
"""Configuration for the STYLORA IQ AI Business Analyst."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass(frozen=True)
class AISettings:

    provider: str
    api_key: str = field(repr=False)
    model: str

    max_llm_calls: int = 3
    max_tool_calls: int = 5

    max_output_tokens: int = 1000
    max_input_tokens: int = 12000

    max_history_messages: int = 6
    timeout_seconds: int = 180
    temperature: float = 0.2

    @classmethod
    def from_environment(cls) -> AISettings:

        load_dotenv()

        settings = cls(
            provider=os.getenv(
                "AI_PROVIDER", ""
            ).strip().lower(),

            api_key=os.getenv(
                "AI_API_KEY", ""
            ).strip(),

            model=os.getenv(
                "AI_MODEL", ""
            ).strip(),

            max_llm_calls=int(
                os.getenv("AI_MAX_LLM_CALLS", "3")
            ),

            max_tool_calls=int(
                os.getenv("AI_MAX_TOOL_CALLS", "5")
            ),

            max_output_tokens=int(
                os.getenv("AI_MAX_OUTPUT_TOKENS", "1000")
            ),

            max_input_tokens=int(
                os.getenv("AI_MAX_INPUT_TOKENS", "12000")
            ),

            max_history_messages=int(
                os.getenv("AI_MAX_HISTORY_MESSAGES", "6")
            ),

            timeout_seconds=int(
                os.getenv("AI_TIMEOUT_SECONDS", "180")
            ),

            temperature=float(
                os.getenv("AI_TEMPERATURE", "0.2")
            ),
        )

        settings.validate()

        return settings

    def validate(self) -> None:

        if not 2 <= self.max_llm_calls <= 3:
            raise ValueError(
                "AI_MAX_LLM_CALLS must be between 2 and 3."
            )

        if not 1 <= self.max_tool_calls <= 5:
            raise ValueError(
                "AI_MAX_TOOL_CALLS must be between 1 and 5."
            )

        if self.max_output_tokens <= 0:
            raise ValueError(
                "AI_MAX_OUTPUT_TOKENS must be positive."
            )

        if self.max_input_tokens <= 0:
            raise ValueError(
                "AI_MAX_INPUT_TOKENS must be positive."
            )

        if self.max_history_messages < 0:
            raise ValueError(
                "AI_MAX_HISTORY_MESSAGES cannot be negative."
            )

        if self.timeout_seconds <= 0:
            raise ValueError(
                "AI_TIMEOUT_SECONDS must be positive."
            )

        if not 0.0 <= self.temperature <= 1.0:
            raise ValueError(
                "AI_TEMPERATURE must be between 0 and 1."
            )

    @property
    def is_configured(self) -> bool:

        if self.provider.lower() == "ollama":
            return bool(self.model)

        return bool(
            self.provider
            and self.api_key
            and self.model
        )
