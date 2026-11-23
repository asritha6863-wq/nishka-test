"""pt.580 — one call to the document reader (OpenAI vision via the Emergent key) with automatic retries, so a single provider
hiccup ('The reader could not process this file right now') no longer reaches the person scanning a quotation / bill / delivery note."""
import asyncio
import base64
import logging
import os
import uuid

logger = logging.getLogger(__name__)


async def read_pages(system: str, prompt: str, pages: list, model: tuple, tag: str, attempts: int = 3) -> str:
    from emergentintegrations.llm.chat import ImageContent, LlmChat, UserMessage
    key = os.environ.get("EMERGENT_LLM_KEY")
    images = [ImageContent(image_base64=base64.b64encode(p).decode()) for p in pages]
    last: Exception = RuntimeError("no attempt made")
    for i in range(attempts):
        try:
            chat = LlmChat(api_key=key, session_id=f"{tag}-{uuid.uuid4()}", system_message=system).with_model(*model)
            text = await chat.send_message(UserMessage(text=prompt, file_contents=images))
            return text if isinstance(text, str) else str(text)
        except Exception as e:  # noqa: BLE001
            last = e
            logger.warning("%s: reader attempt %s/%s failed: %s", tag, i + 1, attempts, e)
            if i < attempts - 1:
                await asyncio.sleep(2 * (i + 1))
    raise last
