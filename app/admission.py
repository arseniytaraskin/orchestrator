# функции Модуля допуска - ряд проверок определяющие дальнейшую судьбу обращения пользователя
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from app import verifiers

Mode = Literal["auto", "approval", "manual", "reject"]


@dataclass
class Ticket:
    ticket_id: str #номер заявки
    service: str #услуга
    payload: dict[str, Any] = field(default_factory=dict) #параметры от пользователя
    initiator: str | None = None #инициатор 


@dataclass
class Context: #условия среды, паузы, лимиты, окно, дубли
    now: datetime
    system_paused: bool = False
    max_runs_per_hour: int = 20
    runs_last_hour: int = 0
    allowed_initiators: list[str] = field(default_factory=list)
    work_start: int = 0
    work_end: int = 24
    ticket_in_progress: bool = False


@dataclass
class Decision: #вердикт: режим, проверки, параметры для робота
    mode: Mode
    reason: str
    checks: dict[str, bool]
    bound_params: dict[str, Any] = field(default_factory=dict)
    scenario_code: str | None = None
    scenario_version: int = 1


def bind_params(schema, payload): #берет паспорт робота и параметры заявки, сравнивает их, должны присуствовать все обязательные
    bound, missing = {}, []
    for name, rule in schema.items():
        rule = rule or {}
        value, path = None, rule.get("from")
        if path:
            if path.startswith("payload."):
                path = path[len("payload."):]
            value = payload
            for part in path.split("."):
                if isinstance(value, dict) and part in value:
                    value = value[part]
                else:
                    value = None
                    break
        else:
            value = payload.get(name)
        if value is None:
            value = rule.get("default")
        if value is None:
            if rule.get("required", False):
                missing.append(name)
            continue
        bound[name] = value
    return bound, missing

    # bound - словарь с найденными параметрами
    # missing - список обязательных, но отсуствующих полей

def decide(ticket: Ticket, scenario: dict | None, ctx: Context) -> Decision:
    # чек-лист из 9-ти проверок по порядку
    checks: dict[str, bool] = {}

    checks["scenario_exists"] = scenario is not None
    if scenario is None:
        return Decision("manual", f"нет сценария для услуги {ticket.service}", checks)

    scenario = dict(scenario)
    checks["scenario_active"] = bool(scenario.get("is_active", True))
    if not checks["scenario_active"]:
        return Decision("manual", "сценарий выключен администратором", checks)

    checks["system_running"] = not ctx.system_paused
    if not checks["system_running"]:
        return Decision("reject", "система на аварийной паузе", checks)

    checks["within_rate_limit"] = ctx.runs_last_hour < ctx.max_runs_per_hour
    if not checks["within_rate_limit"]:
        return Decision("reject", f"превышен лимит запусков: {ctx.max_runs_per_hour} в час", checks)

    checks["initiator_allowed"] = not ctx.allowed_initiators or ticket.initiator in ctx.allowed_initiators
    if not checks["initiator_allowed"]:
        return Decision("reject", f"у инициатора {ticket.initiator} нет полномочий", checks)

    schema = scenario.get("params_schema") or {}
    if not schema:
        params = dict(ticket.payload or {})
        missing = []
    else:
        params, missing = bind_params(schema, ticket.payload)
    checks["params_present"] = not missing
    if missing:
        return Decision("manual", f"не хватает параметров: {', '.join(missing)}", checks)

    names = [scenario.get("verifier")] + [s.get("verify") for s in scenario.get("steps", [])]
    checks["verifier_exists"] = all(verifiers.exists(n) for n in names)
    if not checks["verifier_exists"]:
        return Decision("manual", "проверка результата не зарегистрирована", checks)

    checks["not_duplicate"] = not ctx.ticket_in_progress
    if not checks["not_duplicate"]:
        return Decision("manual", "заявка уже в работе", checks)

    checks["within_work_window"] = ctx.work_start <= ctx.now.hour < ctx.work_end
    if not checks["within_work_window"]:
        return Decision("manual", f"вне окна регламента {ctx.work_start}:00–{ctx.work_end}:00", checks)

    needs_approval = bool(scenario.get("approval_at")) or any(
        s.get("mode") == "approval" for s in scenario.get("steps", [])
    )
    if needs_approval:
        return Decision("approval", "требуется подтверждение человека", checks, params)
    return Decision("auto", "все условия выполнены", checks, params)

"""
Чек-лист из 9 проверок, по порядку:

Паспорт существует? Нет → manual.

Паспорт активен? Нет → manual.

Система не на паузе? Пауза → reject.

Лимит запусков не превышен? Превышен → reject.

Инициатор допущен? Нет → reject.

Все параметры на месте? (bind_params) Нет → manual.

Все проверки зарегистрированы? (verifiers.exists) Нет → manual.

Нет дубля заявки? Есть → manual.

В рабочем окне? Нет → manual.
"""