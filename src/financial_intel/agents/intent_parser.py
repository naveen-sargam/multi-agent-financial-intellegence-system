"""Intent Parser Agent.

Parses a raw user query into a structured `ParsedIntent` using an LLM with
`with_structured_output`. This is the entry point of the pipeline.
"""

from __future__ import annotations

import logging

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from financial_intel.models.intent import ParsedIntent
from financial_intel.prompts.intent_parser import SYSTEM_PROMPT, USER_TEMPLATE

logger = logging.getLogger(__name__)


def parse_intent(query: str, llm: BaseChatModel) -> ParsedIntent:
    """Parse a user query into a structured intent.

    Args:
        query: Raw natural-language financial question from the user.
        llm: Pre-configured LangChain chat model.

    Returns:
        A `ParsedIntent` with resolved symbols, analysis type, and time horizon.
    """
    structured_llm = llm.with_structured_output(ParsedIntent)
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=USER_TEMPLATE.format(query=query)),
    ]
    logger.debug("Parsing intent for query: %s", query)
    result = structured_llm.invoke(messages)
    # Ensure raw_query is set (LLM may omit it)
    if isinstance(result, ParsedIntent):
        return result.model_copy(update={"raw_query": query})
    raise ValueError(f"Intent parser returned unexpected type: {type(result)}")
