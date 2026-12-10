from .db import get_connection


def add_artifact(name: str, regex_pattern: str) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO artifacts (artifact_name, regex_pattern)
            VALUES (?, ?)
            ON CONFLICT(artifact_name) DO UPDATE SET
                regex_pattern = excluded.regex_pattern
            """,
            (name, regex_pattern),
        )
        conn.commit()


def add_problem_class(
    class_name: str,
    artifact_names: list[str],
    description: str | None = None,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO problem_classes (class_name, description)
            VALUES (?, ?)
            ON CONFLICT(class_name) DO UPDATE SET
                description = excluded.description
            """,
            (class_name, description),
        )

        for artifact_name in artifact_names:
            row = conn.execute(
                "SELECT artifact_id FROM artifacts WHERE artifact_name = ?",
                (artifact_name,),
            ).fetchone()

            if row is None:
                raise ValueError(f"Артефакт '{artifact_name}' не найден")

            conn.execute(
                """
                INSERT OR IGNORE INTO class_artifacts
                    (class_name, artifact_id)
                VALUES (?, ?)
                """,
                (class_name, row["artifact_id"]),
            )

        conn.commit()