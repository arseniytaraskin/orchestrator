import pytest
from pydantic import ValidationError

from app.schemas import ScenarioCreate


def test_empty_steps_rejected():
    with pytest.raises(ValidationError):
        ScenarioCreate(code="x.y", service="x", steps=[], verifier="v")


def test_duplicate_step_ids_rejected():
    with pytest.raises(ValidationError):
        ScenarioCreate(
            code="x.y",
            service="x",
            steps=[{"id": "one"}, {"id": "one"}],
            verifier="v",
        )


def test_approval_at_must_exist():
    with pytest.raises(ValidationError):
        ScenarioCreate(
            code="x.y",
            service="x",
            steps=[{"id": "one"}],
            verifier="v",
            approval_at="missing",
        )


def test_unknown_mode_rejected():
    with pytest.raises(ValidationError):
        ScenarioCreate(
            code="x.y",
            service="x",
            steps=[{"id": "one", "mode": "auto_magic"}],
            verifier="v",
        )
