import logging
import re

from .db import get_connection

logger = logging.getLogger(__name__)


def validate_request(problem_class: str, text: str):
    normalized_text = re.sub(r"\s+", " ", text).strip()

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT a.artifact_name, a.regex_pattern
            FROM class_artifacts ca
            JOIN artifacts a ON a.artifact_id = ca.artifact_id
            WHERE ca.class_name = ?
            ORDER BY a.artifact_id
            """,
            (problem_class,),
        ).fetchall()

    if not rows:
        logger.warning(
            "Класс '%s' не найден в БД. Проверка пропущена.",
            problem_class,
        )
        return True

    missing = [
        row["artifact_name"]
        for row in rows
        if not re.search(row["regex_pattern"], normalized_text, re.IGNORECASE)
    ]

    return (False, missing) if missing else True