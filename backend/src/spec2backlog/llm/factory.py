"""Select the LLM client from settings. No code change is needed to switch providers."""

from __future__ import annotations

from spec2backlog.config import LLMProvider, Settings
from spec2backlog.llm.base import LLMClient
from spec2backlog.llm.fake import FakeLLMClient, ScriptedFakeLLM
from spec2backlog.llm.vllm import VLLMClient


def create_llm_client(settings: Settings) -> LLMClient:
    if settings.llm_provider is LLMProvider.FAKE:
        if settings.llm_fake_script is not None:
            return ScriptedFakeLLM.from_file(settings.llm_fake_script)
        return FakeLLMClient()
    if settings.llm_provider is LLMProvider.VLLM:
        return VLLMClient(settings)
    raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")  # pragma: no cover
