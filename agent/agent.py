import os
import time
import threading
import requests
from concurrent.futures import ThreadPoolExecutor
from robots import RobotConfigError, RobotError, run_robot, cleanup_logs
import shutil
import tempfile
from pathlib import Path


ORCHESTRATOR = os.getenv("ORCHESTRATOR_URL", "http://127.0.0.1:8000")
WORKER = os.getenv("WORKER_NAME", "agent-01")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "5"))
APPROVAL_WAIT = int(os.getenv("APPROVAL_WAIT", "3600"))
CONCURRENCY = int(os.getenv("AGENT_CONCURRENCY", "3"))
HEARTBEAT_EVERY = int(os.getenv("HEARTBEAT_EVERY", "30"))
TEMP_PREFIXES = ("chrome_profile_", "chrome_downloads_")
TEMP_MAX_AGE = int(os.getenv("TEMP_MAX_AGE_HOURS", "24")) * 3600

LOG_LOCK = threading.Lock()


def log(message):
    stamp = time.strftime("%H:%M:%S")
    with LOG_LOCK:
        print(f"[{stamp}] [agent] {message}", flush=True)


def api(method, path, payload=None):
    """Обращение к оркестратору с защитой от сетевых сбоев."""
    url = f"{ORCHESTRATOR}{path}"
    try:
        if method == "GET":
            response = requests.get(url, timeout=10)
        else:
            response = requests.request(method, url, json=payload, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        log(f"ошибка обращения к оркестратору: {e}")
        return None


def claim():
    return api("POST", "/queue/claim", {"worker": WORKER})


def send_event(run_id, type_, message=""):
    api("POST", f"/queue/{run_id}/events", {"type": type_, "message": message})


def send_heartbeat(run_id):
    api("POST", f"/queue/{run_id}/heartbeat", {})


def request_approval(run_id, message):
    return api("POST", f"/queue/{run_id}/request-approval", {"message": message})


def wait_for_approval(run_id):
    """Ждёт решения человека, пока запуск не вернётся в работу или не закроется."""
    deadline = time.time() + APPROVAL_WAIT
    while time.time() < deadline:
        run = api("GET", f"/queue/{run_id}")
        if run is None:
            return False
        status = run.get("status")
        if status == "running":
            return True
        if status in ("cancelled", "failed", "done"):
            return False
        time.sleep(POLL_INTERVAL)
    return False


def get_done_steps(run_id):
    """Какие шаги уже закрыты — чтобы после сбоя не начинать с нуля."""
    events = api("GET", f"/queue/{run_id}/events") or []
    return {
        e["payload"].get("step_id")
        for e in events
        if e["type"] == "step_completed" and e.get("payload")
    }


class Heartbeat:
    """Фоновый heartbeat, пока заявка выполняется — чтобы оркестратор не счёл её зависшей."""

    def __init__(self, run_id):
        self.run_id = run_id
        self.stop_flag = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self.stop_flag.wait(HEARTBEAT_EVERY):
            send_heartbeat(self.run_id)

    def __enter__(self):
        send_heartbeat(self.run_id)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop_flag.set()
        self.thread.join(timeout=2)


def process(run):
    run_id = run["id"]
    ticket = run.get("ticket_id") or f"run-{run_id}"
    send_event(run_id, "started")

    passport = api("GET", f"/scenarios/{run['scenario_code']}")
    if passport is None:
        raise RobotError("не удалось получить паспорт сценария")

    done = get_done_steps(run_id)
    last_result = {}

    for step in passport["steps"]:
        step_id = step["id"]
        if step_id in done:
            continue

        send_event(run_id, "step_started", f"шаг {step_id}")
        log(f"[{ticket}] шаг {step_id}: запуск")

        result = run_robot(run, step_id)
        last_result = result

        check = api("POST", f"/queue/{run_id}/verify-step", {
            "step_id": step_id,
            "context": {**run["params"], **result},
        })
        if check is None or not check.get("ok"):
            raise RobotError(f"шаг {step_id}: проверка не пройдена")

        if step["mode"] == "approval":
            message = result.get("message", f"шаг {step_id} требует подтверждения")
            send_event(run_id, "approval_requested", message)
            request_approval(run_id, message)

            if not wait_for_approval(run_id):
                send_event(run_id, "approval_rejected", "подтверждение не получено")
                log(f"[{ticket}] подтверждение не получено")
                return None

            send_event(run_id, "approval_granted")
            # повторный запуск шага безопасен: робот идемпотентен
            result = run_robot(run, step_id)
            last_result = result

    finish = api("POST", f"/queue/{run_id}/finish", {"result": last_result})
    if finish is None:
        raise RobotError("оркестратор не принял финальный результат")

    log(f"[{ticket}] завершена")
    return last_result


def run_and_release(run, sem):
    """Выполняет заявку в отдельном потоке и освобождает слот."""
    run_id = run["id"]
    ticket = run.get("ticket_id") or f"run-{run_id}"
    try:
        with Heartbeat(run_id):
            process(run)
    except RobotConfigError as e:
        api("POST", f"/queue/{run_id}/fail",
            {"error": str(e), "retryable": False})
        send_event(run_id, "failed", f"повтор не имеет смысла: {e}")
        log(f"[{ticket}] ошибка конфигурации, без повторов: {e}")
    except RobotError as e:
        api("POST", f"/queue/{run_id}/fail", {"error": str(e)})
        send_event(run_id, "failed", str(e))
        log(f"[{ticket}] ошибка: {e}")
    except Exception as e:
        api("POST", f"/queue/{run_id}/fail",
            {"error": f"непредвиденная ошибка: {e}"})
        send_event(run_id, "failed", str(e))
        log(f"[{ticket}] непредвиденная ошибка: {e}")
    finally:
        sem.release()

def cleanup_temp_dirs(base=None, max_age=TEMP_MAX_AGE, prefixes=TEMP_PREFIXES):
    """Удаляет старые временные профили Chrome, оставшиеся после сбоев."""
    base = Path(base or tempfile.gettempdir())
    try:
        entries = list(base.iterdir())
    except OSError:
        return 0

    now = time.time()
    removed = 0
    for path in entries:
        if not path.is_dir() or not path.name.startswith(prefixes):
            continue
        try:
            age = now - path.stat().st_mtime
        except OSError:
            continue
        if age < max_age:
            continue
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            removed += 1
    return removed

def main():
    log(f"{WORKER} запущен, оркестратор: {ORCHESTRATOR}, потоков: {CONCURRENCY}")

    removed = cleanup_temp_dirs()
    if removed:
        log(f"удалено старых временных профилей Chrome: {removed}")

    removed_logs = cleanup_logs()
    if removed_logs:
        log(f"удалено старых логов роботов: {removed_logs}")

    sem = threading.Semaphore(CONCURRENCY)

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        while True:
            sem.acquire()  # ждём свободный слот

            try:
                run = claim()
            except Exception as e:
                sem.release()
                log(f"ошибка захвата заявки: {e}")
                time.sleep(POLL_INTERVAL)
                continue

            if not run:
                sem.release()
                time.sleep(POLL_INTERVAL)
                continue

            ticket = run.get("ticket_id") or f"run-{run['id']}"
            log(f"[{ticket}] взята в работу")
            pool.submit(run_and_release, run, sem)


if __name__ == "__main__":
    main()