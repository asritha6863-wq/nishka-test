"""SOP Knowledge Base — search-first UX (v213.89).

User asked for a search-driven knowledge base instead of the legacy
"library browse" experience. Three core capabilities live here:

  1. **Visibility cascade**: every SOP carries `visibility_level` from
     the set {employee, manager, director, superadmin}. A user can see
     SOPs at-or-below their tier so:
       • employees see only `employee`
       • managers see `employee` + `manager`
       • directors see `employee` + `manager` + `director`
       • superadmins see everything
     Existing SOPs without an explicit level default to `employee` (most
     permissive baseline so nothing disappears on rollout).

  2. **Search endpoint** (`/api/sop-kb/search`): MongoDB text-index
     scored search across title, description, step text, department,
     and tags. Returns ranked results with the user's RBAC visibility
     applied. Each hit carries the matched step indexes so the frontend
     can highlight the relevant steps in the procedure view.

  3. **Bulk upload** (`/api/sop-kb/upload-doc`): accepts PDF / DOCX /
     plain-text and uses the Emergent LLM key (Gemini) to extract
     `{title, summary, steps[]}` structured content. Saves as a draft
     SOP that the uploader (HR / SuperAdmin) can review + tag with
     visibility_level + department before publishing.

Endpoints intentionally use a separate `/api/sop-kb/` prefix from the
older `/api/sops/` namespace — the existing acknowledgement +
daily-checklist machinery in `sops.py` stays untouched.
"""
from fastapi import APIRouter, HTTPException, UploadFile, File, Query, Form
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone
import uuid
import logging

from database import db, EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage, FileContentWithMimeType

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sop-kb", tags=["SOP Knowledge Base"])

# Cascade order — index = tier rank. Higher rank = more privileged.
VISIBILITY_ORDER = ["employee", "manager", "director", "superadmin"]


def _normalize_steps(steps) -> list:
    """Map legacy `step_title` / `step_description` step fields onto the
    standardised `action` / `detail` shape so the frontend (and search
    scoring) only ever read one schema. ~41 of the 51 SOPs in this DB
    predate the standardisation and would otherwise render blank steps.
    """
    out: list = []
    for i, st in enumerate(steps or [], 1):
        if not isinstance(st, dict):
            continue
        action = st.get("action") or st.get("step_title") or ""
        detail = st.get("detail") or st.get("step_description") or ""
        out.append({
            "step_no": st.get("step_no") or i,
            "action": action,
            "detail": detail,
        })
    return out



def _user_max_visibility(role: str) -> int:
    """Return the highest visibility tier rank a role can see.

    Role → tier mapping:
      • superadmin / chairman / coo / cfo → superadmin (3)
      • director / regional_head / national_head → director (2)
      • manager / store_manager / area_manager / cluster_head → manager (1)
      • everyone else (employee / sales / cashier / …) → employee (0)
    """
    r = (role or "").lower().strip()
    if r in ("superadmin", "chairman", "coo", "cfo", "ceo"):
        return 3  # superadmin
    if r in ("director", "regional_head", "national_head", "zonal_head", "regional_director"):
        return 2  # director
    if r in ("manager", "store_manager", "area_manager", "cluster_head",
              "store_head", "assistant_manager", "senior_manager",
              "assistant_store_head", "hr", "hr_manager"):
        return 1  # manager
    return 0  # employee


def _visibility_filter_for_role(role: str) -> dict:
    """Build the Mongo $in filter that restricts a query to SOPs the
    user's role is permitted to see (cascade)."""
    rank = _user_max_visibility(role)
    visible = VISIBILITY_ORDER[: rank + 1]
    # SOPs without `visibility_level` default to "employee" — everyone
    # can see them. The OR captures both the explicit-level docs and
    # legacy untagged ones.
    return {"$or": [
        {"visibility_level": {"$in": visible}},
        {"visibility_level": {"$exists": False}},
        {"visibility_level": None},
    ]}


# ────────────────────────────────────────────────────────────────────────────
# Search

@router.get("/search")
async def search_kb(
    q: str = Query("", description="Free-text query (blank = browse mode)"),
    employee_id: str = Query(..., description="Caller — used to scope visibility"),
    department: Optional[str] = Query(None, description="Optional department filter"),
    limit: int = Query(20, ge=1, le=200),
):
    """Search SOPs by free-text query, scoped to the caller's visibility tier.

    If `q` is blank/too short, runs in BROWSE mode: lists every visible SOP
    (optionally filtered by `department`), sorted by department + title. This
    powers the "tap a department to browse" affordance in the search UI so
    employees (who no longer have the Library tab) can still browse by dept.

    Uses Mongo's regex search (no text index dependency) for portability;
    the result set is small so this is fast in practice.
    """
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="employee not found")
    role = user.get("role") or "employee"

    vis_filter = _visibility_filter_for_role(role)
    raw_q = (q or "").strip()
    browse_mode = len(raw_q) < 2  # blank / too-short → browse-and-list mode

    # v213.89.1 — Split the query into words so "sales return gold" matches
    # SOPs containing ANY of those tokens (multi-token hits score higher).
    raw_tokens = [t for t in raw_q.lower().split() if len(t) >= 2]
    if not raw_tokens and not browse_mode:
        raw_tokens = [raw_q.lower()]

    def _re(token: str) -> dict:
        # Escape regex metacharacters so an accidental `(` or `*` can't crash Mongo.
        import re as _re_mod
        return {"$regex": _re_mod.escape(token), "$options": "i"}

    match: dict = {"$and": [vis_filter]}
    if not browse_mode:
        or_terms = []
        for tok in raw_tokens:
            rx = _re(tok)
            or_terms.extend([
                {"title": rx},
                {"description": rx},
                {"category": rx},
                {"department": rx},
                {"tags": rx},
                {"steps.action": rx},
                {"steps.detail": rx},
                {"steps.step_title": rx},
                {"steps.step_description": rx},
            ])
        match["$and"].append({"$or": or_terms})
    if department:
        match["$and"].append({"department": {"$regex": f"^{department}$", "$options": "i"}})
    # Only show approved + active SOPs in search.
    match["$and"].append({"status": {"$in": ["approved", "active"]}})

    pipeline = [
        {"$match": match},
        {"$project": {
            "_id": 0, "id": 1, "code": 1, "title": 1, "category": 1,
            "department": 1, "country_scope": 1, "description": 1,
            "version": 1, "visibility_level": 1, "status": 1,
            "steps": 1, "tags": 1, "created_at": 1, "updated_at": 1,
        }},
        # Safety cap only — relevance scoring + the real `limit` are applied
        # in Python AFTER scoring (see below). Capping here (not at `limit`)
        # ensures the most relevant SOPs aren't cut off before ranking.
        {"$limit": 200},
    ]

    rows: list = []
    async for r in db.sops.aggregate(pipeline):
        if not r.get("id"):
            r["id"] = r.get("code") or r.get("sop_code") or "—"
        # Normalise legacy `step_title`/`step_description` → `action`/`detail`.
        r["steps"] = _normalize_steps(r.get("steps"))

        if browse_mode:
            # Browse/list mode — no relevance scoring, just list the SOPs.
            r["score"] = 0
            r["matched_steps"] = []
            rows.append(r)
            continue

        # v213.89.1 — Per-token relevance scoring.
        title_l = (r.get("title") or "").lower()
        desc_l  = (r.get("description") or "").lower()
        cat_l   = (r.get("category") or "").lower()
        dept_l  = (r.get("department") or "").lower()
        score = 0
        ql_full = raw_q.lower()
        if ql_full in title_l: score += 25
        elif ql_full in desc_l: score += 12
        for tok in raw_tokens:
            if tok in title_l: score += 10
            if tok in desc_l:  score += 5
            if tok in cat_l:   score += 3
            if tok in dept_l:  score += 3
        matched_steps: list = []
        for i, st in enumerate(r.get("steps") or []):
            blob = " ".join(filter(None, [str(st.get("action") or ""),
                                            str(st.get("detail") or "")])).lower()
            for tok in raw_tokens:
                if tok in blob:
                    matched_steps.append(i)
                    score += 2
                    break  # one match per step is enough
        r["score"] = score
        r["matched_steps"] = matched_steps
        rows.append(r)

    if browse_mode:
        rows.sort(key=lambda x: ((x.get("department") or "").lower(), (x.get("title") or "").lower()))
    else:
        rows.sort(key=lambda x: x["score"], reverse=True)
    rows = rows[:limit]  # apply the real result limit AFTER relevance ranking

    return {
        "query": q,
        "department": department,
        "role": role,
        "visibility_tier": VISIBILITY_ORDER[_user_max_visibility(role)],
        "results": rows,
        "count": len(rows),
    }


# ────────────────────────────────────────────────────────────────────────────
# Visibility helper for the existing GET /sops endpoint

@router.get("/visibility-info/{employee_id}")
async def get_visibility_info(employee_id: str):
    """Return the visibility tier the caller is allowed to see — useful
    for the frontend to show or hide create/edit affordances."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="employee not found")
    role = user.get("role") or "employee"
    rank = _user_max_visibility(role)
    return {
        "role": role,
        "tier_rank": rank,
        "tier_name": VISIBILITY_ORDER[rank],
        "can_see": VISIBILITY_ORDER[: rank + 1],
        "can_assign_levels": VISIBILITY_ORDER[: rank + 1] if rank >= 1 else [],
    }


# ────────────────────────────────────────────────────────────────────────────
# Bulk upload — paste structured content (Option 4c)

class SOPStepBulk(BaseModel):
    step_no: Optional[int] = None
    action: str
    detail: Optional[str] = ""


class KBUploadOne(BaseModel):
    title: str
    description: str = ""
    department: str = "General"
    category: str = "General"
    country_scope: str = "UAE"
    visibility_level: str = "employee"  # employee | manager | director | superadmin
    tags: List[str] = []
    steps: List[SOPStepBulk] = []
    requires_daily_checklist: bool = False
    roles_applicable: List[str] = []
    status: str = "approved"  # approved or draft


class KBUploadBatch(BaseModel):
    employee_id: str  # uploader (HR / SuperAdmin)
    sops: List[KBUploadOne]


@router.post("/upload-batch")
async def upload_batch(payload: KBUploadBatch):
    """Bulk-create SOPs from paste-able structured content (Option 4c).

    Each SOP is normalised + assigned a UUID `id` + a code if missing.
    Visibility level defaults to "employee" if not specified.
    Returns per-row status so partial failures are visible.
    """
    uploader = await db.users.find_one(
        {"employee_id": payload.employee_id},
        {"_id": 0, "role": 1, "name": 1},
    )
    if not uploader:
        raise HTTPException(status_code=404, detail="uploader not found")
    role = uploader.get("role") or "employee"
    if _user_max_visibility(role) < 1:
        raise HTTPException(
            status_code=403,
            detail="Only managers / directors / superadmins can upload SOPs.",
        )

    results: list = []
    now = datetime.now(timezone.utc).isoformat()
    for idx, sop in enumerate(payload.sops):
        try:
            vis = (sop.visibility_level or "employee").strip().lower()
            if vis not in VISIBILITY_ORDER:
                vis = "employee"
            steps_norm = []
            for i, st in enumerate(sop.steps, 1):
                steps_norm.append({
                    "step_no": st.step_no or i,
                    "action": st.action,
                    "detail": st.detail or "",
                })
            doc = {
                "id": str(uuid.uuid4()),
                "code": f"SOP-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}",
                "title": sop.title,
                "description": sop.description,
                "department": sop.department,
                "category": sop.category,
                "country_scope": sop.country_scope,
                "visibility_level": vis,
                "tags": sop.tags,
                "steps": steps_norm,
                "requires_daily_checklist": sop.requires_daily_checklist,
                "roles_applicable": sop.roles_applicable,
                "status": sop.status if sop.status in ("draft", "approved", "active") else "approved",
                "version": "1.0",
                "created_by": payload.employee_id,
                "created_at": now,
                "updated_at": now,
            }
            await db.sops.insert_one(doc)
            results.append({"idx": idx, "ok": True, "id": doc["id"], "code": doc["code"]})
        except Exception as e:
            logger.warning(f"[sop-kb] upload row {idx} failed: {e}")
            results.append({"idx": idx, "ok": False, "error": str(e)})
    ok_count = sum(1 for r in results if r["ok"])
    return {"uploaded": ok_count, "failed": len(results) - ok_count, "results": results}


# ────────────────────────────────────────────────────────────────────────────
# PDF / DOCX ingestion (Option 4d) — LLM-extracted structured steps

@router.post("/upload-doc")
async def upload_doc(
    employee_id: str = Form(...),
    file: UploadFile = File(...),
    department: str = Form("General"),
    visibility_level: str = Form("employee"),
):
    """Parse a PDF / DOCX / TXT into structured SOP steps via Emergent LLM.

    The uploader's role must be ≥ manager. The extracted SOP is saved as
    `status="draft"` so HR can review/edit before publishing. Returns
    `{id, code, title, steps_count, raw_chars}` so the frontend can deep
    -link straight to the new SOP for review.
    """
    uploader = await db.users.find_one(
        {"employee_id": employee_id}, {"_id": 0, "role": 1},
    )
    if not uploader:
        raise HTTPException(status_code=404, detail="uploader not found")
    if _user_max_visibility(uploader.get("role") or "") < 1:
        raise HTTPException(status_code=403, detail="Only managers / directors / superadmins can upload SOP docs.")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="file too large (max 10 MB)")

    if not (EMERGENT_AVAILABLE and EMERGENT_LLM_KEY):
        raise HTTPException(
            status_code=503,
            detail="LLM extraction unavailable — emergentintegrations not configured",
        )

    import tempfile
    import os as _os

    fname = (file.filename or "").lower()
    text = ""             # populated for DOCX / TXT (text-mode extraction)
    pdf_tmp_path = None   # populated for PDF (sent directly to Gemini)
    use_file_attachment = False

    try:
        if fname.endswith(".pdf"):
            # v213.90 — send the PDF directly to Gemini (native multimodal
            # ingestion). This handles scanned / image-based PDFs that plain
            # pdfplumber text extraction silently drops. The SDK needs a path
            # on disk, so spool the bytes to a temp file.
            fd, pdf_tmp_path = tempfile.mkstemp(suffix=".pdf")
            with _os.fdopen(fd, "wb") as tf:
                tf.write(raw)
            use_file_attachment = True
        elif fname.endswith(".docx"):
            from io import BytesIO
            try:
                from docx import Document  # python-docx (already in requirements)
                d = Document(BytesIO(raw))
                text = "\n".join(p.text for p in d.paragraphs if p.text.strip())
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"docx parse failed: {e}")
        else:
            text = raw.decode("utf-8", errors="ignore")
    except HTTPException:
        raise
    except Exception as e:
        if pdf_tmp_path:
            try: _os.remove(pdf_tmp_path)
            except OSError: pass
        raise HTTPException(status_code=400, detail=f"unable to read file: {e}")

    if not use_file_attachment and len(text.strip()) < 30:
        raise HTTPException(status_code=400, detail="document carries no extractable text")

    base_prompt = (
        "You are extracting an SOP (Standard Operating Procedure) from "
        "a document.\n\nReturn STRICT JSON in this shape — no prose "
        "before/after, no markdown:\n"
        "{\n"
        '  "title": "<short SOP title>",\n'
        '  "description": "<1-2 sentence summary of what the SOP covers>",\n'
        '  "category": "<best-guess category>",\n'
        '  "tags": ["...", "..."],\n'
        '  "steps": [\n'
        '    {"step_no": 1, "action": "<imperative verb-led step heading>", "detail": "<1-3 sentence elaboration>"}\n'
        "  ]\n"
        "}\n\n"
        "Rules:\n"
        " - The `steps[]` array MUST be ordered. Number consecutively from 1.\n"
        " - 4 to 15 steps is typical. Don't pad — collapse trivial sub-steps.\n"
        " - The `action` must start with an imperative verb (Verify, Capture, Print, Hand over, …).\n"
        " - The `detail` must be 1-3 plain sentences. No bullet points inside detail.\n"
        " - Strip page numbers / headers / footers / boilerplate.\n\n"
    )
    if use_file_attachment:
        extraction_prompt = base_prompt + "The SOP document is attached. Extract the procedure from it.\n"
    else:
        # Trim very large docs so the LLM call stays cheap — first ~24k chars
        # is plenty for an SOP (≈ 8 pages of dense content).
        extraction_prompt = base_prompt + "Document text:\n---\n" + text[:24000] + "\n---\n"

    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"sop-extract-{uuid.uuid4().hex[:8]}",
            system_message="You convert procedure documents into clean, structured JSON.",
        ).with_model("gemini", "gemini-2.5-flash")
        if use_file_attachment:
            pdf_file = FileContentWithMimeType(file_path=pdf_tmp_path, mime_type="application/pdf")
            msg = UserMessage(text=extraction_prompt, file_contents=[pdf_file])
        else:
            msg = UserMessage(text=extraction_prompt)
        llm_out = await chat.send_message(msg)
    except Exception as e:
        logger.exception("[sop-kb] LLM extraction failed")
        raise HTTPException(status_code=502, detail=f"LLM extraction failed: {e}")
    finally:
        if pdf_tmp_path:
            try: _os.remove(pdf_tmp_path)
            except OSError: pass

    # Strip code-fence wrappers if the model added any.
    import json
    llm_text = (llm_out or "").strip()
    if llm_text.startswith("```"):
        llm_text = llm_text.strip("`")
        if llm_text.lower().startswith("json"):
            llm_text = llm_text[4:].lstrip()
    try:
        parsed = json.loads(llm_text)
    except json.JSONDecodeError:
        # Try to slice from first { to last }
        a = llm_text.find("{"); b = llm_text.rfind("}")
        if a >= 0 and b > a:
            try:
                parsed = json.loads(llm_text[a:b + 1])
            except json.JSONDecodeError as e:
                raise HTTPException(status_code=502,
                                    detail=f"LLM returned invalid JSON: {e}")
        else:
            raise HTTPException(status_code=502, detail="LLM returned no JSON")

    title = (parsed.get("title") or file.filename or "Untitled SOP").strip()
    description = (parsed.get("description") or "").strip()
    category = (parsed.get("category") or "General").strip()
    tags_in = parsed.get("tags") or []
    tags = [str(t).strip() for t in tags_in if str(t).strip()] if isinstance(tags_in, list) else []
    steps_in = parsed.get("steps") or []
    steps_out = []
    for i, st in enumerate(steps_in, 1):
        if not isinstance(st, dict):
            continue
        steps_out.append({
            "step_no": int(st.get("step_no") or i),
            "action": str(st.get("action") or "").strip()[:300],
            "detail": str(st.get("detail") or "").strip()[:1200],
        })

    if not steps_out:
        raise HTTPException(status_code=422,
                            detail="LLM produced no usable steps — try a different file.")

    vis = (visibility_level or "employee").strip().lower()
    if vis not in VISIBILITY_ORDER:
        vis = "employee"

    now = datetime.now(timezone.utc).isoformat()
    # For PDFs sent directly to Gemini, `text` is empty — fall back to the raw
    # byte count so the audit field still reflects the document's size.
    source_chars = len(text) if text else len(raw)
    doc = {
        "id": str(uuid.uuid4()),
        "code": f"SOP-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}",
        "title": title,
        "description": description,
        "department": department,
        "category": category,
        "country_scope": "UAE",
        "visibility_level": vis,
        "tags": tags,
        "steps": steps_out,
        "requires_daily_checklist": False,
        "roles_applicable": [],
        "status": "draft",  # uploader reviews & approves before going live
        "version": "1.0",
        "created_by": employee_id,
        "created_at": now,
        "updated_at": now,
        "source_file_name": file.filename,
        "source_file_chars": source_chars,
    }
    await db.sops.insert_one(doc)
    logger.info(f"[sop-kb] uploaded doc → SOP {doc['code']} ({len(steps_out)} steps)")
    return {
        "ok": True,
        "id": doc["id"],
        "code": doc["code"],
        "title": title,
        "steps_count": len(steps_out),
        "raw_chars": source_chars,
        "status": "draft",
    }


# ────────────────────────────────────────────────────────────────────────────
# Get one SOP by id (returns the full step list, scoped by visibility)

@router.get("/sop/{sop_id}")
async def get_sop_for_user(sop_id: str, employee_id: str = Query(...)):
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="employee not found")
    role = user.get("role") or "employee"
    sop = await db.sops.find_one(
        {"$and": [
            {"$or": [{"id": sop_id}, {"code": sop_id}, {"sop_code": sop_id}]},
            _visibility_filter_for_role(role),
        ]},
        {"_id": 0},
    )
    if not sop:
        # Don't reveal whether the SOP exists at all — could be a privacy leak
        raise HTTPException(status_code=404, detail="SOP not found")
    sop["steps"] = _normalize_steps(sop.get("steps"))
    if not sop.get("id"):
        sop["id"] = sop.get("code") or sop_id
    return sop


# ────────────────────────────────────────────────────────────────────────────
# Departments list (used by the search page filter chips)

@router.get("/departments")
async def list_kb_departments(employee_id: str = Query(...)):
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="employee not found")
    role = user.get("role") or "employee"
    pipeline = [
        {"$match": {"$and": [
            _visibility_filter_for_role(role),
            {"status": {"$in": ["approved", "active"]}},
        ]}},
        {"$group": {"_id": {"$ifNull": ["$department", "General"]},
                     "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    rows = []
    async for r in db.sops.aggregate(pipeline):
        rows.append({"department": r["_id"], "count": r["count"]})
    return {"departments": rows}


# ════════════════════════════════════════════════════════════════════════════
# v213.91 — Draft review + "Approve & Publish" (self-service)
#
# After `/upload-doc` extracts a PDF into a draft, a manager+/owner can
# review the Gemini output, edit the steps inline, and publish it (status
# → "approved") so it shows up in search — all without the formal multi
# -approver `/api/sops/*` governance flow.
# ════════════════════════════════════════════════════════════════════════════

class SOPStepEdit(BaseModel):
    step_no: Optional[int] = None
    action: str
    detail: Optional[str] = ""


class SOPDraftUpdate(BaseModel):
    employee_id: str
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    department: Optional[str] = None
    visibility_level: Optional[str] = None
    tags: Optional[List[str]] = None
    steps: Optional[List[SOPStepEdit]] = None


class SOPActionPayload(BaseModel):
    employee_id: str


async def _manager_or_403(employee_id: str):
    """Resolve the caller and assert they are ≥ manager. Returns (user, rank)."""
    user = await db.users.find_one(
        {"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1},
    )
    if not user:
        raise HTTPException(status_code=404, detail="employee not found")
    rank = _user_max_visibility(user.get("role") or "employee")
    if rank < 1:
        raise HTTPException(
            status_code=403,
            detail="Only managers / directors / superadmins can manage SOPs.",
        )
    return user, rank


async def _load_manageable_sop(sop_id: str, employee_id: str, rank: int) -> dict:
    """Fetch a SOP and assert the caller may manage it (superadmin, or owner)."""
    sop = await db.sops.find_one({"$or": [{"id": sop_id}, {"code": sop_id}, {"sop_code": sop_id}]}, {"_id": 0})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")
    if rank < 3 and sop.get("created_by") != employee_id:
        raise HTTPException(status_code=403, detail="You can only manage SOPs you created.")
    return sop


def _doc_filter(sop: dict) -> dict:
    """Precise single-document filter for the loaded SOP."""
    if sop.get("id"):
        return {"id": sop["id"]}
    if sop.get("code"):
        return {"code": sop["code"]}
    return {"sop_code": sop.get("sop_code")}


@router.get("/drafts")
async def list_drafts(employee_id: str = Query(...)):
    """List unpublished (draft) SOPs the caller can review.

    SuperAdmins see all drafts; managers/directors see only the ones they
    uploaded. Steps are normalized so the editor renders consistently.
    """
    user, rank = await _manager_or_403(employee_id)
    q: dict = {"status": "draft"}
    if rank < 3:
        q["created_by"] = employee_id
    rows: list = []
    async for d in db.sops.find(q, {"_id": 0}).sort("created_at", -1):
        d["steps"] = _normalize_steps(d.get("steps"))
        if not d.get("id"):
            d["id"] = d.get("code") or d.get("sop_code")
        rows.append(d)
    return {"drafts": rows, "count": len(rows)}


@router.put("/sop/{sop_id}")
async def update_sop(sop_id: str, payload: SOPDraftUpdate):
    """Edit a SOP's content (title / steps / visibility / tags …). Used by
    the draft review editor to fix the Gemini extraction before publishing."""
    user, rank = await _manager_or_403(payload.employee_id)
    sop = await _load_manageable_sop(sop_id, payload.employee_id, rank)

    update: dict = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if payload.title is not None:
        update["title"] = payload.title.strip()
    if payload.description is not None:
        update["description"] = payload.description
    if payload.category is not None:
        update["category"] = payload.category
    if payload.department is not None:
        update["department"] = payload.department
    if payload.visibility_level is not None:
        vis = (payload.visibility_level or "employee").strip().lower()
        update["visibility_level"] = vis if vis in VISIBILITY_ORDER else "employee"
    if payload.tags is not None:
        update["tags"] = payload.tags
    if payload.steps is not None:
        update["steps"] = [
            {"step_no": s.step_no or i, "action": s.action.strip(), "detail": (s.detail or "").strip()}
            for i, s in enumerate(payload.steps, 1)
            if (s.action or "").strip()
        ]
    if not sop.get("id"):
        update["id"] = sop.get("code")  # backfill a stable id for legacy docs

    await db.sops.update_one(_doc_filter(sop), {"$set": update})
    return {"ok": True, "id": sop.get("id") or sop.get("code"), "updated": list(update.keys())}


@router.post("/sop/{sop_id}/publish")
async def publish_sop(sop_id: str, payload: SOPActionPayload):
    """Approve & publish a SOP — sets status to 'approved' so it appears in
    search. Requires a title and at least one step."""
    user, rank = await _manager_or_403(payload.employee_id)
    sop = await _load_manageable_sop(sop_id, payload.employee_id, rank)
    if not (sop.get("title") or "").strip():
        raise HTTPException(status_code=400, detail="Add a title before publishing.")
    if not _normalize_steps(sop.get("steps")):
        raise HTTPException(status_code=400, detail="Add at least one step before publishing.")
    now = datetime.now(timezone.utc).isoformat()
    set_fields = {"status": "approved", "updated_at": now,
                  "published_by": payload.employee_id, "published_at": now}
    if not sop.get("id"):
        set_fields["id"] = sop.get("code")
    await db.sops.update_one(_doc_filter(sop), {"$set": set_fields})
    logger.info(f"[sop-kb] published SOP {sop.get('code')} by {payload.employee_id}")
    return {"ok": True, "status": "approved", "id": sop.get("id") or sop.get("code")}


@router.post("/sop/{sop_id}/unpublish")
async def unpublish_sop(sop_id: str, payload: SOPActionPayload):
    """Pull a published SOP back to draft (removes it from search)."""
    user, rank = await _manager_or_403(payload.employee_id)
    sop = await _load_manageable_sop(sop_id, payload.employee_id, rank)
    await db.sops.update_one(
        _doc_filter(sop),
        {"$set": {"status": "draft", "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return {"ok": True, "status": "draft", "id": sop.get("id") or sop.get("code")}


@router.post("/sop/{sop_id}/discard")
async def discard_sop(sop_id: str, payload: SOPActionPayload):
    """Discard a SOP. Non-superadmins may only discard their own *draft*
    SOPs; published SOPs can only be removed by a SuperAdmin.

    Modelled as POST (not DELETE) so it works under preview Safety Mode,
    which blocks the DELETE HTTP method.
    """
    user, rank = await _manager_or_403(payload.employee_id)
    sop = await _load_manageable_sop(sop_id, payload.employee_id, rank)
    if rank < 3 and sop.get("status") in ("approved", "active"):
        raise HTTPException(status_code=403, detail="Published SOPs can only be removed by a SuperAdmin.")
    await db.sops.delete_one(_doc_filter(sop))
    logger.info(f"[sop-kb] discarded SOP {sop.get('code')} by {payload.employee_id}")
    return {"ok": True, "discarded": sop.get("id") or sop.get("code")}


class BulkPublishPayload(BaseModel):
    employee_id: str
    ids: List[str]


@router.post("/drafts/bulk-publish")
async def bulk_publish(payload: BulkPublishPayload):
    """Approve & publish many drafts at once. Skips (rather than aborts) any
    SOP the caller can't manage or that's missing a title / steps; returns a
    per-id result so the UI can report 'published X, skipped Y'."""
    user, rank = await _manager_or_403(payload.employee_id)
    now = datetime.now(timezone.utc).isoformat()
    results: list = []
    for sid in payload.ids:
        try:
            sop = await db.sops.find_one(
                {"$or": [{"id": sid}, {"code": sid}, {"sop_code": sid}]}, {"_id": 0})
            if not sop:
                results.append({"id": sid, "ok": False, "reason": "not found"}); continue
            if rank < 3 and sop.get("created_by") != payload.employee_id:
                results.append({"id": sid, "ok": False, "reason": "not owner"}); continue
            if not (sop.get("title") or "").strip():
                results.append({"id": sid, "ok": False, "reason": "no title"}); continue
            if not _normalize_steps(sop.get("steps")):
                results.append({"id": sid, "ok": False, "reason": "no steps"}); continue
            set_fields = {"status": "approved", "updated_at": now,
                          "published_by": payload.employee_id, "published_at": now}
            if not sop.get("id"):
                set_fields["id"] = sop.get("code") or sop.get("sop_code")
            await db.sops.update_one(_doc_filter(sop), {"$set": set_fields})
            results.append({"id": sid, "ok": True})
        except Exception as e:
            results.append({"id": sid, "ok": False, "reason": str(e)})
    published = sum(1 for r in results if r["ok"])
    logger.info(f"[sop-kb] bulk-publish by {payload.employee_id}: {published}/{len(payload.ids)} published")
    return {"published": published, "skipped": len(results) - published, "results": results}


@router.post("/drafts/bulk-discard")
async def bulk_discard(payload: BulkPublishPayload):
    """Discard many SOPs at once. Skips (rather than aborts) any the caller
    can't manage; non-superadmins can only discard their own drafts (published
    SOPs require a SuperAdmin). Returns a per-id result."""
    user, rank = await _manager_or_403(payload.employee_id)
    results: list = []
    for sid in payload.ids:
        try:
            sop = await db.sops.find_one(
                {"$or": [{"id": sid}, {"code": sid}, {"sop_code": sid}]}, {"_id": 0})
            if not sop:
                results.append({"id": sid, "ok": False, "reason": "not found"}); continue
            if rank < 3 and sop.get("created_by") != payload.employee_id:
                results.append({"id": sid, "ok": False, "reason": "not owner"}); continue
            if rank < 3 and sop.get("status") in ("approved", "active"):
                results.append({"id": sid, "ok": False, "reason": "published"}); continue
            await db.sops.delete_one(_doc_filter(sop))
            results.append({"id": sid, "ok": True})
        except Exception as e:
            results.append({"id": sid, "ok": False, "reason": str(e)})
    discarded = sum(1 for r in results if r["ok"])
    logger.info(f"[sop-kb] bulk-discard by {payload.employee_id}: {discarded}/{len(payload.ids)} discarded")
    return {"discarded": discarded, "skipped": len(results) - discarded, "results": results}
