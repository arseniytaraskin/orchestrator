from datetime import datetime, timedelta, timezone

from app.timing import duration_seconds


def test_duration_between_two_points():
    start = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
    assert duration_seconds(start, start + timedelta(seconds=75.5)) == 75.5


def test_duration_mixed_naive_and_aware():
    aware = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
    naive = datetime(2026, 12, 30, 12, 0, 10)
    assert duration_seconds(aware, naive) == 10.0


def test_duration_unknown_while_running():
    assert duration_seconds(datetime(2026, 12, 30), None) is None
    assert duration_seconds(None, None) is None