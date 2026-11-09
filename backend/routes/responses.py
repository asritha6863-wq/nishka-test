from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.scoring import calculate_advanced_score, calculate_weighted_final_score
from helpers.notifications import create_notification
from helpers.permissions import verify_permission

router = APIRouter(prefix="/api", tags=["Responses"])

class ScoreResult(BaseModel):
    question_id: str
    question_text: str
    target_value: float
    achieved_value: float
    achievement_percentage: float
    capped_percentage: float
    weightage: float
    score: float
    max_possible_score: float

# Response Models
class Answer(BaseModel):
    question_id: str
    answer: Any  # Can be string, number, or selected option
    target_value: Optional[float] = None  # For target-based questions
    achieved_value: Optional[float] = None  # Employee's achievement
    achievement_percentage: Optional[float] = None  # Auto-calculated
    calculated_marks: Optional[float] = None  # Auto-calculated based on percentage

class ResponseCreate(BaseModel):
    form_id: str
    assignment_id: str
    employee_id: str  # Person being assessed
    answers: List[Answer]

class Response(BaseModel):
    id: Optional[str] = None
    response_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    form_id: str
    assignment_id: str
    employee_id: str  # Person being assessed
    responder_id: str  # Person filling the form
    responder_role: str  # employee, manager, director, hod, coo, chairman
    answers: List[Answer]
    status: str = "draft"  # draft, submitted
    submitted_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Sales Achievement Models (ERP Integration)

@router.get("/responses/my-forms")
async def get_my_forms(employee_id: str, role: str):
    """Get forms assigned to user based on their role"""
    current_time = datetime.utcnow()
    
    # For ALL roles, get forms directly assigned to this employee
    assignments = await db.form_assignments.find({
        "assigned_to": employee_id,
        "status": "active",
        "$or": [
            {"start_date": {"$lte": current_time}, "end_date": {"$gte": current_time}},
            {"start_date": None},
            {"end_date": None}
        ]
    }).to_list(1000)
    
    # Get form details and response status - BATCH FETCH to avoid N+1
    result = []
    if assignments:
        # Extract all unique form IDs
        form_ids = list(set(a["form_id"] for a in assignments))
        
        # Batch fetch all forms
        forms = await db.forms.find({"form_id": {"$in": form_ids}}).to_list(1000)
        forms_dict = {f["form_id"]: f for f in forms}
        
        for assignment in assignments:
            assignment["id"] = str(assignment["_id"])
            assignment.pop("_id")
            
            form = forms_dict.get(assignment["form_id"])
            if form:
                form["id"] = str(form["_id"])
                form.pop("_id")
                
                # Check if user has already responded for their role
                response = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "employee_id": employee_id
                })
                
                result.append({
                    "form": form,
                    "assignment": assignment,
                    "has_responded": response is not None and response.get("status") != "returned",  # pt.479 — returned forms are refilled
                    "response_status": response.get("status") if response else None,
                    "returned_comment": response.get("returned_comment") if response else None,
                    "route_summary": (form.get("review_route") or {}).get("summary"),
                    "response_id": response.get("response_id") if response else None,
                    "submitted_at": str(response.get("submitted_at")) if response and response.get("submitted_at") else None
                })
    
    return result

@router.post("/responses/submit")
async def submit_response(response_data: ResponseCreate, responder_id: str, responder_role: str):
    # Validate responder role to avoid invalid workflow states
    allowed_roles = {"employee", "staff", "manager", "director", "cluster_director", "zonal_director", "hod", "coo", "chairman", "hr"}
    if responder_role not in allowed_roles:
        raise HTTPException(status_code=400, detail="Invalid responder_role")
    # Check if already submitted
    existing = await db.responses.find_one({
        "form_id": response_data.form_id,
        "assignment_id": response_data.assignment_id,
        "employee_id": response_data.employee_id,
        "responder_role": responder_role
    })
    
    if existing and existing.get("status") == "submitted":
        raise HTTPException(status_code=400, detail=f"{responder_role.title()} has already submitted response for this form")
    
    response_dict = response_data.dict()
    response_dict["response_id"] = str(uuid.uuid4())
    response_dict["responder_id"] = responder_id
    response_dict["responder_role"] = responder_role
    response_dict["status"] = "submitted"
    response_dict["submitted_at"] = datetime.utcnow()
    response_dict["created_at"] = datetime.utcnow()
    
    if existing:
        # Update existing draft
        await db.responses.update_one(
            {"_id": existing["_id"]},
            {"$set": response_dict}
        )
        response_dict["id"] = str(existing["_id"])
    else:
        result = await db.responses.insert_one(response_dict)
        response_dict["id"] = str(result.inserted_id)
        response_dict.pop("_id", None)
    
    return Response(**response_dict)

@router.post("/responses")
async def create_response(response_data: dict):
    """Create a new assessment response from employee"""
    # Determine initial status based on employee's role
    employee = await db.users.find_one({"employee_id": response_data.get("employee_id")})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Resolve reviewer chain from branch management
    mgr = await _resolve_branch_manager(employee)
    director = await _resolve_branch_director(employee)
    
    reviewer_1_id = mgr["employee_id"] if mgr else None
    reviewer_2_id = director["employee_id"] if director else None
    reviewer_3_id = employee.get("reviewer_3") or None

    response_dict = {
        "response_id": str(uuid.uuid4()),
        "form_id": response_data.get("form_id"),
        "assignment_id": response_data.get("assignment_id"),
        "employee_id": response_data.get("employee_id"),
        "employee_name": employee.get("name", ""),
        "responder_role": "employee",
        "answers": response_data.get("answers", []),
        "comments": response_data.get("comments", ""),
        "total_score": response_data.get("total_score", 0),
        "status": response_data.get("status", "pending_manager_review"),
        # Copy reviewer chain resolved from branch management
        "reviewer_1": reviewer_1_id,
        "reviewer_2": reviewer_2_id,
        "reviewer_3": reviewer_3_id,
        "submitted_at": datetime.utcnow(),
        "created_at": datetime.utcnow()
    }
    
    # Check if already exists
    existing = await db.responses.find_one({
        "form_id": response_dict["form_id"],
        "assignment_id": response_dict["assignment_id"],
        "employee_id": response_dict["employee_id"],
        "responder_role": "employee"
    })

    # pt.479 — forms with a review route follow it instead of the legacy role chain
    form_doc = await db.forms.find_one({"form_id": response_dict["form_id"]}, {"_id": 0})
    if form_doc and form_doc.get("review_route") is not None:
        from routes.form_routes import start_route
        if existing and existing.get("response_id"):
            response_dict["response_id"] = existing["response_id"]
            response_dict["route_history"] = existing.get("route_history") or []   # pt.481 — keep the audit trail across re-fills
        response_dict.update(await start_route(response_dict, form_doc, employee))
    
    if existing:
        # Update existing — keep the same response_id (returned forms are re-filled in place)
        response_dict["response_id"] = existing.get("response_id") or response_dict["response_id"]
        response_dict["created_at"] = existing.get("created_at") or response_dict["created_at"]
        await db.responses.update_one(
            {"_id": existing["_id"]},
            {"$set": response_dict}
        )
        response_dict["id"] = str(existing["_id"])
    else:
        result = await db.responses.insert_one(response_dict)
        response_dict["id"] = str(result.inserted_id)
    
    response_dict.pop("_id", None)
    return response_dict

@router.get("/responses/{response_id}")
async def get_response(response_id: str):
    """Get a specific response by ID"""
    # Try to find by response_id field first
    response = await db.responses.find_one({"response_id": response_id})
    
    # If not found, try by _id
    if not response:
        try:
            from bson import ObjectId
            response = await db.responses.find_one({"_id": ObjectId(response_id)})
        except Exception:
            pass
    
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")
    
    response["id"] = str(response["_id"])
    response.pop("_id")
    return response

@router.post("/responses/fix-reviewers/{employee_id}")
async def fix_response_reviewers(employee_id: str):
    """Fix reviewer fields for existing responses (utility endpoint) - uses branch management resolution"""
    employee = await db.users.find_one({"employee_id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    mgr = await _resolve_branch_manager(employee)
    director = await _resolve_branch_director(employee)
    
    reviewer_1 = mgr["employee_id"] if mgr else None
    reviewer_2 = director["employee_id"] if director else None
    reviewer_3 = employee.get("reviewer_3")
    
    result = await db.responses.update_many(
        {"employee_id": employee_id},
        {"$set": {
            "reviewer_1": reviewer_1,
            "reviewer_2": reviewer_2,
            "reviewer_3": reviewer_3
        }}
    )
    
    return {"message": f"Updated {result.modified_count} responses", "reviewer_1": reviewer_1, "reviewer_2": reviewer_2, "reviewer_3": reviewer_3}

@router.post("/responses/{response_id}/review")
async def submit_review(response_id: str, review_data: dict):
    """Submit a review for an assessment response - updates status for next reviewer"""
    # Find the original response
    response = await db.responses.find_one({"response_id": response_id})
    if not response:
        try:
            from bson import ObjectId
            response = await db.responses.find_one({"_id": ObjectId(response_id)})
        except Exception:
            pass
    
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")
    
    # Store reviewer's review data
    reviewer_user = await db.users.find_one({"employee_id": review_data.get("reviewer_id")}, {"_id": 0, "name": 1})
    review_record = {
        "review_id": str(uuid.uuid4()),
        "response_id": response_id,
        "reviewer_id": review_data.get("reviewer_id"),
        "reviewer_name": reviewer_user.get("name", "") if reviewer_user else "",
        "reviewer_role": review_data.get("reviewer_role"),
        "reviewer_answers": review_data.get("reviewer_answers", []),
        "reviewer_comments": review_data.get("reviewer_comments", ""),
        "reviewer_total_score": review_data.get("reviewer_total_score", 0),
        "reviewed_at": datetime.utcnow()
    }
    
    # Save review to reviews collection
    await db.reviews.insert_one(review_record)
    
    # Calculate next status based on workflow (backend determines, not frontend)
    assessed_user = await db.users.find_one({"employee_id": response.get("employee_id")})
    reviewer_role = _normalize_role(review_data.get("reviewer_role", "").lower())
    
    # Determine next status based on assessed user's role and current reviewer's role
    assessed_role = _normalize_role(assessed_user.get("role", "employee")) if assessed_user else "employee"
    
    # Check custom reviewers first
    reviewer_1 = assessed_user.get("reviewer_1") if assessed_user else None
    reviewer_2 = assessed_user.get("reviewer_2") if assessed_user else None
    reviewer_3 = assessed_user.get("reviewer_3") if assessed_user else None
    
    current_reviewer_id = review_data.get("reviewer_id")
    
    if response.get("route"):
        # pt.479 — routed form: the scored review is the LAST step → approved
        from routes.form_routes import complete_final_step
        if response.get("status") != "in_route" or current_reviewer_id not in (response.get("pending_reviewer_ids") or []):
            raise HTTPException(status_code=403, detail="This form is not waiting for your review")
        route_fields = await complete_final_step(response, current_reviewer_id)
        next_status = "approved"
    elif reviewer_1 or reviewer_2 or reviewer_3:
        # Custom reviewer workflow
        if current_reviewer_id == reviewer_1 and reviewer_2:
            next_status = "pending_director_review"  # Go to reviewer_2
        elif current_reviewer_id == reviewer_2 and reviewer_3:
            next_status = "pending_coo_review"  # Go to reviewer_3
        else:
            next_status = "approved"  # Final reviewer done
    else:
        # Default role-based workflow
        if assessed_role == "employee":
            # Employee: manager -> director -> DONE
            if reviewer_role == "manager":
                next_status = "pending_director_review"
            else:
                next_status = "approved"
        elif assessed_role == "manager":
            # Manager: director -> coo -> DONE
            if reviewer_role == "director":
                next_status = "pending_coo_review"
            else:
                next_status = "approved"
        elif assessed_role in ["director", "hod", "hr"]:
            # Director/HOD/HR: coo -> chairman -> DONE
            if reviewer_role == "coo":
                next_status = "pending_chairman_review"
            else:
                next_status = "approved"
        elif assessed_role == "coo":
            # COO: chairman -> DONE
            next_status = "approved"
        else:
            next_status = "approved"
    
    update_data = {
        "status": next_status,
        "last_reviewed_by": review_data.get("reviewer_id"),
        "last_reviewed_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    if response.get("route"):
        update_data.update(route_fields)
    
    # If final approval, calculate weighted final score
    if next_status == "approved":
        update_data["approved_at"] = datetime.utcnow()
        update_data["approved_by"] = review_data.get("reviewer_id")
        
        # Get all reviews for this response
        all_reviews = await db.reviews.find({"response_id": response_id}).to_list(10)
        
        # Get employee role
        employee = await db.users.find_one({"employee_id": response.get("employee_id")})
        employee_role = _normalize_role(employee.get("role", "employee")) if employee else "employee"
        
        # Extract scores
        self_score = response.get("total_score", 0)
        reviewer_1_score = None
        reviewer_2_score = None
        
        for rev in all_reviews:
            if rev.get("reviewer_role") == "manager":
                reviewer_1_score = rev.get("reviewer_total_score")
            elif rev.get("reviewer_role") == "director":
                if employee_role == "employee":
                    reviewer_2_score = rev.get("reviewer_total_score")
                else:
                    reviewer_1_score = rev.get("reviewer_total_score")
            elif rev.get("reviewer_role") == "coo":
                if employee_role in ["manager", "director"]:
                    reviewer_2_score = rev.get("reviewer_total_score")
                else:
                    reviewer_1_score = rev.get("reviewer_total_score")
            elif rev.get("reviewer_role") == "chairman":
                reviewer_2_score = rev.get("reviewer_total_score")
        
        # Calculate weighted final score
        final_score = await calculate_weighted_final_score(
            self_score=self_score,
            reviewer_1_score=reviewer_1_score,
            reviewer_2_score=reviewer_2_score,
            employee_role=employee_role
        )
        
        update_data["final_score"] = final_score
        update_data["score_breakdown"] = {
            "self_score": self_score,
            "reviewer_1_score": reviewer_1_score,
            "reviewer_2_score": reviewer_2_score,
            "calculation_method": "weighted_average"
        }
    
    await db.responses.update_one(
        {"_id": response["_id"]},
        {"$set": update_data}
    )
    
    return {"message": "Review submitted successfully", "next_status": next_status}


@router.get("/responses/{response_id}/reviews")
async def get_response_reviews(response_id: str):
    """Get all reviews for a response, enriched with reviewer names"""
    reviews = await db.reviews.find({"response_id": response_id}).to_list(20)
    result = []
    for r in reviews:
        r["id"] = str(r["_id"])
        r.pop("_id")
        # Enrich with reviewer name if not already present
        if not r.get("reviewer_name") and r.get("reviewer_id"):
            reviewer_user = await db.users.find_one({"employee_id": r["reviewer_id"]}, {"_id": 0, "name": 1})
            r["reviewer_name"] = reviewer_user.get("name", r["reviewer_id"]) if reviewer_user else r["reviewer_id"]
        result.append(r)
    return result



# ============ Assessment Routing Helpers ============


async def _resolve_branch_manager(user: dict) -> Optional[dict]:
    """Resolve the manager for an employee by checking:
    1. user.reviewer_1
    2. user.manager_id
    3. branch.manager_id (branch management assignee 1)
    4. Any user with role 'manager' in the same branch
    """
    # 1. Custom reviewer_1
    reviewer_1 = user.get("reviewer_1")
    if reviewer_1:
        rev = await db.users.find_one({"employee_id": reviewer_1}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if rev:
            return rev
    
    # 2. Direct manager_id on user
    mgr_id = user.get("manager_id")
    if mgr_id:
        mgr = await db.users.find_one({"employee_id": mgr_id}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if mgr:
            return mgr
    
    # 3. Branch management - branch's manager_id
    branch_id = user.get("branch_id")
    if branch_id:
        branch = await db.branches.find_one({"branch_id": branch_id})
        if branch and branch.get("manager_id"):
            mgr = await db.users.find_one({"employee_id": branch["manager_id"]}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
            if mgr:
                return mgr
        
        # 4. Fallback: find any user with role 'manager' in the same branch
        mgr = await db.users.find_one(
            {"branch_id": branch_id, "role": "manager", "employee_id": {"$ne": user.get("employee_id")}},
            {"_id": 0, "name": 1, "role": 1, "employee_id": 1}
        )
        if mgr:
            return mgr
    
    return None


async def _resolve_branch_director(user: dict) -> Optional[dict]:
    """Resolve the director for an employee by checking:
    1. user.reviewer_2
    2. user.director_id
    3. branch.director_id (branch management assignee 2)
    4. Any user with role 'director' in the same branch
    """
    # 1. Custom reviewer_2
    reviewer_2 = user.get("reviewer_2")
    if reviewer_2:
        rev = await db.users.find_one({"employee_id": reviewer_2}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if rev:
            return rev
    
    # 2. Direct director_id on user
    dir_id = user.get("director_id")
    if dir_id:
        director = await db.users.find_one({"employee_id": dir_id}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if director:
            return director
    
    # 3. Branch management - branch's director_id
    branch_id = user.get("branch_id")
    if branch_id:
        branch = await db.branches.find_one({"branch_id": branch_id})
        if branch and branch.get("director_id"):
            director = await db.users.find_one({"employee_id": branch["director_id"]}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
            if director:
                return director
        
        # 4. Fallback: find any user with role 'director' in the same branch
        director = await db.users.find_one(
            {"branch_id": branch_id, "role": "director", "employee_id": {"$ne": user.get("employee_id")}},
            {"_id": 0, "name": 1, "role": 1, "employee_id": 1}
        )
        if director:
            return director
    
    return None


def _normalize_role(role: str) -> str:
    """Normalize role - treat 'staff' the same as 'employee', cluster/zonal director as 'director'"""
    if role in ("staff", "employee"):
        return "employee"
    if role in ("cluster_director", "zonal_director"):
        return "director"
    return role


@router.get("/next-approver/{employee_id}")
async def get_next_approver(employee_id: str):
    """Get the next approver name and designation for an employee"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        return {"name": "Unknown", "role": "unknown", "employee_id": ""}
    
    role = _normalize_role(user.get("role", ""))
    
    if role == "employee":
        # Employee/Staff -> Manager (resolve from branch management)
        mgr = await _resolve_branch_manager(user)
        if mgr:
            return {"name": mgr["name"], "role": mgr.get("role", "Manager").title(), "employee_id": mgr["employee_id"]}
        return {"name": "Manager", "role": "Manager", "employee_id": ""}
    
    elif role == "manager":
        # Manager -> Director (resolve from branch management)
        director = await _resolve_branch_director(user)
        if director:
            return {"name": director["name"], "role": "Director", "employee_id": director["employee_id"]}
        return {"name": "Director", "role": "Director", "employee_id": ""}
    
    elif role == "director":
        # Director -> COO
        coo = await db.users.find_one({"role": "coo"}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if coo:
            return {"name": coo["name"], "role": "COO", "employee_id": coo["employee_id"]}
        return {"name": "COO", "role": "COO", "employee_id": ""}
    
    elif role == "coo":
        chairman = await db.users.find_one({"role": "chairman"}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if chairman:
            return {"name": chairman["name"], "role": "Chairman", "employee_id": chairman["employee_id"]}
        return {"name": "Chairman", "role": "Chairman", "employee_id": ""}
    
    return {"name": "Admin", "role": "HR", "employee_id": ""}


def _get_next_reviewer_roles_for_assessed_user(assessed_user: Dict[str, Any]) -> List[str]:
    """Returns ordered reviewer employee_ids from custom reviewer fields.

    New flexible approval chain using reviewer_1, reviewer_2, reviewer_3 fields.
    If custom reviewers are not set, falls back to role-based defaults.
    """

    # Check if custom reviewers are set
    reviewer_1 = assessed_user.get("reviewer_1")
    reviewer_2 = assessed_user.get("reviewer_2")
    reviewer_3 = assessed_user.get("reviewer_3")
    
    # If custom reviewers are defined, return them as a special marker
    # The actual lookup will be done in the calling function
    if reviewer_1:
        return ["_custom_reviewer"]  # Signal to use custom reviewers
    
    # Fallback to role-based defaults if no custom reviewers set
    role = _normalize_role(assessed_user.get("role"))

    if role == "employee":
        return ["manager", "director"]

    if role == "manager":
        return ["director", "coo"]

    if role == "director":
        return ["coo", "chairman"]

    if role == "hod":
        return ["coo", "chairman"]

    if role == "hr":
        return ["coo", "chairman"]

    if role == "coo":
        return ["chairman"]

    return []


def _get_custom_reviewers_for_user(user: Dict[str, Any]) -> List[str]:
    """Returns list of custom reviewer employee_ids for a user."""
    reviewers = []
    if user.get("reviewer_1"):
        reviewers.append(user.get("reviewer_1"))
    if user.get("reviewer_2"):
        reviewers.append(user.get("reviewer_2"))
    if user.get("reviewer_3"):
        reviewers.append(user.get("reviewer_3"))
    return reviewers


@router.get("/responses/form/{form_id}")
async def get_form_responses(form_id: str):
    """Get all responses for a specific form - for HR/Admin to see all submissions"""
    responses = await db.responses.find({"form_id": form_id}).to_list(500)
    
    result = []
    for r in responses:
        if "_id" in r:
            del r["_id"]
        # Get employee details
        emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0})
        r["employee_name"] = emp.get("name", "Unknown") if emp else "Unknown"
        r["branch_id"] = emp.get("branch_id", "") if emp else ""
        r["department"] = emp.get("department", "") if emp else ""
        # Calculate score
        r["score"] = r.get("final_score") or r.get("total_score") or 0
        r["max_score"] = 100  # Will be calculated from questions if needed
        result.append(r)
    
    return result


@router.get("/responses/form/{form_id}/employee/{employee_id}")
async def get_employee_responses(form_id: str, employee_id: str):
    """Get all responses (employee, manager, director) for a specific employee's form"""
    responses = await db.responses.find({
        "form_id": form_id,
        "employee_id": employee_id
    }).to_list(10)
    
    for response in responses:
        response["id"] = str(response["_id"])
        response.pop("_id")
    
    return [Response(**response) for response in responses]

@router.get("/responses/pending/{employee_id}")
async def get_pending_responses(employee_id: str):
    """Get forms pending for manager/director to review"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    pending = []
    
    # Normalize role for routing logic
    normalized_role = _normalize_role(user["role"])
    
    if normalized_role == "manager" and user["role"] not in ("director", "cluster_director", "zonal_director"):
        # Get team members (employees who report to this manager)
        # Check both role: "employee" and role: "staff" (actual employee role in DB)
        team = await db.users.find({"manager_id": employee_id, "role": {"$in": ["employee", "staff"]}}).to_list(1000)
        employee_ids = [u["employee_id"] for u in team]
        
        # ALSO check reviewer_1 field for employees assigned to this manager
        reviewer_team = await db.users.find({"reviewer_1": employee_id}).to_list(1000)
        for u in reviewer_team:
            if u["employee_id"] not in employee_ids:
                employee_ids.append(u["employee_id"])
        
        # ALSO check branch management: find staff in same branch where this user is branch manager
        branch_id = user.get("branch_id")
        if branch_id:
            # Check if this manager is the branch's assigned manager
            branch = await db.branches.find_one({"branch_id": branch_id})
            is_branch_manager = (branch and branch.get("manager_id") == employee_id)
            
            if is_branch_manager or True:  # Manager should see all staff in their branch
                branch_staff = await db.users.find({
                    "branch_id": branch_id, 
                    "role": {"$in": ["employee", "staff"]},
                    "employee_id": {"$ne": employee_id}
                }).to_list(1000)
                for u in branch_staff:
                    if u["employee_id"] not in employee_ids:
                        employee_ids.append(u["employee_id"])
        
        # Also check responses that have this manager as reviewer_1
        reviewer_responses = await db.responses.find({
            "reviewer_1": employee_id,
            "status": {"$in": ["submitted", "pending_manager_review"]}
        }).to_list(1000)
        for r in reviewer_responses:
            if r.get("employee_id") not in employee_ids:
                employee_ids.append(r["employee_id"])

        # Get responses pending manager review from team members
        for emp_id in employee_ids:
            # Find responses with status pending_manager_review
            emp_responses = await db.responses.find({
                "employee_id": emp_id,
                "status": {"$in": ["submitted", "pending_manager_review"]}
            }).to_list(100)
            
            for emp_response in emp_responses:
                # Check if THIS manager has already submitted a review
                mgr_review = await db.reviews.find_one({
                    "response_id": emp_response.get("response_id"),
                    "reviewer_id": employee_id,
                    "reviewer_role": "manager"
                })
                
                # Only show if manager hasn't reviewed yet
                if not mgr_review:
                    form = await db.forms.find_one({"form_id": emp_response.get("form_id")})
                    employee = await db.users.find_one({"employee_id": emp_id})
                    if form and employee:
                        pending.append({
                            "form": {k: v for k, v in form.items() if k != "_id"},
                            "employee": {"employee_id": emp_id, "name": employee.get("name", emp_id)},
                            "response_id": emp_response.get("response_id"),
                            "employee_response": {
                                "response_id": emp_response.get("response_id"),
                                "answers": emp_response.get("answers", []),
                                "comments": emp_response.get("comments"),
                                "total_score": emp_response.get("total_score"),
                                "submitted_at": str(emp_response.get("submitted_at", ""))
                            }
                        })
    
    elif user["role"] in ("director", "cluster_director", "zonal_director"):
        # Director: See forms where employees/managers have submitted and need director review
        # Get employees who have this director as reviewer_2
        team = await db.users.find({"reviewer_2": employee_id}).to_list(1000)
        # Also get by director_id field
        team2 = await db.users.find({"director_id": employee_id}).to_list(1000)
        
        # Also check responses that have this director as reviewer_2
        reviewer2_responses = await db.responses.find({
            "reviewer_2": employee_id,
            "status": "pending_director_review"
        }).to_list(1000)
        
        # Combine and dedupe
        all_people = {u["employee_id"]: u for u in team + team2}
        # Add employees from direct response assignment
        for r in reviewer2_responses:
            emp_id = r.get("employee_id")
            if emp_id and emp_id not in all_people:
                emp_user = await db.users.find_one({"employee_id": emp_id})
                if emp_user:
                    all_people[emp_id] = emp_user
        
        # Also check branch-based assignment: director's assigned branches
        assigned_branches = user.get("assigned_branches", [])
        if assigned_branches:
            branch_staff = await db.users.find({
                "branch_id": {"$in": assigned_branches},
                "employee_id": {"$ne": employee_id}
            }).to_list(1000)
            for u in branch_staff:
                if u["employee_id"] not in all_people:
                    all_people[u["employee_id"]] = u
        
        for emp_id, emp_user in all_people.items():
            # Find responses with status pending_director_review
            emp_responses = await db.responses.find({
                "employee_id": emp_id,
                "status": "pending_director_review"
            }).to_list(100)
            
            for emp_response in emp_responses:
                # Check if director has already reviewed (check both exact and normalized roles)
                dir_review = await db.reviews.find_one({
                    "response_id": emp_response.get("response_id"),
                    "reviewer_id": employee_id,
                    "reviewer_role": {"$in": ["director", "cluster_director", "zonal_director", user["role"]]}
                })
                
                if dir_review:
                    continue  # Already reviewed by director
                
                form = await db.forms.find_one({"form_id": emp_response.get("form_id")})
                employee = await db.users.find_one({"employee_id": emp_id})
                if form and employee:
                    pending.append({
                        "form": {k: v for k, v in form.items() if k != "_id"},
                        "employee": {"employee_id": emp_id, "name": employee.get("name", emp_id)},
                        "response_id": emp_response.get("response_id"),
                        "employee_response": {
                            "response_id": emp_response.get("response_id"),
                            "answers": emp_response.get("answers", []),
                            "comments": emp_response.get("comments"),
                            "total_score": emp_response.get("total_score"),
                            "submitted_at": str(emp_response.get("submitted_at", ""))
                        }
                    })
    elif user["role"] == "hod":
        # Head Office HOD: pending for their managers and employees
        team_managers = await db.users.find({"hod_id": employee_id, "role": "manager"}).to_list(1000)
        team_employees = await db.users.find({"hod_id": employee_id, "role": "employee"}).to_list(1000)

        # Managers: self -> HOD pending (then COO later)
        for mgr in team_managers:
            assignments = await db.form_assignments.find({"assigned_to": mgr["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                mgr_self = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": mgr["employee_id"],
                    "responder_role": "manager",
                    "status": "submitted",
                })
                hod_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": mgr["employee_id"],
                    "responder_role": "hod",
                })

                if mgr_self and not hod_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": mgr["employee_id"], "name": mgr["name"]},
                        "assignment": assignment,
                        "employee_response": mgr_self,
                    })

        # Employees: self + manager -> HOD pending (final)
        for emp in team_employees:
            assignments = await db.form_assignments.find({"assigned_to": emp["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                emp_self = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": emp["employee_id"],
                    "responder_role": "employee",
                    "status": "submitted",
                })
                mgr_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": emp["employee_id"],
                    "responder_role": "manager",
                    "status": "submitted",
                })
                hod_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": emp["employee_id"],
                    "responder_role": "hod",
                })

                if emp_self and mgr_resp and not hod_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": emp["employee_id"], "name": emp["name"]},
                        "assignment": assignment,
                        "employee_response": emp_self,
                        "manager_response": mgr_resp,
                    })

    elif user["role"] == "coo":
        # COO: See ALL forms where director has reviewed but COO hasn't
        all_responses = await db.responses.find({
            "status": "pending_coo_review"
        }).to_list(1000)
        
        for resp in all_responses:
            emp_id = resp.get("employee_id")
            resp_id = resp.get("response_id")
            
            # Check COO hasn't already reviewed
            coo_review = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "coo"})
            if coo_review:
                continue
            
            # Get director review
            dir_review = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "director"})
            mgr_review = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "manager"})
            
            form = await db.forms.find_one({"form_id": resp.get("form_id")})
            employee = await db.users.find_one({"employee_id": emp_id})
            
            item = {
                "form": form,
                "employee": {"employee_id": emp_id, "name": employee["name"] if employee else emp_id},
                "assignment": {"form_id": resp.get("form_id"), "assignment_id": resp.get("assignment_id")},
                "response_id": resp_id,
                "employee_response": {
                    "response_id": resp_id,
                    "answers": resp.get("answers", []),
                    "comments": resp.get("comments"),
                    "total_score": resp.get("total_score"),
                    "submitted_at": str(resp.get("submitted_at", ""))
                },
            }
            if mgr_review:
                item["manager_review"] = {
                    "reviewer_id": mgr_review.get("reviewer_id"),
                    "reviewer_answers": mgr_review.get("reviewer_answers", []),
                    "reviewer_total_score": mgr_review.get("reviewer_total_score"),
                    "reviewer_comments": mgr_review.get("reviewer_comments"),
                }
            if dir_review:
                item["director_review"] = {
                    "reviewer_id": dir_review.get("reviewer_id"),
                    "reviewer_answers": dir_review.get("reviewer_answers", []),
                    "reviewer_total_score": dir_review.get("reviewer_total_score"),
                    "reviewer_comments": dir_review.get("reviewer_comments"),
                }
            pending.append(item)
    elif user["role"] == "chairman":
        # Chairman/MD pending:
        # 1) HODs: COO submitted -> Chairman pending
        hods = await db.users.find({"role": "hod"}).to_list(1000)
        for h in hods:
            assignments = await db.form_assignments.find({"assigned_to": h["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                coo_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": h["employee_id"],
                    "responder_role": "coo",
                    "status": "submitted",
                })
                md_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": h["employee_id"],
                    "responder_role": "chairman",
                })
                if coo_resp and not md_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": h["employee_id"], "name": h["name"]},
                        "assignment": assignment,
                        "employee_response": coo_resp,
                    })

        # 2) Directors: COO submitted -> Chairman pending
        directors = await db.users.find({"role": "director"}).to_list(1000)
        for d in directors:
            assignments = await db.form_assignments.find({"assigned_to": d["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                coo_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": d["employee_id"],
                    "responder_role": "coo",
                    "status": "submitted",
                })
                md_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": d["employee_id"],
                    "responder_role": "chairman",
                })
                if coo_resp and not md_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": d["employee_id"], "name": d["name"]},
                        "assignment": assignment,
                        "employee_response": coo_resp,
                    })

        # 3) COO: self submitted -> Chairman pending
        coo = await db.users.find_one({"role": "coo"})
        if coo:
            assignments = await db.form_assignments.find({"assigned_to": coo["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                coo_self = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": coo["employee_id"],
                    "responder_role": "coo",
                    "status": "submitted",
                })
                md_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": coo["employee_id"],
                    "responder_role": "chairman",
                })
                if coo_self and not md_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": coo["employee_id"], "name": coo["name"]},
                        "assignment": assignment,
                        "employee_response": coo_self,
                    })

        # NOTE: Chairman has no branch-level pending items.
    
    # Serialize all pending items to convert ObjectId to string
    # Also enrich with manager/previous reviews from reviews collection
    serialized_pending = []
    for item in pending:
        serialized_item = {}
        if item.get("form"):
            serialized_item["form"] = serialize_doc(item["form"])
        if item.get("employee"):
            serialized_item["employee"] = serialize_doc(item["employee"]) if isinstance(item["employee"], dict) else item["employee"]
        if item.get("assignment"):
            serialized_item["assignment"] = serialize_doc(item["assignment"])
        if item.get("response_id"):
            serialized_item["response_id"] = item["response_id"]
        if item.get("employee_response"):
            serialized_item["employee_response"] = serialize_doc(item["employee_response"])
        if item.get("manager_response"):
            serialized_item["manager_response"] = serialize_doc(item["manager_response"])
        
        # Enrich with manager review from reviews collection (for director/COO/chairman)
        if item.get("manager_review"):
            serialized_item["manager_review"] = serialize_doc(item["manager_review"])
        elif item.get("response_id") or (item.get("employee_response") and item["employee_response"].get("response_id")):
            resp_id = item.get("response_id") or item["employee_response"].get("response_id")
            mgr_rev = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "manager"})
            if mgr_rev:
                serialized_item["manager_review"] = serialize_doc(mgr_rev)
        
        serialized_pending.append(serialized_item)
    
    return serialized_pending

# Dashboard Routes
@router.get("/dashboard/hr")
async def get_hr_dashboard():
    # Count only ACTIVE users and group by role dynamically
    all_users = await db.users.find(
        {"is_active": {"$ne": False}},
        {"role": 1, "_id": 0}
    ).to_list(5000)
    role_counts = {}
    for u in all_users:
        role = u.get("role", "unknown")
        role_counts[role] = role_counts.get(role, 0) + 1
    
    grand_total = len(all_users)
    
    # Organization stats
    total_branches = await db.branches.count_documents({})
    total_departments = await db.departments.count_documents({"is_active": True})
    
    # Assessment stats
    total_forms = await db.forms.count_documents({})
    published_forms = await db.forms.count_documents({"status": "published"})
    pending_approval_forms = await db.forms.count_documents({"status": "pending_approval"})
    total_responses = await db.responses.count_documents({})
    pending_responses = await db.responses.count_documents({"status": {"$in": ["pending_manager_review", "pending_director_review", "pending_coo_review"]}})
    
    return {
        "employee_stats": {
            "total": grand_total,
            "by_role": role_counts
        },
        "organization": {
            "branches": total_branches,
            "departments": total_departments
        },
        "assessment_stats": {
            "total_forms": total_forms,
            "published_forms": published_forms,
            "pending_approval": pending_approval_forms,
            "total_responses": total_responses,
            "pending_assessments": pending_responses,
            "pending_reviews": pending_responses
        }
    }

@router.get("/dashboard/employee/{employee_id}")
async def get_employee_dashboard(employee_id: str):
    # Get assigned forms count
    assignments = await db.form_assignments.find({"assigned_to": employee_id}).to_list(1000)
    
    # Get submitted responses
    submitted = await db.responses.count_documents({
        "employee_id": employee_id,
        "responder_role": "employee",
        "status": "submitted"
    })
    
    # Get pending forms
    pending = len(assignments) - submitted
    
    return {
        "total_assigned": len(assignments),
        "submitted": submitted,
        "pending": pending
    }

