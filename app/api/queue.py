from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.queue import add_event, request_approval
from app.schemas import ApprovalRequestIn, EventIn, EventRead
from app.admission import Ticket
from app.admission_service import decide_for_ticket
from app.db import get_db
from app.models import Event, Run
from app.queue import (
    InvalidTransition, RunNotFound, approve, claim_next, complete, enqueue,
    fail, get_by_ticket, heartbeat, list_by_ticket, recover_stale, stats,
)
from app.schemas import ApprovalIn, ClaimIn, CompleteIn, FailIn, RunRead, TicketIn
from app.executor import build_card, finish_run, verify_step
from app.schemas import StepVerifyIn


router = APIRouter(prefix="/queue", tags=["queue"])


@router.post("/enqueue", response_model=RunRead)
def enqueue_endpoint(data: TicketIn, db: Session = Depends(get_db)):
    ticket = Ticket(ticket_id=data.ticket_id, service=data.service,
                    payload=data.payload, initiator=data.initiator)
    decision = decide_for_ticket(db, ticket)

    if decision.mode not in ("auto", "approval"):
        raise HTTPException(status_code=409, detail=f"{decision.mode}: {decision.reason}")

    run = enqueue(db, ticket, decision, {
        "code": decision.scenario_code,
        "version": decision.scenario_version,
    })
    if run is None:
        raise HTTPException(status_code=409, detail="запуск не создан")
    return run

@router.post("/claim", response_model=RunRead | None)
def claim(data: ClaimIn, db: Session = Depends(get_db)):
    return claim_next(db, data.worker)


@router.post("/{run_id}/heartbeat", response_model=RunRead)
def beat(run_id: int, db: Session = Depends(get_db)):
    try:
        return heartbeat(db, run_id)
    except RunNotFound:
        raise HTTPException(404, "запуск не найден")
    except InvalidTransition:
        raise HTTPException(409, "недопустимый статус")


@router.post("/{run_id}/complete", response_model=RunRead)
def finish(run_id: int, data: CompleteIn, db: Session = Depends(get_db)):
    run = complete(db, run_id, data.result)
    add_event(db, run_id, "completed")
    return run


@router.post("/{run_id}/fail", response_model=RunRead)
def fail_endpoint(run_id: int, data: FailIn, db: Session = Depends(get_db)):
    run = fail(db, run_id, data.error, retryable=data.retryable)
    add_event(db, run_id, "failed", data.error)
    return run


@router.post("/{run_id}/approve", response_model=RunRead)
def approve_endpoint(run_id: int, data: ApprovalIn, db: Session = Depends(get_db)):
    return approve(db, run_id, data.approved, data.approved_by)


@router.post("/recover")
def recover(db: Session = Depends(get_db)):
    return {"restored": recover_stale(db)}


@router.get("/stats")
def queue_stats(db: Session = Depends(get_db)):
    return stats(db)

@router.get("/{run_id}", response_model=RunRead)
def get_run(run_id: int, db: Session = Depends(get_db)):
    """Просмотр одного запуска — нужен агенту, чтобы ждать решения по подтверждению."""
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="запуск не найден")
    return run

@router.get("/by-ticket/{ticket_id}", response_model=RunRead)
def run_by_ticket(ticket_id: str, active: bool = False, db: Session = Depends(get_db)):
    """Последний запуск по заявке — то, чем оперирует пользователь."""
    run = get_by_ticket(db, ticket_id, active_only=active)
    if run is None:
        raise HTTPException(status_code=404, detail=f"запусков по заявке {ticket_id} нет")
    return run


@router.get("/by-ticket/{ticket_id}/all", response_model=list[RunRead])
def runs_by_ticket(ticket_id: str, db: Session = Depends(get_db)):
    """История всех запусков по заявке, от новых к старым."""
    return list_by_ticket(db, ticket_id)

@router.post("/{run_id}/events", response_model=EventRead)
def add_event_endpoint(run_id: int, data: EventIn, db: Session = Depends(get_db)):
    """Агент сообщает, что происходит с заявкой."""
    return add_event(db, run_id, data.type, data.message, data.payload)


@router.post("/{run_id}/request-approval", response_model=RunRead)
def request_approval_endpoint(run_id: int, data: ApprovalRequestIn,
                             db: Session = Depends(get_db)):
    """Робот запросил паузу для подтверждения."""
    try:
        return request_approval(db, run_id, data.message)
    except RunNotFound:
        raise HTTPException(status_code=404, detail="запуск не найден")
    except InvalidTransition:
        raise HTTPException(status_code=409, detail="запуск не в работе")


@router.post("/{run_id}/verify-step")
def verify_step_endpoint(run_id: int, data: StepVerifyIn,
                         db: Session = Depends(get_db)):
    """Агент сообщает: шаг выполнен, проверь его."""
    return verify_step(db, run_id, data.step_id, data.context)


@router.post("/{run_id}/finish", response_model=RunRead)
def finish_endpoint(run_id: int, data: CompleteIn, db: Session = Depends(get_db)):
    """Агент сообщает: все шаги выполнены, закрой запуск."""
    return finish_run(db, run_id, data.result)


@router.get("/{run_id}/card")
def card_endpoint(run_id: int, db: Session = Depends(get_db)):
    """Карточка заявки для специалиста."""
    return build_card(db, run_id)


@router.get("/{run_id}/events", response_model=list[EventRead])
def list_events(run_id: int, db: Session = Depends(get_db)):
    """События запуска — агенту нужно для продолжения после сбоя."""
    return list(db.scalars(
        select(Event).where(Event.run_id == run_id).order_by(Event.id)
    ).all())