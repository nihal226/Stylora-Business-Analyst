
"""Local demonstration client using synthetic responses."""

from stylora_iq.ai_analyst.llm import (
    LLMResponse,
    TokenUsage,
)


class DemoLLM:

    def generate(self, messages, tools=None):

        return LLMResponse(
            content=(
                "### Demonstration response\n\n"
                "This confirms that the chat interface and "
                "agent execution loop are connected.\n\n"
                "Live analytical reasoning is not enabled. "
                "No business conclusions have been generated."
            ),
            usage=TokenUsage(
                input_tokens=0,
                output_tokens=0,
            ),
        )
