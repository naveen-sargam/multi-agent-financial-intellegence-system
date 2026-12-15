"""LLM client factory — builds the correct LangChain chat model based on config.

Keeping construction here means agents receive an already-configured
`BaseChatModel` and tests can inject a fake without touching agent logic.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from financial_intel.config import LLMProvider, Settings, get_settings


def build_llm(settings: Settings | None = None) -> BaseChatModel:
    """Return a configured LangChain chat model.

    Args:
        settings: Optional settings override (useful for tests).
    """
    cfg = settings or get_settings()

    if cfg.llm_provider == LLMProvider.ANTHROPIC:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(  # type: ignore[call-arg]
            model=cfg.llm_model,
            api_key=cfg.anthropic_api_key,
            temperature=0,
        )

    from langchain_openai import ChatOpenAI

    if cfg.llm_provider == LLMProvider.OLLAMA:
        return ChatOpenAI(
            model=cfg.llm_model,
            api_key="ollama",  # local Ollama ignores the key; required by the client
            base_url=cfg.ollama_base_url,
            temperature=0,
            # Thinking models (qwen3.x, etc.) otherwise reason for minutes before
            # answering; our structured-output tasks don't need it. Ignored by
            # non-thinking models.
            reasoning_effort="none",
        )

    kwargs: dict = {
        "model": cfg.llm_model,
        "api_key": cfg.openai_api_key,
        "temperature": 0,
    }
    if cfg.openai_base_url:
        kwargs["base_url"] = cfg.openai_base_url

    return ChatOpenAI(**kwargs)  # type: ignore[arg-type]
