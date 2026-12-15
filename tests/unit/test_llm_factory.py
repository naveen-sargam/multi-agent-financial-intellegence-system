"""Unit tests for the LLM factory."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from financial_intel.agents.llm_factory import build_llm
from financial_intel.config import LLMProvider, Settings


def test_build_llm_ollama_uses_local_base_url() -> None:
    settings = Settings(
        llm_provider=LLMProvider.OLLAMA,
        llm_model="llama3.2",
        ollama_base_url="http://localhost:11434/v1",
    )
    with patch("langchain_openai.ChatOpenAI") as mock_cls:
        mock_cls.return_value = MagicMock()
        build_llm(settings)

    mock_cls.assert_called_once()
    kwargs = mock_cls.call_args.kwargs
    assert kwargs["model"] == "llama3.2"
    assert kwargs["base_url"] == "http://localhost:11434/v1"
    assert kwargs["api_key"] == "ollama"
    assert kwargs["temperature"] == 0
    assert kwargs["reasoning_effort"] == "none"


def test_build_llm_openai_passes_optional_base_url() -> None:
    settings = Settings(
        llm_provider=LLMProvider.OPENAI,
        llm_model="gpt-4o-mini",
        openai_api_key="sk-test",
        openai_base_url="https://example.com/v1",
    )
    with patch("langchain_openai.ChatOpenAI") as mock_cls:
        mock_cls.return_value = MagicMock()
        build_llm(settings)

    kwargs = mock_cls.call_args.kwargs
    assert kwargs["api_key"] == "sk-test"
    assert kwargs["base_url"] == "https://example.com/v1"


def test_build_llm_anthropic() -> None:
    settings = Settings(
        llm_provider=LLMProvider.ANTHROPIC,
        llm_model="claude-3-5-haiku-latest",
        anthropic_api_key="ant-test",
    )
    with patch("langchain_anthropic.ChatAnthropic") as mock_cls:
        mock_cls.return_value = MagicMock()
        build_llm(settings)

    kwargs = mock_cls.call_args.kwargs
    assert kwargs["model"] == "claude-3-5-haiku-latest"
    assert kwargs["api_key"] == "ant-test"
