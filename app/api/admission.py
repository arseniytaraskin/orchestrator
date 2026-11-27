from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admission import Ticket
from app.admission_service import decide_for_ticket
from app.db import get_db
from app.models import Decision as DecisionRow
from app.schemas import DecisionRead, TicketIn

router = APIRouter(prefix="/admission", tags=["admission"])


@router.post("/decide", response_model=DecisionRead)
def decide_endpoint(data: TicketIn, db: Session = Depends(get_db)): #Session - это сессия для общения с БД
    decide_for_ticket(db, Ticket(
        ticket_id=data.ticket_id, service=data.service,
        payload=data.payload, initiator=data.initiator,
    ))
    return db.scalars(select(DecisionRow)
                      .where(DecisionRow.ticket_id == data.ticket_id)
                      .order_by(DecisionRow.id.desc())).first()


@router.get("/decisions", response_model=list[DecisionRead])
def list_decisions(limit: int = 50, db: Session = Depends(get_db)):
    return list(db.scalars(select(DecisionRow).order_by(DecisionRow.id.desc()).limit(limit)).all())