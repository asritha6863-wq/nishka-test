"""pt.597 — Step-by-step tutorials per module, inside the app only (screenshot-protected), in English, Malayalam, Tagalog and Hindi.
Staff see only the tutorials of modules they can open. Admins (HR / admins / SuperAdmin) download a tutorial as PDF or PowerPoint,
send it to people (app bell + WhatsApp; the link opens it in the app — never the file) and see who opened / finished it.
Translations are made once by Claude from the English source (helpers/tutorial_content.py) and kept until the English changes.
pt.598 — a 3-question quiz ends every guide (the first try is what HR sees) · new joiners get their guides on day one."""
import asyncio
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from database import db
from helpers.session_auth import actor_rank
from helpers.tutorial_content import LANG_CODES, LANGS, TUTORIALS, by_key, source_hash, source_text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tutorials", tags=["Tutorials"])
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tutorial_assets")
TR, VIEWS, SENDS, DOWNLOADS = "tutorial_translations", "tutorial_views", "tutorial_sends", "tutorial_downloads"
JOINERS, JOINER_SETTING = "tutorial_joiners", "tutorial_joiner_pack"
_running: set = set()
_LABEL = re.compile(r"\[\[(.+?)\]\]")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _me(request: Request) -> dict:
    u = getattr(request.state, "auth_user", None)
    if not u:
        raise HTTPException(status_code=401, detail="Please sign in")
    return u


def can_manage(user: dict) -> bool:
    return actor_rank(user) >= 999


def _manager(request: Request) -> dict:
    u = _me(request)
    if not can_manage(u):
        raise HTTPException(status_code=403, detail="Only HR and admins can do this")
    return u


def _store(u: dict) -> str:
    return str(u.get("branch_id") or u.get("branch") or "")


async def allowed_keys(user: dict) -> set:
    """Tutorial keys this person may open — the same modules the Home screen shows them."""
    if can_manage(user):
        return {t["key"] for t in TUTORIALS}
    from routes.permissions import get_my_modules
    try:
        mods = (await get_my_modules(str(user["employee_id"]))).get("modules") or {}
    except HTTPException:
        return set()
    out = {t["key"] for t in TUTORIALS if any(mods.get(m) for m in t["modules"])}
    if "procurement" not in out:
        from routes.procurement import has_module_access
        if await has_module_access(user):
            out.add("procurement")
    return out


# ───────────────────────── translations
SYSTEM = ("You translate short step-by-step app tutorials for the staff of Nishka Jewellery stores in the UAE into {name}.\n"
          "Rules:\n1. Use simple, friendly, everyday {name} that shop staff speak — short sentences, no formal or literary words.{extra}\n"
          "2. Text inside [[double square brackets]] is an app button or label: copy it exactly, unchanged, including the brackets.\n"
          "3. Keep numbers, AED amounts, ticket numbers (TKT-…), names (Mr. Javeed) and short forms (IT, HR, HO, PO, GP, SLA, VAT, MD, HOD, POS, "
          "CRM, WhatsApp, PDF) as they are.\n"
          "4. The quiz options stay in the same order (the right answer is chosen by its position).\n"
          "5. Reply with ONLY the JSON — same structure, the same number of steps, quiz questions and options: "
          '{{"title": "...", "summary": "...", "steps": [{{"title": "...", "body": "..."}}], "quiz": [{{"q": "...", "options": ["...", "...", "..."]}}]}}')
_EXTRA = {"tl": " Everyday Filipino with common English words (Taglish) is fine where staff would say it that way.",
          "ml": " Common English words that Malayali staff use every day (bill, store, manager) may stay in English.",
          "hi": " Common English words that staff use every day (bill, store, manager) may stay in English."}


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no JSON in the reply")
    return json.loads(m.group(0))


async def translate(key: str, lang: str, force: bool = False) -> Optional[dict]:
    t, h = by_key(key), None
    if not t or lang not in LANG_CODES or lang == "en":
        return None
    h = source_hash(t)
    if not force:
        doc = await db[TR].find_one({"key": key, "lang": lang, "src_hash": h}, {"_id": 0})
        if doc:
            return doc
    if (key, lang) in _running:
        return None
    _running.add((key, lang))
    try:
        from emergentintegrations.llm.chat import UserMessage
        from helpers.ai_models import TEXT_MODEL_LABEL, text_chat
        name = next(x["name"] for x in LANGS if x["code"] == lang)
        src = source_text(t)
        chat = text_chat(f"tutorial-{key}-{lang}-{uuid.uuid4().hex[:6]}", SYSTEM.format(name=name, extra=_EXTRA.get(lang, "")))
        data = _parse(await chat.send_message(UserMessage(text=json.dumps(src, ensure_ascii=False))))
        steps = data.get("steps") or []
        if len(steps) != len(src["steps"]) or not data.get("title"):
            raise ValueError(f"got {len(steps)} steps, expected {len(src['steps'])}")
        for s, o in zip(steps, src["steps"]):   # an app label the model changed is put back in English
            if set(_LABEL.findall(s.get("body") or "")) != set(_LABEL.findall(o["body"])):
                logger.info("[tutorials] %s/%s step '%s': labels changed by the translation", key, lang, o["title"])
        quiz = data.get("quiz") or []
        if len(quiz) != len(src["quiz"]) or any(not a.get("q") or len(a.get("options") or []) != len(b["options"]) for a, b in zip(quiz, src["quiz"])):
            logger.info("[tutorials] %s/%s: quiz came back changed — the English quiz is kept", key, lang)
            quiz = src["quiz"]
        doc = {"key": key, "lang": lang, "src_hash": h, "title": data["title"], "summary": data.get("summary") or "",
               "steps": [{"title": s.get("title") or o["title"], "body": s.get("body") or o["body"]} for s, o in zip(steps, src["steps"])],
               "quiz": [{"q": str(a["q"]), "options": [str(x) for x in a["options"]]} for a in quiz],
               "at": _now().isoformat(), "model": TEXT_MODEL_LABEL}
        await db[TR].update_one({"key": key, "lang": lang}, {"$set": doc}, upsert=True)
        return doc
    except Exception as e:  # noqa: BLE001
        logger.warning("[tutorials] translate %s/%s failed: %s", key, lang, e)
        await db[TR].update_one({"key": key, "lang": lang}, {"$set": {"key": key, "lang": lang, "error": str(e)[:300], "error_at": _now().isoformat()}}, upsert=True)
        return None
    finally:
        _running.discard((key, lang))


async def content(key: str, lang: str) -> dict:
    """The tutorial in `lang` (English while a translation is being made — `translating` tells the app)."""
    t = by_key(key)
    tr = None
    if lang != "en":
        tr = await db[TR].find_one({"key": key, "lang": lang, "src_hash": source_hash(t)}, {"_id": 0})
        if not tr:
            asyncio.create_task(translate(key, lang))
    base = tr or source_text(t)
    steps = [{"title": b["title"], "body": b["body"], "image": s.get("image") or "", "who": s.get("who") or "",
              "image_url": f"/api/tutorials/img/{s['image']}" if s.get("image") else ""} for b, s in zip(base["steps"], t["steps"])]
    return {"key": key, "lang": lang if (tr or lang == "en") else "en", "asked_lang": lang, "translating": lang != "en" and not tr,
            "title": base["title"], "summary": base["summary"], "icon": t["icon"], "color": t["color"], "steps": steps,
            "quiz": base.get("quiz") or source_text(t)["quiz"]}


# ───────────────────────── staff: list · open · progress
@router.get("")
async def list_tutorials(request: Request, lang: str = "en"):
    me = _me(request)
    keys = await allowed_keys(me)
    lang = lang if lang in LANG_CODES else "en"
    views = {v["key"]: v async for v in db[VIEWS].find({"employee_id": str(me["employee_id"])}, {"_id": 0})}
    trs = {d["key"]: d async for d in db[TR].find({"lang": lang, "title": {"$exists": True}}, {"_id": 0, "key": 1, "title": 1, "summary": 1, "src_hash": 1})}
    rows = []
    for t in TUTORIALS:
        if t["key"] not in keys:
            continue
        tr = trs.get(t["key"]) if trs.get(t["key"], {}).get("src_hash") == source_hash(t) else None
        v = views.get(t["key"]) or {}
        rows.append({"key": t["key"], "icon": t["icon"], "color": t["color"], "title": (tr or t)["title"], "summary": (tr or t)["summary"],
                     "steps": len(t["steps"]), "opened": bool(v), "finished": bool(v.get("finished_at")), "max_step": v.get("max_step", -1),
                     "quiz": _quiz_brief(v.get("quiz")), "quiz_total": len(t.get("quiz") or [])})
    return {"langs": LANGS, "lang": lang, "can_manage": can_manage(me), "tutorials": rows}


@router.get("/img/{name}")
async def tutorial_image(name: str, request: Request):
    _me(request)
    path = os.path.join(ASSETS, os.path.basename(name))
    if not re.fullmatch(r"[a-z0-9-]+\.jpg", name) or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


async def _guard(request: Request, key: str) -> dict:
    me = _me(request)
    if not by_key(key):
        raise HTTPException(status_code=404, detail="Tutorial not found")
    if key not in await allowed_keys(me):
        raise HTTPException(status_code=403, detail="This tutorial is for a module you don't use")
    return me


@router.get("/{key}")
async def open_tutorial(key: str, request: Request, lang: str = "en", send_id: str = ""):
    me = await _guard(request, key)
    doc = await content(key, lang if lang in LANG_CODES else "en")
    now = _now().isoformat()
    await db[VIEWS].update_one({"employee_id": str(me["employee_id"]), "key": key},
                               {"$set": {"last_at": now, "lang": doc["asked_lang"], "name": me.get("name") or "", "store": _store(me), "steps_total": len(doc["steps"])},
                                "$setOnInsert": {"first_at": now, "max_step": 0}, "$inc": {"opens": 1},
                                **({"$addToSet": {"send_ids": send_id}} if send_id else {})}, upsert=True)
    v = await db[VIEWS].find_one({"employee_id": str(me["employee_id"]), "key": key}, {"_id": 0, "quiz": 1, "quiz_last": 1, "quiz_attempts": 1}) or {}
    return {**doc, "my_quiz": {"first": v.get("quiz"), "last": v.get("quiz_last"), "attempts": v.get("quiz_attempts", 0)} if v.get("quiz") else None}


def _quiz_brief(q: Optional[dict]) -> Optional[dict]:
    return {"score": q["score"], "total": q["total"], "at": q.get("at")} if q else None


class QuizIn(BaseModel):
    answers: List[int]
    lang: str = "en"


@router.post("/{key}/quiz")
async def submit_quiz(key: str, body: QuizIn, request: Request):
    """pt.598 — 3 questions at the end of a guide; the first try is kept (what HR sees), later tries are practice."""
    me = await _guard(request, key)
    quiz = by_key(key).get("quiz") or []
    if len(body.answers) != len(quiz) or any(a < 0 or a >= len(q["options"]) for a, q in zip(body.answers, quiz)):
        raise HTTPException(status_code=400, detail=f"Answer all {len(quiz)} questions")
    right = [a == q["answer"] for a, q in zip(body.answers, quiz)]
    now = _now().isoformat()
    res = {"score": sum(right), "total": len(quiz), "answers": body.answers, "at": now, "lang": body.lang if body.lang in LANG_CODES else "en"}
    f = {"employee_id": str(me["employee_id"]), "key": key}
    await db[VIEWS].update_one(f, {"$set": {"quiz_last": res, "last_at": now, "name": me.get("name") or "", "store": _store(me)}, "$inc": {"quiz_attempts": 1},
                                   "$setOnInsert": {"first_at": now, "max_step": 0}}, upsert=True)
    await db[VIEWS].update_one({**f, "quiz": {"$exists": False}}, {"$set": {"quiz": res}})
    v = await db[VIEWS].find_one(f, {"_id": 0, "quiz": 1, "quiz_attempts": 1})
    return {"score": res["score"], "total": res["total"], "right": right, "correct": [q["answer"] for q in quiz], "passed": res["score"] == res["total"],
            "first": _quiz_brief(v.get("quiz")), "attempts": v.get("quiz_attempts", 1)}


class ProgressIn(BaseModel):
    step: int
    lang: str = "en"


@router.post("/{key}/progress")
async def tutorial_progress(key: str, body: ProgressIn, request: Request):
    me = await _guard(request, key)
    total = len(by_key(key)["steps"])
    step = max(0, min(body.step, total - 1))
    f = {"employee_id": str(me["employee_id"]), "key": key}
    await db[VIEWS].update_one(f, {"$max": {"max_step": step}, "$set": {"last_at": _now().isoformat()}}, upsert=True)
    if step == total - 1:
        await db[VIEWS].update_one({**f, "finished_at": {"$exists": False}}, {"$set": {"finished_at": _now().isoformat()}})
    return {"ok": True, "finished": step == total - 1}


# ───────────────────────── admin: translations · downloads
@router.get("/admin/status")
async def admin_status(request: Request):
    _manager(request)
    trs = {(d["key"], d["lang"]): d async for d in db[TR].find({}, {"_id": 0, "steps": 0})}
    views = {}
    async for v in db[VIEWS].aggregate([{"$group": {"_id": "$key", "opened": {"$sum": 1}, "finished": {"$sum": {"$cond": [{"$ifNull": ["$finished_at", False]}, 1, 0]}},
                                                    "quiz_taken": {"$sum": {"$cond": [{"$ifNull": ["$quiz", False]}, 1, 0]}},
                                                    "quiz_full": {"$sum": {"$cond": [{"$and": [{"$ifNull": ["$quiz", False]}, {"$eq": ["$quiz.score", "$quiz.total"]}]}, 1, 0]}}}}]):
        views[v["_id"]] = v
    rows = []
    for t in TUTORIALS:
        h = source_hash(t)
        st = {"en": "ready"}
        for c in LANG_CODES[1:]:
            d = trs.get((t["key"], c)) or {}
            st[c] = "translating" if (t["key"], c) in _running else "ready" if d.get("src_hash") == h and d.get("title") else \
                "failed" if d.get("error") and not d.get("title") else "out of date" if d.get("title") else "not made yet"
        rows.append({"key": t["key"], "title": t["title"], "summary": t["summary"], "steps": len(t["steps"]), "langs": st,
                     "opened": (views.get(t["key"]) or {}).get("opened", 0), "finished": (views.get(t["key"]) or {}).get("finished", 0),
                     "quiz_taken": (views.get(t["key"]) or {}).get("quiz_taken", 0), "quiz_full": (views.get(t["key"]) or {}).get("quiz_full", 0)})
    stores = sorted({_store(u) async for u in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "branch_id": 1, "branch": 1}) if _store(u)})
    return {"langs": LANGS, "tutorials": rows, "stores": stores}


class TranslateIn(BaseModel):
    key: str = ""
    lang: str = ""
    force: bool = False


@router.post("/admin/translate")
async def admin_translate(body: TranslateIn, request: Request):
    _manager(request)
    keys = [body.key] if body.key else [t["key"] for t in TUTORIALS]
    langs = [body.lang] if body.lang else LANG_CODES[1:]
    if any(not by_key(k) for k in keys) or any(c not in LANG_CODES[1:] for c in langs):
        raise HTTPException(status_code=400, detail="Unknown tutorial or language")

    async def run():
        for k in keys:
            await asyncio.gather(*[translate(k, c, body.force) for c in langs])
    asyncio.create_task(run())
    return {"started": len(keys) * len(langs), "message": "Translations are being made — this takes about a minute per tutorial"}


@router.get("/{key}/download")
async def download(key: str, request: Request, fmt: str = "pdf", lang: str = "en"):
    me = _manager(request)
    if not by_key(key) or lang not in LANG_CODES or fmt not in ("pdf", "pptx"):
        raise HTTPException(status_code=400, detail="Unknown tutorial, language or format")
    doc = await content(key, lang)
    if doc["translating"]:
        raise HTTPException(status_code=409, detail="This language is still being prepared — try again in a minute")
    from helpers.tutorial_docs import build_pdf, build_pptx
    from helpers.uae_date import uae_now
    label = next(x["name"] for x in LANGS if x["code"] == lang)
    builder = build_pdf if fmt == "pdf" else build_pptx
    data = await asyncio.to_thread(builder, doc, label, lang, me.get("name") or str(me["employee_id"]), uae_now().strftime("%d/%m/%Y"))
    await db[DOWNLOADS].insert_one({"key": key, "lang": lang, "fmt": fmt, "employee_id": str(me["employee_id"]), "name": me.get("name") or "", "at": _now().isoformat()})
    mt = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    return Response(content=data, media_type=mt, headers={"Content-Disposition": f'attachment; filename="Nishka-guide-{key}-{lang}.{fmt}"'})


# ───────────────────────── admin: send · who opened · remind
class SendIn(BaseModel):
    stores: List[str] = []
    roles: List[str] = []
    employee_ids: List[str] = []
    everyone: bool = False
    note: str = ""
    dry_run: bool = False


async def _audience(body: SendIn, key: str, sender: dict) -> list:
    if not (body.everyone or body.stores or body.roles or body.employee_ids):
        raise HTTPException(status_code=400, detail="Pick who should get it: everyone, stores, jobs or people")
    q: dict = {"is_active": {"$ne": False}}
    if not body.everyone:
        ors = []
        if body.stores:
            ors += [{"branch_id": {"$in": body.stores}}, {"branch": {"$in": body.stores}}]
        if body.roles:
            ors.append({"role": {"$in": [r.lower() for r in body.roles]}})
        if body.employee_ids:
            ors.append({"employee_id": {"$in": [str(x) for x in body.employee_ids]}})
        q["$or"] = ors
    users = await db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "branch": 1, "is_test_account": 1,
                                    "department": 1, "is_admin": 1}).to_list(3000)
    picked = {str(x) for x in body.employee_ids}
    qa_sender = bool((await db.users.find_one({"employee_id": str(sender["employee_id"])}, {"_id": 0, "is_test_account": 1}) or {}).get("is_test_account"))
    users = [u for u in users if str(u["employee_id"]) != str(sender["employee_id"]) and
             (bool(u.get("is_test_account")) if qa_sender else (not u.get("is_test_account") or str(u["employee_id"]) in picked))]
    sem = asyncio.Semaphore(16)

    async def ok(u):
        async with sem:
            return key in await allowed_keys(u)
    flags = await asyncio.gather(*[ok(u) for u in users])
    return [u for u, f in zip(users, flags) if f]


@router.post("/{key}/send")
async def send_tutorial(key: str, body: SendIn, request: Request):
    me = _manager(request)
    t = by_key(key)
    if not t:
        raise HTTPException(status_code=404, detail="Tutorial not found")
    people = await _audience(body, key, me)
    if body.dry_run:
        return {"dry_run": True, "count": len(people), "people": [{"employee_id": u["employee_id"], "name": u.get("name") or "", "store": _store(u)} for u in people[:300]]}
    if not people:
        raise HTTPException(status_code=400, detail="Nobody in that choice can open this module")
    from routes.ticket_escalation import _app_url, _ping
    sid = f"TS-{uuid.uuid4().hex[:8].upper()}"
    link = f"{_app_url()}/help/tutorial/{key}?send={sid}"
    note = body.note.strip()[:300]
    first = (me.get("name") or "HR").split(" ")[0].title()
    wa = f"📘 New guide from {first}: *{t['title']}*" + (f"\n{note}" if note else "") + f"\nOpen it in Nishka One (English · മലയാളം · Tagalog · हिन्दी): {link}"
    sem = asyncio.Semaphore(8)

    async def one(u):
        async with sem:
            r = await _ping(str(u["employee_id"]), f"📘 Guide: {t['title']}", note or t["summary"], wa, "tutorial", key, reference_type="tutorial")
            return {"employee_id": str(u["employee_id"]), "name": u.get("name") or "", "store": _store(u), "whatsapp": r.get("whatsapp")}
    rows = await asyncio.gather(*[one(u) for u in people])
    await db[SENDS].insert_one({"send_id": sid, "key": key, "title": t["title"], "by": str(me["employee_id"]), "by_name": me.get("name") or "",
                                "at": _now().isoformat(), "note": note, "audience": body.model_dump(exclude={"dry_run", "note"}), "recipients": rows})
    return {"send_id": sid, "count": len(rows), "message": f"Sent to {len(rows)} people"}


async def _status_rows(s: dict) -> list:
    ids = [r["employee_id"] for r in s.get("recipients") or []]
    views = {v["employee_id"]: v async for v in db[VIEWS].find({"key": s["key"], "employee_id": {"$in": ids}}, {"_id": 0})}
    out = []
    for r in s.get("recipients") or []:
        v = views.get(r["employee_id"]) or {}
        out.append({**r, "opened_at": v.get("first_at"), "last_at": v.get("last_at"), "finished_at": v.get("finished_at"), "lang": v.get("lang"),
                    "step": (v.get("max_step", -1) + 1) if v else 0, "steps": v.get("steps_total") or len(by_key(s["key"])["steps"]), "quiz": _quiz_brief(v.get("quiz"))})
    return out


@router.get("/admin/sends")
async def list_sends(request: Request, key: str = ""):
    _manager(request)
    out = []
    async for s in db[SENDS].find({"key": key} if key else {}, {"_id": 0}).sort("at", -1).limit(30):
        rows = await _status_rows(s)
        out.append({k: s.get(k) for k in ("send_id", "key", "title", "by_name", "at", "note")} |
                   {"count": len(rows), "opened": sum(1 for r in rows if r["opened_at"]), "finished": sum(1 for r in rows if r["finished_at"]), "reminded_at": s.get("reminded_at")})
    return {"sends": out}


@router.get("/admin/sends/{send_id}")
async def send_detail(send_id: str, request: Request):
    _manager(request)
    s = await db[SENDS].find_one({"send_id": send_id}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="Send not found")
    rows = await _status_rows(s)
    rows.sort(key=lambda r: (bool(r["finished_at"]), bool(r["opened_at"]), r["name"]))
    return {k: s.get(k) for k in ("send_id", "key", "title", "by_name", "at", "note", "reminded_at")} | {"people": rows}


@router.post("/admin/sends/{send_id}/remind")
async def remind_send(send_id: str, request: Request):
    _manager(request)
    s = await db[SENDS].find_one({"send_id": send_id}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="Send not found")
    todo = [r for r in await _status_rows(s) if not r["opened_at"]]
    if not todo:
        return {"count": 0, "message": "Everyone has opened it"}
    from routes.ticket_escalation import _app_url, _ping
    link = f"{_app_url()}/help/tutorial/{s['key']}?send={send_id}"
    wa = f"🔔 Reminder: please open the guide *{s['title']}* in Nishka One: {link}"
    for r in todo:
        await _ping(r["employee_id"], f"🔔 Please open: {s['title']}", "You have not opened this guide yet.", wa, "tutorial", s["key"], reference_type="tutorial")
    await db[SENDS].update_one({"send_id": send_id}, {"$set": {"reminded_at": _now().isoformat()}, "$inc": {"reminders": 1}})
    return {"count": len(todo), "message": f"Reminded {len(todo)} people who have not opened it"}


# ───────────────────────── admin: quiz results (pt.598)
@router.get("/admin/quiz/{key}")
async def quiz_results(key: str, request: Request):
    """Who took the quiz of this guide (first try) and which questions people get wrong."""
    _manager(request)
    t = by_key(key)
    if not t:
        raise HTTPException(status_code=404, detail="Tutorial not found")
    quiz = t.get("quiz") or []
    people, wrong = [], [0] * len(quiz)
    async for v in db[VIEWS].find({"key": key, "quiz": {"$exists": True}}, {"_id": 0}).sort("quiz.at", -1).limit(1000):
        q = v["quiz"]
        miss = [i for i, (a, x) in enumerate(zip(q.get("answers") or [], quiz)) if a != x["answer"]]
        for i in miss:
            wrong[i] += 1
        people.append({"employee_id": v["employee_id"], "name": v.get("name") or "", "store": v.get("store") or "", "score": q["score"], "total": q["total"],
                       "at": q.get("at"), "lang": q.get("lang"), "attempts": v.get("quiz_attempts", 1), "missed": [quiz[i]["q"] for i in miss]})
    people.sort(key=lambda p: (p["score"] - p["total"], p["name"]))
    n = len(people)
    return {"key": key, "title": t["title"], "taken": n, "full": sum(1 for p in people if p["score"] == p["total"]), "people": people,
            "questions": [{"q": x["q"], "answer": x["options"][x["answer"]], "wrong": wrong[i], "right": n - wrong[i]} for i, x in enumerate(quiz)]}


# ───────────────────────── new joiner pack (pt.598): every new employee gets the guides of their modules on day one
async def joiner_settings() -> dict:
    d = await db.settings.find_one({"setting_type": JOINER_SETTING}, {"_id": 0}) or {}
    return {"enabled": d.get("enabled", True), "hour": int(d.get("hour", 10))}


def _ymd(v) -> str:
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    v = str(v or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", v) or re.match(r"^(\d{2})[/-](\d{2})[/-](\d{4})", v)
    if not m:
        return ""
    return "-".join(m.groups()) if len(m.group(1)) == 4 else f"{m.group(3)}-{m.group(2)}-{m.group(1)}"


def _uae_day(v) -> str:
    from helpers.uae_date import UAE_TZ
    if not isinstance(v, datetime):
        return ""
    return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(UAE_TZ).strftime("%Y-%m-%d")


def first_day_today(u: dict, today: str) -> bool:
    """Joining date is today — or the account was made today and the joining date is not in the future (added late)."""
    joined = _ymd(u.get("date_of_joining") or u.get("joining_date"))
    return joined == today or (_uae_day(u.get("created_at")) == today and (not joined or joined <= today))


async def due_joiners(today: str) -> list:
    from helpers.uae_date import UAE_TZ
    start = datetime.strptime(today, "%Y-%m-%d").replace(tzinfo=UAE_TZ).astimezone(timezone.utc).replace(tzinfo=None)
    y, m, d = today.split("-")
    q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True},
         "$or": [{"date_of_joining": {"$regex": f"^{today}"}}, {"date_of_joining": {"$regex": f"^{d}[/-]{m}[/-]{y}"}}, {"created_at": {"$gte": start}}]}
    users = await db.users.find(q, {"_id": 0, "password": 0, "password_hash": 0}).to_list(500)
    done = {j["employee_id"] async for j in db[JOINERS].find({"employee_id": {"$in": [str(u.get("employee_id")) for u in users]}}, {"_id": 0, "employee_id": 1})}
    return [u for u in users if u.get("employee_id") and str(u["employee_id"]) not in done and first_day_today(u, today)]


_joiner_index: list = []


async def send_joiner_pack(u: dict, by: Optional[dict] = None, force: bool = False) -> dict:
    from routes.ticket_escalation import _app_url, _ping
    if not _joiner_index:   # one pack per person, even with two servers running
        await db[JOINERS].create_index("employee_id", unique=True)
        _joiner_index.append(True)
    eid = str(u["employee_id"])
    guides = [t for t in TUTORIALS if t["key"] in await allowed_keys(u)]
    rec = {"employee_id": eid, "name": u.get("name") or "", "store": _store(u), "role": u.get("role") or "", "at": _now().isoformat(),
           "keys": [t["key"] for t in guides], "by": (by or {}).get("name") or "automatic", "status": "sending"}
    try:
        await db[JOINERS].insert_one(dict(rec))
    except DuplicateKeyError:
        if not force:
            return {"employee_id": eid, "status": "already sent"}
        await db[JOINERS].update_one({"employee_id": eid}, {"$set": rec})
    if not guides:
        await db[JOINERS].update_one({"employee_id": eid}, {"$set": {"status": "no guides for their modules"}})
        return {**rec, "status": "no guides for their modules"}
    first = (u.get("name") or "").split(" ")[0].title() or "there"
    wa = (f"👋 Welcome to Nishka Jewellery, {first}!\nYour step-by-step guides are ready in Nishka One (English · മലയാളം · Tagalog · हिन्दी):\n"
          + "\n".join(f"• {t['title']}" for t in guides) + f"\n\nOpen them: {_app_url()}/help/tutorials\nEach guide ends with a quick 3-question quiz.")
    r = await _ping(eid, "👋 Welcome — your guides are ready", f"{len(guides)} step-by-step guides for your modules are in Profile → User Manual. Each ends with a 3-question quiz.",
                    wa, "tutorial", "", reference_type="tutorials")
    await db[JOINERS].update_one({"employee_id": eid}, {"$set": {"status": "sent", "whatsapp": r.get("whatsapp")}})
    return {**rec, "status": "sent", "whatsapp": r.get("whatsapp")}


async def run_joiner_pack(today: Optional[str] = None) -> dict:
    from helpers.uae_date import uae_now
    today = today or uae_now().strftime("%Y-%m-%d")
    out = []
    for u in await due_joiners(today):
        try:
            out.append(await send_joiner_pack(u))
        except Exception as e:  # noqa: BLE001
            logger.error("[tutorials] joiner pack for %s failed: %s", u.get("employee_id"), e)
    return {"day": today, "sent": [o for o in out if o.get("status") == "sent"], "results": out}


async def _joiner_loop():
    from helpers.uae_date import uae_now
    from routes.email_service import _is_preview_pod
    await asyncio.sleep(150)
    for t in TUTORIALS:   # translations of new / changed guides are made once, in the background
        for c in LANG_CODES[1:]:
            if not await db[TR].find_one({"key": t["key"], "lang": c, "src_hash": source_hash(t)}, {"_id": 1}):
                await translate(t["key"], c)
    while True:
        try:
            st = await joiner_settings()
            if st["enabled"] and not _is_preview_pod() and uae_now().hour >= st["hour"]:
                res = await run_joiner_pack()
                if res["results"]:
                    logger.info("[tutorials] joiner pack %s: %s", res["day"], [(r["employee_id"], r["status"]) for r in res["results"]])
        except Exception as e:  # noqa: BLE001
            logger.error("[tutorials] joiner loop: %s", e)
        await asyncio.sleep(900)


def start_tutorial_jobs():
    asyncio.ensure_future(_joiner_loop())


class JoinerSettingsIn(BaseModel):
    enabled: bool = True
    hour: int = 10


@router.get("/admin/joiners")
async def list_joiners(request: Request):
    _manager(request)
    from helpers.uae_date import uae_now
    today = uae_now().strftime("%Y-%m-%d")
    rows = await db[JOINERS].find({}, {"_id": 0}).sort("at", -1).limit(60).to_list(60)
    views = {}
    async for v in db[VIEWS].find({"employee_id": {"$in": [r["employee_id"] for r in rows]}}, {"_id": 0, "employee_id": 1, "key": 1, "finished_at": 1, "quiz": 1}):
        views.setdefault(v["employee_id"], {})[v["key"]] = v
    for r in rows:
        mine = views.get(r["employee_id"], {})
        r["guides"] = [{"key": k, "title": (by_key(k) or {}).get("title", k), "opened": k in mine, "finished": bool(mine.get(k, {}).get("finished_at")),
                        "quiz": _quiz_brief(mine.get(k, {}).get("quiz"))} for k in r.get("keys") or []]
    waiting = [{"employee_id": u["employee_id"], "name": u.get("name") or "", "store": _store(u)} for u in await due_joiners(today)]
    return {"settings": await joiner_settings(), "today": today, "waiting_today": waiting, "joiners": rows}


@router.put("/admin/joiners/settings")
async def save_joiner_settings(body: JoinerSettingsIn, request: Request):
    me = _manager(request)
    if not 6 <= body.hour <= 20:
        raise HTTPException(status_code=400, detail="Pick a time between 06:00 and 20:00")
    await db.settings.update_one({"setting_type": JOINER_SETTING}, {"$set": {"setting_type": JOINER_SETTING, "enabled": body.enabled, "hour": body.hour,
                                                                             "updated_at": _now().isoformat(), "updated_by": me.get("name") or str(me["employee_id"])}}, upsert=True)
    return {"settings": await joiner_settings()}


class JoinerSendIn(BaseModel):
    employee_id: str
    dry_run: bool = False


@router.post("/admin/joiners/send")
async def send_joiner_now(body: JoinerSendIn, request: Request):
    """Send (or send again) the new-joiner pack to one person by hand — e.g. someone who joined before the pack existed."""
    me = _manager(request)
    u = await db.users.find_one({"employee_id": body.employee_id.strip(), "is_active": {"$ne": False}}, {"_id": 0, "password": 0, "password_hash": 0})
    if not u:
        raise HTTPException(status_code=404, detail="No active employee with that ID")
    if body.dry_run:
        keys = await allowed_keys(u)
        return {"dry_run": True, "name": u.get("name") or "", "store": _store(u), "guides": [t["title"] for t in TUTORIALS if t["key"] in keys]}
    r = await send_joiner_pack(u, by=me, force=True)
    return {"result": r, "message": f"Sent {len(r.get('keys') or [])} guides to {r.get('name') or body.employee_id}" if r.get("status") == "sent" else r.get("status")}
