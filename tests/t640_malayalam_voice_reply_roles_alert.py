"""pt.640 — (1) the WhatsApp chatbot understands English and Malayalam (typed in Malayalam, typed in English letters, spoken); the language
of the answer is a setting: english (standard) / same / both; (2) voice replies are a setting: off (standard, text only) / voice_note /
listen_link; (3) 'Roles & Permissions', 'Module Permissions' and 'User Permission Control' left the portal's menu registry and with it the
Portal Access list — the one page is the Permission Center; (4) Workload alert: one person holds at least twice as many open tickets as
the others (and 3+ more) → the department's Level 2 / Level 3 and HR get one note a day (app + WhatsApp + e-mail).
ONLY QA DATA: category `qa639_desk` (made active for the run, left inactive), tickets TKT-QA640-A1…A6 / -B1 / -B2 (left closed), accounts
9001 / 9011 / 9012 / 9013; 9001 gets a made-up mobile for the run and it is put back; the chatbot settings end as english / off.
Every WhatsApp / e-mail send is faked or suppressed (preview). NOTHING IS DELETED.
Run:  nohup python3 /app/tests/t640_malayalam_voice_reply_roles_alert.py > /tmp/t640.log 2>&1 &   (~9 min; alone)."""
import asyncio
import io
import math
import re
import struct
import sys
import wave
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/640_", u.ok
API = BASE + "/api"
login, txt = t5.login, t5.txt
UAE = timedelta(hours=4)
CAT, PHONE, QA = "qa639_desk", "971500000640", ["9001", "9011", "9012", "9013"]
MGR, DIR = "QA-MANAGER (TEST)", "QA-DIRECTOR (TEST)"
A = [f"TKT-QA640-A{i}" for i in range(1, 7)]
B = [f"TKT-QA640-B{i}" for i in range(1, 3)]
DAY, DAY2 = "2031-04-01", "2031-04-02"
ML, TA = re.compile(r"[\u0D00-\u0D7F]"), re.compile(r"[\u0B80-\u0CFF]")
Q_ML = "എനിക്ക് അസൈൻ ചെയ്ത ഓപ്പൺ ഹെൽപ്‌ഡെസ്ക് ടിക്കറ്റുകൾ എത്ര?"
Q_EN = "how many open helpdesk tickets are with me?"
SAID_ML = "എനിക്ക് അസൈൻ ചെയ്ത ഓപ്പൺ ടിക്കറ്റുകൾ എത്രയെണ്ണം ഉണ്ട്?"
NATIVE = "Speak in fluent, natural Malayalam exactly as a native speaker from Kerala would in a normal phone voice message: conversational pace, clear pronunciation."
OPEN = ["open", "approved", "assigned", "in_progress", "waiting_user", "escalated"]


def wav_of(samples):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return out.getvalue()


TONE = wav_of([int(6000 * math.sin(2 * math.pi * 300 * i / 16000)) for i in range(16000 * 2)])   # loud enough to count as speech
SILENCE = wav_of([0] * 48000)


def setting():
    return db.settings.find_one({"setting_type": "ai_assistant"}, {"_id": 0}) or {}


def put_setting(H, **body):
    return requests.put(f"{API}/ai/assistant/access", headers=H, json=body, timeout=120)


class Mode:
    """The chatbot settings for one check, without saving them."""

    def __init__(self, lang="english", voice="off"):
        self.lang, self.voice = lang, voice

    async def __aenter__(self):
        from routes import ai_assistant as AA
        self.real = AA.access_setting

        async def fake():
            return {**(await self.real()), "reply_language": self.lang, "voice_reply": self.voice}
        AA.access_setting = fake

    async def __aexit__(self, *a):
        from routes import ai_assistant as AA
        AA.access_setting = self.real


class FakeChat:
    calls, script = [], {"answer": [], "lang": []}

    def __init__(self, sid, system, **kw):
        self.sid, self.system = sid, system

    async def send_message(self, msg):
        kind = "classify" if "-classify-" in self.sid else "lang" if "-lang-" in self.sid else "answer"
        FakeChat.calls.append((kind, self.system, msg.text))
        return '{"intent": "general"}' if kind == "classify" else FakeChat.script[kind].pop(0)


# ───────────────────────── 1 · the settings ─────────────────────────
def settings_part(Ad, Mg):
    a = requests.get(f"{API}/ai/assistant/access", headers=Ad, timeout=120).json()
    ok("the chatbot settings start as asked: answers always in English, text only", a.get("reply_language") == "english" and a.get("voice_reply") == "off", a)
    before = {k: v for k, v in setting().items() if k not in ("updated_at", "updated_by", "reply_language", "voice_reply")}
    bad = {k: put_setting(Ad, **b) for k, b in (("lang", {"reply_language": "hindi"}), ("voice", {"voice_reply": "video"}))}
    said = {k: (r.status_code, r.json().get("detail")) for k, r in bad.items()}
    no = put_setting(Mg, reply_language="same")
    ok("an unknown language / voice choice is refused and only the Super Admin may change the chatbot settings",
       said == {"lang": (400, "reply_language must be one of ('english', 'same', 'both')"), "voice": (400, "voice_reply must be one of ('off', 'voice_note', 'listen_link')")}
       and no.status_code == 403 and setting().get("reply_language") in (None, "english"), (said, no.status_code))
    s = put_setting(Ad, reply_language="both", voice_reply="voice_note")
    got = setting()
    seen = requests.get(f"{API}/ai/assistant/access", headers=Ad, timeout=120).json()
    ok("the language of the answer and the voice reply are saved and come back; the other assistant settings are untouched",
       s.status_code == 200 and s.json()["reply_language"] == "both" and s.json()["voice_reply"] == "voice_note" and got["reply_language"] == "both" and got["voice_reply"] == "voice_note"
       and seen["reply_language"] == "both" and seen["voice_reply"] == "voice_note"
       and before == {k: v for k, v in got.items() if k not in ("updated_at", "updated_by", "reply_language", "voice_reply")}, (s.status_code, s.text[:200]))
    one = put_setting(Ad, voice_reply="listen_link")
    ok("one setting can be changed on its own", one.status_code == 200 and one.json()["reply_language"] == "both" and one.json()["voice_reply"] == "listen_link", one.text[:200])
    back = put_setting(Ad, reply_language="english", voice_reply="off")
    ok("…and put back to English / text only", back.status_code == 200 and setting()["reply_language"] == "english" and setting()["voice_reply"] == "off")


# ───────────────────────── 2 · the language of the answer ─────────────────────────
async def language_part():
    from routes import ai_assistant as AA, whatsapp_inbound as WI
    real_chat = AA.text_chat
    AA.text_chat = FakeChat
    ask = lambda q: WI.handle_inbound_text(PHONE, q, provider="qa640", send=False)  # noqa: E731
    try:
        FakeChat.calls, FakeChat.script = [], {"answer": ["നിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്."], "lang": ["You have 3 tickets."]}
        async with Mode("english"):
            r = await ask(Q_ML)
        kinds = [c[0] for c in FakeChat.calls]
        cl, an, lg = FakeChat.calls
        ok("'Always English': a Malayalam question is passed on as it is, the writer is told to answer in English — in its rules and again as the last line of the request",
           r["outcome"] == "answered" and kinds == ["classify", "answer", "lang"] and "may be in English or in Malayalam" in cl[2] and Q_ML in cl[2] and Q_ML in an[2]
           and an[1] == AA._answer_sys() + "\n" + AA.LANG_RULES["english"] and an[2].endswith("\n\n" + AA.LANG_ASK["english"]) and r["reply_language"] == "english", (kinds, an[2][-200:]))
        ok("…and an answer that still came in Malayalam is rewritten in English before it goes out (the safety net), keeping the figures",
           lg[1] == AA._REWRITE["english"] and lg[2] == "നിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്." and r["reply"] == "You have 3 tickets."
           and db.ai_chat_messages.find_one({"session_id": r["session_id"], "role": "assistant"}, sort=[("created_at", -1)])["content"] == "You have 3 tickets.", r["reply"])

        FakeChat.calls, FakeChat.script = [], {"answer": ["You have 3 tickets."], "lang": []}
        async with Mode("english"):
            r = await ask(Q_EN)
        ok("an English answer needs no second look", [c[0] for c in FakeChat.calls] == ["classify", "answer"] and r["reply"] == "You have 3 tickets.")

        FakeChat.calls, FakeChat.script = [], {"answer": ["You have 3 tickets."], "lang": ["നിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്."]}
        async with Mode("both"):
            r = await ask(Q_EN)
        an, lg = FakeChat.calls[1], FakeChat.calls[2]
        ok("'English + Malayalam': the writer is asked for both halves; an answer that came in English only gets its Malayalam half below a line",
           an[1].endswith(AA.LANG_RULES["both"]) and an[2].endswith(AA.LANG_ASK["both"]) and lg[1] == AA._REWRITE["both"]
           and r["reply"] == "You have 3 tickets.\n\n———\n\nനിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്." and r["reply_language"] == "both", r["reply"])

        FakeChat.calls, FakeChat.script = [], {"answer": ["You have 3 tickets.\n\n———\n\nനിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്."], "lang": []}
        async with Mode("both"):
            r = await ask(Q_ML)
        ok("…an answer that already has both halves goes out as it is", [c[0] for c in FakeChat.calls] == ["classify", "answer"] and r["reply"].count("———") == 1)

        FakeChat.calls, FakeChat.script = [], {"answer": ["നിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്."], "lang": []}
        async with Mode("same"):
            r = await ask(Q_ML)
        an = FakeChat.calls[1]
        ok("'Same language as the question': the writer is told to answer Malayalam in Malayalam and English in English; the answer is not touched",
           [c[0] for c in FakeChat.calls] == ["classify", "answer"] and an[1].endswith(AA.LANG_RULES["same"]) and an[2].endswith(AA.LANG_ASK["same"]) and r["reply"] == "നിങ്ങൾക്ക് 3 ടിക്കറ്റുകൾ ഉണ്ട്.", r["reply"])

        FakeChat.calls, FakeChat.script = [], {"answer": ["Three."], "lang": []}
        me = await db_user("9001")
        from helpers.uae_date import uae_now
        s = await WI._whatsapp_session(me, uae_now().date().isoformat())
        async with Mode("both", "voice_note"):
            app = await AA.answer_for_user(me, s["session_id"], Q_ML)
        cl, an = FakeChat.calls
        ok("the assistant in the app and the portal is as before: no language rule is added there, whatever the WhatsApp setting says",
           an[1] == AA._answer_sys() and not any(x in an[2] for x in AA.LANG_ASK.values()) and "may be in English or in Malayalam" not in cl[2] and app["answer"] == "Three." and app["reply_language"] == "", an[2][-160:])
    finally:
        AA.text_chat = real_chat

    real_answer = AA.answer_for_user
    try:
        long_en, two = "x" * 2000, "E" * 1200 + "\n\n———\n\n" + "മ" * 1200

        async def fake(user, session_id, question, intents=None, note=""):
            return {"answer": two if "both" in question else long_en, "intent": "general"}
        AA.answer_for_user = fake
        async with Mode("english"):
            e = await ask("long english please")
        async with Mode("both"):
            b = await ask("long both please")
        ok("a long answer is cut at 1,500 characters; with 'English + Malayalam' both halves fit (3,000)",
           len(e["reply"]) == 1500 and e["reply"].endswith("…") and b["reply"] == two and len(b["reply"]) > 2400, (len(e["reply"]), len(b["reply"])))
        acks = {x: (await ask(x))["outcome"] for x in ("ശരി", "നന്ദി!", "ok 👍", "sheri")}
        ok("a Malayalam 'ok' / 'thanks' is an acknowledgement like the English ones — nothing is answered", set(acks.values()) == {"ignored_short"}, acks)
    finally:
        AA.answer_for_user = real_answer

    # the real assistant (2–3 model calls each)
    async with Mode("english"):
        r1 = await ask(Q_ML)
    ok("REAL · 'Always English': a question typed in Malayalam is understood (helpdesk tickets) and answered in English only",
       r1["outcome"] == "answered" and r1["intent"] == "helpdesk_tickets" and not ML.search(r1["reply"]) and "ticket" in r1["reply"].lower(), (r1.get("intent"), r1["reply"][:300]))
    async with Mode("same"):
        r2 = await ask("innathe sale ethra aanu?")
    ok("REAL · 'Same language': Malayalam typed in English letters is understood (today's sales) and answered in Malayalam script, figures kept",
       r2["outcome"] == "answered" and r2["intent"] in ("today_sales_report", "sales_turnover", "daily_sales") and len(ML.findall(r2["reply"])) > 20 and "AED" in r2["reply"], (r2.get("intent"), r2["reply"][:300]))
    async with Mode("both"):
        r3 = await ask(Q_EN)
    halves = re.split(r"\n\s*———\s*\n", r3["reply"])
    ok("REAL · 'English + Malayalam': an English question gets the answer in English, a line, then the same in Malayalam",
       r3["outcome"] == "answered" and len(halves) == 2 and not ML.search(halves[0]) and len(ML.findall(halves[1])) > 20 and "ticket" in halves[0].lower(), r3["reply"][:400])


async def db_user(eid):
    from database import db as adb
    return await adb.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0, "password_hash": 0})


# ───────────────────────── 3 · a Malayalam voice message ─────────────────────────
async def voice_in_part():
    from helpers.ai_models import llm_key
    from routes import ai_voice as AV, whatsapp_inbound as WI
    real = AV.transcribe_bytes
    calls, outs = [], []

    async def fake(raw, ext, language=None, prompt=AV.STT_PROMPT):
        calls.append((language, prompt))
        return outs.pop(0)
    AV.transcribe_bytes = fake
    try:
        quiet = (await WI.hear({"data": SILENCE, "mime": "audio/wav"}), await WI.hear({"data": wav_of([((i * 7919) % 400) - 200 for i in range(48000)]), "mime": "audio/wav"}))
        ok("a silent or hiss-only voice note is not given to the speech reader at all (it would make a question up) — the person is asked to record again",
           [q.get("problem") for q in quiet] == ["not_heard", "not_heard"] and quiet[0]["detail"] == "nothing but silence" and calls == [] and WI._speech_seconds(TONE) > 1.5, (quiet, calls))
        outs[:] = ["எனக்கு அசைன் செய்த ஓப்பன் டிக்கெட்டுகள் எத்தனை?", SAID_ML]
        t = await WI.hear({"data": TONE, "mime": "audio/wav"})
        ok("Malayalam speech that the reader wrote in Tamil letters is read again as Malayalam; the reader is told the speech is English or Malayalam",
           t == {"text": SAID_ML} and calls == [(None, AV.STT_PROMPT_ML), ("ml", AV.STT_PROMPT_ML)] and "മലയാളം" in AV.STT_PROMPT_ML, (t, [c[0] for c in calls]))
        calls.clear()
        outs[:] = ["How many open tickets are with me?"]
        e = await WI.hear({"data": TONE, "mime": "audio/wav"})
        ok("English speech is read once, as before", e == {"text": "How many open tickets are with me?"} and [c[0] for c in calls] == [None], (e, calls))
        outs[:] = ["Context: ###\n" + AV.STT_PROMPT_ML[:120]]
        echo = await WI.hear({"data": TONE, "mime": "audio/wav"})
        ok("when the reader hands back its own instructions instead of speech, that is 'not understood' — never a question",
           echo.get("problem") == "not_heard" and not echo.get("text") and not WI._is_echo("How many open helpdesk tickets are assigned to me right now?", AV.STT_PROMPT_ML), echo)
    finally:
        AV.transcribe_bytes = real

    from emergentintegrations.llm.openai import OpenAITextToSpeech
    mp3 = await OpenAITextToSpeech(api_key=llm_key()).generate_speech(text=SAID_ML, model="gpt-4o-mini-tts", voice="coral", instructions=NATIVE, response_format="mp3")
    ogg = AV.to_voice_note(mp3)
    heard = await WI.hear({"data": ogg, "mime": "audio/ogg"})
    h = heard.get("text") or ""
    ok("REAL · a WhatsApp voice note spoken in Malayalam is written down in Malayalam letters (not Tamil) and the words are there",
       ogg[:4] == b"OggS" and len(ML.findall(h)) > 15 and not TA.search(h) and "ടിക്കറ്റ" in h, heard)
    return mp3, ogg


# ───────────────────────── 4 · voice replies ─────────────────────────
async def voice_reply_part(Ad, Mg, mp3, ogg):
    from routes import ai_assistant as AA, ai_voice as AV, whatsapp_delivery as WD, whatsapp_inbound as WI, whatsapp_nexus as WN
    n0 = db.ai_wa_audio.count_documents({})
    async with Mode("english", "listen_link"):
        r = await WI.handle_inbound_text(PHONE, "", provider="qa640", send=False, voice={"data": ogg, "mime": "audio/ogg"})
    vr, reply = r.get("voice_reply") or {}, r.get("reply") or ""
    m = re.fullmatch(r"🎤 I heard: “(.+?)”\n\n(.+)\n\n🔊 Listen: (https://\S+)", reply, flags=re.S)
    ok("REAL · a Malayalam voice question with 'Always English' + 'Listen link': the reply starts with what was heard (in Malayalam), answers in English and ends with a Listen link",
       r["outcome"] == "answered" and bool(m) and len(ML.findall(m.group(1))) > 15 and not ML.search(m.group(2)) and vr.get("mode") == "listen_link" and vr.get("made") is True
       and m.group(3) == vr.get("link") and re.search(r"/l/[A-Za-z0-9]{5,12}$", vr["link"]) is not None, (reply[:500], vr))
    path = vr.get("path") or "/api/ai/voice/wa/none"
    g3, gg, hd = requests.get(BASE + path + ".mp3", timeout=120), requests.get(BASE + path + ".ogg", timeout=120), requests.head(BASE + path + ".ogg", timeout=120)
    link = db.short_links.find_one({"code": vr.get("link", "/").rsplit("/", 1)[-1]}) or {}
    row = db.whatsapp_inbound_log.find_one({"provider": "qa640", "voice": True}, sort=[("created_at", -1)]) or {}
    ok("the link plays the answer without signing in: an MP3 for the browser and the same recording as a voice note (Ogg / Opus); the short link leads to it; kept in the log without the address",
       g3.status_code == 200 and g3.headers["content-type"] == "audio/mpeg" and len(g3.content) > 20000 and gg.status_code == 200 and gg.headers["content-type"] == "audio/ogg" and gg.content[:4] == b"OggS"
       and hd.status_code == 200 and link.get("url") == vr.get("mp3") and vr["mp3"].endswith(path + ".mp3") and db.ai_wa_audio.count_documents({}) == n0 + 1
       and (row.get("voice_reply") or {}).get("mode") == "listen_link" and not {"mp3", "ogg"} & set(row.get("voice_reply") or {}), (g3.status_code, gg.status_code, hd.status_code, link.get("url"), row.get("voice_reply")))
    spoken = await WI.hear({"data": gg.content, "mime": "audio/ogg"})
    ok("REAL · the recording says the answer (heard back: English, about the tickets)", "ticket" in (spoken.get("text") or "").lower() and not ML.search(spoken.get("text") or ""), spoken)
    code = path.rsplit("/", 1)[-1]
    wrong = [requests.get(f"{API}/ai/voice/wa/{x}", timeout=60).status_code for x in ("0" * 48 + ".mp3", code + ".wav", code[:-1] + ".mp3", code.upper() + ".mp3")]
    other = requests.get(f"{API}/ai/voice/audio/{'0' * 64}.mp3", timeout=60).status_code
    ok("an unknown code or another file type is 'not found'; nothing else of the voice module opens without signing in", wrong == [404, 404, 404, 404] and other == 401, (wrong, other))

    # the send itself — every call out is faked
    said, sent, audio_res, active = [], {"texts": [], "audio": []}, [{"success": True}], [True]
    keep = (AA.answer_for_user, AV._generate, WI._send_reply, WN.get_nexus_config, WN.nexus_active, WN.send_audio, WD.log_send)

    async def answer(user, session_id, question, intents=None, note=""):
        if "broken" in question:
            return {"answer": "Sorry — the assistant is busy, please ask again in a moment.", "intent": "error", "error": "x"}
        if "fail" in question:
            return {"answer": "This one will fail.", "intent": "tickets"}
        return {"answer": "EN line with **3** tickets.\n\n———\n\nML വരി 3 ടിക്കറ്റുകൾ." if "both" in question or ML.search(question) else "**3** tickets are with you.", "intent": "tickets"}

    async def gen(text):
        said.append(text)
        if "fail" in text:
            raise RuntimeError("no voice today")
        return {"audio": mp3, "model": "stub", "voice": "", "instructions": ""}

    async def reply_(phone, text, eid):
        sent["texts"].append(text)
        return {"success": True}

    async def audio_(phone, link, config=None):
        sent["audio"].append((phone, link))
        return audio_res[0]

    async def cfg_():
        return {"from_number": "971500000000"}

    async def nolog(*a, **k):
        return None
    AA.answer_for_user, AV._generate, WI._send_reply, WN.get_nexus_config, WN.send_audio, WD.log_send = answer, gen, reply_, cfg_, audio_, nolog
    WN.nexus_active = lambda cfg: active[0]

    async def go(q, lang="english", voice="voice_note"):
        said.clear()
        sent["texts"], sent["audio"] = [], []
        async with Mode(lang, voice):
            return await WI.handle_inbound_text(PHONE, q, provider="qa640", send=True)
    try:
        r = await go("how many tickets?")
        v = r["voice_reply"]
        ok("'Text + voice note': first the text answer, then the same answer as a voice note (the Ogg / Opus link) — one of each, no Listen link",
           sent["texts"] == ["*3* tickets are with you."] and sent["audio"] == [(PHONE, v["ogg"])] and v["ogg"].endswith(".ogg") and v["voice_note"] == "sent" and "link" not in v
           and said == ["3 tickets are with you."], (sent, v, said))
        audio_res[0] = {"success": False, "error": "Invalid media"}
        r = await go("how many tickets?")
        v = r["voice_reply"]
        ok("the provider refuses the voice note → the person gets a short second message with the link that plays the answer",
           sent["texts"] == ["*3* tickets are with you.", f"🔊 Listen to this answer: {v.get('link')}"] and v["voice_note"] == "refused: Invalid media" and v.get("link_sent") is True
           and db.short_links.find_one({"code": v["link"].rsplit("/", 1)[-1]})["url"] == v["mp3"], (sent, v))
        audio_res[0], active[0] = {"success": True}, False
        r = await go("how many tickets?")
        ok("voice notes go through e& Nexus only — with another provider the Listen link is sent instead", r["voice_reply"]["voice_note"] == "refused: voice notes go through e& Nexus only"
           and sent["audio"] == [] and len(sent["texts"]) == 2 and sent["texts"][1].startswith("🔊 Listen to this answer: https://"), (sent, r["voice_reply"]))
        active[0] = True
        r = await go("please fail the voice")
        failed = (list(sent["texts"]), list(sent["audio"]))
        r2 = await go("how many tickets?", voice="listen_link")
        ok("when the voice cannot be made the answer simply stays text; with 'Listen link' the text ends with the link and no voice note is sent",
           r["voice_reply"] == {"mode": "voice_note", "made": False} and failed == (["This one will fail."], []) and r2["reply"] == f"*3* tickets are with you.\n\n🔊 Listen: {r2['voice_reply']['link']}"
           and sent["texts"] == [r2["reply"]] and sent["audio"] == [], (r["voice_reply"], failed, r2["reply"]))
        r = await go("how many tickets?", voice="off")
        off = (list(said), list(sent["texts"]), list(sent["audio"]))
        r2 = await go("broken please")
        ok("'Text only' makes no voice at all; an apology ('the assistant is busy') never gets a voice either",
           "voice_reply" not in r and off == ([], ["*3* tickets are with you."], []) and "voice_reply" not in r2 and r2["outcome"] == "answer_error" and said == [] and sent["audio"] == [],
           (r.get("voice_reply"), off, r2.get("voice_reply")))
        r = await go(Q_ML, lang="both")
        ml_said = list(said)
        r2 = await go("both halves please", lang="both")
        ok("'English + Malayalam': the text carries both halves, the voice reads only the half in the language the question was written in",
           ml_said == ["ML വരി 3 ടിക്കറ്റുകൾ."] and said == ["EN line with 3 tickets."] and r["reply"].count("———") == 1 and WI._to_speak("a\n\n———\n\nb", "x", "english") == "a\n\n———\n\nb", (ml_said, said))
    finally:
        AA.answer_for_user, AV._generate, WI._send_reply, WN.get_nexus_config, WN.nexus_active, WN.send_audio, WD.log_send = keep

    bodies, keep2 = [], (WN._api, WN._safety_mode)

    async def api(method, path, cfg=None, json_body=None, **k):
        bodies.append((method, path, json_body))
        return 200, {"txnId": "qa640"}
    WN._api, WN._safety_mode = api, lambda: False
    try:
        cfg = {"from_number": "+971 50 000 0000", "country": "ae"}
        a = await WN.send_audio(PHONE, "https://files.example.com/a.ogg", config=cfg)
        t = await WN.send_text(PHONE, "hello", config=cfg)
    finally:
        WN._api, WN._safety_mode = keep2
    ok("what e& Nexus is sent: a voice note is the same call as a session text with type 'audio' and the link; a text is sent exactly as before",
       bodies == [("POST", "/v1/whatsapp/text", {"from": "971500000000", "to": PHONE, "type": "audio", "audio": {"link": "https://files.example.com/a.ogg"}, "country": "AE"}),
                  ("POST", "/v1/whatsapp/text", {"from": "971500000000", "to": PHONE, "type": "text", "text": {"body": "hello"}, "country": "AE"})]
       and a["success"] and t["success"] and a["message_id"] == "qa640", bodies)
    here = await WN.send_audio(PHONE, "https://files.example.com/a.ogg")
    ok("the preview sends nothing: a voice note is suppressed like every other WhatsApp message", here.get("suppressed") is True and not here.get("success"), here)

    last = (db.notification_channels.find_one(WN.Q) or {}).get("last_test")
    try:
        no = requests.post(f"{API}/whatsapp/nexus/test", headers=Mg, json={"phone": PHONE, "kind": "voice"}, timeout=120)
        tv = requests.post(f"{API}/whatsapp/nexus/test", headers=Ad, json={"phone": PHONE, "kind": "voice", "message": ""}, timeout=240)
        d = tv.json() if tv.status_code == 200 else {}
        ok("Messaging Provider → 'Voice note' test: Super Admin only; it makes the spoken test sentence and hands it to the provider (suppressed in the preview)",
           no.status_code == 403 and tv.status_code == 200 and d.get("kind") == "voice" and d.get("suppressed") is True and not d.get("success"), (no.status_code, tv.status_code, tv.text[:300]))
    finally:
        if last is not None:
            db.notification_channels.update_one(WN.Q, {"$set": {"last_test": last}})
        else:
            db.notification_channels.update_one(WN.Q, {"$unset": {"last_test": ""}})


# ───────────────────────── 5 · Roles & Permissions ─────────────────────────
def roles_part(Ad):
    r = requests.get(f"{API}/portal-access/bundles", headers=Ad, params={"requester_id": "9001"}, timeout=120)
    d = r.json() if r.status_code == 200 else {}
    keys, labels = set(d.get("all_modules") or []), {m["key"]: m["label"] for m in d.get("all_modules_meta") or []}
    old = {"rbac", "module-perms", "user-perms"}
    ok("Portal Access no longer lists 'Roles & Permissions', 'Module Permissions' or 'User Permission Control' — the one page is 'Permission Center'",
       r.status_code == 200 and not old & keys and "permission-center" in keys and labels.get("permission-center") == "Permission Center"
       and not {"Roles & Permissions", "Module Permissions", "User Permission Control"} & set(labels.values()) and len(keys) > 60, (r.status_code, sorted(old & keys)))
    held = db.users.count_documents({"portal_access": {"$in": sorted(old)}})
    ok("nobody held one of the three old names, so nobody loses a page", held == 0, held)


# ───────────────────────── 6 · the workload alert ─────────────────────────
def tdoc(tid, to, hours=3.0):
    at = datetime.now(timezone.utc) - timedelta(hours=hours)
    name = {"9011": MGR, "9012": DIR}[to]
    return t5.ticket_doc(tid, f"QA640 load {tid[-2:]}", status="assigned", **{
        "category": CAT, "type_code": "Q639A", "type_name": "QA639 plain line", "assigned_to": to, "assigned_to_name": name, "assigned_by": "system", "assigned_at": at,
        "created_at": at - timedelta(minutes=5), "type_route": None, "escalation_level": 1, "qa": "t640", "description": "QA640 — workload alert test",
        "escalation_history": [{"level": 1, "employee_id": to, "employee_name": name, "assigned_at": at.isoformat()}]})


def seed_tickets():
    db.ticket_categories.update_one({"category_id": CAT}, {"$set": {"is_active": True}})
    for tid in A:
        d = tdoc(tid, "9011")
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)
    for tid in B:
        d = tdoc(tid, "9012")
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    for row in db.ticket_workload_alerts.find({"employee_id": {"$in": QA}, "key": {"$not": re.compile("#old-")}}):
        db.ticket_workload_alerts.update_one({"_id": row["_id"]}, {"$set": {"key": f"{row['key']}#old-{stamp}"}})


async def alert_part():
    from helpers import security_alerts as SA
    from routes import email_service as ES, ticket_escalation as TE, ticket_workload_alert as WA, whatsapp_service as WS
    P = lambda n, away=None, i="x": {"employee_id": i + str(n), "name": i, "open": n, "away_until": away}  # noqa: E731
    hit = lambda *p: bool(WA.uneven_of(list(p)))  # noqa: E731
    ok("the rule: one person holds at least twice as many open tickets as each of the others AND at least 3 more — 6 v 3 and 3 v 0 count; 4 v 2 (only 2 more), 5 v 3 (not twice), "
       "10 v 9 v 1 (two are busy) and an even load do not",
       hit(P(6), P(3)) and hit(P(3), P(0)) and hit(P(9), P(4), P(2)) and not hit(P(4), P(2)) and not hit(P(5), P(3)) and not hit(P(10), P(9), P(1)) and not hit(P(4), P(4))
       and not hit(P(2), P(0)) and not hit(P(8)) and not hit())
    top_away = WA.uneven_of([P(7, "05/04/2031", "a"), P(1, None, "b")])
    ok("someone on approved leave today is not one of 'the others' (nobody at work to compare with → no note); the person who holds the most is named even when on leave",
       not hit(P(6), P(1, "05/04/2031")) and hit(P(6), P(1, "05/04/2031"), P(2)) and WA.uneven_of([P(6), P(1, "05/04/2031"), P(2)])["others"] == [P(2)]
       and top_away["top"]["open"] == 7 and "(on leave until 05/04/2031)" in WA.line({"name": "Dept", **top_away}))
    at = lambda h, m: datetime(2031, 4, 1, h, m)  # noqa: E731
    ok("it runs at 10:00 UAE (up to three hours late after a restart), not before and not in the afternoon",
       [WA.due(at(9, 59)), WA.due(at(10, 0)), WA.due(at(12, 59)), WA.due(at(13, 0))] == [False, True, True, False] and (WA.TIMES, WA.MIN_GAP) == (2, 3))
    two = [{"name": "IT", "top": P(9, None, "Anil"), "others": [P(2, None, "Binu"), P(1, None, "Chitra")], "can_spread": False},
           {"name": "HR Desk", "top": P(3, None, "Dev"), "others": [P(0, None, n) for n in ("E", "F", "G", "H", "I", "J")], "can_spread": True}]
    ok("the wording: one department is named in the title, several are counted; the others are listed (at most four names, then '…and N more')",
       WA.title_of(two[:1]) == "Uneven ticket load — IT" and WA.title_of(two) == "Uneven ticket load — 2 departments"
       and WA.line(two[0]) == "IT: Anil holds 9 open tickets — the others: Binu 2, Chitra 1" and WA.line(two[1]) == "HR Desk: Dev holds 3 open tickets — the others: E 0, F 0, G 0, H 0 …and 2 more"
       and WA.advice(two[:1]) == "Helpdesk → Workload shows who holds what." and "'Spread the load'" in WA.advice(two), (WA.line(two[0]), WA.line(two[1])))

    seed_tickets()
    rows = await WA.uneven(test_only=True)
    live = await WA.uneven()
    mine = [r for r in rows if r["category"] == CAT]
    ok("the QA department is uneven (6 against 2): the two Level 1 people are compared, the Level 2 person is its head, 'Spread the load' is possible",
       len(rows) == 1 and len(mine) == 1 and mine[0]["top"] == {"employee_id": "9011", "name": MGR, "open": 6, "away_until": None}
       and mine[0]["others"] == [{"employee_id": "9012", "name": DIR, "open": 2, "away_until": None}] and mine[0]["heads"] == ["9001"] and mine[0]["can_spread"] is True, rows)
    ok("the real (scheduled) run never counts QA tickets or QA people — the QA department is not in it",
       all(r["category"] != CAT and r["top"]["employee_id"] not in QA and not {p["employee_id"] for p in r["others"]} & set(QA) and not set(r["heads"]) & set(QA) for r in live), [r["category"] for r in live])

    pings, mails, was, keep = [], [], [], (TE._ping, ES.send_email, SA.login_alert_email, WS.send_whatsapp_text)

    async def ping(eid, title, message, wa, notif_type, ticket_id, whatsapp=True, reference_type="ticket"):
        pings.append({"eid": eid, "title": title, "message": message, "wa": wa, "type": notif_type, "ref": ticket_id, "whatsapp": whatsapp, "reference_type": reference_type})
        return await keep[0](eid, title, message, wa, notif_type, ticket_id, whatsapp, reference_type)

    async def mail(to, subject, html, cc=None, inline_images=None):
        mails.append((to, subject, html))
        return {"success": True}
    async def whatsapp(phone, text, config=None, *, context=None):
        was.append((re.sub(r"\D", "", str(phone)), text, (context or {}).get("kind"), (context or {}).get("employee_id")))
        return {"success": True}
    TE._ping, ES.send_email, SA.login_alert_email, WS.send_whatsapp_text = ping, mail, (lambda user: ("qa640.9001@nishka.test", "official")), whatsapp
    since = datetime.utcnow() - timedelta(seconds=5)
    try:
        res = await WA.send_alerts(DAY, test_only=True)
        line = f"QA639 Desk: {MGR} holds 6 open tickets — the other: {DIR} 2"
        ok("the note goes to the department's Level 2 person and HR — one person here, told once: app + WhatsApp + e-mail",
           res["departments"] == [{"category": CAT, "top": "9011", "open": 6, "next": 2}]
           and res["people"] == [{"employee_id": "9001", "departments": [CAT], "channels": ["app", "whatsapp: sent", "email"]}] and len(pings) == 1 and len(mails) == 1 and len(was) == 1, res)
        p = pings[0] if pings else {}
        ok("the app note and the WhatsApp message name the department, who holds the most and what the others hold, and lead to the workload",
           p.get("eid") == "9001" and p.get("title") == "Uneven ticket load — QA639 Desk"
           and p.get("message") == line + ". Helpdesk → Workload shows who holds what. Tickets nobody has started can be moved with 'Spread the load' (portal → Ticket Routing)."
           and p.get("wa") == f"⚖️ Uneven ticket load — QA639 Desk | {line} | Open: {WA.workload_link()}" and WA.workload_link().endswith("/tickets/workload")
           and (p.get("type"), p.get("ref"), p.get("reference_type"), p.get("whatsapp")) == ("ticket_workload_alert", CAT, "ticket_workload", True)
           and was == [(PHONE, p.get("wa"), "ticket_workload_alert", "9001")], (p, was))
        bell = list(db.notifications.find({"recipient_employee_id": "9001", "notification_type": "ticket_workload_alert", "created_at": {"$gte": since}}))
        ok("the bell of the QA head has the note (it opens the workload); nobody else got one",
           len(bell) == 1 and bell[0]["title"] == "Uneven ticket load — QA639 Desk" and bell[0]["reference_type"] == "ticket_workload" and bell[0]["reference_id"] == CAT
           and db.notifications.count_documents({"notification_type": "ticket_workload_alert", "recipient_employee_id": {"$nin": QA}}) == 0, [b.get("title") for b in bell])
        to, subject, html = mails[0] if mails else ([], "", "")
        ok("the e-mail: dated subject, a table with the department, who holds the most and the others, the link, and that it comes every morning while it stays uneven",
           to == ["qa640.9001@nishka.test"] and subject == "[Nishka One] Uneven ticket load — QA639 Desk — 01/04/2031" and "Hi Qa-Admin, on 01/04/2031" in html and f"{MGR} — 6" in html
           and f"{DIR} — 2" in html and "QA639 Desk" in html and WA.workload_link() in html and "every morning while the load stays this uneven" in html, (to, subject))
        sent_row = db.ticket_workload_alerts.find_one({"key": f"9001:{DAY}"}) or {}
        again = await WA.send_alerts(DAY, test_only=True)
        ok("the same morning nobody is told twice (a second server or a restart finds the day already claimed)",
           again["people"] == [] and len(pings) == 1 and len(mails) == 1 and len(was) == 1 and sent_row.get("channels") == ["app", "whatsapp: sent", "email"] and sent_row.get("departments") == [CAT], again)
        nxt = await WA.send_alerts(DAY2, test_only=True)
        ok("the next morning, still uneven → the note comes again", [x["employee_id"] for x in nxt["people"]] == ["9001"] and len(pings) == 2 and len(mails) == 2 and len(was) == 2, nxt)
        db.tickets.update_many({"ticket_id": {"$in": A[4:]}}, {"$set": {"assigned_to": "9012", "assigned_to_name": DIR}})   # 4 against 4
        even = await WA.send_alerts("2031-04-03", test_only=True)
        db.tickets.update_many({"ticket_id": {"$in": A[5:]}}, {"$set": {"assigned_to": "9011", "assigned_to_name": MGR}})   # 5 against 3: not twice
        near = await WA.uneven(test_only=True)
        ok("once the load is even again (4 against 4) nothing is sent; 5 against 3 is not 'twice as many' either",
           even == {"day": "2031-04-03", "departments": [], "people": [], "skipped": "the load is even"} and near == [] and len(pings) == 2 and len(mails) == 2
           and db.ticket_workload_alerts.find_one({"key": "9001:2031-04-03"}) is None, (even, near))
    finally:
        TE._ping, ES.send_email, SA.login_alert_email, WS.send_whatsapp_text = keep
    src = open("/app/backend/routes/scheduled_jobs.py", encoding="utf-8").read()
    ok("the server's own clock calls the alert every minute next to the other morning jobs (it decides itself when it is due)", "await ticket_workload_alert.tick()" in src)


# ───────────────────────── 7 · the screens ─────────────────────────
ON = "(id) => getComputedStyle(document.querySelector(`[data-testid='${id}']`)).backgroundColor === 'rgb(15, 118, 110)'"


async def portal_part(b, errs, Ad):
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    reg = await pg.evaluate("() => { openCmdPalette(); cmdFilter('roles'); const hit = _cmdFiltered.map(m => m.key); cmdFilter('module perm'); const hit2 = _cmdFiltered.map(m => m.key); closeCmdPalette(); "
                            "return {keys: CMD_MODULES.map(m => m.key), labels: CMD_MODULES.map(m => m.label), hit, hit2}; }")
    ok("portal · the menu registry has one entry, 'Permission Center'; searching for 'roles' or 'module perm' in the command box still finds it",
       not {"rbac", "module-perms", "user-perms"} & set(reg["keys"]) and "permission-center" in reg["keys"] and "Roles & Permissions" not in reg["labels"]
       and "permission-center" in reg["hit"] and reg["hit2"] == ["permission-center"], (reg["hit"], reg["hit2"]))
    await pg.evaluate("showPortalAccessModal('9013', 'QA-STAFF (TEST)')")
    await pg.wait_for_selector("#portal-access-modal", timeout=60000)
    await pg.wait_for_timeout(1500)
    modal = await pg.inner_text("#portal-access-modal")
    ok("portal · Portal Access of a staff member: 'Permission Center' is there, 'Roles & Permissions' / 'Module Permissions' / 'User Permission Control' are not",
       "Permission Center" in modal and not any(x in modal for x in ("Roles & Permissions", "Module Permissions", "User Permission Control", "Rbac")) and "Password Management" in modal, modal[:200])
    await pg.screenshot(path=SS + "portal_access.jpg", quality=40, type="jpeg")
    await pg.evaluate("closePortalAccessModal()")
    await u.go(pg, "rbac", T("row-my_duty"))
    ok("portal · an old 'Roles & Permissions' link still opens the Permission Center", (await pg.inner_text("#page-title")).strip() == "Permission Center" and await pg.locator(T("row-roles_permissions")).count() == 1)

    await u.go(pg, "ai-assistant", T("ai-wa-panel"))
    panel = " ".join((await pg.inner_text(T("ai-wa-panel"))).split())
    on = {k: await pg.evaluate(ON, k) for k in ("ai-reply-language-english", "ai-reply-language-same", "ai-reply-language-both", "ai-voice-reply-off", "ai-voice-reply-voice-note", "ai-voice-reply-listen-link")}
    ok("portal · Nishka AI Assistant → WhatsApp replies has 'Language of the answer' (Always English chosen) and 'Voice reply' (Text only chosen), each explained",
       on == {"ai-reply-language-english": True, "ai-reply-language-same": False, "ai-reply-language-both": False, "ai-voice-reply-off": True, "ai-voice-reply-voice-note": False, "ai-voice-reply-listen-link": False}
       and "Language of the answer" in panel and "Always English" in panel and "Same language as the question" in panel and "English + Malayalam" in panel
       and "Questions are understood in English and Malayalam" in (await txt(pg, "ai-reply-language-note")) and (await txt(pg, "ai-voice-reply-note")) == "Every answer is text only.", (on, panel[:300]))
    await pg.screenshot(path=SS + "ai_settings.jpg", quality=40, type="jpeg")
    await pg.click(T("ai-reply-language-same"))
    await pg.wait_for_function("() => (document.querySelector(`[data-testid='ai-wa-msg']`) || {}).textContent === 'Saved.'", timeout=60000)
    same = await pg.evaluate(ON, "ai-reply-language-same") and setting().get("reply_language") == "same"
    await pg.click(T("ai-reply-language-english"))
    await pg.wait_for_function(ON, arg="ai-reply-language-english", timeout=60000)
    await pg.click(T("ai-voice-reply-voice-note"))
    await pg.wait_for_function(ON, arg="ai-voice-reply-voice-note", timeout=60000)
    note_v = await txt(pg, "ai-voice-reply-note")
    saved_v = setting().get("voice_reply")
    await pg.click(T("ai-voice-reply-listen-link"))
    await pg.wait_for_function(ON, arg="ai-voice-reply-listen-link", timeout=60000)
    note_l = await txt(pg, "ai-voice-reply-note")
    ok("portal · a click saves the choice at once and the line below says what it does (voice note with the Listen link as the fallback; Listen link kept 7 days)",
       same and setting().get("reply_language") == "english" and saved_v == "voice_note" and setting().get("voice_reply") == "listen_link"
       and "voice note" in note_v and "a link that plays it is sent instead" in note_v and "“Listen” link" in note_l and "7 days" in note_l, (same, saved_v, note_v, note_l))

    await u.go(pg, "nexus-settings", T("nx-sim-phone"))
    card = " ".join((await pg.inner_text(T("nx-replies-card"))).split())
    ok("portal · Messaging Provider: the card says questions may be English or Malayalam and where the settings are; there is a 'Voice note' test button",
       "Questions may be in English or Malayalam" in card and "Nishka AI Assistant → WhatsApp replies" in card and await pg.is_visible(T("nx-test-voice")) and "typed or as a voice message" in card, card[:300])
    await pg.fill(T("nx-sim-phone"), PHONE)
    await pg.fill(T("nx-sim-text"), Q_EN)
    await pg.click(T("nx-sim-run"))
    await pg.wait_for_selector(T("nx-sim-voice-player"), state="attached", timeout=280000)
    out = await pg.inner_text(T("nx-sim-out"))
    src = await pg.get_attribute(T("nx-sim-voice-player"), "src")
    got = requests.get(BASE + src, timeout=120)
    ok("portal · REAL · the reply tester with 'Listen link' on: the reply ends with the Listen link and the spoken answer can be played right there",
       "Reply that would go to 9001:" in out and "🔊 Listen: https://" in out and "The Listen link plays this:" in out and re.fullmatch(r"/api/ai/voice/wa/[0-9a-f]{48}\.mp3", src or "") is not None
       and got.status_code == 200 and got.headers["content-type"] == "audio/mpeg", (out[-300:], src))
    await pg.screenshot(path=SS + "sim_voice.jpg", quality=40, type="jpeg")
    await u.go(pg, "ai-assistant", T("ai-wa-panel"))
    await pg.click(T("ai-voice-reply-off"))
    await pg.wait_for_function(ON, arg="ai-voice-reply-off", timeout=60000)
    ok("portal · back to 'Text only'", setting().get("voice_reply") == "off" and (await txt(pg, "ai-voice-reply-note")) == "Every answer is text only.")
    await ctx.close()


async def app_part(b, errs):
    ctx, pg = await u.app(b, "9001", errs)
    await pg.goto(f"{BASE}/notifications", wait_until="domcontentloaded")
    note = pg.get_by_text("Uneven ticket load — QA639 Desk", exact=True).first
    await note.wait_for(timeout=180000)
    await pg.screenshot(path=SS + "app_bell.jpg", quality=40, type="jpeg")
    await note.click()
    await pg.wait_for_url("**/tickets/workload", timeout=120000)
    await pg.locator(T("workload-screen")).first.wait_for(timeout=120000)
    await pg.locator(T(f"workload-dept-{CAT}")).first.wait_for(timeout=120000)
    ok("phone app · tapping the 'Uneven ticket load' note in the bell opens the Workload screen with the department", pg.url.endswith("/tickets/workload"))
    await pg.screenshot(path=SS + "app_workload.jpg", quality=40, type="jpeg")
    await ctx.close()


async def main():
    errs = []
    from helpers.uae_date import uae_now
    today = uae_now().date().isoformat()
    real_cats = {c["category_id"]: (c.get("updated_at"), c.get("is_active")) for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
    held0 = {r["_id"]: r["n"] for r in db.tickets.aggregate([{"$match": {"category": {"$ne": CAT}, "status": {"$in": OPEN}}}, {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}])}
    mobile0 = db.users.find_one({"employee_id": "9001"}).get("official_mobile")
    base0 = {k: v for k, v in setting().items() if k not in ("updated_at", "updated_by", "reply_language", "voice_reply")}
    # the day's 40-question limit counts QA rows too: park the ones of earlier runs
    Ad, Mg = login("9001"), login("9011")
    db.whatsapp_inbound_log.update_many({"employee_id": "9001", "date": today, "provider": {"$in": ["qa640", "qa640x", "qa639", "simulate"]}}, {"$set": {"date": f"qa-parked-{today}"}})
    try:
        db.users.update_one({"employee_id": "9001"}, {"$set": {"official_mobile": PHONE}})
        settings_part(Ad, Mg)
        await language_part()
        mp3, ogg = await voice_in_part()
        await voice_reply_part(Ad, Mg, mp3, ogg)
        roles_part(Ad)
        await alert_part()
        db.tickets.update_many({"ticket_id": {"$in": A}}, {"$set": {"assigned_to": "9011", "assigned_to_name": MGR}})
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await portal_part(b, errs, Ad)
                await app_part(b, errs)
            finally:
                await b.close()
        ok("no page error in the portal or the phone app", not errs, errs[:3])
    finally:
        put_setting(Ad, reply_language="english", voice_reply="off")
        db.tickets.update_many({"ticket_id": {"$in": A + B}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "qa": "t640"}})
        db.ticket_categories.update_one({"category_id": CAT}, {"$set": {"is_active": False}})
        db.users.update_one({"employee_id": "9001"}, {"$set": {"official_mobile": mobile0}})
    ok("nothing real was touched: every other category is as it was, nobody's real open tickets moved, the QA category is inactive again, the QA tickets are closed, the made-up mobile is gone, "
       "the chatbot answers in English and text only, the other assistant settings are as before, and no real person was sent a workload note",
       real_cats == {c["category_id"]: (c.get("updated_at"), c.get("is_active")) for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
       and held0 == {r["_id"]: r["n"] for r in db.tickets.aggregate([{"$match": {"category": {"$ne": CAT}, "status": {"$in": OPEN}}}, {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}])}
       and db.ticket_categories.find_one({"category_id": CAT})["is_active"] is False and db.tickets.count_documents({"ticket_id": {"$in": A + B}, "status": {"$ne": "closed"}}) == 0
       and db.users.find_one({"employee_id": "9001"}).get("official_mobile") == mobile0 and setting().get("reply_language") == "english" and setting().get("voice_reply") == "off"
       and base0 == {k: v for k, v in setting().items() if k not in ("updated_at", "updated_by", "reply_language", "voice_reply")}
       and db.ticket_workload_alerts.count_documents({"employee_id": {"$nin": QA}}) == 0
       and db.notifications.count_documents({"notification_type": "ticket_workload_alert", "recipient_employee_id": {"$nin": QA}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)" + ("" if not FAILS else "\n" + "\n".join(FAILS)), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
