# Ticket Models - Pydantic Models for Support Tickets
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid


# ============ Support Ticket Models ============
class TicketCreate(BaseModel):
    title: str
    description: str
    category: str  # it_support, hr_query, facility, other
    priority: str = "medium"  # low, medium, high, urgent
    attachments: Optional[List[str]] = None


class TicketUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None  # open, in_progress, resolved, closed
    priority: Optional[str] = None
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None


class TicketComment(BaseModel):
    ticket_id: str
    author_id: str
    author_name: str
    comment: str
    attachments: Optional[List[str]] = None
