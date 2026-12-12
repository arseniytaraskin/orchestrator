# место для хранения глобальных настроек проекта: адрес БД, лимиты запусков и т.д.

import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/orchestrator.db")
RUN_TIMEOUT = int(os.getenv("RUN_TIMEOUT", "300"))
STEP_TIMEOUT = int(os.getenv("STEP_TIMEOUT", "120"))

def _bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


SYSTEM_PAUSED = _bool("SYSTEM_PAUSED")
MAX_RUNS_PER_HOUR = _int("MAX_RUNS_PER_HOUR", 20)
ALLOWED_INITIATORS = [
    x.strip() for x in os.getenv("ALLOWED_INITIATORS", "").split(",") if x.strip()
]
WORK_START = _int("WORK_START", 0)
WORK_END = _int("WORK_END", 24)

# сколько раз пробуем выполнить запуск
MAX_ATTEMPTS = _int("MAX_ATTEMPTS", 3)
# пауза перед повтором, умножается на номер попытки
RETRY_DELAY = _int("RETRY_DELAY", 300)
# через сколько секунд без признаков жизни запуск считается зависшим
STALE_TIMEOUT = _int("STALE_TIMEOUT", 12000)
