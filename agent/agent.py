"""Агент на рабочем месте: забирает заявки из очереди и запускает роботов."""

import os
import time

import requests

from robots import RobotError, run_robot

ORCHESTRATOR = os.getenv("ORCHESTRATOR_URL", "http://127.0.0.1:8000")
WORKER = os.getenv("WORKER_NAME", "agent-01")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "5"))
APPROVAL_WAIT = int(os.getenv("APPROVAL_WAIT", "3600"))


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
        print(f"[agent] ошибка обращения к оркестратору: {e}")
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
    """Какие шаги уже закрыты — нужно, чтобы после сбоя не начинать с нуля."""
    events = api("GET", f"/queue/{run_id}/events") or []
    return {
        e["payload"].get("step_id")
        for e in events
        if e["type"] == "step_completed" and e.get("payload")
    }


def process(run):
    run_id = run["id"]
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
        api("POST", f"/queue/{run_id}/heartbeat", {})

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
                return None

            send_event(run_id, "approval_granted")
            # повторный запуск шага безопасен: робот идемпотентен
            result = run_robot(run, step_id)
            last_result = result

    finish = api("POST", f"/queue/{run_id}/finish", {"result": last_result})
    if finish is None:
        raise RobotError("оркестратор не принял финальный результат")

    return last_result


def main():
    print(f"[agent] {WORKER} запущен, оркестратор: {ORCHESTRATOR}")
    while True:
        run = claim()
        if not run:
            time.sleep(POLL_INTERVAL)
            continue

        run_id = run["id"]
        try:
            process(run)
        except RobotError as e:
            api("POST", f"/queue/{run_id}/fail", {"error": str(e)})
            send_event(run_id, "failed", str(e))
        except Exception as e:
            api("POST", f"/queue/{run_id}/fail",
                {"error": f"непредвиденная ошибка: {e}"})
            send_event(run_id, "failed", str(e))


if __name__ == "__main__":
    main()