"""Адаптеры роботов: как запустить конкретного робота на этой машине."""

import json
import subprocess
import time
from pathlib import Path
import os
import re
import time

LOG_DIR = Path(os.getenv("ROBOT_LOG_DIR", Path(__file__).resolve().parent / "logs"))
LOG_MAX_AGE_DAYS = int(os.getenv("LOG_MAX_AGE_DAYS", "14"))
LOG_MAX_CHARS = 200_000


def _save_output(run, step_id, stdout, stderr, outcome):
    """Сохраняет вывод робота в файл. Сбой записи не должен ломать запуск."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        step = re.sub(r"[^\w.-]", "_", str(step_id))
        stamp = time.strftime("%Y%m%d_%H%M%S")
        path = LOG_DIR / f"run{run['id']}_{step}_{stamp}.log"
        path.write_text(
            f"# сценарий: {run.get('scenario_code')}\n"
            f"# заявка: {run.get('ticket_id')}\n"
            f"# итог: {outcome}\n\n"
            f"--- stdout ---\n{(stdout or '')[-LOG_MAX_CHARS:]}\n"
            f"--- stderr ---\n{(stderr or '')[-LOG_MAX_CHARS:]}\n",
            encoding="utf-8",
        )
        return path
    except OSError:
        return None


def _log_hint(path):
    return f" (лог: {path.name})" if path else ""


def cleanup_logs(max_age_days=None):
    """Удаляет логи роботов старше заданного срока."""
    days = LOG_MAX_AGE_DAYS if max_age_days is None else max_age_days
    if not LOG_DIR.exists():
        return 0
    limit = time.time() - days * 86400
    removed = 0
    for f in LOG_DIR.glob("*.log"):
        try:
            if f.stat().st_mtime < limit:
                f.unlink()
                removed += 1
        except OSError:
            pass
    return removed

class RobotError(Exception):
    """Робот не смог выполнить работу или не вернул результат."""

class RobotConfigError(RobotError):
    """Ошибка конфигурации: повторный запуск ничего не изменит."""


# Соответствие «код сценария → способ запуска».
# Хранится на рабочем месте, а не в паспорте: паспорт описывает контракт,
# а не команды запуска и пути к файлам.
ROBOTS = {
    "portal.transfer_case": {
        "type": "command",
        "command": ["python", "robots/portal_transfer.py", "--case-id", "{case_id}"],
        "result_file": "results/{ticket_id}_result.json",
        "timeout": 900,
    },
    "report.build_daily": {
        "type": "file",
        "task_file": "exchange/{ticket_id}_task.json",
        "result_file": "exchange/{ticket_id}_result.json",
        "timeout": 600,
    },
    "report.merge_files": {
    "type": "command",
    "command": [
        r"C:\Robots\Merge_Excel\.venv\Scripts\python.exe",
        r"C:\Robots\Merge_Excel\excel_merge.py",
        "--step", "{step}",
        "--ticket-id", "{ticket_id}",
    ],
    "result_file": r"C:\Robots\Merge_Excel\results\{ticket_id}_result.json",
    "timeout": 300,
},

"web.search_results": {
    "type": "command",
    "command": [
        "C:/Robots/Research_Chrome/.venv/Scripts/python.exe",
        "C:/Robots/Research_Chrome/selenium_search.py",
        "--query", "{query}",
        "--ticket-id", "{ticket_id}",
        "--max-results", "10",
        "--out-dir", "C:/Robots/Research_Chrome/results",
    ],
    "result_file":
        "C:/Robots/Research_Chrome/results/{ticket_id}_result.json",
    "timeout": 120,
},

"finance.exchange_rate": {
    "type": "command",
    "command": [
        "C:/Robots/Exchange_Rate/.venv/Scripts/python.exe",
        "C:/Robots/Exchange_Rate/exchange_rate.py",
        "--base", "{base}",
        "--target", "{target}",
        "--ticket-id", "{ticket_id}",
        "--out-dir", "C:/Robots/Exchange_Rate/results",
    ],
    "result_file":
        "C:/Robots/Exchange_Rate/results/{ticket_id}_result.json",
    "timeout": 60,
},
}


def _render(text, params):
    try:
        return text.format(**params)
    except KeyError as e:
        raise RobotConfigError(f"не передан параметр {e}") from e

def _kill_tree(pid):
    """Завершает процесс робота вместе со всеми потомками (Chrome, chromedriver)."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True, check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(pid), 9)
        except ProcessLookupError:
            pass

def _run_command(cfg, run, step_id):
    """Робот запускается командой, результат читается из файла."""
    params = {
        **run["params"],
        "step": step_id,
        "ticket_id": run["ticket_id"],
    }
    command = [_render(part, params) for part in cfg["command"]]

    proc = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        start_new_session=(os.name != "nt"),
    )
    try:
        stdout, stderr = proc.communicate(timeout=cfg["timeout"])
    except subprocess.TimeoutExpired:
        _kill_tree(proc.pid)
        try:
            stdout, stderr = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            stdout, stderr = "", ""
        log = _save_output(run, step_id, stdout, stderr,
                           f"таймаут {cfg['timeout']} с")
        raise RobotError(
            f"робот не уложился в {cfg['timeout']} секунд{_log_hint(log)}"
        )

    log = _save_output(run, step_id, stdout, stderr, f"код {proc.returncode}")

    if proc.returncode != 0:
        raise RobotError(
            f"робот завершился с кодом {proc.returncode}: "
            f"{stderr[-300:]}{_log_hint(log)}"
        )

    result_path = Path(_render(cfg["result_file"], params))
    if not result_path.exists():
        raise RobotError(
            f"робот не создал файл результата {result_path}{_log_hint(log)}"
        )

    with result_path.open(encoding="utf-8") as f:
        return json.load(f)

# def _run_command(cfg, run, step_id):
#     """Робот запускается командой, результат читается из файла."""
#     params = {
#         **run["params"],
#         "step": step_id,
#         "ticket_id": run["ticket_id"],
#     }
#     command = [_render(part, params) for part in cfg["command"]]
#     try:
#         proc = subprocess.run(
#             command, capture_output=True, text=True, timeout=cfg["timeout"]
#         )
#     except subprocess.TimeoutExpired:
#         raise RobotError(f"робот не уложился в {cfg['timeout']} секунд")

#     if proc.returncode != 0:
#         raise RobotError(
#             f"робот завершился с кодом {proc.returncode}: {proc.stderr[-300:]}"
#         )

#     result_path = Path(_render(cfg["result_file"], params))
#     if not result_path.exists():
#         raise RobotError(f"робот не создал файл результата {result_path}")

#     with result_path.open(encoding="utf-8") as f:
#         return json.load(f)


def _run_file(cfg, run, step_id):
    """Робот работает через папку обмена: задание кладём, результат ждём."""
    params = {
        **run["params"],
        "step": step_id,
        "ticket_id": run["ticket_id"],
    }
    task_path = Path(_render(cfg["task_file"], params))
    result_path = Path(_render(cfg["result_file"], params))

    task_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.parent.mkdir(parents=True, exist_ok=True)

    if result_path.exists():
        result_path.unlink()

    task = {
        "ticket_id": run["ticket_id"],
        "scenario": run["scenario_code"],
        "params": params,
    }
    task_path.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")

    deadline = time.time() + cfg["timeout"]
    while time.time() < deadline:
        if result_path.exists():
            with result_path.open(encoding="utf-8") as f:
                return json.load(f)
        time.sleep(2)

    raise RobotError(f"робот не создал файл результата за {cfg['timeout']} секунд")


def run_robot(run, step_id):
    cfg = ROBOTS.get(run["scenario_code"])
    if cfg is None:
        raise RobotConfigError(
            f"на этом компьютере нет робота для сценария {run['scenario_code']}"
        )
    if cfg["type"] == "command":
        return _run_command(cfg, run, step_id)
    return _run_file(cfg, run, step_id)