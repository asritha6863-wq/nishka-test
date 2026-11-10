"""Split a long WhatsApp alert into a few messages: head + " | "-joined lines + tail, each under the template's text limit."""
from typing import List

MAX_TEXT = 850


def chunk_texts(head: str, lines: List[str], tail: str, limit: int = MAX_TEXT) -> List[str]:
    out, cur = [], []
    for ln in lines:
        if cur and len(head) + len(" | ".join(cur + [ln])) + len(tail) > limit:
            out.append(cur)
            cur = []
        cur.append(ln)
    out.append(cur)
    return [head + " | ".join(c) + tail for c in out]
