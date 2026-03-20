# Scheme Models - Pydantic Models for Scheme Incentives
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid


# ============ Scheme Incentive Models ============
class SchemeIncentive(BaseModel):
    id: Optional[str] = None
    incentive_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    employee_id: str
    employee_name: Optional[str] = None
    scheme_name: str
    bill_number: str
    customer_name: str
    incentive_amount: float
    status: str = "pending"  # pending, eligible, deducted, paid
    remarks: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None


class SchemeIncentiveCreate(BaseModel):
    employee_id: str
    employee_name: Optional[str] = None
    scheme_name: str
    bill_number: str
    customer_name: str
    incentive_amount: float
    status: str = "pending"
    remarks: Optional[str] = None


class SchemeIncentiveUpdate(BaseModel):
    status: Optional[str] = None
    remarks: Optional[str] = None
    incentive_amount: Optional[float] = None


class BulkPaymentCreate(BaseModel):
    employee_ids: List[str]
    month: str  # YYYY-MM format
    payment_mode: str = "bank_transfer"
    reference_number: Optional[str] = None
