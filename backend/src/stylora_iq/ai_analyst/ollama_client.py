
"""Local Ollama LLM client for STYLORA IQ."""

from __future__ import annotations

import json
from typing import Any
from urllib.request import Request, urlopen
from uuid import uuid4

from stylora_iq.ai_analyst.config import AISettings
from stylora_iq.ai_analyst.llm import (
    LLMError,
    LLMResponse,
    TokenUsage,
    ToolCall,
)


class OllamaClient:

    API_URL = "http://127.0.0.1:11434/api/chat"

    def __init__(self, settings: AISettings):

        self.settings = settings

        if settings.provider.lower() != "ollama":
            raise LLMError("Invalid Ollama configuration.")

        if not settings.model:
            raise LLMError("Ollama model is not configured.")

    def _convert_messages(
        self,
        messages: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:

        converted = []
        tool_names = {}

        for message in messages:

            role = message["role"]

            item = {
                "role": role,
                "content": message.get("content") or "",
            }

            if role == "assistant" and message.get("tool_calls"):

                calls = []

                for call in message["tool_calls"]:

                    function = call["function"]

                    arguments = function["arguments"]

                    if isinstance(arguments, str):
                        arguments = json.loads(arguments)

                    tool_names[call["id"]] = function["name"]

                    calls.append({
                        "function": {
                            "name": function["name"],
                            "arguments": arguments,
                        }
                    })

                item["tool_calls"] = calls

            elif role == "tool":

                call_id = message.get("tool_call_id")

                if call_id not in tool_names:
                    raise LLMError("Invalid tool response.")

                item["tool_name"] = tool_names[call_id]

            converted.append(item)

        return converted

    def generate(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:

        try:

            payload = {
                "model": self.settings.model,
                "messages": self._convert_messages(messages),
                "stream": False,
                "think": False,
                "keep_alive": "5m",
                "options": {
                    "temperature": self.settings.temperature,
                    "num_ctx": 8192,
                    "num_predict": (
                        self.settings.max_output_tokens
                    ),
                },
            }

            if tools:
                payload["tools"] = tools

            request = Request(
                self.API_URL,
                data=json.dumps(
                    payload,
                    ensure_ascii=False,
                ).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                },
                method="POST",
            )

            with urlopen(
                request,
                timeout=self.settings.timeout_seconds,
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            if not result.get("done"):
                raise LLMError("Incomplete Ollama response.")

            message = result["message"]

            tool_calls = []

            for call in message.get("tool_calls", []):

                function = call["function"]

                arguments = function.get("arguments", {})

                if isinstance(arguments, str):
                    arguments = json.loads(arguments)

                if not isinstance(arguments, dict):
                    raise LLMError("Invalid tool arguments.")

                tool_calls.append(
                    ToolCall(
                        id=call.get("id") or uuid4().hex,
                        name=function["name"],
                        arguments=arguments,
                    )
                )

            return LLMResponse(
                content=message.get("content") or "",
                usage=TokenUsage(
                    input_tokens=int(
                        result.get("prompt_eval_count", 0)
                    ),
                    output_tokens=int(
                        result.get("eval_count", 0)
                    ),
                ),
                tool_calls=tuple(tool_calls),
            )

        except LLMError:
            raise

        except Exception:
            raise LLMError(
                "Local Ollama request failed."
            ) from None
