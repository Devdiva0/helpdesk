"""
ORM models for the simulated B2B helpdesk / CRM system.

This is the "real software" the RL environment exposes to an agent — a
simplified but behaviorally-realistic Zendesk/Intercom-style ticketing
system, including SLA timers and escalation state, so agent trajectories
can be scored against genuine business rules rather than toy conditions.
"""
import enum
from datetime import datetime, timedelta, timezone
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Enum, Boolean
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow_naive() -> datetime:
    """Return current UTC time as a naive datetime matching SQLAlchemy DateTime columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Priority(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class TicketStatus(str, enum.Enum):
    open = "open"
    in_progress = "in_progress"
    escalated = "escalated"
    closed = "closed"


# SLA response windows per priority (kept short so demo runs are fast;
# in a production environment these would be hours, not minutes)
SLA_MINUTES = {
    Priority.urgent: 15,
    Priority.high: 60,
    Priority.medium: 240,
    Priority.low: 1440,
}


class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)
    plan_tier = Column(String, default="standard")  # standard | pro | enterprise

    tickets = relationship("Ticket", back_populates="customer")


class Agent(Base):
    __tablename__ = "agents"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    role = Column(String, default="support")  # support | senior | billing

    tickets = relationship("Ticket", back_populates="assigned_agent")


class Ticket(Base):
    __tablename__ = "tickets"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    subject = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String, default="general")  # general | billing | technical | outage
    priority = Column(Enum(Priority), default=Priority.medium)
    status = Column(Enum(TicketStatus), default=TicketStatus.open)
    assigned_agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)

    created_at = Column(DateTime, default=utcnow_naive)
    sla_due_at = Column(DateTime, nullable=True)
    first_response_at = Column(DateTime, nullable=True)
    escalated = Column(Boolean, default=False)
    escalation_reason = Column(Text, nullable=True)
    closed_at = Column(DateTime, nullable=True)
    resolution_summary = Column(Text, nullable=True)

    customer = relationship("Customer", back_populates="tickets")
    assigned_agent = relationship("Agent", back_populates="tickets")
    comments = relationship("Comment", back_populates="ticket", cascade="all, delete-orphan")

    def compute_sla_due(self):
        self.sla_due_at = self.created_at + timedelta(minutes=SLA_MINUTES[self.priority])


class Comment(Base):
    __tablename__ = "comments"
    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    author = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    is_internal = Column(Boolean, default=False)  # internal note vs customer-facing reply
    created_at = Column(DateTime, default=utcnow_naive)

    ticket = relationship("Ticket", back_populates="comments")
