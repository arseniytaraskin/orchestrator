import pytest

from app.registry import (
    ScenarioExists,
    ScenarioNotFound,
    create_scenario,
    get_by_code,
    get_by_service,
    list_all,
)
from app.schemas import ScenarioCreate


def payload(code="demo.run", service="demo"):
    return ScenarioCreate(
        code=code,
        service=service,
        steps=[{"id": "one"}, {"id": "two", "mode": "approval"}],
        verifier="demo_ok",
        approval_at="two",
    )


def test_create_scenario(db_session):
    scenario = create_scenario(db_session, payload())
    assert scenario.code == "demo.run"
    assert len(scenario.steps) == 2
    assert scenario.version == 1


def test_find_by_service(db_session):
    create_scenario(db_session, payload())
    found = get_by_service(db_session, "demo")
    assert found.code == "demo.run"


def test_find_by_code(db_session):
    create_scenario(db_session, payload())
    assert get_by_code(db_session, "demo.run").service == "demo"


def test_unknown_scenario(db_session):
    with pytest.raises(ScenarioNotFound):
        get_by_service(db_session, "missing")


def test_duplicate_code(db_session):
    create_scenario(db_session, payload())
    with pytest.raises(ScenarioExists):
        create_scenario(db_session, payload())


def test_list_all(db_session):
    create_scenario(db_session, payload("a.one", "a"))
    create_scenario(db_session, payload("b.two", "b"))
    assert [s.code for s in list_all(db_session)] == ["a.one", "b.two"]
