"""pt.462 — Voice for the Nishka AI assistant (directors / management, branch-scoped like every answer).

- POST /api/ai/voice/transcribe  (multipart `audio`) → text         OpenAI gpt-4o-mini-transcribe via the Emergent key
- POST /api/ai/voice/speak {text}  → {url, chars, cached}           OpenAI gpt-4o-mini-tts (steerable, calm delivery),
                                                                     falls back to tts-1-hd; mp3 cached in `ai_tts_cache`
- GET  /api/ai/voice/audio/{key}.mp3?_tk=…                          5-minute download token (never the session token)
- GET  /api/ai/voice/wa/{code}.mp3 | .ogg                           pt.640 — a WhatsApp answer, spoken (no sign-in: a 48-character
                                                                     random code, kept 7 days); .ogg is the voice note WhatsApp plays
"""
import hashlib
import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from database import db
from helpers.ai_models import llm_key
from helpers.session_auth import create_download_token
from routes.ai_assistant import _gate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ai/voice", tags=["ai-voice"])

CACHE = "ai_tts_cache"
STT_MODEL = "gpt-4o-mini-transcribe"
TTS_MODEL, TTS_VOICE = "gpt-4o-mini-tts", "sage"
TTS_FALLBACK_MODEL, TTS_FALLBACK_VOICE = "tts-1-hd", "onyx"
TTS_INSTRUCTIONS = ("Speak as a calm, confident retail operations advisor briefing a director: unhurried, warm, clear. "
                    "Read currency as 'AED' followed by the amount, percentages naturally, dates as day month. "
                    "Pause briefly between bullet points; no theatrical emphasis.")
STT_PROMPT = ("Nishka Jewellery, Nishka One. Stores: Karama, Musaffah, Hamdan, Barsha, Al Quoz, Safari Mall. "
              "Terms: GP, gross profit, turnover, walk-ins, scheme customers, overdue, Direct, incentive slab, AED, SOP.")
# pt.640 — WhatsApp voice messages: English or Malayalam. Without the Malayalam words the reader often writes Malayalam speech in Tamil script.
STT_PROMPT_ML = ("A work question to Nishka One (Nishka Jewellery), spoken in English or in Malayalam. Malayalam speech is written in Malayalam script (മലയാളം), English speech in English. "
                 "Stores: Karama കരാമ, Musaffah മുസഫ, Hamdan ഹംദാൻ, Barsha ബർഷ, Al Quoz അൽ ഖൂസ്, Safari Mall. "
                 "Terms: sale സെയിൽ, sales സെയിൽസ്, ticket ടിക്കറ്റ്, helpdesk, stock സ്റ്റോക്ക്, duty ഡ്യൂട്ടി, scheme സ്കീം, GP, gross profit, turnover, walk-ins, overdue, incentive, AED, SOP.")
MIN_BYTES = 2048
MAX_BYTES = 25 * 1024 * 1024
ALLOWED_EXT = {".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".wav", ".webm", ".ogg", ".flac"}
AUDIO_PREFIX = "/api/ai/voice/audio/"
WA_AUDIO, WA_PREFIX, WA_KEEP_DAYS = "ai_wa_audio", "/api/ai/voice/wa/", 7


def _ext(name: str, content_type: str) -> str:
    ext = os.path.splitext(name or "")[1].lower()
    if ext in ALLOWED_EXT:
        return ext
    ct = (content_type or "").lower()
    for k, v in (("ogg", ".ogg"), ("opus", ".ogg"), ("webm", ".webm"), ("mp4", ".m4a"), ("m4a", ".m4a"), ("aac", ".m4a"), ("wav", ".wav"), ("mpeg", ".mp3"), ("mp3", ".mp3")):
        if k in ct:
            return v
    return ".m4a"


@router.post("/transcribe")
async def transcribe(request: Request, audio: UploadFile = File(...), language: Optional[str] = Form(None)):
    await _gate(request)
    if not llm_key():
        raise HTTPException(status_code=503, detail="Voice is not configured (LLM key missing)")
    raw = await audio.read()
    if len(raw) < MIN_BYTES:
        return {"text": "", "reason": "too_short", "model": STT_MODEL}
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Recording too long (25 MB limit)")
    try:
        text = await transcribe_bytes(raw, _ext(audio.filename or "", audio.content_type or ""), language)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ai-voice] transcribe failed: %s", e)
        raise HTTPException(status_code=502, detail="Could not understand the recording — please try again")
    return {"text": text, "reason": None if text else "no_speech", "model": STT_MODEL}


async def transcribe_bytes(raw: bytes, ext: str, language: Optional[str] = None, prompt: str = STT_PROMPT) -> str:
    """A recording → what was said (the app's microphone and, pt.639, a WhatsApp voice message). Raises when the audio cannot be read."""
    from emergentintegrations.llm.openai import OpenAISpeechToText
    stt = OpenAISpeechToText(api_key=llm_key())
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(raw)
            path = tmp.name
        with open(path, "rb") as fh:
            kwargs: Dict[str, Any] = {"file": fh, "model": STT_MODEL, "response_format": "json", "prompt": prompt, "temperature": 0}
            if language and re.fullmatch(r"[a-z]{2}", language.lower()):
                kwargs["language"] = language.lower()
            resp = await stt.transcribe(**kwargs)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass
    return (getattr(resp, "text", None) or (resp.get("text") if isinstance(resp, dict) else "") or "").strip()


# ── text to speech ───────────────────────────────────────────────────
def clean_for_tts(text: str) -> str:
    t = re.sub(r"https?://\S+", "", text or "")
    t = re.sub(r"`{1,3}[^`]*`{1,3}", "", t)
    t = re.sub(r"[*_#>~|]", "", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]", "", t)
    t = t.replace("▲", "up ").replace("▼", "down ").replace("•", ",").replace("→", " to ").replace("·", ",")
    t = re.sub(r"\b(up|down)\s*[−\-+]\s*(?=\d)", r"\1 ", t)  # "down −20.6%" → "down 20.6%" (not "down minus")
    t = re.sub(r"(?<=[\s(])−(?=\d)", "minus ", t)
    t = re.sub(r"\b(\d{2})/(\d{2})/(\d{4})\b", lambda m: _spoken_date(m.group(1), m.group(2), m.group(3)), t)
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)  # 1,394,859 → 1394859 (the voice reads it correctly)
    return re.sub(r"\s+", " ", t).strip()


_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _spoken_date(d: str, m: str, y: str) -> str:
    try:
        return f"{int(d)} {_MONTHS[int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return f"{d}/{m}/{y}"


def _key(text: str, model: str, voice: str, instructions: str) -> str:
    return hashlib.sha256(f"{text}|{voice}|1.0|{model}|mp3|{instructions}".encode()).hexdigest()


class Speak(BaseModel):
    text: str


async def _generate(text: str) -> Dict[str, Any]:
    from emergentintegrations.llm.openai import OpenAITextToSpeech
    tts = OpenAITextToSpeech(api_key=llm_key())
    try:
        audio = await tts.generate_speech(text=text, model=TTS_MODEL, voice=TTS_VOICE, instructions=TTS_INSTRUCTIONS, response_format="mp3")
        return {"audio": audio, "model": TTS_MODEL, "voice": TTS_VOICE, "instructions": TTS_INSTRUCTIONS}
    except Exception as e:  # noqa: BLE001
        logger.warning("[ai-voice] %s failed (%s) — falling back to %s", TTS_MODEL, str(e)[:160], TTS_FALLBACK_MODEL)
        audio = await tts.generate_speech(text=text, model=TTS_FALLBACK_MODEL, voice=TTS_FALLBACK_VOICE, response_format="mp3")
        return {"audio": audio, "model": TTS_FALLBACK_MODEL, "voice": TTS_FALLBACK_VOICE, "instructions": ""}


@router.post("/speak")
async def speak(body: Speak, request: Request):
    await _gate(request)
    if not llm_key():
        raise HTTPException(status_code=503, detail="Voice is not configured (LLM key missing)")
    text = clean_for_tts(body.text)[:4000]
    if len(text) < 2:
        raise HTTPException(status_code=400, detail="Nothing to read")
    key = _key(text, TTS_MODEL, TTS_VOICE, TTS_INSTRUCTIONS)
    hit = await db[CACHE].find_one({"key": key}, {"_id": 0, "key": 1, "model": 1, "bytes": 1})
    cached = bool(hit)
    if not hit:
        try:
            gen = await _generate(text)
        except Exception as e:  # noqa: BLE001
            logger.warning("[ai-voice] speech failed: %s", e)
            raise HTTPException(status_code=502, detail="Could not create the voice reply — please try again")
        await db[CACHE].update_one({"key": key}, {"$set": {"key": key, "model": gen["model"], "voice": gen["voice"], "chars": len(text), "audio": gen["audio"],
                                                            "bytes": len(gen["audio"]), "created_at": datetime.now(timezone.utc)}}, upsert=True)
        hit = {"model": gen["model"], "bytes": len(gen["audio"])}
    claims = getattr(request.state, "auth_claims", None) or {}
    tk = create_download_token(claims, AUDIO_PREFIX)
    return {"url": f"{AUDIO_PREFIX}{key}.mp3?_tk={tk}", "path": f"{AUDIO_PREFIX}{key}.mp3", "chars": len(text), "bytes": hit.get("bytes"),
            "model": hit.get("model"), "cached": cached}


# ── pt.640 — a WhatsApp answer, spoken ───────────────────────────────
def to_voice_note(mp3: bytes) -> bytes:
    """MP3 → Ogg / Opus (mono) — the format WhatsApp shows and plays as a voice note."""
    import io

    import av
    out = io.BytesIO()
    with av.open(io.BytesIO(mp3)) as src, av.open(out, "w", format="ogg") as dst:
        st = dst.add_stream("libopus", rate=48000)
        st.layout = "mono"
        st.bit_rate = 32000
        res = av.AudioResampler(format=st.format.name, layout="mono", rate=48000)
        for frame in src.decode(audio=0):
            for f in res.resample(frame):
                for pkt in st.encode(f):
                    dst.mux(pkt)
        for f in res.resample(None):
            for pkt in st.encode(f):
                dst.mux(pkt)
        for pkt in st.encode(None):
            dst.mux(pkt)
    return out.getvalue()


async def spoken_answer(text: str, employee_id: str = "") -> Optional[Dict[str, Any]]:
    """The text read aloud → {mp3, ogg, path, chars}: two links to the same recording (`ogg` = the WhatsApp voice note, `mp3` plays in any browser).
    None when there is nothing to read or the voice could not be made — the answer then simply stays text."""
    import asyncio
    import secrets
    say = clean_for_tts(text)[:4000]
    if len(say) < 2 or not llm_key():
        return None
    try:
        gen = await _generate(say)
        ogg = await asyncio.to_thread(to_voice_note, gen["audio"])
    except Exception as e:  # noqa: BLE001
        logger.warning("[ai-voice] spoken answer failed: %s", e)
        return None
    code = secrets.token_hex(24)
    await db[WA_AUDIO].insert_one({"code": code, "mp3": gen["audio"], "ogg": ogg, "chars": len(say), "employee_id": employee_id, "model": gen["model"],
                                   "created_at": datetime.now(timezone.utc)})
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/") + WA_PREFIX + code
    return {"mp3": base + ".mp3", "ogg": base + ".ogg", "path": WA_PREFIX + code, "chars": len(say), "bytes": len(ogg)}


@router.api_route("/wa/{name}", methods=["GET", "HEAD"])
async def wa_audio(name: str):
    m = re.fullmatch(r"([0-9a-f]{48})\.(mp3|ogg)", name)
    d = await db[WA_AUDIO].find_one({"code": m.group(1)}, {"_id": 0, m.group(2): 1}) if m else None
    if not d or not d.get(m.group(2)):
        raise HTTPException(status_code=404, detail="This voice reply is no longer kept — please ask the question again")
    return Response(content=bytes(d[m.group(2)]), media_type="audio/mpeg" if m.group(2) == "mp3" else "audio/ogg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/audio/{key}.mp3")
async def audio(key: str, request: Request):
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise HTTPException(status_code=404, detail="Not found")
    d = await db[CACHE].find_one({"key": key}, {"_id": 0, "audio": 1})
    if not d:
        raise HTTPException(status_code=404, detail="Not found")
    return Response(content=bytes(d["audio"]), media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=3600"})


async def ensure_indexes() -> None:
    try:
        await db[CACHE].create_index("key", unique=True)
        await db[CACHE].create_index("created_at", expireAfterSeconds=7 * 24 * 3600)
        await db[WA_AUDIO].create_index("code", unique=True)
        await db[WA_AUDIO].create_index("created_at", expireAfterSeconds=WA_KEEP_DAYS * 24 * 3600)
    except Exception as e:  # noqa: BLE001
        logger.info("[ai-voice] index: %s", e)
