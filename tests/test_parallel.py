"""Параллельный захват: PAR-01, PAR-02, PAR-03, PAR-07."""


import threading


from app.queue import claim_next



def _claim_in_thread(session_factory, worker, results, barrier=None):
    """Агент в отдельном потоке: своя сессия, один захват."""
    session = session_factory()
    try:
        if barrier is not None:
            barrier.wait(timeout=10)
        run = claim_next(session, worker)
        results.append(None if run is None else run.id)
    finally:
        session.close()



def test_two_threads_get_different_runs(session_factory, make_run):
    """PAR-01: два потока одновременно не получают одну и ту же заявку."""
    make_run(ticket_id="A")
    make_run(ticket_id="B")

    results = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_claim_in_thread,
            args=(session_factory, f"agent-{i}", results, barrier),
        )
        for i in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert all(t.is_alive() is False for t in threads)
    claimed = [r for r in results if r is not None]
    assert len(claimed) == 2
    assert len(set(claimed)) == 2  # ни одной заявки дважды



def test_five_threads_three_runs(session_factory, make_run):
    """PAR-02: пять агентов на три заявки — три захвата, два None."""
    for i in range(3):
        make_run(ticket_id=f"T-{i}")

    results = []
    barrier = threading.Barrier(5)
    threads = [
        threading.Thread(
            target=_claim_in_thread,
            args=(session_factory, f"agent-{i}", results, barrier),
        )
        for i in range(5)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    claimed = [r for r in results if r is not None]
    assert len(claimed) == 3
    assert len(set(claimed)) == 3
    assert results.count(None) == 2



def test_claim_retries_on_collision(session_factory, make_run):
    """PAR-03: при столкновении агент пробует следующую заявку, а не спит."""
    for i in range(10):
        make_run(ticket_id=f"T-{i}")

    results = []
    barrier = threading.Barrier(5)
    threads = [
        threading.Thread(
            target=_claim_in_thread,
            args=(session_factory, f"agent-{i}", results, barrier),
        )
        for i in range(5)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    claimed = [r for r in results if r is not None]
    assert len(claimed) == 5
    assert len(set(claimed)) == 5



def test_no_more_than_concurrency_running(session_factory, make_run):
    """PAR-07: одновременно в running не больше заявок, чем слотов."""
    for i in range(10):
        make_run(ticket_id=f"T-{i}")

    session = session_factory()
    try:
        for i in range(3):
            assert claim_next(session, f"agent-{i}") is not None

        from app.models import Run
        from sqlalchemy import select

        running = session.scalars(
            select(Run).where(Run.status == "running")
        ).all()
        assert len(running) == 3
    finally:
        session.close()
