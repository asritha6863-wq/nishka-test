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
from helpers.scoring import calculate_weighted_final_score

router = APIRouter(prefix="/api", tags=["Scores"])

# ============ Score Calculation APIs ============

@router.post("/scores/calculate")
async def calculate_employee_scores(form_id: str, employee_id: str, month: int, year: int):
    """Calculate scores for an employee based on targets and achievements.
    Formula: Score = (Achievement / Target) * Weightage, capped at 120%"""
    
    # Get form with questions
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Get employee targets for this form
    emp_targets = await db.employee_targets.find({
        "employee_id": employee_id,
        "form_id": form_id,
        "month": month,
        "year": year
    }).to_list(500)
    
    targets_by_question = {t["question_id"]: t["target_value"] for t in emp_targets}
    
    # Get employee's response/achievements
    response = await db.responses.find_one({
        "form_id": form_id,
        "employee_id": employee_id,
        "responder_role": "employee"
    })
    
    achievements_by_question = {}
    if response:
        for ans in response.get("answers", []):
            if isinstance(ans, dict) and ans.get("achieved_value") is not None:
                achievements_by_question[ans["question_id"]] = ans["achieved_value"]
    
    # Calculate scores per question
    scores = []
    total_score = 0
    total_max_score = 0
    
    for q in form.get("questions", []):
        qid = q.get("question_id", "")
        weightage = q.get("weightage", 0)
        target = targets_by_question.get(qid, 0)
        achieved = achievements_by_question.get(qid, 0)
        cap = q.get("cap_percentage", 120.0)
        
        if target > 0 and weightage > 0:
            achievement_pct = (achieved / target) * 100
            capped_pct = min(achievement_pct, cap)
            score = (capped_pct / 100) * weightage
            max_score = (cap / 100) * weightage
        else:
            achievement_pct = 0
            capped_pct = 0
            score = 0
            max_score = (cap / 100) * weightage if weightage > 0 else 0
        
        scores.append({
            "question_id": qid,
            "question_text": q.get("question_text", ""),
            "product_category": q.get("product_category", ""),
            "measurement_unit": q.get("measurement_unit", ""),
            "target_value": target,
            "achieved_value": achieved,
            "achievement_percentage": round(achievement_pct, 2),
            "capped_percentage": round(capped_pct, 2),
            "weightage": weightage,
            "score": round(score, 2),
            "max_possible_score": round(max_score, 2)
        })
        total_score += score
        total_max_score += max_score
    
    return {
        "employee_id": employee_id,
        "form_id": form_id,
        "month": month,
        "year": year,
        "scores": scores,
        "total_score": round(total_score, 2),
        "total_max_score": round(total_max_score, 2),
        "overall_percentage": round((total_score / total_max_score * 100) if total_max_score > 0 else 0, 2)
    }

@router.get("/scores/store-summary/{branch_id}")
async def get_store_score_summary(branch_id: str, form_id: str, month: int, year: int):
    """Get score summary for all employees in a store"""
    # Get all employees in the branch
    employees = await db.users.find({"branch_id": branch_id, "role": "employee", "is_active": {"$ne": False}}).to_list(500)
    
    results = []
    for emp in employees:
        emp_id = emp["employee_id"]
        
        # Get targets
        emp_targets = await db.employee_targets.find({
            "employee_id": emp_id,
            "form_id": form_id,
            "month": month,
            "year": year
        }).to_list(500)
        
        has_targets = len(emp_targets) > 0
        
        # Get form for questions
        form = await db.forms.find_one({"form_id": form_id})
        questions = form.get("questions", []) if form else []
        
        # Get response
        response = await db.responses.find_one({
            "form_id": form_id,
            "employee_id": emp_id,
            "responder_role": "employee"
        })
        
        total_score = 0
        total_max = 0
        targets_by_q = {t["question_id"]: t["target_value"] for t in emp_targets}
        
        for q in questions:
            qid = q.get("question_id", "")
            weightage = q.get("weightage", 0)
            target = targets_by_q.get(qid, 0)
            cap = q.get("cap_percentage", 120.0)
            achieved = 0
            
            if response:
                for ans in response.get("answers", []):
                    if isinstance(ans, dict) and ans.get("question_id") == qid:
                        achieved = ans.get("achieved_value", 0) or 0
            
            if target > 0 and weightage > 0:
                pct = min((achieved / target) * 100, cap)
                total_score += (pct / 100) * weightage
            total_max += (cap / 100) * weightage if weightage > 0 else 0
        
        results.append({
            "employee_id": emp_id,
            "employee_name": emp["name"],
            "has_targets": has_targets,
            "has_response": response is not None,
            "total_score": round(total_score, 2),
            "total_max_score": round(total_max, 2),
            "percentage": round((total_score / total_max * 100) if total_max > 0 else 0, 2)
        })
    
    results.sort(key=lambda x: x["total_score"], reverse=True)
    return results


@router.get("/scores/form-submissions/{branch_id}")
async def get_form_submissions_scores(branch_id: str, form_id: str = None, month: int = None, year: int = None):
    """Get all approved form submissions with reviewer scores for a branch"""
    # Build query for responses
    query = {"status": {"$in": ["approved", "completed", "pending_director_review", "pending_coo_review"]}}
    
    # Get employees in the branch
    emp_query = {"branch_id": branch_id}
    if branch_id == "ALL":
        emp_query = {}
    employees = await db.users.find(emp_query).to_list(500)
    emp_ids = [e["employee_id"] for e in employees]
    emp_map = {e["employee_id"]: e for e in employees}
    
    query["employee_id"] = {"$in": emp_ids}
    
    if form_id:
        query["form_id"] = form_id
    
    # Filter by month/year based on submitted_at
    if month and year:
        start_date = datetime(year, month, 1)
        if month == 12:
            end_date = datetime(year + 1, 1, 1)
        else:
            end_date = datetime(year, month + 1, 1)
        query["submitted_at"] = {"$gte": start_date, "$lt": end_date}
    
    responses = await db.responses.find(query).to_list(500)
    
    results = []
    for resp in responses:
        emp_id = resp.get("employee_id")
        emp = emp_map.get(emp_id, {})
        resp_id = resp.get("response_id")
        
        # Get form info
        form = await db.forms.find_one({"form_id": resp.get("form_id")}, {"_id": 0, "form_id": 1, "title": 1})
        
        # Get all reviews
        reviews = await db.reviews.find({"response_id": resp_id}).to_list(10)
        mgr_review = next((r for r in reviews if r.get("reviewer_role") == "manager"), None)
        dir_review = next((r for r in reviews if r.get("reviewer_role") == "director"), None)
        
        # Calculate max possible score from form questions
        form_doc = await db.forms.find_one({"form_id": resp.get("form_id")})
        questions = form_doc.get("questions", []) if form_doc else []
        max_score = sum(q.get("max_marks", 10) for q in questions) if questions else 240
        
        results.append({
            "response_id": resp_id,
            "employee_id": emp_id,
            "employee_name": emp.get("name", "Unknown"),
            "employee_role": emp.get("role", ""),
            "branch_id": emp.get("branch_id", ""),
            "department": emp.get("department", ""),
            "form_id": resp.get("form_id"),
            "form_title": form.get("title", "") if form else "",
            "status": resp.get("status"),
            "self_score": resp.get("total_score", 0),
            "manager_score": mgr_review.get("reviewer_total_score") if mgr_review else None,
            "director_score": dir_review.get("reviewer_total_score") if dir_review else None,
            "final_score": resp.get("final_score") or resp.get("total_score", 0),
            "max_score": max_score,
            "percentage": round((resp.get("final_score") or resp.get("total_score", 0)) / max_score * 100, 1) if max_score > 0 else 0,
            "submitted_at": str(resp.get("submitted_at", "")),
            "approved_at": str(resp.get("approved_at", "")),
        })
    
    # Sort by final_score descending
    results.sort(key=lambda x: x.get("final_score") or 0, reverse=True)
    return results


