"""pt.463 — Briefing replies: a director answers the morning-briefing WhatsApp with a question → Claude answers
(same branch scope as the app) → the reply goes back on WhatsApp.

Inbound text arrives on the existing provider webhook (/api/whatsapp/engati/delivery-webhook and the Nexus alias);
`extract_inbound_messages()` understands the Meta Cloud shape (entry[].changes[].value.messages[]) and the flat
shapes BSPs use ({from|sender|mobile, text|body|message, id}). The sender must be an active employee whose mobile
is on file and who may use the assistant (access level). One WhatsApp conversation per person per day
(`ai_chat_sessions.channel = "whatsapp"`), attached to that day's briefing so "what should I focus on?" works.

pt.639 — a WhatsApp VOICE message is a question too: the recording is fetched (a link in the callback, or the provider's media ID),
turned into text (the same speech-to-text as the app's microphone) and answered like a typed question; the answer starts with
what was heard. A recording that cannot be fetched or understood gets a short 'please type it' reply and is kept in the log.

pt.640 — a question may be Malayalam (Malayalam script, typed in English letters, or spoken); the answer's language and whether it is
also spoken are settings (Nishka AI Assistant → WhatsApp replies): `reply_language` english (standard) / same / both, `voice_reply`
off (standard: text only) / voice_note (the text, then a WhatsApp voice note — refused by the provider → a 'Listen' link) / listen_link.
"""
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from database import db
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor
from helpers.uae_date import uae_now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp/inbound", tags=["whatsapp-inbound"])

LOG = "whatsapp_inbound_log"
MAX_PER_DAY = 40
MAX_REPLY_CHARS = 1500
INACTIVE_NOTE = "Hi — your Nishka One profile is switched off at the moment, so I can't share company information. Please contact HR to switch it back on."
_TEXT_KEYS = ("text", "body", "message", "msg", "content", "caption")
_FROM_KEYS = ("from", "sender", "mobile", "msisdn", "wa_id", "waId", "phone", "phoneNumber", "phone_number", "source", "customer")
_ID_KEYS = ("id", "messageId", "message_id", "wamid", "msgId", "msg_id")
_NAME_KEYS = ("name", "profileName", "profile_name", "senderName")
_AUDIO_KEYS = ("audio", "voice", "ptt")
_MEDIA_KEYS = ("media", "attachment", "file", "document")
_URL_KEYS = ("url", "link", "media_url", "mediaUrl", "file_url", "fileUrl", "download_url", "downloadUrl", "payload_url", "href")
_MID_KEYS = ("id", "media_id", "mediaId")
_MIME_KEYS = ("mime_type", "mimeType", "mimetype", "content_type", "contentType")
VOICE_MAX_BYTES = 16 * 1024 * 1024
VOICE_NOT_OPENED = "🎤 I got your voice message but could not open it. Please send it again, or type your question."
VOICE_NOT_HEARD = "🎤 I could not make out what you said in that voice message. Please record it again (a short one, close to the phone), or type your question."


def _digits(x: Any) -> str:
    return re.sub(r"\D", "", str(x or ""))


def _text_of(m: Dict[str, Any]) -> str:
    for k in _TEXT_KEYS:
        v = m.get(k)
        if isinstance(v, dict):
            v = v.get("body") or v.get("text") or v.get("content")
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _audio_of(m: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """The voice / audio part of an inbound message → {url, id, mime} (a link, the provider's media ID, or both); None when there is none."""
    typ = str(m.get("type") or m.get("message_type") or m.get("messageType") or "").lower()
    nodes = [(k, m[k]) for k in _AUDIO_KEYS + _MEDIA_KEYS if isinstance(m.get(k), dict)]
    for k in ("attachments", "media"):
        nodes += [(k, a) for a in (m.get(k) if isinstance(m.get(k), list) else []) if isinstance(a, dict)]
    for key, node in nodes:
        mime = next((str(node[k]) for k in _MIME_KEYS if node.get(k)), "")
        if key not in _AUDIO_KEYS and typ not in _AUDIO_KEYS and str(node.get("type") or "").lower() not in _AUDIO_KEYS and "audio" not in mime.lower():
            continue
        url = next((str(node[k]) for k in _URL_KEYS if str(node.get(k) or "").lower().startswith(("http://", "https://"))), "")
        mid = next((str(node[k]) for k in _MID_KEYS if node.get(k)), "")
        if url or mid:
            return {"url": url, "id": mid, "mime": mime}
    if typ in _AUDIO_KEYS:   # flat: {type: "audio", media_url: …} / {type: "audio", media_id: …}
        url = next((str(m[k]) for k in _URL_KEYS if str(m.get(k) or "").lower().startswith(("http://", "https://"))), "")
        mid = next((str(m[k]) for k in ("media_id", "mediaId") if m.get(k)), "")
        if url or mid:
            return {"url": url, "id": mid, "mime": next((str(m[k]) for k in _MIME_KEYS if m.get(k)), "")}
    return None


def _from_of(m: Dict[str, Any], parent: Optional[Dict[str, Any]] = None) -> str:
    for src in (m, parent or {}):
        for k in _FROM_KEYS:
            v = src.get(k)
            if isinstance(v, dict):
                v = v.get("wa_id") or v.get("waId") or v.get("phone") or v.get("id") or v.get("number")
            if v and len(_digits(v)) >= 8:
                return _digits(v)
    return ""


def extract_inbound_messages(body: Any) -> List[Dict[str, Any]]:
    """→ [{from, text, id, name[, audio]}] for every inbound TEXT or VOICE message in a provider callback (statuses are ignored)."""
    out: List[Dict[str, Any]] = []
    if not isinstance(body, dict):
        return out

    def _add(m: Dict[str, Any], parent: Optional[Dict[str, Any]] = None, contacts: Optional[List[Dict[str, Any]]] = None):
        audio = _audio_of(m)
        if audio and _from_of(m, parent):   # pt.639 — a voice message: answered like a typed question once it is turned into text
            out.append({"from": _from_of(m, parent), "text": "", "audio": audio, "id": next((str(m[k]) for k in _ID_KEYS if m.get(k) and not isinstance(m[k], dict)), ""),
                        "name": next((str(m[k]) for k in _NAME_KEYS if m.get(k)), "")[:80]})
            return
        if str(m.get("type") or "text").lower() not in ("text", "chat", "message", "button", "interactive"):
            return
        if m.get("status") and not _text_of(m):
            return  # a delivery receipt, not a message
        text = _text_of(m)
        if not text and isinstance(m.get("button"), dict):
            text = str(m["button"].get("text") or "")
        if not text and isinstance(m.get("interactive"), dict):
            br = m["interactive"].get("button_reply") or m["interactive"].get("list_reply") or {}
            text = str(br.get("title") or "")
        frm = _from_of(m, parent)
        if not text or not frm:
            return
        name = ""
        for c in contacts or []:
            if _digits(c.get("wa_id")) == frm:
                name = str((c.get("profile") or {}).get("name") or "")
        for k in _NAME_KEYS:
            name = name or str(m.get(k) or "")
        mid = next((str(m[k]) for k in _ID_KEYS if m.get(k)), "")
        out.append({"from": frm, "text": text[:2000], "id": mid, "name": name[:80]})

    for ent in body.get("entry") or []:                      # Meta Cloud / most BSPs
        for ch in ent.get("changes") or []:
            val = ch.get("value") or {}
            for m in val.get("messages") or []:
                if isinstance(m, dict):
                    _add(m, val, val.get("contacts"))
    if out:
        return out
    for key in ("messages", "data", "results", "events", "payload"):
        lst = body.get(key)
        if isinstance(lst, dict):
            lst = [lst]
        if isinstance(lst, list):
            for m in lst:
                if isinstance(m, dict):
                    _add(m, body)
    if out:
        return out
    if (_text_of(body) and not body.get("status") or _audio_of(body)) and _from_of(body):   # flat single message
        _add(body)
    return out


# ── pt.639 — a voice message → text ──────────────────────────────────
async def _public(url: str) -> bool:
    """Only an https link to a public host is fetched — a callback must never make the server read its own network."""
    import asyncio
    import ipaddress
    from urllib.parse import urlparse
    p = urlparse(url)
    if p.scheme != "https" or not p.hostname:
        return False
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(p.hostname, p.port or 443)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


async def _get_bytes(url: str, headers: Optional[Dict[str, str]] = None) -> Optional[tuple]:
    import httpx
    async with httpx.AsyncClient(timeout=40, follow_redirects=False) as c:
        for _ in range(4):   # redirects are followed by hand so every hop is checked
            if not await _public(url):
                return None
            async with c.stream("GET", url, headers=headers or {}) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    url, headers = str(r.url.join(r.headers["location"])), None   # our sign-in is not carried to another address
                    continue
                if r.status_code != 200:
                    return None
                data = b""
                async for chunk in r.aiter_bytes():
                    data += chunk
                    if len(data) > VOICE_MAX_BYTES:
                        return None
                return data, (r.headers.get("content-type") or "").split(";")[0].strip().lower()
    return None


async def fetch_voice(audio: Dict[str, Any], provider: str = "") -> Optional[tuple]:
    """The recording as (bytes, mime) — from the link in the callback, else from the provider by its media ID; None when it cannot be fetched."""
    if audio.get("data"):
        return audio["data"], str(audio.get("mime") or "")
    try:
        from routes.whatsapp_nexus import _base, auth_headers, get_nexus_config
        cfg = await get_nexus_config()
        base = _base(cfg) if cfg else ""
        url = str(audio.get("url") or "")
        if url:
            own = bool(base) and url.split("/")[2:3] == base.split("/")[2:3]   # a link on the provider's own host needs our sign-in
            got = await _get_bytes(url, await auth_headers(cfg) if own else None)
            if got and "json" not in got[1]:
                return got[0], got[1] or str(audio.get("mime") or "")
        if audio.get("id") and base:
            for path in (f"/v1/whatsapp/media/{audio['id']}", f"/v1/media/{audio['id']}"):
                got = await _get_bytes(base + path, await auth_headers(cfg))
                if got and "json" in got[1]:   # the provider answers with a link to the file
                    import json as _json
                    link = next((str(v) for v in (_json.loads(got[0].decode("utf-8", "replace")) or {}).values() if str(v).lower().startswith("http")), "")
                    got = await _get_bytes(link, await auth_headers(cfg)) if link else None
                if got and got[0] and "json" not in got[1]:
                    return got[0], got[1] or str(audio.get("mime") or "")
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] voice message could not be fetched: %s", e)
    return None


def _as_wav(raw: bytes) -> bytes:
    """Any recording WhatsApp sends (a voice note is Ogg / Opus; also AAC, AMR, MP3, M4A) → 16 kHz mono WAV, which the speech-to-text accepts."""
    import io
    import wave

    import av
    with av.open(io.BytesIO(raw)) as src:
        stream = next(s for s in src.streams if s.type == "audio")
        res, pcm = av.AudioResampler(format="s16", layout="mono", rate=16000), bytearray()
        for frame in src.decode(stream):
            for f in res.resample(frame):
                pcm += bytes(f.planes[0])[: f.samples * 2]
        for f in res.resample(None):
            pcm += bytes(f.planes[0])[: f.samples * 2]
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(pcm))
    return out.getvalue()


def _speech_seconds(wav: bytes) -> float:
    """pt.640 — how long the recording (16 kHz mono WAV) is louder than a quiet room. A silent or hiss-only voice note is not given to the
    speech reader at all: with nothing to hear it makes a question up."""
    import io
    import wave

    import numpy as np
    with wave.open(io.BytesIO(wav)) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
    n = len(pcm) // 320   # 20 ms pieces
    return float((np.sqrt((pcm[: n * 320].reshape(n, 320) ** 2).mean(axis=1)) > 250).sum()) * 0.02 if n else 0.0


def _is_echo(text: str, prompt: str) -> bool:
    """The reader sometimes hands back its own instructions instead of what was said — that is not a question."""
    from difflib import SequenceMatcher
    return SequenceMatcher(None, prompt, text, autojunk=False).find_longest_match(0, len(prompt), 0, len(text)).size >= 25


async def hear(audio: Dict[str, Any], provider: str = "") -> Dict[str, Any]:
    """→ {text} when the voice message was understood, else {problem: 'not_opened' | 'not_heard', detail}."""
    import asyncio

    from routes.ai_voice import MAX_BYTES, MIN_BYTES, STT_PROMPT_ML, transcribe_bytes
    got = await fetch_voice(audio, provider)
    if not got:
        return {"problem": "not_opened", "detail": "no link / media id that could be fetched: " + ", ".join(k for k in ("url", "id") if audio.get(k))}
    data = got[0]
    if len(data) < MIN_BYTES:
        return {"problem": "not_heard", "detail": f"too short ({len(data)} bytes)"}
    try:
        wav = await asyncio.to_thread(_as_wav, data)
        if len(wav) > MAX_BYTES:
            return {"problem": "not_heard", "detail": f"too long ({len(wav) // 32000 // 60} minutes)"}
        if await asyncio.to_thread(_speech_seconds, wav) < 0.3:
            return {"problem": "not_heard", "detail": "nothing but silence"}
        text = await transcribe_bytes(wav, ".wav", prompt=STT_PROMPT_ML)   # pt.640 — English or Malayalam
        if re.search(r"[\u0B80-\u0CFF]", text):   # written in Tamil / Telugu / Kannada script: Malayalam that was taken for a neighbour — read again as Malayalam
            again = await transcribe_bytes(wav, ".wav", "ml", STT_PROMPT_ML)
            text = again if re.search(r"[\u0D00-\u0D7F]", again) else text
        if _is_echo(text, STT_PROMPT_ML):
            return {"problem": "not_heard", "detail": "no speech (the reader returned its own instructions)"}
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] voice message could not be turned into text: %s", e)
        return {"problem": "not_heard", "detail": str(e)[:200]}
    return {"text": text[:2000]} if text else {"problem": "not_heard", "detail": "no speech"}


# ── sender → employee ────────────────────────────────────────────────
async def find_employee_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    """Active profiles first; pt.530 — a switched-off profile is still recognised (whatsapp_gate decides what it gets)."""
    want = _digits(phone)
    if len(want) < 8:
        return None
    tail = want[-9:]
    rx = {"$regex": r"\D*".join(tail) + r"\D*$"}  # digits may be stored with spaces / dashes / 0 prefix
    q = {"$or": [{"official_mobile": rx}, {"personal_mobile": rx}, {"mobile_number": rx}, {"whatsapp_number": rx}]}
    cands = [u async for u in db.users.find(q, {"_id": 0, "password": 0, "password_hash": 0}).limit(10)]
    cands.sort(key=lambda u: u.get("is_active") is False)
    for u in cands:
        for f in ("official_mobile", "personal_mobile", "mobile_number", "whatsapp_number"):
            if _digits(u.get(f)).endswith(tail):
                return u
    return None


_ACKS = {"ok", "okay", "k", "kk", "thanks", "thank you", "thankyou", "thx", "ty", "tq", "noted", "great", "good", "fine", "done", "got it", "sure",
         "cool", "nice", "super", "perfect", "welcome", "yes", "no", "hmm", "hi", "hello", "hey", "good morning", "good evening", "gm",
         "ശരി", "ഓക്കേ", "ഓകെ", "നന്ദി", "താങ്ക്സ്", "ഹായ്", "ഹലോ", "sheri", "shari", "nanni", "seri"}   # pt.640 — the same in Malayalam


def _is_ack(text: str) -> bool:
    """Acknowledgements ('ok', 'thanks', a thumbs-up) get no Claude reply."""
    t = re.sub(r"[^\w\s\u0D00-\u0D7F]", "", (text or "").lower()).strip()   # Malayalam vowel signs are part of the word
    t = re.sub(r"\s+", " ", t)
    return len(re.sub(r"[^\w]", "", t)) < 3 or t in _ACKS


def _for_whatsapp(text: str, limit: int = MAX_REPLY_CHARS) -> str:
    t = re.sub(r"^#{1,6}\s*", "", text or "", flags=re.M)
    t = re.sub(r"\*\*(.+?)\*\*", r"*\1*", t)
    t = re.sub(r"(?m)^\s*[-•]\s+", "• ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


def _to_speak(answer: str, question: str, lang: str) -> str:
    """pt.640 — what the voice reads: the answer; with 'English + Malayalam' only the half in the language the question was written in."""
    parts = re.split(r"\n\s*[—–-]{3,}\s*\n", answer or "", maxsplit=1)
    if lang == "both" and len(parts) == 2:
        return parts[1] if re.search(r"[\u0D00-\u0D7F]", question or "") else parts[0]
    return answer or ""


async def _listen_link(spoken: Dict[str, Any]) -> str:
    try:
        from routes.wa_links import shorten
        return await shorten(spoken["mp3"])
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] listen link not shortened: %s", e)
        return spoken["mp3"]


async def _send_voice(phone: str, spoken: Dict[str, Any], employee_id: str) -> Dict[str, Any]:
    """pt.640 — the spoken answer as a WhatsApp voice note (e& Nexus, inside the open 24-hour chat)."""
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active, send_audio
        cfg = await get_nexus_config()
        if not nexus_active(cfg):
            return {"success": False, "error": "voice notes go through e& Nexus only"}
        res = await send_audio(phone, spoken["ogg"], config=cfg)
        try:
            from routes.whatsapp_delivery import log_send
            await log_send(phone, "🔊 voice reply", res, "routes.whatsapp_inbound", {"module": "routes.whatsapp_inbound", "kind": "ai_whatsapp_voice_reply", "employee_id": employee_id})
        except Exception:  # noqa: BLE001
            pass
        return res
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] voice note failed: %s", e)
        return {"success": False, "error": str(e)[:200]}


async def _send_reply(phone: str, text: str, employee_id: str) -> Dict[str, Any]:
    """Inside the 24-h window a plain session text is allowed (Nexus /v1/whatsapp/text); otherwise the template path."""
    ctx = {"module": "routes.whatsapp_inbound", "kind": "ai_whatsapp_reply", "employee_id": employee_id}
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active, send_text
        cfg = await get_nexus_config()
        if nexus_active(cfg):
            res = await send_text(phone, text, config=cfg)
            if res.get("success") or res.get("suppressed"):
                try:
                    from routes.whatsapp_delivery import log_send
                    await log_send(phone, text, res, "routes.whatsapp_inbound", ctx)
                except Exception:  # noqa: BLE001
                    pass
                return res
            logger.info("[wa-inbound] Nexus session text failed (%s) — using the template path", res.get("error"))
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] Nexus text path error: %s", e)
    from routes.whatsapp_service import send_whatsapp_text
    return await send_whatsapp_text(phone, text, context=ctx)


async def _whatsapp_session(u: Dict[str, Any], today: str) -> Dict[str, Any]:
    from routes.ai_assistant import SESS
    s = await db[SESS].find_one({"employee_id": u["employee_id"], "channel": "whatsapp", "date": today, "deleted": {"$ne": True}}, {"_id": 0})
    if s:
        return s
    ctx = None
    try:
        from routes.ai_briefing import COL, _scopes_for
        scopes = _scopes_for(u)
        if scopes:
            b = await db[COL].find_one({"scope": {"$in": scopes}, "dry_run": {"$ne": True}}, {"_id": 0, "briefing_id": 1, "title": 1}, sort=[("created_at", -1)])
            if b:
                ctx = {"kind": "briefing", "ref": b["briefing_id"], "title": b.get("title") or "Morning briefing"}
    except Exception as e:  # noqa: BLE001
        logger.info("[wa-inbound] briefing context skipped: %s", e)
    now = datetime.now(timezone.utc).isoformat()
    import uuid
    s = {"session_id": f"chat-{uuid.uuid4().hex[:12]}", "employee_id": u["employee_id"], "title": f"WhatsApp · {datetime.strptime(today, '%Y-%m-%d').strftime('%d/%m/%Y')}",
         "created_at": now, "updated_at": now, "message_count": 0, "channel": "whatsapp", "date": today, **({"context": ctx} if ctx else {})}
    await db[SESS].insert_one(dict(s))
    return s


async def handle_inbound_text(phone: str, text: str, *, msg_id: str = "", provider: str = "webhook", name: str = "", send: bool = True,
                              voice: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Resolve the sender → ask Claude → reply. Always returns what happened (also written to whatsapp_inbound_log).
    pt.639 — `voice`: the message is a recording; it is turned into text first (only for a known sender who may use the assistant)."""
    now = datetime.now(timezone.utc).isoformat()
    today = uae_now().date().isoformat()
    digits = _digits(phone)
    rec: Dict[str, Any] = {"phone_masked": (digits[:5] + "…" + digits[-3:]) if len(digits) > 8 else digits, "phone_tail": digits[-4:], "text": text[:500], "msg_id": msg_id,
                           "provider": provider, "name": name, "created_at": now, "date": today, **({"voice": True} if voice else {})}
    if msg_id and await db[LOG].find_one({"msg_id": msg_id, "provider": provider}, {"_id": 1}):
        return {"ok": True, "duplicate": True}
    u = await find_employee_by_phone(digits)
    if not u:
        rec.update(outcome="unknown_number")
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "unknown_number"}
    rec.update(employee_id=u["employee_id"], employee_name=u.get("name") or "")
    from routes.ai_assistant import whatsapp_gate
    gate = await whatsapp_gate(u)
    if gate.get("inactive"):
        rec["inactive_profile"] = True
    if not gate.get("allowed"):
        reply = (INACTIVE_NOTE if gate.get("reason") == "inactive_note" else
                 "Hi — Nishka AI replies are available to management only at the moment. Please use the Nishka One app for your questions.")
        outcome = "inactive_note" if gate.get("reason") == "inactive_note" else "not_allowed"
        rec.update(outcome=outcome, reply=reply)
        res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
        rec["sent"] = bool(res.get("success"))
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": outcome, "reply": reply, "send": res}
    heard = ""
    if voice:   # pt.639 — the recording becomes the question; every reply then starts with what was heard
        got = await hear(voice, provider)
        if not got.get("text"):
            reply = VOICE_NOT_OPENED if got.get("problem") == "not_opened" else VOICE_NOT_HEARD
            rec.update(outcome="voice_" + str(got.get("problem")), reply=reply, voice_detail=got.get("detail"))
            res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
            rec["sent"] = bool(res.get("success"))
            await db[LOG].insert_one(dict(rec))
            return {"ok": True, "outcome": rec["outcome"], "employee_id": u["employee_id"], "reply": reply, "detail": got.get("detail"), "send": res}
        text = got["text"]
        rec["text"] = text[:500]
        heard = f"🎤 I heard: “{text if len(text) <= 300 else text[:299].rstrip() + '…'}”\n\n"
    clean = text.strip()
    from helpers import wa_remind  # pt.531 — "remind" → nudge whoever holds the listed tickets / requests (no Claude call)
    if wa_remind.is_remind(clean):
        reply = heard + await wa_remind.handle(u, clean, bool(gate.get("management")) and gate.get("intents") is None)
        rec.update(outcome="remind", reply=reply[:1500])
        res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
        rec["sent"] = bool(res.get("success"))
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "remind", "employee_id": u["employee_id"], "reply": reply, "send": res}
    if _is_ack(clean):
        rec.update(outcome="ignored_short")
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "ignored_short"}
    used = await db[LOG].count_documents({"employee_id": u["employee_id"], "date": today, "outcome": "answered"})
    if used >= MAX_PER_DAY:
        reply = f"You have reached today's limit of {MAX_PER_DAY} WhatsApp questions — please continue in the Nishka One app."
        rec.update(outcome="rate_limited", reply=reply)
        res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "rate_limited", "reply": reply, "send": res}
    s = await _whatsapp_session(u, today)
    from routes.ai_assistant import answer_for_user
    try:
        ans = await answer_for_user({**u, "_channel": "whatsapp"}, s["session_id"], clean, gate.get("intents"), gate.get("note") or "")
    except HTTPException as e:
        ans = {"answer": f"Sorry — {e.detail}", "intent": "error", "error": str(e.detail)}
    except Exception as e:  # noqa: BLE001
        logger.exception("[wa-inbound] answer failed: %s", e)
        ans = {"answer": "Sorry — the assistant is busy, please ask again in a moment.", "intent": "error", "error": str(e)[:200]}
    from routes.ai_assistant import access_setting
    st = await access_setting()
    lang, mode = st["reply_language"], st["voice_reply"]
    reply = heard + _for_whatsapp(ans.get("answer") or "", MAX_REPLY_CHARS * (2 if lang == "both" else 1))
    try:
        await wa_remind.remember(u["employee_id"], ans.get("data") or {})
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] could not keep the listed items: %s", e)
    spoken, vr = None, None
    if mode != "off" and not ans.get("error"):   # pt.640 — the answer is also spoken (a setting; standard = text only)
        from routes.ai_voice import spoken_answer
        spoken = await spoken_answer(_to_speak(_for_whatsapp(ans.get("answer") or "", MAX_REPLY_CHARS * 2), clean, lang), u["employee_id"])
        vr = {"mode": mode, "made": bool(spoken), **({k: spoken[k] for k in ("mp3", "ogg", "path", "chars")} if spoken else {})}
    if spoken and mode == "listen_link":
        vr["link"] = await _listen_link(spoken)
        reply += f"\n\n🔊 Listen: {vr['link']}"
    res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
    if spoken and mode == "voice_note":   # after the text: the voice note; refused by the provider → the link that plays it
        note = await _send_voice(digits, spoken, u["employee_id"]) if send else {"skipped": True}
        vr["voice_note"] = "sent" if note.get("success") else "suppressed" if note.get("suppressed") else "not sent (preview only)" if note.get("skipped") else f"refused: {note.get('error') or note.get('reason') or 'unknown'}"
        if vr["voice_note"].startswith("refused"):
            vr["link"] = await _listen_link(spoken)
            again = await _send_reply(digits, f"🔊 Listen to this answer: {vr['link']}", u["employee_id"])
            vr["link_sent"] = bool(again.get("success"))
    rec.update(outcome="answered" if not ans.get("error") else "answer_error", reply=reply[:1500], intent=ans.get("intent"), session_id=s["session_id"],
               sent=bool(res.get("success")), suppressed=bool(res.get("suppressed")), send_error=res.get("error") or res.get("reason"),
               **({"voice_reply": {k: v for k, v in vr.items() if k not in ("mp3", "ogg")}} if vr else {}))
    await db[LOG].insert_one(dict(rec))
    return {"ok": True, "outcome": rec["outcome"], "employee_id": u["employee_id"], "intent": ans.get("intent"), "reply": reply, "session_id": s["session_id"], "send": res,
            "reply_language": lang, **({"voice_reply": vr} if vr else {}), **({"heard": text} if voice else {})}


async def process_webhook_inbound(body: Any, provider: str) -> int:
    """Called by the delivery webhook (after statuses) — one background task per inbound text or voice message."""
    msgs = extract_inbound_messages(body)
    import asyncio
    for m in msgs:
        asyncio.create_task(handle_inbound_text(m["from"], m["text"], msg_id=m.get("id") or "", provider=provider, name=m.get("name") or "", voice=m.get("audio")))
    return len(msgs)


# ── admin ────────────────────────────────────────────────────────────
async def _superadmin(request: Request) -> Dict[str, Any]:
    me = current_actor(request)
    u = await db.users.find_one({"employee_id": str(me.get("employee_id") or "")}, {"_id": 0, "employee_id": 1, "role": 1})
    if not u or not is_full_access(u["employee_id"], str(u.get("role") or "")):
        raise HTTPException(status_code=403, detail="SuperAdmin only")
    return u


@router.get("/log")
async def inbound_log(request: Request, limit: int = Query(20, ge=1, le=200)):
    await _superadmin(request)
    rows = [r async for r in db[LOG].find({}, {"_id": 0}).sort("created_at", -1).limit(limit)]
    return {"rows": rows, "today": await db[LOG].count_documents({"date": uae_now().date().isoformat()})}


class Simulate(BaseModel):
    phone: str
    text: str = ""
    send: bool = False
    audio_url: Optional[str] = None   # pt.639 — try a voice message: a link to a recording (ogg / mp3 / m4a / wav)


@router.post("/simulate")
async def simulate(body: Simulate, request: Request):
    """SuperAdmin tester: run an inbound WhatsApp question as if it arrived from `phone`; send=false returns the reply only."""
    await _superadmin(request)
    voice = {"url": body.audio_url.strip()} if (body.audio_url or "").strip().lower().startswith(("http://", "https://")) else None
    if not voice and not body.text.strip():
        raise HTTPException(status_code=400, detail="Type the question, or give the link of a recording")
    return await handle_inbound_text(body.phone, body.text, msg_id="", provider="simulate", send=body.send, voice=voice)
