from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Union
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.permissions import verify_permission
from helpers.notifications import create_notification, create_bulk_notifications

router = APIRouter(prefix="/api", tags=["Forms"])

class Question(BaseModel):
    question_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    question_text: str
    question_type: str  # "text", "rating", "scoring", "multiple_choice", "sales_target", "expense_target", "gp_target"
    max_marks: float
    weightage: float
    question_category: Optional[str] = "quantitative"  # "quantitative" or "qualitative"
    product_category: Optional[str] = None
    custom_options: Optional[List[dict]] = None  # [{label: "Option A", marks: 10}, ...]  # "gold", "diamond", "precia", "uncut", "platinum", "silver", "scheme", "leads", "google_reviews"
    measurement_unit: Optional[str] = None  # "grams", "aed", "numbers"
    options: Optional[List[str]] = None  # for multiple_choice
    rating_scale: Optional[int] = None  # e.g., 5 for 1-5, 10 for 1-10
    is_mandatory: bool = True
    order_index: int = 0
    # Scoring configuration
    cap_percentage: Optional[float] = 120.0  # For sales targets (default 120%)
    optimal_min: Optional[float] = 90.0  # For expense targets (default 90%)
    optimal_max: Optional[float] = 100.0  # For expense targets (default 100%)
    overspend_max: Optional[float] = 150.0  # For expense targets (default 150%)
    overspend_marks_percentage: Optional[float] = 75.0  # Marks for overspend (default 75%)

class FormCreate(BaseModel):
    title: str
    description: str
    form_type: str  # "monthly", "quarterly", "annual"
    department: Optional[str] = None  # if department-specific
    quantitative_weightage: Optional[float] = 70.0  # % for quantitative questions
    qualitative_weightage: Optional[float] = 30.0  # % for qualitative questions
    questions: List[Question]
    quarter: Optional[str] = None  # Q1, Q2, Q3, Q4 for quarterly forms
    year: Optional[int] = None  # Year for quarterly forms
    route_id: Optional[str] = None  # pt.479 — review route template; None/"direct" = straight to HR

class Form(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: Optional[str] = None
    form_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    form_type: str
    department: Optional[str] = None
    quantitative_weightage: Optional[float] = 70.0
    qualitative_weightage: Optional[float] = 30.0
    created_by: str  # HR employee_id
    status: str = "draft"  # draft, pending_approval, approved, rejected, published, recalled, archived
    approval_status: Optional[str] = None  # pending, approved, rejected
    approved_by: Optional[str] = None  # COO employee_id
    approval_date: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    questions: List[Question]
    created_at: datetime = Field(default_factory=datetime.utcnow)
    published_at: Optional[datetime] = None
    recalled_at: Optional[datetime] = None
    recalled_by: Optional[str] = None
    quarter: Optional[str] = None  # Q1, Q2, Q3, Q4 for quarterly forms
    year: Optional[int] = None  # Year for quarterly forms
    review_route: Optional[Dict[str, Any]] = None  # pt.479 — {route_id, name, steps, summary}; None = legacy role chain
    # pt.482 — recall
    recalled_by_name: Optional[str] = None
    recall_reason: Optional[str] = None
    recall_mode: Optional[str] = None   # keep | reopen | reset
    recall_counts: Optional[Dict[str, Any]] = None
    republished_at: Optional[datetime] = None
    kept_submissions: Optional[int] = None
    total_submissions: Optional[int] = None

class FormUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    quantitative_weightage: Optional[float] = None
    qualitative_weightage: Optional[float] = None
    questions: Optional[List[Question]] = None

class FormApprovalRequest(BaseModel):
    action: str  # approve, reject
    reason: Optional[str] = None  # Required for rejection

class FormRecallRequest(BaseModel):
    reason: Optional[str] = None

# Form Assignment Models
class FormAssignmentCreate(BaseModel):
    form_id: str
    assigned_to: Union[List[str], str]  # List of employee_ids or "all"
    start_date: datetime
    end_date: datetime
    target_departments: Optional[List[str]] = None
    target_roles: Optional[List[str]] = None
    target_branches: Optional[List[str]] = None

class FormAssignment(BaseModel):
    id: Optional[str] = None
    assignment_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    form_id: str
    assigned_to: List[str]  # List of employee_ids
    start_date: datetime
    end_date: datetime
    status: str = "active"  # active, expired, completed
    assigned_by: str  # HR employee_id
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Target Models

@router.post("/forms", response_model=Form)
async def create_form(form_data: FormCreate, created_by: str):
    # Enforce RBAC permission
    await verify_permission(created_by, "forms", "add")
    
    form_dict = form_data.dict()
    route_id = form_dict.pop("route_id", None)
    form_dict["review_route"] = await _route_snapshot(route_id)  # pt.479 — every new form carries its route (direct to HR by default)
    form_dict["form_id"] = str(uuid.uuid4())
    form_dict["created_by"] = created_by
    form_dict["status"] = "draft"
    form_dict["created_at"] = datetime.utcnow()
    
    result = await db.forms.insert_one(form_dict)
    form_dict["id"] = str(result.inserted_id)
    form_dict.pop("_id", None)
    
    form_dict.pop("_id", None); return form_dict


async def _route_snapshot(route_id: Optional[str], steps: Optional[list] = None) -> Dict[str, Any]:
    """pt.479 — the route a form will follow, frozen onto the form (templates may change later)."""
    from routes.form_routes import route_summary
    if steps is not None:
        return {"route_id": route_id, "name": "Custom", "steps": steps, "summary": route_summary(steps), "set_at": datetime.utcnow().isoformat()}
    if route_id and route_id != "direct":
        tpl = await db.form_routes.find_one({"route_id": route_id, "is_active": {"$ne": False}}, {"_id": 0})
        if not tpl:
            raise HTTPException(status_code=404, detail="Review route not found")
        return {"route_id": route_id, "name": tpl["name"], "steps": tpl.get("steps") or [], "summary": route_summary(tpl.get("steps") or []), "set_at": datetime.utcnow().isoformat()}
    return {"route_id": None, "name": "Direct to HR", "steps": [], "summary": route_summary([]), "set_at": datetime.utcnow().isoformat()}


@router.put("/forms/{form_id}/route")
async def set_form_route(form_id: str, request: Request):
    """pt.479 — change a form's route any time (HR / SuperAdmin / Forms Management update). New submissions follow it."""
    from helpers.session_auth import require_actor_permission
    from routes.form_routes import _clean_steps, StepIn
    actor = await require_actor_permission(request, "hr_forms", "update")
    body = await request.json()
    steps = None
    if body.get("steps") is not None:
        steps = await _clean_steps([StepIn(**s) for s in body["steps"]])
    snap = await _route_snapshot(body.get("route_id"), steps)
    snap["set_by"] = actor["employee_id"]
    r = await db.forms.update_one({"form_id": form_id}, {"$set": {"review_route": snap}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Form not found")
    from routes.form_routes import PENDING_STATUSES
    pending = await db.responses.count_documents({"form_id": form_id, "status": {"$in": PENDING_STATUSES}})
    return {"ok": True, "review_route": snap, "pending_count": pending}


@router.post("/forms/{form_id}/route/apply-pending")
async def apply_route_to_pending(form_id: str, request: Request):
    """pt.481 — move submissions still waiting with managers/approvers onto the form's current route."""
    from helpers.session_auth import require_actor_permission
    from routes.form_routes import reroute_pending
    actor = await require_actor_permission(request, "hr_forms", "update")
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    return await reroute_pending(form, actor)


@router.get("/forms/active-progress")
async def active_forms_progress(request: Request):
    """pt.479 — home card "Form X: 12/83 filled". pt.509 — HR / SuperAdmin / the owner (007) see every open form; anyone else only forms
    routed THROUGH them (a review step resolves to them), counting only the staff whose route passes them. Direct-to-HR forms: HR / owner only."""
    from helpers.session_auth import current_actor
    from routes.form_routes import resolve_step
    eid = str(current_actor(request).get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    me = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1}) or {}
    see_all = me.get("role") in ("hr", "superadmin") or eid == "007"
    staff = me.get("role") in ("employee", "staff")
    now = datetime.utcnow()
    out = []
    async for a in db.form_assignments.find({"status": "active"}, {"_id": 0, "assignment_id": 1, "form_id": 1, "assigned_to": 1, "end_date": 1, "start_date": 1}).sort("created_at", -1):
        end = a.get("end_date")
        if isinstance(end, datetime) and end < now - timedelta(days=7):
            continue  # closed more than a week ago — off the home screen
        form = await db.forms.find_one({"form_id": a["form_id"], "status": "published"}, {"_id": 0, "form_id": 1, "title": 1, "review_route": 1})
        if not form:
            continue
        steps = (form.get("review_route") or {}).get("steps") or []
        if not see_all and not any(s.get("type") == "person" and s.get("employee_id") == eid or (s.get("type") not in ("person", "hr") and not staff) for s in steps):
            continue
        ids = a.get("assigned_to") if isinstance(a.get("assigned_to"), list) else []
        users = await db.users.find({"employee_id": {"$in": ids}, "is_test_account": {"$ne": True}, "is_test": {"$ne": True}, "is_active": {"$ne": False}}, {"_id": 0, "password_hash": 0}).to_list(5000)
        if not see_all:
            mine = []
            for u in users:
                for s in steps:
                    if eid in (await resolve_step(s, u))[0]:
                        mine.append(u)
                        break
            users = mine
            if not users:
                continue
        real = [u["employee_id"] for u in users]
        filled = len(set(await db.responses.distinct("employee_id", {"form_id": a["form_id"], "assignment_id": a["assignment_id"], "responder_role": "employee"})) & set(real))
        out.append({"form_id": form["form_id"], "title": form["title"], "assignment_id": a["assignment_id"], "total": len(real), "filled": filled, "scope": "all" if see_all else "mine",
                    "pct": round(100 * filled / len(real)) if real else 0, "end_date": end, "overdue": bool(isinstance(end, datetime) and end < now)})
    return out

@router.get("/forms", response_model=List[Form])
async def get_forms(status: Optional[str] = None, form_type: Optional[str] = None, year: Optional[int] = None, viewer_id: Optional[str] = None):
    query = {}
    if status:
        query["status"] = status
    if form_type:
        query["form_type"] = form_type
    if year:
        query["year"] = year
    
    forms = await db.forms.find(query).sort("created_at", -1).to_list(1000)

    # Branch scoping: a store director (or cluster/zonal director) only sees
    # forms relevant to their branch — forms they created, global forms (no
    # branch targeting) and forms whose active assignment targets their branch.
    # Forms explicitly targeted only at OTHER branches are hidden. Any other
    # role (HR/COO/admin/superadmin) is unaffected. No viewer_id => no scoping.
    if viewer_id:
        viewer = await db.users.find_one(
            {"employee_id": viewer_id},
            {"_id": 0, "role": 1, "is_admin": 1, "assigned_branches": 1, "branch_id": 1},
        )
        scoped_roles = {"director", "cluster_director", "zonal_director"}
        if viewer and viewer.get("role") in scoped_roles and not viewer.get("is_admin"):
            raw_branches = viewer.get("assigned_branches") or ([viewer.get("branch_id")] if viewer.get("branch_id") else [])
            my_branches = {str(b).strip().upper() for b in raw_branches if b}
            if my_branches:
                assigns = await db.form_assignments.find({}, {"_id": 0, "form_id": 1, "target_branches": 1}).to_list(5000)
                by_form: Dict[str, list] = {}
                for a in assigns:
                    by_form.setdefault(a.get("form_id"), []).append(
                        [str(b).strip().upper() for b in (a.get("target_branches") or [])]
                    )
                kept = []
                for form in forms:
                    fid = form.get("form_id", "")
                    if form.get("created_by") == viewer_id:
                        kept.append(form); continue
                    assignment_branches = by_form.get(fid)
                    if not assignment_branches:
                        kept.append(form); continue  # unassigned / global template
                    show = any((not tb) or (my_branches & set(tb)) for tb in assignment_branches)
                    if show:
                        kept.append(form)
                forms = kept

    result = []
    for form in forms:
        form["id"] = str(form["_id"])
        form.pop("_id")
        form_id = form.get("form_id", "")
        
        # Check for questions in the form document first
        questions_in_form = form.get("questions", [])
        
        # If no questions in form doc, check the separate questions collection
        if not questions_in_form and form_id:
            questions_from_collection = await db.questions.find({"form_id": form_id}).to_list(100)
            if questions_from_collection:
                # Clean up and add questions from collection
                for q in questions_from_collection:
                    if "_id" in q:
                        q.pop("_id")
                questions_in_form = questions_from_collection
        
        form["questions"] = questions_in_form
        form.setdefault("description", "")
        form.setdefault("form_type", "assessment")
        form.setdefault("created_by", "system")
        form.setdefault("status", "draft")
        form.pop("_id", None); result.append(form)
    return result

# Get forms pending COO approval (MUST be before /forms/{form_id})
@router.get("/forms/pending-approval")
async def get_forms_pending_approval(coo_id: str):
    """Get all forms pending COO approval"""
    # Verify user is COO
    user = await db.users.find_one({"employee_id": coo_id})
    if not user or user.get("role") != "coo":
        raise HTTPException(status_code=403, detail="Only COO can view pending approvals")
    
    forms = await db.forms.find({"status": "pending_approval"}).to_list(1000)
    for form in forms:
        form["id"] = str(form["_id"])
        form.pop("_id")
    return forms

@router.get("/forms/{form_id}", response_model=Form)
async def get_form(form_id: str):
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    form["id"] = str(form["_id"])
    form.pop("_id")
    # pt.482 — recall context for the editor / publish screens
    form["kept_submissions"] = await db.responses.count_documents({"form_id": form_id, "status": {"$ne": "returned"}})
    form["total_submissions"] = await db.responses.count_documents({"form_id": form_id})
    form.pop("_id", None); return form

@router.put("/forms/{form_id}")
async def update_form(form_id: str, update_data: FormUpdate, updated_by: Optional[str] = None):
    # Enforce RBAC permission if updated_by is provided
    if updated_by:
        await verify_permission(updated_by, "forms", "update")
    
    # Check if form exists and get its status
    existing_form = await db.forms.find_one({"form_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # pt.482 — with answers kept (published, or recalled in 'keep' mode) only the wording may change
    if existing_form.get("status") in ("published", "recalled"):
        from routes.form_recall import ensure_wording_only, kept_submissions
        kept = await kept_submissions(form_id)
        if kept > 0 and update_data.questions is not None:
            ensure_wording_only(existing_form.get("questions") or [], [q.dict() for q in update_data.questions], kept)
    
    update_dict = {k: v for k, v in update_data.dict().items() if v is not None}
    
    # Validate custom_choice options must total 100%
    if 'questions' in update_dict:
        for q in update_dict['questions']:
            if q.get('question_type') == 'custom_choice' and q.get('custom_options'):
                total = sum(float(opt.get('marks', 0)) for opt in q['custom_options'])
                if abs(total - 100) > 0.1:
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Question '{q.get('question_text', 'Unknown')}': Custom options must total 100% (currently {total:.1f}%)"
                    )
    
    result = await db.forms.update_one(
        {"form_id": form_id},
        {"$set": update_dict}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")
    
    updated = await db.forms.find_one({"form_id": form_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    updated.pop("_id", None); return updated

@router.delete("/forms/{form_id}")
async def delete_form(form_id: str, request: Request, deleted_by: Optional[str] = None):
    """pt.484 — HR / SuperAdmin / COO (007) may delete any form, even with submissions. Soft: the form and every related
    record are copied to `forms_trash` first, so a mistaken delete can be restored by support."""
    from helpers.session_auth import current_actor
    eid = str(current_actor(request).get("employee_id") or deleted_by or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    actor = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1, "name": 1})
    if not actor:
        raise HTTPException(status_code=403, detail="User not found")
    if not (actor.get("role") in ("hr", "superadmin", "coo", "chairman") or eid == "007"
            or await verify_permission(eid, "hr_forms", "delete") or await verify_permission(eid, "forms", "delete")):
        raise HTTPException(status_code=403, detail="Only HR, SuperAdmin or the COO can delete forms")
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    responses = await db.responses.find({"form_id": form_id}, {"_id": 0}).to_list(20000)
    response_ids = [r.get("response_id") for r in responses if r.get("response_id")]
    reviews = await db.reviews.find({"response_id": {"$in": response_ids}}, {"_id": 0}).to_list(50000) if response_ids else []
    assignments = await db.form_assignments.find({"form_id": form_id}, {"_id": 0}).to_list(500)
    questions = await db.questions.find({"form_id": form_id}, {"_id": 0}).to_list(2000)
    await db.forms_trash.insert_one({"trash_id": str(uuid.uuid4()), "form_id": form_id, "title": form.get("title"), "status_at_delete": form.get("status"),
                                     "deleted_by": eid, "deleted_by_name": actor.get("name"), "deleted_at": datetime.utcnow(),
                                     "counts": {"responses": len(responses), "reviews": len(reviews), "assignments": len(assignments)},
                                     "form": form, "responses": responses, "reviews": reviews, "assignments": assignments, "questions": questions})
    if response_ids:
        await db.reviews.delete_many({"response_id": {"$in": response_ids}})
    await db.responses.delete_many({"form_id": form_id})
    await db.form_assignments.delete_many({"form_id": form_id})
    await db.questions.delete_many({"form_id": form_id})
    await db.forms.delete_one({"form_id": form_id})
    return {"message": "Form and all related data deleted", "deleted_responses": len(responses), "deleted_assignments": len(assignments),
            "deleted_reviews": len(reviews), "trash": True}

@router.get("/forms/{form_id}/questions")
async def get_form_questions(form_id: str):
    """Get all questions for a specific form"""
    # First try to get from questions collection
    questions = await db.questions.find({"form_id": form_id}).to_list(100)
    
    # If no questions in separate collection, get from form document
    if not questions:
        form = await db.forms.find_one({"form_id": form_id})
        if form and form.get("questions"):
            questions = form.get("questions", [])
            # Ensure each question has a question_id
            for i, q in enumerate(questions):
                if not q.get("question_id"):
                    q["question_id"] = f"{form_id}_q{i}"
            return questions
    
    result = []
    for q in questions:
        if "_id" in q:
            q["id"] = str(q["_id"])
            q.pop("_id")
        result.append(q)
    return result

@router.get("/responses/employee/{employee_id}")
async def get_employee_responses(employee_id: str):
    """Get all responses submitted by an employee"""
    responses = await db.responses.find({"employee_id": employee_id}).to_list(100)
    result = []
    for r in responses:
        r["id"] = str(r["_id"])
        r.pop("_id")
        result.append(r)
    return result

@router.get("/forms/assigned/{employee_id}")
async def get_assigned_forms(employee_id: str):
    """Get all forms assigned to a specific employee that they need to fill"""
    current_time = datetime.utcnow()
    
    # Get user info
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Find all active assignments that include this employee
    assignments = await db.form_assignments.find({
        "status": "active"
    }).to_list(1000)
    
    assigned_forms = []
    
    for assignment in assignments:
        assigned_to = assignment.get("assigned_to", [])
        # pt.509 — only the people the form was published to (the targets were resolved into this list at publish time);
        # a director / manager who merely works at a targeted store or holds a targeted role is NOT asked to fill it
        if isinstance(assigned_to, list):
            is_assigned = employee_id in assigned_to or "all" in assigned_to
        else:
            is_assigned = assigned_to in ("all", employee_id)
        
        if not is_assigned:
            continue
        
        # Get form details
        form = await db.forms.find_one({"form_id": assignment["form_id"]})
        if not form:
            continue
        if form.get("status") != "published":   # pt.482 — recalled / archived forms are paused for staff
            continue
        
        # Check if user has already submitted a response
        existing_response = await db.responses.find_one({
            "form_id": assignment["form_id"],
            "assignment_id": assignment["assignment_id"],
            "employee_id": employee_id,
            "responder_role": "employee"
        })
        
        status = "pending"
        returned_comment = None
        if existing_response:
            status = existing_response.get("status", "completed")
            if status == "returned":  # pt.479 — sent back by a reviewer: the employee must update and resubmit
                returned_comment = existing_response.get("returned_comment")
        
        assigned_forms.append({
            "form_id": form["form_id"],
            "assignment_id": assignment["assignment_id"],
            "title": form.get("title", "Assessment Form"),
            "form_title": form.get("title", "Assessment Form"),
            "description": form.get("description", ""),
            "period": f"{assignment.get('start_date', '').strftime('%b %Y') if assignment.get('start_date') else 'Current'}",
            "start_date": assignment.get("start_date"),
            "end_date": assignment.get("end_date"),
            "due_date": assignment.get("end_date"),
            "status": status,
            "returned_comment": returned_comment,
            "route_summary": (form.get("review_route") or {}).get("summary"),
            "response_id": str(existing_response["_id"]) if existing_response else None
        })
    
    return assigned_forms

@router.post("/forms/{form_id}/publish")
async def publish_form(form_id: str, assignment_data: FormAssignmentCreate, assigned_by: str):
    # Check if form exists
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Check if form is approved by COO (only approved forms can be published)
    if form.get("status") != "approved":
        if form.get("status") == "draft":
            raise HTTPException(status_code=400, detail="Form must be approved by COO before publishing. Please submit for approval first.")
        elif form.get("status") == "pending_approval":
            raise HTTPException(status_code=400, detail="Form is pending COO approval. Please wait for approval.")
        elif form.get("status") == "rejected":
            raise HTTPException(status_code=400, detail="Form was rejected by COO. Please edit and resubmit.")
        elif form.get("status") == "recalled":
            raise HTTPException(status_code=400, detail="Form was recalled. Please resubmit for approval.")
        elif form.get("status") == "published":
            raise HTTPException(status_code=400, detail="Form is already published")
        else:
            raise HTTPException(status_code=400, detail=f"Form cannot be published. Current status: {form.get('status')}")
    
    # Update form status to published
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {"status": "published", "published_at": datetime.utcnow()}}
    )
    
    # Get employee list
    if assignment_data.assigned_to == "all":
        users = await db.users.find({"role": "employee", "is_active": {"$ne": False}}).to_list(1000)
        employee_ids = [u["employee_id"] for u in users]
    else:
        employee_ids = assignment_data.assigned_to if isinstance(assignment_data.assigned_to, list) else [assignment_data.assigned_to]
    
    # pt.482 — republish after a 'keep' / 'reopen' recall: the earlier assignment (with its answers) is reused, not duplicated
    prev = await db.form_assignments.find_one({"form_id": form_id, "status": "active"}, {"_id": 0}, sort=[("created_at", -1)])
    prev_has_answers = bool(prev) and await db.responses.count_documents({"form_id": form_id, "assignment_id": prev["assignment_id"]}) > 0
    if prev_has_answers:
        merged_ids = list(dict.fromkeys([str(i) for i in (prev.get("assigned_to") if isinstance(prev.get("assigned_to"), list) else [])] + [str(i) for i in employee_ids]))
        await db.form_assignments.update_one({"assignment_id": prev["assignment_id"]}, {"$set": {
            "assigned_to": merged_ids, "target_departments": assignment_data.target_departments or prev.get("target_departments") or [],
            "target_roles": assignment_data.target_roles or prev.get("target_roles") or [], "target_branches": assignment_data.target_branches or prev.get("target_branches") or [],
            "start_date": assignment_data.start_date, "end_date": assignment_data.end_date, "republished_at": datetime.utcnow(), "republished_by": assigned_by}})
        assignment_dict = {**prev, "assigned_to": merged_ids, "start_date": assignment_data.start_date, "end_date": assignment_data.end_date}
        # keep-mode: those whose answers stand are not asked again; reopen-mode: everyone (their forms are 'returned')
        done = set(await db.responses.distinct("employee_id", {"form_id": form_id, "assignment_id": prev["assignment_id"], "status": {"$ne": "returned"}}))
        notify_ids = [i for i in merged_ids if i not in done]
        mode = form.get("recall_mode")
        form_title = form.get("title", "Assessment Form")
        await create_bulk_notifications(
            employee_ids=notify_ids,
            title="Assessment republished",
            message=(f"'{form_title}' has been republished. Please update your answers and resubmit before the deadline." if mode == "reopen"
                     else f"'{form_title}' has been republished. Please complete it before the deadline."),
            notification_type="form_published", reference_type="form", reference_id=form_id)
        from helpers.form_whatsapp import kick_publish_whatsapp
        kick_publish_whatsapp(form_id, prev["assignment_id"], notify_ids, "republished")
        await db.forms.update_one({"form_id": form_id}, {"$set": {"republished_at": datetime.utcnow(), "republish_notified": len(notify_ids)}})
        assignment_dict.pop("_id", None)
        return FormAssignment(**assignment_dict)
    
    # Create assignment
    assignment_dict = {
        "assignment_id": str(uuid.uuid4()),
        "form_id": form_id,
        "assigned_to": employee_ids,
        "target_departments": assignment_data.target_departments or [],
        "target_roles": assignment_data.target_roles or [],
        "target_branches": assignment_data.target_branches or [],
        "start_date": assignment_data.start_date,
        "end_date": assignment_data.end_date,
        "status": "active",
        "assigned_by": assigned_by,
        "created_at": datetime.utcnow()
    }
    
    result = await db.form_assignments.insert_one(assignment_dict)
    assignment_dict["id"] = str(result.inserted_id)
    assignment_dict.pop("_id", None)
    
    # Send notifications to all assigned employees
    form_title = form.get("title", "Assessment Form")
    await create_bulk_notifications(
        employee_ids=employee_ids,
        title="New Assessment Published",
        message=f"A new assessment form '{form_title}' has been published. Please complete it before the deadline.",
        notification_type="form_published",
        reference_type="form",
        reference_id=form_id
    )
    # pt.477 — and a WhatsApp telling each person where the form is (background; test accounts skipped)
    from helpers.form_whatsapp import kick_publish_whatsapp
    kick_publish_whatsapp(form_id, assignment_dict["assignment_id"], employee_ids)
    
    return FormAssignment(**assignment_dict)


@router.post("/forms/{form_id}/whatsapp-nudge")
async def whatsapp_nudge(form_id: str, request: Request, only_pending: bool = True):
    """pt.477 — HR re-sends the 'your form is waiting' WhatsApp to the assignees (default: only those who have not filled it)."""
    from helpers.session_auth import require_actor_permission
    from helpers.form_whatsapp import whatsapp_form_assignees
    await require_actor_permission(request, "hr_forms", "update")
    assignment = await db.form_assignments.find_one({"form_id": form_id, "status": "active"}, {"_id": 0}, sort=[("created_at", -1)])
    if not assignment:
        raise HTTPException(status_code=404, detail="No active assignment for this form")
    ids = assignment.get("assigned_to") if isinstance(assignment.get("assigned_to"), list) else []
    tally = await whatsapp_form_assignees(form_id, assignment["assignment_id"], ids, "nudge", only_pending=only_pending)
    return {"ok": True, **tally}


@router.get("/forms/{form_id}/progress")
async def form_progress(form_id: str, request: Request):
    """pt.478 — fill progress board: per store how many assignees have submitted, who is still pending."""
    from helpers.session_auth import require_actor_permission
    await require_actor_permission(request, "hr_forms", "view")
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0, "form_id": 1, "title": 1, "status": 1})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    assignment = await db.form_assignments.find_one({"form_id": form_id, "status": "active"}, {"_id": 0}, sort=[("created_at", -1)])
    if not assignment:
        return {"form": form, "assignment": None, "total": 0, "filled": 0, "pending": 0, "by_branch": []}
    ids = assignment.get("assigned_to") if isinstance(assignment.get("assigned_to"), list) else []
    users = await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1, "is_test": 1, "is_test_account": 1, "is_active": 1}).to_list(5000)
    users = [u for u in users if not (u.get("is_test") or u.get("is_test_account")) and u.get("is_active") is not False]
    done = set(await db.responses.distinct("employee_id", {"form_id": form_id, "assignment_id": assignment["assignment_id"], "responder_role": "employee"}))
    by: Dict[str, Dict[str, Any]] = {}
    for u in users:
        b = (u.get("branch_id") or u.get("branch") or "UNASSIGNED").upper()
        row = by.setdefault(b, {"branch": b, "total": 0, "filled": 0, "pending": []})
        row["total"] += 1
        if u["employee_id"] in done:
            row["filled"] += 1
        else:
            row["pending"].append({"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"]})
    rows = sorted(by.values(), key=lambda r: (-(r["total"] - r["filled"]), r["branch"]))
    for r in rows:
        r["pending"].sort(key=lambda p: p["name"])
        r["pct"] = round(100 * r["filled"] / r["total"]) if r["total"] else 0
    total = len(users)
    filled = sum(r["filled"] for r in rows)
    end = assignment.get("end_date")
    return {"form": form, "assignment": {"assignment_id": assignment["assignment_id"], "start_date": assignment.get("start_date"), "end_date": end},
            "total": total, "filled": filled, "pending": total - filled, "pct": round(100 * filled / total) if total else 0,
            "by_branch": rows, "whatsapp_published": assignment.get("whatsapp_published"), "whatsapp_nudge": assignment.get("whatsapp_nudge"),
            "whatsapp_reminder": assignment.get("whatsapp_reminder"), "as_of": datetime.utcnow().isoformat()}

@router.get("/forms/{form_id}/assignments")
async def get_form_assignments(form_id: str):
    assignments = await db.form_assignments.find({"form_id": form_id}).to_list(1000)
    for assignment in assignments:
        assignment["id"] = str(assignment["_id"])
        assignment.pop("_id")
    return [FormAssignment(**assignment) for assignment in assignments]

# Form Submission for Approval (HR submits form for COO approval)
@router.post("/forms/{form_id}/submit-for-approval")
async def submit_form_for_approval(form_id: str, submitted_by: str):
    """HR submits a draft form for COO approval"""
    # Verify user is HR
    user = await db.users.find_one({"employee_id": submitted_by})
    if not user or user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can submit forms for approval")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") not in ["draft", "rejected"]:
        raise HTTPException(status_code=400, detail="Only draft or rejected forms can be submitted for approval")
    
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {
            "status": "pending_approval",
            "approval_status": "pending",
            "rejection_reason": None
        }}
    )
    
    # Notify COO about new form pending approval
    form_title = form.get("title", "Assessment Form")
    await create_notification(
        recipient_role="coo",
        title="Form Pending Approval",
        message=f"A new form '{form_title}' is pending your approval.",
        notification_type="form_pending_approval",
        reference_type="form",
        reference_id=form_id
    )
    
    return {"message": "Form submitted for approval", "status": "pending_approval"}

# COO Approves or Rejects Form
@router.post("/forms/{form_id}/approval")
async def approve_or_reject_form(form_id: str, coo_id: str, request: FormApprovalRequest):
    """COO (or Chairman / SuperAdmin / 007) approves or rejects a form"""
    user = await db.users.find_one({"employee_id": coo_id})
    if not user or not (user.get("role") in ("coo", "chairman", "superadmin") or coo_id == "007"):
        raise HTTPException(status_code=403, detail="Only COO can approve/reject forms")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") != "pending_approval":
        raise HTTPException(status_code=400, detail="Form is not pending approval")
    
    form_title = form.get("title", "Assessment Form")
    created_by = form.get("created_by", "")
    
    if request.action == "approve":
        await db.forms.update_one(
            {"form_id": form_id},
            {"$set": {
                "status": "approved",
                "approval_status": "approved",
                "approved_by": coo_id,
                "approval_date": datetime.utcnow(),
                "rejection_reason": None
            }}
        )
        # Notify HR that form was approved
        if created_by:
            await create_notification(
                recipient_employee_id=created_by,
                title="Form Approved",
                message=f"Your form '{form_title}' has been approved by COO. You can now publish it to employees.",
                notification_type="form_approved",
                reference_type="form",
                reference_id=form_id
            )
        return {"message": "Form approved successfully", "status": "approved"}
    
    elif request.action == "reject":
        if not request.reason:
            raise HTTPException(status_code=400, detail="Rejection reason is required")
        
        await db.forms.update_one(
            {"form_id": form_id},
            {"$set": {
                "status": "rejected",
                "approval_status": "rejected",
                "approved_by": coo_id,
                "approval_date": datetime.utcnow(),
                "rejection_reason": request.reason
            }}
        )
        # Notify HR that form was rejected
        if created_by:
            await create_notification(
                recipient_employee_id=created_by,
                title="Form Rejected",
                message=f"Your form '{form_title}' was rejected. Reason: {request.reason}",
                notification_type="form_rejected",
                reference_type="form",
                reference_id=form_id
            )
        return {"message": "Form rejected", "status": "rejected", "reason": request.reason}
    
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Use 'approve' or 'reject'")

# COO Recalls a Published Form — pt.482: moved to routes/form_recall.py (keep / reopen / reset modes, HR + SuperAdmin + COO)

# Resubmit recalled form for approval
@router.post("/forms/{form_id}/resubmit")
async def resubmit_form(form_id: str, submitted_by: str):
    """HR / SuperAdmin / 007 resubmits a recalled or rejected form for COO approval"""
    user = await db.users.find_one({"employee_id": submitted_by})
    if not user or not (user.get("role") in ("hr", "superadmin") or submitted_by == "007"):
        raise HTTPException(status_code=403, detail="Only HR can resubmit forms")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") not in ["recalled", "rejected"]:
        raise HTTPException(status_code=400, detail="Only recalled or rejected forms can be resubmitted")
    
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {
            "status": "pending_approval",
            "approval_status": "pending",
            "recalled_at": None,
            "recalled_by": None,
            "rejection_reason": None
        }}
    )
    
    return {"message": "Form resubmitted for approval", "status": "pending_approval"}




# ========== Publishing Templates ==========

class PublishingTemplateCreate(BaseModel):
    name: str
    department: str
    roles: Optional[List[str]] = []
    branches: Optional[List[str]] = []

@router.post("/publishing-templates")
async def create_publishing_template(template: PublishingTemplateCreate, created_by: str):
    """Save an audience configuration as a reusable template"""
    doc = {
        "template_id": str(uuid.uuid4()),
        "name": template.name,
        "department": template.department,
        "roles": template.roles or [],
        "branches": template.branches or [],
        "created_by": created_by,
        "created_at": datetime.utcnow(),
    }
    await db.publishing_templates.insert_one(doc)
    doc.pop("_id", None)
    return doc

@router.get("/publishing-templates")
async def list_publishing_templates():
    """List all publishing templates"""
    templates = await db.publishing_templates.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return templates

@router.delete("/publishing-templates/{template_id}")
async def delete_publishing_template(template_id: str):
    """Delete a publishing template"""
    result = await db.publishing_templates.delete_one({"template_id": template_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"message": "Template deleted"}
