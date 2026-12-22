
"""Lightweight AI Business Analyst orchestration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from stylora_iq.ai_analyst.config import AISettings
from stylora_iq.ai_analyst.llm import LLMClient, TokenUsage
from stylora_iq.ai_analyst.prompts import build_system_prompt
from stylora_iq.ai_analyst.tools import (
    AnalyticsTools,
    MultiBranchAnalyticsTools,
    ToolExecutionError,
    get_tool_definitions,
    get_multi_branch_tool_definitions,
)


@dataclass(frozen=True)
class AgentResponse:
    answer: str
    usage: TokenUsage
    llm_calls: int
    tool_calls: int
    tools_used: tuple[str, ...]
    completed: bool


class BusinessAnalystAgent:

    def __init__(
    self,
    llm: LLMClient,
    analytics_tools: AnalyticsTools | MultiBranchAnalyticsTools,
    settings: AISettings,
):
        self.llm = llm
        self.analytics_tools = analytics_tools
        self.settings = settings

    def ask(
        self,
        question: str,
        start_date: date,
        end_date: date,
        history: list[dict[str, Any]] | None = None,
    ) -> AgentResponse:

        question = question.strip()

        if not question:
            raise ValueError("Question cannot be empty.")

        if len(question) > 2000:
            raise ValueError("Question is too long.")

        today = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).date()

        is_multi_branch = isinstance(
            self.analytics_tools,
            MultiBranchAnalyticsTools,
        )

        if is_multi_branch:

            system_prompt = build_system_prompt(
                branch_id="",
                today=today,
                start_date=start_date,
                end_date=end_date,
                branch_ids=self.analytics_tools.branch_ids,
            )

        else:

            system_prompt = build_system_prompt(
                branch_id=self.analytics_tools.branch_id,
                today=today,
                start_date=start_date,
                end_date=end_date,
            )

        messages = [
            {
                "role": "system",
                "content": system_prompt,
            }
        ]

        # Include only recent conversational messages.
        safe_history = [
            {
                "role": message["role"],
                "content": message["content"][:2000],
            }
            for message in (history or [])
            if message.get("role") in {"user", "assistant"}
            and isinstance(message.get("content"), str)
        ]

        history_limit = self.settings.max_history_messages

        if history_limit > 0:
            messages.extend(safe_history[-history_limit:])

        messages.append({
            "role": "user",
            "content": question,
        })

        definitions = (
    get_multi_branch_tool_definitions()
    if is_multi_branch
    else get_tool_definitions()
)

        input_tokens = 0
        output_tokens = 0
        llm_calls = 0
        tool_calls = 0
        tools_used = []

        # Avoid repeating identical analytics queries.
        tool_cache = {}

        def finish(
            answer: str,
            completed: bool = True,
        ) -> AgentResponse:

            return AgentResponse(
                answer=answer,
                usage=TokenUsage(
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                ),
                llm_calls=llm_calls,
                tool_calls=tool_calls,
                tools_used=tuple(tools_used),
                completed=completed,
            )

        while llm_calls < self.settings.max_llm_calls:

            final_round = (
                llm_calls == self.settings.max_llm_calls - 1
            )

            allow_tools = (
                not final_round
                and tool_calls < self.settings.max_tool_calls
            )

            active_tools = definitions if allow_tools else None

            if not allow_tools:
                messages.append({
                    "role": "user",
                    "content": (
                        "Provide your final answer using the "
                        "available evidence. State any limitations. "
                        "Do not request additional tools."
                    ),
                })

            # Preliminary conservative input-size check.
            # Exact enforcement requires provider token counting.
            payload = json.dumps(
                {
                    "messages": messages,
                    "tools": active_tools,
                },
                ensure_ascii=False,
            )

            estimated_tokens = (
                len(payload.encode("utf-8")) + 2
            ) // 3

            if (
                input_tokens + estimated_tokens
                > self.settings.max_input_tokens
            ):
                return finish(
                    "The analysis reached its input budget. "
                    "Please narrow the question or date range.",
                    completed=False,
                )

            llm_calls += 1

            try:
                response = self.llm.generate(
                    messages=messages,
                    tools=active_tools,
                )

            except Exception:
                return finish(
                    "The AI service is temporarily unavailable. "
                    "Please try again later.",
                    completed=False,
                )

            input_tokens += response.usage.input_tokens
            output_tokens += response.usage.output_tokens

            if not response.tool_calls:
                return finish(
                    response.content
                    or "No analytical response was generated.",
                    completed=bool(response.content),
                )

            if not allow_tools:
                return finish(
                    "The analysis reached its investigation limit.",
                    completed=False,
                )

            messages.append({
                "role": "assistant",
                "content": response.content or None,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(
                                call.arguments
                            ),
                        },
                    }
                    for call in response.tool_calls
                ],
            })

            for call in response.tool_calls:

                if tool_calls >= self.settings.max_tool_calls:
                    result = {
                        "available": False,
                        "error": "Tool execution limit reached.",
                    }

                else:
                    tool_calls += 1

                    cache_key = (
                        call.name,
                        json.dumps(
                            call.arguments,
                            sort_keys=True,
                        ),
                    )

                    if cache_key in tool_cache:
                        result = tool_cache[cache_key]

                    else:
                        try:
                            result = self.analytics_tools.execute(
                                call.name,
                                call.arguments,
                            )

                            tool_cache[cache_key] = result

                            if call.name not in tools_used:
                                tools_used.append(call.name)

                        except ToolExecutionError:
                            result = {
                                "available": False,
                                "error": (
                                    "Requested analytics could "
                                    "not be retrieved."
                                ),
                            }

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(
                        result,
                        ensure_ascii=False,
                    ),
                })

        return finish(
            "The analysis reached its execution limit.",
            completed=False,
        )
