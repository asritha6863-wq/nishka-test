"""pt.460 — one place for the LLM choice. Text work runs on Claude Sonnet 5.5 (Emergent universal key);
images / PDFs stay on a vision-capable model because Claude through the universal key is text-only."""
import os
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

TEXT_MODEL = ("anthropic", "claude-sonnet-5-5")
VISION_MODEL = ("openai", "gpt-5.4-mini")
TEXT_MODEL_LABEL = "Claude Sonnet 5.5"


def llm_key() -> str:
    return os.environ.get("EMERGENT_LLM_KEY") or ""


def text_chat(session_id: str, system_message: str, *, max_tokens: Optional[int] = None):
    """A Claude text chat (emergentintegrations LlmChat) — history is kept by the caller in Mongo, not by the library."""
    from emergentintegrations.llm.chat import LlmChat
    chat = LlmChat(api_key=llm_key(), session_id=session_id, system_message=system_message).with_model(*TEXT_MODEL)
    if max_tokens:  # NOTE: Claude's thinking tokens count against this — keep it generous (>= 2000) or leave it unset
        chat = chat.with_params(max_tokens=max_tokens)
    return chat
