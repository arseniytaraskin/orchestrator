import pytest

from request_validator.admin import add_artifact, add_problem_class
from request_validator.core import validate_request
from request_validator.db import db


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")


@pytest.fixture
def data():
    add_artifact("Телефон", r"\+7\d{10}")
    add_artifact("Лицевой счёт", r"\d{20}")

    add_problem_class(
        "Проблема с личным счётом",
        ["Телефон", "Лицевой счёт"],
    )


def test_all_data_present(data):
    text = "Телефон: +79991234567, лицевой счёт: 12345678901234567890"

    assert validate_request("Проблема с личным счётом", text) is True


def test_missing_data(data):
    text = "Телефон: +79991234567"

    result = validate_request("Проблема с личным счётом", text)

    assert result == (False, ["Лицевой счёт"])


def test_unknown_class(data):
    result = validate_request("Неизвестный класс", "Любой текст")

    assert result is True