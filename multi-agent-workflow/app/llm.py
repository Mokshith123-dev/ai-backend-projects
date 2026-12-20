"""OPTIONAL LLM integration points — not used by the deterministic core.

The agents in app/agents.py are rule/template-based so this project runs and
tests with NO paid API keys. If you add keys, you can swap a template step
for a model call here, e.g.:

    # OpenAI:    from openai import OpenAI; client = OpenAI()  # OPENAI_API_KEY
    # Anthropic: from anthropic import Anthropic              # ANTHROPIC_API_KEY
    # LangGraph: model Planner -> Researcher -> Writer -> Reviewer as graph
    #            nodes sharing state, with a human-in-the-loop interrupt
    #            before completion when confidence is low.

Nothing in this module is imported by the default workflow path.
"""
from .config import settings


def llm_available() -> dict:
    """Report which optional providers are configured (never required)."""
    return {
        "openai": bool(settings.openai_api_key),
        "anthropic": bool(settings.anthropic_api_key),
        "mode": "deterministic (default)" ,
    }
