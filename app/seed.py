"""Базовые сценарии для локальной проверки."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Scenario


SEED = [
    {
        "code": "portal.transfer_case",
        "service": "case_transfer",
        "verifier": "case_transferred",
        "approval_at": None,
        "idempotency_key": "ticket.id",
        "timeout_seconds": 900,
        "params_schema": {
            "case_id": {"from": "payload.case_id", "required": True},
            "target_db": {"default": "cases"},
        },
        "steps": [
            {"id": "run", "mode": "auto", "verify": "case_transferred",
             "params": ["case_id"], "idempotent": True},
        ],
    },
    {
        "code": "report.build_daily",
        "service": "reporting",
        "verifier": "report_is_correct",
        "approval_at": "publish_report",
        "timeout_seconds": 600,
        "params_schema": {
            "inbox": {"default": "inbox"},
            "outbox": {"default": "outbox"},
            "date": {"from": "payload.date", "required": True},
        },
        "steps": [
            {"id": "scan_inbox", "mode": "auto", "verify": "files_found",
             "params": ["inbox"], "idempotent": True},
            {"id": "validate_columns", "mode": "auto", "verify": "columns_present",
             "params": ["inbox"], "idempotent": True},
            {"id": "build_report", "mode": "auto", "verify": "report_created",
             "params": ["inbox", "date"], "idempotent": True},
            {"id": "publish_report", "mode": "approval", "verify": "report_is_correct",
             "params": ["outbox", "date"], "idempotent": True},
        ],
    },
    {
        "code": "applications.delete",
        "service": "applications",
        "verifier": "status_is_deleted",
        "approval_at": "mark_deleted",
        "params_schema": {
            "application_id": {"from": "payload.application_id", "required": True},
        },
        "steps": [
            {"id": "read_status", "mode": "auto", "verify": "status_allows_delete",
             "params": ["application_id"], "idempotent": True},
            {"id": "mark_deleted", "mode": "approval", "verify": "status_is_deleted",
             "params": ["application_id"], "idempotent": True},
        ],
    },
]


def seed_into(db: Session) -> None:
    """Идемпотентно добавляет базовые сценарии в переданную сессию."""
    for item in SEED:
        exists = db.scalars(select(Scenario).where(Scenario.code == item["code"])).first()
        if exists is None:
            db.add(Scenario(**item))
    db.commit()


def seed_scenarios() -> None:
    with SessionLocal() as db:
        seed_into(db)