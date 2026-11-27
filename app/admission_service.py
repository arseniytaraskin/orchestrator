from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import config
from app.admission import Context, Decision, Ticket, decide
from app.models import Decision as DecisionRow
from app.models import Scenario
from app.registry import ScenarioNotFound, get_by_service


def _runs_last_hour(db, service, now): #сколько заявок этой услуги уже запущено за последний час (для лимита)
    since = now - timedelta(hours=1)
    return len(db.scalars(select(DecisionRow).where(
        DecisionRow.service == service,
        DecisionRow.created_at >= since,
        DecisionRow.mode.in_(("auto", "approval")),
    )).all())


def _ticket_in_progress(db, ticket_id): # есть ли уже активный процесс по этому номеру заявки
    return db.scalars(select(DecisionRow).where(
        DecisionRow.ticket_id == ticket_id,
        DecisionRow.mode.in_(("auto", "approval")),
    )).first() is not None


def _snapshot(s: Scenario): # снимок паспорта робота, из БД возвращает JSON-структуру
    return {
        "code": s.code,
        "version": s.version,        # добавлено на этапе 3
        "service": s.service,
        "steps": s.steps,
        "verifier": s.verifier,
        "approval_at": s.approval_at,
        "is_active": s.is_active,
        "params_schema": s.params_schema or {},
    }


def decide_for_ticket(db, ticket, now=None): #принимает заявку и определяет ее допуск
    now = now or datetime.now(timezone.utc)
    try:
        snapshot = _snapshot(get_by_service(db, ticket.service))
    except ScenarioNotFound:
        snapshot = None

    ctx = Context(
        now=now,
        system_paused=config.SYSTEM_PAUSED,
        max_runs_per_hour=config.MAX_RUNS_PER_HOUR,
        runs_last_hour=_runs_last_hour(db, ticket.service, now),
        allowed_initiators=config.ALLOWED_INITIATORS,
        work_start=config.WORK_START,
        work_end=config.WORK_END,
        ticket_in_progress=_ticket_in_progress(db, ticket.ticket_id),
    )

    # ctx(Context) все данные для решения судьбы заявки

    decision = decide(ticket, snapshot, ctx) #по чеклисту выдает решение исходя из контекста
    decision.scenario_code = (snapshot or {}).get("code")
    decision.scenario_version = (snapshot or {}).get("version", 1)
    db.add(DecisionRow(
        ticket_id=ticket.ticket_id, service=ticket.service,
        scenario_code=(snapshot or {}).get("code"),
        mode=decision.mode, reason=decision.reason, checks=decision.checks,
    ))
    db.commit() # сохраняет решение в таблицу decisions (журнал допуска)
    return decision


"""
Context
«Условия среды» на момент решения: текущее время, аварийная пауза, лимит запусков в час, 
сколько уже запущено, разрешённые инициаторы, рабочее окно, есть ли дубль заявки. 
Всё это decide() проверяет по чек-листу.

Decision
Результат решения: режим (auto/approval/manual/reject), причина, словарь проверок (checks), 
привязанные параметры (bound_params), код и версия сценария. Именно bound_params из Decision
потом попадает в Run.params — это то место, где у тебя раньше был пустой query.

DecisionRow
Строка в таблице decisions — сохранённое решение в базе. 
Нужно для журнала: потом в карточке заявки видно, какой режим был выбран, 
почему и какие проверки прошли/не прошли.
"""