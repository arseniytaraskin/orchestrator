from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, select, update
from app import config
#from app.api.queue import add_event
from app.models import Event, Run



class RunNotFound(Exception):
    pass



class InvalidTransition(Exception):
    pass



ACTIVE = ("pending", "running", "waiting_approval")


# проверяет, остались ли попытки
def should_retry(attempts: int, max_attempts: int) -> bool:
    return attempts < max_attempts


# создает запуск для обращения, если auto или approval
def enqueue(db, ticket, decision, scenario):
    if decision.mode not in ("auto", "approval"): # если режим не auto или не approval, заявка дальше на роботов не назначается
        return None
    active = db.scalars(select(Run).where(
        Run.ticket_id == ticket.ticket_id, Run.status.in_(ACTIVE)
    )).first()
    if active is not None:
        return active
    run = Run(
        ticket_id=ticket.ticket_id,
        service=ticket.service,
        scenario_code=scenario["code"],
        scenario_version=scenario.get("version", 1),
        mode=decision.mode,
        status="waiting_approval" if decision.mode == "approval" else "pending",
        params=decision.bound_params,
        max_attempts=config.MAX_ATTEMPTS,
        priority=scenario.get("priority", 0),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def claim_next(db, worker: str, now=None, tries: int = 5):
    """
    Выбирает доступный запуск pending: сначала с большим приоритетом,
    затем с меньшим ID. Пытается закрепить его за агентом, переводит в running,
    записывает время начала, сбрасывает время окончания и увеличивает счётчик попыток.
    При столкновении с другим агентом пробует следующего кандидата.
    """
    now = now or datetime.now(timezone.utc)


    for _ in range(tries):
        candidate = db.scalars(
            select(Run).where(
                Run.status == "pending",
                or_(Run.next_attempt_at.is_(None), Run.next_attempt_at <= now),
            ).order_by(Run.priority.desc(), Run.id)
        ).first()


        if candidate is None:
            return None

        result = db.execute(
            update(Run).where(Run.id == candidate.id, Run.status == "pending").values(
                status="running", worker=worker, started_at=now,
                finished_at=None,
                heartbeat_at=now, attempts=Run.attempts + 1,
            )
        )
        db.commit()


        if result.rowcount:
            db.refresh(candidate)
            return candidate


        # кандидата забрал другой поток — пробуем следующего
        db.expire_all()


    return None



def _get(db, run_id): #находит запуск по id
    run = db.get(Run, run_id)
    if run is None:
        raise RunNotFound(run_id)
    return run

def get_by_ticket(db, ticket_id: str, active_only: bool = False):
    """Последний запуск по заявке (или последний активный)."""
    query = select(Run).where(Run.ticket_id == ticket_id)
    if active_only:
        query = query.where(Run.status.in_(ACTIVE))
    return db.scalars(query.order_by(Run.id.desc())).first()


def list_by_ticket(db, ticket_id: str):
    """Все запуски по заявке, от новых к старым."""
    return db.scalars(
        select(Run).where(Run.ticket_id == ticket_id).order_by(Run.id.desc())
    ).all()

def heartbeat(db, run_id, worker=None, now=None): #обновляет время последнего сигнала активности
    now = now or datetime.now(timezone.utc)
    run = _get(db, run_id)
    if run.status not in ("running", "waiting_approval"):
        raise InvalidTransition(run.status)
    run.heartbeat_at = now
    if worker:
        run.worker = worker
    db.commit()
    return run



def complete(db, run_id, result=None, now=None): #завершает запуск, устаналивает done и сохраняет результат со временем окончания
    now = now or datetime.now(timezone.utc)
    run = _get(db, run_id)
    if run.status not in ("running", "waiting_approval"):
        raise InvalidTransition(run.status)
    run.status = "done"
    run.result = result or {}
    run.finished_at = now
    db.commit()
    db.refresh(run)
    return run



def fail(db, run_id, error: str, now=None, retryable: bool = True):
    """Сохраняет ошибку. Если попытки остались и ошибка повторяемая — запуск вернётся в очередь."""
    now = now or datetime.now(timezone.utc)
    run = _get(db, run_id)
    if run.status not in ("running", "waiting_approval"):
        raise InvalidTransition(run.status)
    run.error = (error or "")[:500]
    if retryable and should_retry(run.attempts, run.max_attempts):
        run.status = "pending"
        run.worker = None
        run.started_at = None
        run.next_attempt_at = now + timedelta(seconds=config.RETRY_DELAY * run.attempts)
    else:
        run.status = "failed"
        run.finished_at = now
    db.commit()
    db.refresh(run)
    return run



def approve(db, run_id, approved: bool, approved_by=None, now=None):
    """Решение человека по запуску, который ждёт подтверждения."""
    now = now or datetime.now(timezone.utc)
    run = _get(db, run_id)
    if run.status != "waiting_approval":
        raise InvalidTransition(run.status)


    if approved:
        # если робот уже начинал — продолжает, если нет — становится доступен исполнителю
        run.status = "running" if run.started_at else "pending"
        run.approved_at = now
        run.approved_by = approved_by
        add_event(db, run_id, "approval_granted", f"подтвердил: {approved_by}")
    else:
        run.status = "cancelled"
        run.finished_at = now
        add_event(db, run_id, "approval_rejected", f"отклонил: {approved_by}")


    db.commit()
    db.refresh(run)
    return run



def recover_stale(db, timeout_seconds=None, now=None): #находит те запуски, где давно не было активностей, если есть еще попытки, то возвращает в очередь, иначе возвращает failed
    now = now or datetime.now(timezone.utc)
    timeout_seconds = timeout_seconds or config.STALE_TIMEOUT
    border = now - timedelta(seconds=timeout_seconds)
    stale = db.scalars(select(Run).where(
        Run.status == "running", Run.heartbeat_at < border
    )).all()
    restored = 0
    for run in stale:
        run.error = "нет признаков жизни дольше лимита"
        if should_retry(run.attempts, run.max_attempts):
            run.status = "pending"
            run.worker = None
            run.started_at = None
            restored += 1
        else:
            run.status = "failed"
            run.finished_at = now
    db.commit()
    return restored



def stats(db): #считает количество запусков в каждом статусе одним запросом
    rows = db.execute(
        select(Run.status, func.count()).group_by(Run.status)
    ).all()
    return {status: count for status, count in rows}


def add_event(db, run_id, type_, message=None, payload=None): #добавляет запись в журнал событий
    """Записывает событие в журнал запуска."""
    event = Event(
        run_id=run_id, type=type_, message=message, payload=payload or {}
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event



def request_approval(db, run_id, message="", now=None):
    """Робот запросил паузу: запуск переходит в ожидание человека."""
    now = now or datetime.now(timezone.utc)
    run = _get(db, run_id)
    if run.status != "running":
        raise InvalidTransition(run.status)
    run.status = "waiting_approval"
    db.commit()
    add_event(db, run_id, "approval_requested", message)
    return run