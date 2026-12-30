from datetime import timezone


def _as_utc(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def duration_seconds(started_at, finished_at):
    if started_at is None or finished_at is None:
        return None
    return round((_as_utc(finished_at) - _as_utc(started_at)).total_seconds(), 2)