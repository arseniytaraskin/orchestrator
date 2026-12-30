import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
import robots  # noqa: E402

OK_CODE = (
    "import sys, json;"
    "print('hello-out');"
    "print('warn-err', file=sys.stderr);"
    "json.dump(dict(ok=1), open(sys.argv[1], 'w'))"
)
FAIL_CODE = "import sys; print('before-crash'); sys.stderr.write('boom'); sys.exit(3)"


def _register(monkeypatch, tmp_path, code, name):
    monkeypatch.setattr(robots, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setitem(robots.ROBOTS, name, {
        "type": "command",
        "command": [sys.executable, "-c", code, str(tmp_path / "result.json")],
        "result_file": str(tmp_path / "result.json"),
        "timeout": 20,
    })
    return {"id": 7, "scenario_code": name, "ticket_id": "K-1", "params": {}}


def test_output_saved_on_success(tmp_path, monkeypatch):
    run = _register(monkeypatch, tmp_path, OK_CODE, "test.ok")
    robots.run_robot(run, "step")

    logs = list((tmp_path / "logs").glob("run7_*.log"))
    assert len(logs) == 1
    text = logs[0].read_text(encoding="utf-8")
    assert "hello-out" in text and "warn-err" in text


def test_output_saved_and_named_in_error(tmp_path, monkeypatch):
    run = _register(monkeypatch, tmp_path, FAIL_CODE, "test.fail")
    with pytest.raises(robots.RobotError) as exc:
        robots.run_robot(run, "step")

    assert "лог: run7_" in str(exc.value)
    log = next((tmp_path / "logs").glob("run7_*.log"))
    text = log.read_text(encoding="utf-8")
    assert "before-crash" in text and "boom" in text