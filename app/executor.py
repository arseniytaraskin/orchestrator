from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import verifiers
from app.models import Decision, Event, Run
from app.queue import _get, add_event, complete, fail
from app.registry import get_by_code


def _now():
    return datetime.now(timezone.utc)


def verify_step(db: Session, run_id: int, step_id: str, context: dict) -> dict:
    """Проверяет один шаг по внешнему признаку и фиксирует результат."""
    run = _get(db, run_id)
    scenario = get_by_code(db, run.scenario_code)

    step = next((s for s in scenario.steps if s["id"] == step_id), None)
    if step is None:
        return {"ok": False, "reason": f"шаг {step_id} не найден в паспорте"}

    verifier = step.get("verify")
    if verifier is None:
        ok, reason = True, "шаг без проверки"
    else:
        ok = verifiers.run(verifier, context)
        reason = "проверка пройдена" if ok else f"проверка {verifier} не пройдена"

    add_event(
        db, run_id,
        "step_completed" if ok else "step_failed",
        f"шаг {step_id}: {reason}",
        {"step_id": step_id, "verifier": verifier},
    )
    return {"ok": ok, "reason": reason, "verifier": verifier}


def finish_run(db: Session, run_id: int, result: dict) -> Run:
    """Финальная проверка и закрытие запуска."""
    run = _get(db, run_id)
    scenario = get_by_code(db, run.scenario_code)

    context = {**(run.params or {}), **(result or {})}
    ok = verifiers.run(scenario.verifier, context)

    if ok:
        add_event(db, run_id, "verified", "финальная проверка пройдена")
        return complete(db, run_id, result)

    return fail(
        db, run_id,
        f"финальная проверка {scenario.verifier} не пройдена",
    )


def build_card(db: Session, run_id: int) -> dict:
    """Карточка заявки: всё, что с ней произошло, в одном ответе."""
    run = _get(db, run_id)
    events = db.scalars(
        select(Event).where(Event.run_id == run_id).order_by(Event.id)
    ).all()
    decision = db.scalars(
        select(Decision)
        .where(Decision.ticket_id == run.ticket_id)
        .order_by(Decision.id.desc())
    ).first()

    return {
        "run": {
            "id": run.id,
            "ticket_id": run.ticket_id,
            "service": run.service,
            "scenario_code": run.scenario_code,
            "status": run.status,
            "current_step": run.current_step,
            "attempts": run.attempts,
            "params": run.params,
            "result": run.result,
            "error": run.error,
        },
        "decision": {
            "mode": decision.mode,
            "reason": decision.reason,
            "checks": decision.checks,
        } if decision else None,
        "events": [
            {"type": e.type, "message": e.message, "at": e.created_at.isoformat()}
            for e in events
        ],
    }