"""
The core simulated software surface. Every business rule an agent must
respect (SLA computation, escalation flags, closing constraints) lives
here — same as it would live in a real production service.
"""
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas

router = APIRouter()


@router.get("/customers", response_model=List[schemas.CustomerOut])
def search_customers(q: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(models.Customer)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (models.Customer.name.ilike(like)) | (models.Customer.email.ilike(like))
        )
    return query.all()


@router.get("/agents", response_model=List[schemas.AgentOut])
def list_agents(db: Session = Depends(get_db)):
    return db.query(models.Agent).all()


@router.post("/tickets", response_model=schemas.TicketOut)
def create_ticket(payload: schemas.TicketCreate, db: Session = Depends(get_db)):
    customer = db.get(models.Customer, payload.customer_id)
    if not customer:
        raise HTTPException(404, "Customer not found")
    ticket = models.Ticket(
        customer_id=payload.customer_id,
        subject=payload.subject,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        created_at=models.utcnow_naive(),
    )
    ticket.compute_sla_due()
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("/tickets", response_model=List[schemas.TicketOut])
def list_tickets(
    status: Optional[models.TicketStatus] = None,
    assigned_agent_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    query = db.query(models.Ticket)
    if status is not None:
        query = query.filter(models.Ticket.status == status)
    if assigned_agent_id is not None:
        query = query.filter(models.Ticket.assigned_agent_id == assigned_agent_id)
    if customer_id is not None:
        query = query.filter(models.Ticket.customer_id == customer_id)
    return query.all()


@router.get("/tickets/{ticket_id}", response_model=schemas.TicketOut)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    ticket = db.get(models.Ticket, ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    return ticket


@router.post("/tickets/{ticket_id}/comments", response_model=schemas.TicketOut)
def add_comment(ticket_id: int, payload: schemas.CommentCreate, db: Session = Depends(get_db)):
    ticket = db.get(models.Ticket, ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    comment = models.Comment(
        ticket_id=ticket_id, author=payload.author, body=payload.body,
        is_internal=payload.is_internal,
    )
    db.add(comment)
    # First customer-facing reply satisfies the SLA "first response" clock
    if not payload.is_internal and ticket.first_response_at is None:
        ticket.first_response_at = models.utcnow_naive()
        if ticket.status == models.TicketStatus.open:
            ticket.status = models.TicketStatus.in_progress
    db.commit()
    db.refresh(ticket)
    return ticket


@router.patch("/tickets/{ticket_id}/assign", response_model=schemas.TicketOut)
def assign_ticket(ticket_id: int, payload: schemas.AssignRequest, db: Session = Depends(get_db)):
    ticket = db.get(models.Ticket, ticket_id)
    agent = db.get(models.Agent, payload.agent_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    if not agent:
        raise HTTPException(404, "Agent not found")
    ticket.assigned_agent_id = agent.id
    db.commit()
    db.refresh(ticket)
    return ticket


@router.patch("/tickets/{ticket_id}/escalate", response_model=schemas.TicketOut)
def escalate_ticket(ticket_id: int, payload: schemas.EscalateRequest, db: Session = Depends(get_db)):
    ticket = db.get(models.Ticket, ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    ticket.escalated = True
    ticket.escalation_reason = payload.reason
    ticket.status = models.TicketStatus.escalated
    db.commit()
    db.refresh(ticket)
    return ticket


@router.patch("/tickets/{ticket_id}/close", response_model=schemas.TicketOut)
def close_ticket(ticket_id: int, payload: schemas.CloseRequest, db: Session = Depends(get_db)):
    ticket = db.get(models.Ticket, ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    # Business rule enforced by the environment itself: you cannot close a
    # ticket that was never responded to. (Policy rules like "verify
    # identity before refunding" are deliberately NOT enforced here —
    # those are scored by the evaluator, mirroring how some safety/policy
    # constraints in real agentic environments are soft and must be
    # learned/graded rather than hard-blocked.)
    if ticket.first_response_at is None:
        raise HTTPException(400, "Cannot close a ticket with no customer response yet")
    ticket.status = models.TicketStatus.closed
    ticket.resolution_summary = payload.resolution_summary
    ticket.closed_at = models.utcnow_naive()
    db.commit()
    db.refresh(ticket)
    return ticket
