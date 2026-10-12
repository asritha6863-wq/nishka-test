"""pt.353 — application-level encryption for personal identifiers (passport / visa / ID numbers).
Key: PII_KEY (urlsafe base64, 32 bytes) or, when absent, derived from JWT_SECRET so no extra env var is needed."""
import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


def _key() -> bytes:
    raw = (os.environ.get("PII_KEY") or "").strip()
    if raw:
        return raw.encode()
    from helpers.session_auth import JWT_SECRET
    if not (os.environ.get("JWT_SECRET") or "").strip():
        logger.warning("PII_KEY / JWT_SECRET not set — encrypted identifiers will not survive a restart")
    return base64.urlsafe_b64encode(hashlib.sha256(f"nishka-pii:{JWT_SECRET}".encode()).digest())


_fernet = Fernet(_key())
PREFIX = "enc:"


def encrypt(value) -> str | None:
    s = str(value or "").strip()
    if not s:
        return None
    return PREFIX + _fernet.encrypt(s.encode()).decode()


def decrypt(token) -> str | None:
    if not token:
        return None
    s = str(token)
    if not s.startswith(PREFIX):
        return s
    try:
        return _fernet.decrypt(s[len(PREFIX):].encode()).decode()
    except (InvalidToken, ValueError):
        return None


def mask(value, keep: int = 4) -> str:
    s = str(value or "")
    if not s:
        return ""
    return "•" * max(2, len(s) - keep) + s[-keep:] if len(s) > keep else "•" * len(s)


def last4(token) -> str:
    return mask(decrypt(token))
