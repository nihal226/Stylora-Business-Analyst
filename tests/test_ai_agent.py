
"""Tests for lightweight AI analyst orchestration."""

import unittest
from datetime import date

from stylora_iq.ai_analyst.agent import BusinessAnalystAgent
from stylora_iq.ai_analyst.config import AISettings
from stylora_iq.ai_analyst.llm import (
    LLMResponse,
    TokenUsage,
    ToolCall,
)
from stylora_iq.ai_analyst.tools import ToolExecutionError


class MockLLM:

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def generate(self, messages, tools=None):
        self.requests.append({
            "messages": list(messages),
            "tools": tools,
        })

        return self.responses.pop(0)


class MockAnalyticsTools:

    branch_id = "PKPLY"

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def execute(self, name, arguments):
        self.calls.append((name, arguments))

        if self.fail:
            raise ToolExecutionError("Test failure")

        return {
            "available": True,
            "tool": name,
            "totals": {
                "recorded_revenue": "660000.00",
                "bill_count": 1500,
                "average_bill_value": "440.00",
            },
        }


def make_tool_call(name="analyze_revenue", call_id="call_1"):
    return ToolCall(
        id=call_id,
        name=name,
        arguments={
            "start_date": "2026-11-01",
            "end_date": "2026-11-30",
            "granularity": "month",
        },
    )


def tool_response(*calls):
    return LLMResponse(
        content="",
        usage=TokenUsage(100, 20),
        tool_calls=tuple(calls),
    )


def final_response(content="Analysis completed."):
    return LLMResponse(
        content=content,
        usage=TokenUsage(200, 50),
    )


class TestBusinessAnalystAgent(unittest.TestCase):

    def build_agent(
        self,
        responses,
        analytics=None,
        **overrides,
    ):
        config = {
            "provider": "mock",
            "api_key": "",
            "model": "mock-model",
            "max_input_tokens": 20000,
        }

        config.update(overrides)

        settings = AISettings(**config)

        llm = MockLLM(responses)

        analytics = (
            analytics
            if analytics is not None
            else MockAnalyticsTools()
        )

        agent = BusinessAnalystAgent(
            llm=llm,
            analytics_tools=analytics,
            settings=settings,
        )

        return agent, llm, analytics

    def ask(self, agent, question="Analyze November revenue"):
        return agent.ask(
            question=question,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )

    def test_direct_response(self):
        agent, llm, analytics = self.build_agent([
            final_response("Revenue is not profit."),
        ])

        result = self.ask(
            agent,
            "What is the difference between revenue and profit?",
        )

        self.assertTrue(result.completed)
        self.assertEqual(result.llm_calls, 1)
        self.assertEqual(result.tool_calls, 0)
        self.assertEqual(len(analytics.calls), 0)

    def test_single_tool(self):
        agent, llm, analytics = self.build_agent([
            tool_response(make_tool_call()),
            final_response(),
        ])

        result = self.ask(agent)

        self.assertTrue(result.completed)
        self.assertEqual(result.llm_calls, 2)
        self.assertEqual(result.tool_calls, 1)
        self.assertEqual(
            result.tools_used,
            ("analyze_revenue",),
        )

    def test_multiple_tools(self):
        agent, llm, analytics = self.build_agent([
            tool_response(
                make_tool_call("analyze_revenue", "call_1"),
                make_tool_call("analyze_customers", "call_2"),
                make_tool_call("analyze_services", "call_3"),
            ),
            final_response(),
        ])

        result = self.ask(agent)

        self.assertTrue(result.completed)
        self.assertEqual(result.llm_calls, 2)
        self.assertEqual(result.tool_calls, 3)
        self.assertEqual(len(analytics.calls), 3)

    def test_duplicate_tool_cache(self):
        agent, llm, analytics = self.build_agent([
            tool_response(
                make_tool_call(call_id="call_1"),
                make_tool_call(call_id="call_2"),
            ),
            final_response(),
        ])

        result = self.ask(agent)

        self.assertEqual(result.tool_calls, 2)

        # Two requests, but only one analytics execution.
        self.assertEqual(len(analytics.calls), 1)

    def test_tool_failure(self):
        agent, llm, analytics = self.build_agent(
            [
                tool_response(make_tool_call()),
                final_response("Data could not be retrieved."),
            ],
            analytics=MockAnalyticsTools(fail=True),
        )

        result = self.ask(agent)

        self.assertTrue(result.completed)
        self.assertIn("could not", result.answer)

        messages = llm.requests[1]["messages"]

        tool_messages = [
            message for message in messages
            if message["role"] == "tool"
        ]

        self.assertEqual(len(tool_messages), 1)
        self.assertIn(
            '"available": false',
            tool_messages[0]["content"],
        )

    def test_tool_limit(self):
        agent, llm, analytics = self.build_agent(
            [
                tool_response(
                    make_tool_call("analyze_revenue", "call_1"),
                    make_tool_call("analyze_customers", "call_2"),
                    make_tool_call("analyze_services", "call_3"),
                ),
                final_response(),
            ],
            max_tool_calls=2,
        )

        result = self.ask(agent)

        self.assertEqual(result.tool_calls, 2)
        self.assertEqual(len(analytics.calls), 2)
        self.assertIsNone(llm.requests[1]["tools"])

    def test_llm_call_limit(self):
        agent, llm, analytics = self.build_agent(
            [
                tool_response(make_tool_call()),
                tool_response(
                    make_tool_call(
                        "analyze_customers",
                        "call_2",
                    )
                ),
            ],
            max_llm_calls=2,
        )

        result = self.ask(agent)

        self.assertFalse(result.completed)
        self.assertEqual(result.llm_calls, 2)
        self.assertIsNone(llm.requests[-1]["tools"])

    def test_input_budget(self):
        agent, llm, analytics = self.build_agent(
            [final_response()],
            max_input_tokens=10,
        )

        result = self.ask(agent)

        self.assertFalse(result.completed)
        self.assertEqual(result.llm_calls, 0)
        self.assertIn("budget", result.answer)

    def test_token_tracking(self):
        agent, llm, analytics = self.build_agent([
            tool_response(make_tool_call()),
            final_response(),
        ])

        result = self.ask(agent)

        self.assertEqual(result.usage.input_tokens, 300)
        self.assertEqual(result.usage.output_tokens, 70)
        self.assertEqual(result.usage.total_tokens, 370)

    def test_empty_question(self):
        agent, llm, analytics = self.build_agent([])

        with self.assertRaises(ValueError):
            self.ask(agent, "   ")


if __name__ == "__main__":
    unittest.main()
