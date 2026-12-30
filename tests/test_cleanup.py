import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
import agent  # noqa: E402


def test_cleanup_removes_only_old_chrome_dirs(tmp_path):
    old = tmp_path / "chrome_profile_old"
    old.mkdir()
    (old / "data.txt").write_text("x")

    fresh = tmp_path / "chrome_profile_fresh"
    fresh.mkdir()

    foreign = tmp_path / "other_old"
    foreign.mkdir()

    past = time.time() - 48 * 3600
    os.utime(old, (past, past))
    os.utime(foreign, (past, past))

    removed = agent.cleanup_temp_dirs(tmp_path, max_age=24 * 3600)

    assert removed == 1
    assert not old.exists()      
    assert fresh.exists()        
    assert foreign.exists()      