# Реестр сценариев: единственная точка доступа к паспортам. Функции для возврата информации о сценариях из БД

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Scenario
from app.schemas import ScenarioCreate


class ScenarioNotFound(Exception):
    """Сценарий не найден."""


class ScenarioExists(Exception):
    """Сценарий с таким кодом уже зарегистрирован."""


def get_by_service(db: Session, service: str) -> Scenario:
    row = db.scalars(
        select(Scenario).where(Scenario.service == service, Scenario.is_active.is_(True))
    ).first()
    if row is None:
        raise ScenarioNotFound(service)
    return row


def get_by_code(db: Session, code: str) -> Scenario:
    row = db.scalars(select(Scenario).where(Scenario.code == code)).first()
    if row is None:
        raise ScenarioNotFound(code)
    return row


def list_all(db: Session) -> list[Scenario]:
    return list(db.scalars(select(Scenario).order_by(Scenario.code)).all())


def create_scenario(db: Session, payload: ScenarioCreate) -> Scenario:
    existing = db.scalars(select(Scenario).where(Scenario.code == payload.code)).first()
    if existing is not None:
        raise ScenarioExists(payload.code)

    scenario = Scenario(
        code=payload.code,
        service=payload.service,
        steps=[step.model_dump() for step in payload.steps],
        verifier=payload.verifier,
        approval_at=payload.approval_at,
        params_schema=payload.params_schema,
    )
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    return scenario
