from datetime import datetime
from typing import Any, Literal
from datetime import datetime
from pydantic import computed_field

from app.timing import duration_seconds as calc_duration
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Step(BaseModel):
    id: str = Field(min_length=1, max_length=50)
    mode: Literal["auto", "approval"] = "auto"
    verify: str | None = None
    params: list[str] = Field(default_factory=list)
    idempotent: bool = True


class ScenarioCreate(BaseModel):
    code: str = Field(min_length=3, max_length=100)
    service: str = Field(min_length=2, max_length=100)
    steps: list[Step] = Field(min_length=1)
    verifier: str = Field(min_length=1, max_length=100)
    approval_at: str | None = None
    params_schema: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=86400)

    @model_validator(mode="after")
    def params_are_declared(self) -> "ScenarioCreate":
        required = set(self.params_schema.keys())
        used = {name for step in self.steps for name in step.params}
        unknown = used - required
        if unknown:
            raise ValueError(f"параметры не описаны в params_schema: {sorted(unknown)}")
        return self

    @field_validator("steps")
    @classmethod
    def steps_are_unique(cls, value: list[Step]) -> list[Step]:
        ids = [step.id for step in value]
        if len(ids) != len(set(ids)):
            raise ValueError("идентификаторы шагов должны быть уникальны")
        return value

    @model_validator(mode="after")
    def approval_step_exists(self) -> "ScenarioCreate":
        if self.approval_at is None:
            return self
        ids = {step.id for step in self.steps}
        if self.approval_at not in ids:
            raise ValueError("approval_at должен указывать на существующий шаг")
        return self


class ScenarioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    service: str
    params_schema: dict = {}
    version: int
    steps: list[dict]
    verifier: str
    approval_at: str | None
    is_active: bool

class TicketIn(BaseModel):
    ticket_id: str = Field(min_length=1, max_length=100)
    service: str = Field(min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    initiator: str | None = None


class DecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticket_id: str
    service: str
    scenario_code: str | None
    mode: str
    reason: str
    checks: dict[str, bool]

class ClaimIn(BaseModel):
    worker: str = Field(min_length=1, max_length=100)


class CompleteIn(BaseModel):
    result: dict[str, Any] = Field(default_factory=dict)


class FailIn(BaseModel):
    error: str = Field(min_length=1, max_length=500)
    retryable: bool = True


class ApprovalIn(BaseModel):
    approved: bool
    approved_by: str | None = None


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: str
    service: str
    scenario_code: str
    status: str
    mode: str
    params: dict[str, Any]
    attempts: int
    max_attempts: int
    worker: str | None
    error: str | None
    result: dict[str, Any]

    started_at: datetime | None = None
    finished_at: datetime | None = None

    @computed_field
    @property
    def duration_seconds(self) -> float | None:
        return calc_duration(self.started_at, self.finished_at)

class EventIn(BaseModel):
    type: str = Field(min_length=1, max_length=50)
    message: str | None = Field(default=None, max_length=500)
    payload: dict[str, Any] = Field(default_factory=dict)


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    type: str
    message: str | None
    payload: dict[str, Any]
    created_at: datetime


class ApprovalRequestIn(BaseModel):
    message: str = Field(default="", max_length=500)

class StepVerifyIn(BaseModel):
    step_id: str = Field(min_length=1, max_length=50)
    context: dict[str, Any] = Field(default_factory=dict)