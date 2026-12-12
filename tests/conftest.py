import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# изолированная БД до импорта приложения
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_into  # noqa: E402


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as session:
        yield session


@pytest.fixture()
def client(db_session):
    seed_into(db_session)

    def override():
        yield db_session

    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def engine(tmp_path):
    """Отдельный файл SQLite на каждый тест."""
    url = f"sqlite:///{tmp_path / 'test.db'}"
    eng = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 5},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _pragma(connection, record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def db(engine):
    """Сессия для однопоточных тестов."""
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = Session()
    yield session
    session.close()


@pytest.fixture()
def session_factory(engine):
    """Фабрика сессий для тестов параллельности."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def make_run(db):
    """Создаёт запуск с разумными значениями по умолчанию."""
    from app.models import Run

    def _make(**kwargs):
        defaults = dict(
            ticket_id="T-1",
            service="web_search",
            scenario_code="web.search_results",
            scenario_version=1,
            mode="auto",
            status="pending",
            params={"query": "тест"},
            max_attempts=3,
            priority=0,
            attempts=0,
        )
        defaults.update(kwargs)
        run = Run(**defaults)
        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    return _make