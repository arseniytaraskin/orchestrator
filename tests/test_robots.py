import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
import robots  # noqa: E402

PARENT = """
import subprocess, sys, time, pathlib
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
pathlib.Path(sys.argv[1]).write_text(str(child.pid))
time.sleep(120)
"""


@pytest.mark.skipif(os.name != "nt", reason="проверка для Windows")
def test_timeout_kills_process_tree(tmp_path, monkeypatch):
    script = tmp_path / "parent.py"
    script.write_text(PARENT, encoding="utf-8")
    pid_file = tmp_path / "child.pid"

    monkeypatch.setitem(robots.ROBOTS, "test.tree", {
        "type": "command",
        "command": [sys.executable, str(script), str(pid_file)],
        "result_file": str(tmp_path / "result.json"),
        "timeout": 3,
    })
    run = {"scenario_code": "test.tree", "ticket_id": "K-1", "params": {}}

    started = time.time()
    with pytest.raises(robots.RobotError):
        robots.run_robot(run, "step")
    assert time.time() - started < 20  # вернулись быстро, не ждали внука

    child_pid = int(pid_file.read_text())
    time.sleep(1)
    out = subprocess.run(
        ["tasklist", "/FI", f"PID eq {child_pid}"],
        capture_output=True, text=True,
    ).stdout
    assert str(child_pid) not in out