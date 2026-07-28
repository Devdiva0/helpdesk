from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict
from app.models import Priority, TicketStatus


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    plan_tier: str


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    role: str


class CommentCreate(BaseModel):
    author: str
    body: str
    is_internal: bool = False


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    author: str
    body: str
    is_internal: bool
    created_at: datetime


class TicketCreate(BaseModel):
    customer_id: int
    subject: str
    description: str
    category: str = "general"
    priority: Priority = Priority.medium


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_id: int
    subject: str
    description: str
    category: str
    priority: Priority
    status: TicketStatus
    assigned_agent_id: Optional[int]
    created_at: datetime
    sla_due_at: Optional[datetime]
    first_response_at: Optional[datetime]
    escalated: bool
    escalation_reason: Optional[str]
    closed_at: Optional[datetime]
    resolution_summary: Optional[str]
    comments: List[CommentOut] = []


class AssignRequest(BaseModel):
    agent_id: int


class EscalateRequest(BaseModel):
    reason: str


class CloseRequest(BaseModel):
    resolution_summary: str
