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
from helpers.notifications import create_notification

router = APIRouter(prefix="/api", tags=["Tasks"])

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    assigned_to: List[str]  # List of employee_ids
    assigned_by: str  # employee_id of assigner
    due_date: Optional[str] = None  # ISO date string
    priority: str = "medium"  # low, medium, high, urgent
    category: str = "general"  # general, inventory, sales, hr, compliance, other
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None  # daily, weekly, monthly
    branch_id: Optional[str] = None  # Optional branch assignment

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    assigned_to: Optional[List[str]] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None  # pending, in_progress, completed, cancelled

class TaskCompleteRequest(BaseModel):
    employee_id: str
    notes: Optional[str] = None


@router.post("/tasks")
async def create_task(task: TaskCreate):
    """Create a new task and assign to employees (Manager/HR only)"""
    import uuid
    
    task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
    
    task_data = {
        "task_id": task_id,
        "title": task.title,
        "description": task.description,
        "assigned_to": task.assigned_to,
        "assigned_by": task.assigned_by,
        "due_date": task.due_date,
        "priority": task.priority,
        "category": task.category,
        "is_recurring": task.is_recurring,
        "recurrence_pattern": task.recurrence_pattern,
        "branch_id": task.branch_id,
        "status": "pending",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "completions": []  # Track who completed and when
    }
    
    await db.tasks.insert_one(task_data)
    task_data["_id"] = None
    
    return task_data

@router.get("/tasks/my-tasks/{employee_id}")
async def get_my_tasks(employee_id: str, include_completed: bool = False):
    """Get all tasks assigned to an employee"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    query = {"assigned_to": employee_id}
    if not include_completed:
        query["status"] = {"$in": ["pending", "in_progress"]}
    
    tasks = await db.tasks.find(query, {"_id": 0}).to_list(100)
    
    # Check if employee has completed each task today (for recurring)
    for task in tasks:
        task["is_completed_today"] = any(
            c["employee_id"] == employee_id and 
            datetime.fromisoformat(c["completed_at"].replace('Z', '')) >= today
            for c in task.get("completions", [])
            if isinstance(c.get("completed_at"), str)
        ) if task.get("is_recurring") else task.get("status") == "completed"
        
        # Get completion info for this employee
        my_completion = next(
            (c for c in task.get("completions", []) if c["employee_id"] == employee_id),
            None
        )
        task["my_completion"] = my_completion
    
    return tasks

@router.get("/tasks/assigned-by/{manager_id}")
async def get_tasks_assigned_by(manager_id: str):
    """Get all tasks assigned by a manager"""
    tasks = await db.tasks.find(
        {"assigned_by": manager_id},
        {"_id": 0}
    ).to_list(100)
    return tasks

@router.get("/tasks/{task_id}")
async def get_task(task_id: str):
    """Get a specific task by ID"""
    task = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task

@router.put("/tasks/{task_id}")
async def update_task(task_id: str, task: TaskUpdate):
    """Update a task"""
    update_data = {k: v for k, v in task.dict().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()
    
    result = await db.tasks.update_one(
        {"task_id": task_id},
        {"$set": update_data}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    
    updated = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    return updated

@router.post("/tasks/{task_id}/complete")
async def complete_task(task_id: str, data: TaskCompleteRequest):
    """Mark a task as complete by an employee"""
    task = await db.tasks.find_one({"task_id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    if data.employee_id not in task.get("assigned_to", []):
        raise HTTPException(status_code=403, detail="Task not assigned to this employee")
    
    completion = {
        "employee_id": data.employee_id,
        "completed_at": datetime.utcnow().isoformat(),
        "notes": data.notes
    }
    
    # For recurring tasks, add to completions array
    # For one-time tasks, mark as completed
    if task.get("is_recurring"):
        await db.tasks.update_one(
            {"task_id": task_id},
            {
                "$push": {"completions": completion},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
    else:
        # Check if all assigned employees have completed
        existing_completions = task.get("completions", [])
        completed_by = {c["employee_id"] for c in existing_completions}
        completed_by.add(data.employee_id)
        
        all_completed = len(completed_by) >= len(task.get("assigned_to", []))
        
        await db.tasks.update_one(
            {"task_id": task_id},
            {
                "$push": {"completions": completion},
                "$set": {
                    "status": "completed" if all_completed else "in_progress",
                    "updated_at": datetime.utcnow()
                }
            }
        )
    
    return {"message": "Task completed successfully", "completed_at": completion["completed_at"]}

@router.delete("/tasks/{task_id}")
async def delete_task(task_id: str):
    """Delete a task"""
    result = await db.tasks.delete_one({"task_id": task_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted successfully"}

@router.get("/tasks/unified/{employee_id}")
async def get_unified_tasks(employee_id: str):
    """Get all tasks for an employee - both SOP daily tasks and manual tasks"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Get employee info
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not employee:
        return {"sop_tasks": [], "manual_tasks": [], "stats": {"total": 0, "completed": 0, "percentage": 0}}
    
    user_role = employee.get("role", "employee")
    
    # ===== SOP DAILY TASKS =====
    acknowledged_sops = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0, "sop_code": 1}
    ).to_list(1000)
    acknowledged_codes = [ack["sop_code"] for ack in acknowledged_sops]
    
    daily_sops = await db.sops.find(
        {
            "sop_code": {"$in": acknowledged_codes},
            "status": "active",
            "requires_daily_checklist": True,
            "roles_applicable": {"$in": [user_role, "all"]}
        },
        {"_id": 0}
    ).to_list(100)
    
    # Get today's SOP completions
    sop_completions = await db.sop_daily_completions.find(
        {"employee_id": employee_id, "completed_date": {"$gte": today}},
        {"_id": 0}
    ).to_list(1000)
    sop_completion_keys = {f"{c['sop_code']}_{c['step_no']}" for c in sop_completions}
    
    sop_tasks = []
    for sop in daily_sops:
        for step in sop.get("steps", []):
            task_key = f"{sop['sop_code']}_{step['step_no']}"
            completion = next((c for c in sop_completions if f"{c['sop_code']}_{c['step_no']}" == task_key), None)
            sop_tasks.append({
                "type": "sop",
                "sop_code": sop["sop_code"],
                "sop_title": sop["title"],
                "step_no": step["step_no"],
                "title": step["step_title"],
                "description": step["step_description"],
                "is_completed": task_key in sop_completion_keys,
                "completed_at": completion["completed_at"].isoformat() if completion else None,
                "priority": "medium",
                "category": sop.get("category", "store_operations")
            })
    
    # ===== MANUAL TASKS =====
    manual_tasks_raw = await db.tasks.find(
        {"assigned_to": employee_id, "status": {"$in": ["pending", "in_progress"]}},
        {"_id": 0}
    ).to_list(100)
    
    manual_tasks = []
    for task in manual_tasks_raw:
        # Check if completed today for recurring, or overall completion
        is_completed = False
        completed_at = None
        
        if task.get("is_recurring"):
            for c in task.get("completions", []):
                if c["employee_id"] == employee_id:
                    try:
                        comp_date = datetime.fromisoformat(c["completed_at"].replace('Z', ''))
                        if comp_date >= today:
                            is_completed = True
                            completed_at = c["completed_at"]
                            break
                    except:
                        pass
        else:
            my_completion = next(
                (c for c in task.get("completions", []) if c["employee_id"] == employee_id),
                None
            )
            if my_completion:
                is_completed = True
                completed_at = my_completion.get("completed_at")
        
        manual_tasks.append({
            "type": "manual",
            "task_id": task["task_id"],
            "title": task["title"],
            "description": task.get("description"),
            "is_completed": is_completed,
            "completed_at": completed_at,
            "due_date": task.get("due_date"),
            "priority": task.get("priority", "medium"),
            "category": task.get("category", "general"),
            "assigned_by": task.get("assigned_by"),
            "is_recurring": task.get("is_recurring", False)
        })
    
    # ===== STATS =====
    total_sop = len(sop_tasks)
    completed_sop = len([t for t in sop_tasks if t["is_completed"]])
    total_manual = len(manual_tasks)
    completed_manual = len([t for t in manual_tasks if t["is_completed"]])
    
    total = total_sop + total_manual
    completed = completed_sop + completed_manual
    percentage = round((completed / total * 100) if total > 0 else 0)
    
    return {
        "sop_tasks": sop_tasks,
        "manual_tasks": manual_tasks,
        "stats": {
            "total": total,
            "completed": completed,
            "pending": total - completed,
            "percentage": percentage,
            "sop_total": total_sop,
            "sop_completed": completed_sop,
            "manual_total": total_manual,
            "manual_completed": completed_manual
        }
    }


# Serve the web portal
