from sqlalchemy import inspect, text

from app.db import engine

NEW_COLUMNS = {
    "scenarios": {
        "params_schema": "JSON",
        "idempotency_key": "VARCHAR(100)",
        "timeout_seconds": "INTEGER",
        "current_step": "VARCHAR(50)",
    },
}


def add_missing_columns():
    added, inspector = [], inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table, columns in NEW_COLUMNS.items():
            if table not in tables:
                continue
            current = {c["name"] for c in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in current:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
                    added.append(f"{table}.{name}")
    return added


if __name__ == "__main__":
    print("добавлены поля:", add_missing_columns() or "нет")