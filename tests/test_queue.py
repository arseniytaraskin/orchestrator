from datetime import datetime, timedelta, timezone
import pytest
from app import config
from app.models import Run
from app.queue import (
    InvalidTransition,
    claim_next,
    complete,
    fail,
    recover_stale,
)

from app.models import Run
from app.queue import stats


def test_claim_single_run(db, make_run):
    """QUE-01: захват переводит заявку в running и фиксирует исполнителя."""
    run = make_run()
    claimed = claim_next(db, "agent-01")

    assert claimed is not None
    assert claimed.id == run.id
    assert claimed.status == "running"
    assert claimed.worker == "agent-01"
    assert claimed.attempts == 1
    assert claimed.started_at is not None
    assert claimed.heartbeat_at is not None



def test_claim_empty_queue(db):
    """QUE-02: пустая очередь — None, без исключений."""
    assert claim_next(db, "agent-01") is None



def test_claim_priority(db, make_run):
    """QUE-03: заявка с большим приоритетом берётся первой."""
    make_run(ticket_id="LOW", priority=1)
    high = make_run(ticket_id="HIGH", priority=10)

    claimed = claim_next(db, "agent-01")

    assert claimed.id == high.id



def test_claim_same_priority_by_id(db, make_run):
    """QUE-04: при равном приоритете первой берётся заявка с меньшим id."""
    first = make_run(ticket_id="A", priority=0)
    make_run(ticket_id="B", priority=0)

    claimed = claim_next(db, "agent-01")

    assert claimed.id == first.id



def test_claim_respects_next_attempt(db, make_run):
    """QUE-05: заявка с отложенным повтором пока не выдаётся."""
    future = datetime.now(timezone.utc) + timedelta(minutes=10)
    make_run(next_attempt_at=future)

    assert claim_next(db, "agent-01") is None



def test_complete_run(db, make_run):
    """QUE-06: успешное завершение сохраняет результат и время."""
    run = make_run()
    claim_next(db, "agent-01")

    done = complete(db, run.id, {"found": 3})

    assert done.status == "done"
    assert done.result == {"found": 3}
    assert done.finished_at is not None



def test_invalid_transition(db, make_run):
    """QUE-07: нельзя завершить заявку, которая не выполняется."""
    run = make_run()  # статус pending

    with pytest.raises(InvalidTransition):
        complete(db, run.id, {"found": 1})



def test_fail_with_retries_left(db, make_run):
    """QUE-08: при остатке попыток заявка возвращается в очередь с задержкой."""
    run = make_run(max_attempts=3)
    claim_next(db, "agent-01")

    failed = fail(db, run.id, "временный сбой")

    assert failed.status == "pending"
    assert failed.worker is None
    assert failed.next_attempt_at is not None

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    assert failed.next_attempt_at > now_naive


def test_fail_without_retries(db, make_run):
    """QUE-09: исчерпание попыток закрывает заявку как failed."""
    run = make_run(max_attempts=1)
    claim_next(db, "agent-01")  # attempts становится 1

    failed = fail(db, run.id, "постоянный сбой")

    assert failed.status == "failed"
    assert failed.finished_at is not None
    assert "постоянный сбой" in failed.error



def test_recover_stale(db, make_run):
    """QUE-10: запуск без heartbeat дольше лимита возвращается в очередь."""
    run = make_run(max_attempts=3)
    claim_next(db, "agent-01")

    old = datetime.now(timezone.utc) - timedelta(seconds=config.STALE_TIMEOUT + 60)
    run = db.get(Run, run.id)
    run.heartbeat_at = old
    db.commit()

    restored = recover_stale(db)

    assert restored == 1
    db.refresh(run)
    assert run.status == "pending"

def test_fail_non_retryable(db, make_run):
    """Безнадёжная ошибка закрывает заявку сразу, даже если попытки остались."""
    run = make_run(max_attempts=3)
    claim_next(db, "agent-01")

    failed = fail(db, run.id, "не передан параметр", retryable=False)

    assert failed.status == "failed"
    assert failed.finished_at is not None
    assert failed.next_attempt_at is None

def test_stats_counts_by_status(db):
    for status in ["pending", "pending", "running", "done"]:
        db.add(Run(ticket_id="K", service="s", scenario_code="c",
                   mode="auto", status=status))
    db.commit()

    assert stats(db) == {"pending": 2, "running": 1, "done": 1}


def test_stats_empty(db):
    assert stats(db) == {}
