# Form Models - Pydantic Models for Forms and Responses
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid


# ============ Form Models ============
class QuestionCreate(BaseModel):
    question_text: str
    question_type: str  # text, rating, number, scoring, multiple_choice, custom_choice
    max_marks: Optional[int] = 10
    rating_scale: Optional[int] = None
    options: Optional[List[str]] = None
    custom_options: Optional[List[Dict[str, Any]]] = None
    is_mandatory: Optional[bool] = True
    order_index: Optional[int] = 0


class FormCreate(BaseModel):
    title: str
    description: Optional[str] = None
    form_type: str = "assessment"  # assessment, survey, feedback
    questions: List[QuestionCreate] = []


class FormUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    form_type: Optional[str] = None
    status: Optional[str] = None


class FormAssignmentCreate(BaseModel):
    form_id: str
    assigned_to: List[str]  # employee_ids or department names
    assignment_type: str = "individual"  # individual, department, branch
    start_date: Optional[str] = None
    end_date: Optional[str] = None


# ============ Response Models ============
class AnswerInput(BaseModel):
    question_id: str
    answer: Any  # Can be string, number, or rating value
    value: Optional[Any] = None


class ResponseSubmit(BaseModel):
    form_id: str
    assignment_id: Optional[str] = None
    employee_id: str
    responder_role: str
    answers: List[Dict[str, Any]]
    comments: Optional[str] = None
    total_score: Optional[float] = None


class ReviewSubmit(BaseModel):
    reviewer_id: str
    reviewer_role: str
    reviewer_answers: List[Dict[str, Any]]
    reviewer_comments: Optional[str] = None
    reviewer_total_score: Optional[float] = None
