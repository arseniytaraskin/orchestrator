from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).with_name("request_validator.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS problem_classes (
            class_name TEXT PRIMARY KEY,
            description TEXT
        );

        CREATE TABLE IF NOT EXISTS artifacts (
            artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
            artifact_name TEXT NOT NULL UNIQUE,
            regex_pattern TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS class_artifacts (
            class_name TEXT NOT NULL,
            artifact_id INTEGER NOT NULL,
            PRIMARY KEY (class_name, artifact_id),
            FOREIGN KEY (class_name)
                REFERENCES problem_classes(class_name) ON DELETE CASCADE,
            FOREIGN KEY (artifact_id)
                REFERENCES artifacts(artifact_id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()