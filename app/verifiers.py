# здесь находятся функции верификации - независимая проверка результат работы робота

import json
from pathlib import Path
from typing import Any, Callable
import math

VerifyFn = Callable[[dict[str, Any]], bool]


def report_is_correct(ctx): return bool(ctx.get("report_rows")) and bool(ctx.get("report_columns_ok"))
def report_created(ctx): return bool(ctx.get("report_path"))
def files_found(ctx): return bool(ctx.get("files"))
def columns_present(ctx): return bool(ctx.get("columns_ok"))
def status_is_deleted(ctx): return ctx.get("status") == "deleted"
def status_allows_delete(ctx): return ctx.get("status") in ("new", "open")
def case_transferred(ctx): return bool(ctx.get("case_in_db")) and bool(ctx.get("protocol_path"))

def verify_search_results_saved(ctx: dict[str, Any]) -> bool:
    """Проверяет результаты поиска, переданные агентом."""
    results = ctx.get("results")
    found = ctx.get("found")

    return (
        isinstance(results, list)
        and isinstance(found, int)
        and found > 0
        and len(results) > 0
    )

def exchange_rate_received(ctx: dict) -> bool:
    rate = ctx.get("rate")
    response = ctx.get("api_response")

    return (
        ctx.get("status") == "ok"
        and ctx.get("http_status") == 200
        and isinstance(ctx.get("base"), str)
        and isinstance(ctx.get("target"), str)
        and ctx["base"] != ctx["target"]
        and isinstance(rate, (int, float))
        and not isinstance(rate, bool)
        and math.isfinite(rate)
        and rate > 0
        and isinstance(response, dict)
        and response.get("rate") == rate
    )

REGISTRY = {
    "report_is_correct": report_is_correct,
    "report_created": report_created,
    "files_found": files_found,
    "columns_present": columns_present,
    "status_is_deleted": status_is_deleted,
    "status_allows_delete": status_allows_delete,
    "case_transferred": case_transferred,
    "search_results_saved": verify_search_results_saved,
    "exchange_rate_received": exchange_rate_received,
}


def exists(name):
    return bool(name) and name in REGISTRY


def run(name, ctx):
    return REGISTRY[name](ctx)