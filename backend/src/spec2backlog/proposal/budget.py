"""Context-window guard: reject prompts that cannot fit before calling the model."""

from __future__ import annotations

import math
from collections.abc import Sequence

from spec2backlog.config import Settings
from spec2backlog.llm.base import ChatMessage

# Deliberately conservative for English prose and code-heavy specs, and needs no tokenizer.
CHARS_PER_TOKEN = 3.2
TOKENS_PER_MESSAGE = 8  # chat-template overhead per message


class ContextBudgetError(Exception):
    def __init__(self, estimate: int, output_budget: int, limit: int) -> None:
        self.estimate = estimate
        self.output_budget = output_budget
        self.limit = limit
        super().__init__(
            f"Prompt is about {estimate} tokens; with LLM_MAX_OUTPUT_TOKENS={output_budget} it exceeds "
            f"VLLM_MAX_CONTEXT_TOKENS={limit}. Shorten the spec or raise the limits."
        )


def estimate_tokens(messages: Sequence[ChatMessage]) -> int:
    chars = sum(len(m["content"]) for m in messages)
    return math.ceil(chars / CHARS_PER_TOKEN) + TOKENS_PER_MESSAGE * len(messages)


def check_budget(messages: Sequence[ChatMessage], settings: Settings) -> None:
    estimate = estimate_tokens(messages)
    if estimate + settings.llm_max_output_tokens > settings.vllm_max_context_tokens:
        raise ContextBudgetError(estimate, settings.llm_max_output_tokens, settings.vllm_max_context_tokens)
