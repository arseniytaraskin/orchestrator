"""Заглушка робота: имитирует перенос обращения из внешнего портала."""

import argparse
import json
import os
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--step", default="run")
parser.add_argument("--case-id")
parser.add_argument("--ticket-id")
args = parser.parse_args()

# имитация работы с порталом
time.sleep(2)

result = {
    "case_id": args.case_id,
    "step": args.step,
    "status": "ok",
    # признаки успешного переноса — их ждёт проверка case_transferred
    "case_in_db": True,
    "protocol_path": f"protocols/{args.case_id}.json",
}

# имитация запроса подтверждения
if os.getenv("SIMULATE_APPROVAL") == "1" and args.step == "run":
    result["approval_required"] = True
    result["message"] = "требуется подтверждение переноса"

Path("results").mkdir(exist_ok=True)
out = Path(f"results/{args.ticket_id}_result.json")
out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
print(f"шаг {args.step} для обращения {args.case_id} выполнен")