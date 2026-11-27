# Оркестратор обработки обращений — этап 1

Каркас проекта и реестр сценариев. Паспорт сценария хранится в БД и описывает
шаги, режимы выполнения, точку согласования и критерий проверки результата.

## Что уже есть

- конфигурация через переменные окружения (SQLite локально, PostgreSQL в контуре);
- модель сценария с шагами в JSON;
- валидация паспорта: непустой список шагов, уникальные идентификаторы,
  существующая точка согласования, допустимые режимы;
- репозиторий реестра: поиск по услуге и коду, создание, список;
- API: `POST /scenarios`, `GET /scenarios`, `GET /scenarios/{code}`, `GET /health`;
- два базовых сценария: `report.build_daily`, `applications.delete`;
- тесты.

## Запуск (Windows, PowerShell)

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

Документация API: http://127.0.0.1:8000/docs

## Запуск (Linux / macOS)

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m uvicorn app.main:app --reload

## Тесты

    python -m pytest -q

## Проверка вручную

Создать сценарий:

    POST /scenarios
    {
      "code": "api.demo",
      "service": "api",
      "steps": [{"id": "one"}, {"id": "two", "mode": "approval"}],
      "verifier": "demo_ok",
      "approval_at": "two"
    }

Ожидаемо: 201 и запись с шагами. Повторный запрос с тем же кодом — 409.
Паспорт с `approval_at`, указывающим на несуществующий шаг, — 422.

## Структура

    app/
      config.py     настройки из окружения
      db.py         подключение, сессии, создание таблиц
      models.py     таблица scenarios
      schemas.py    валидация паспорта
      registry.py   доступ к реестру
      seed.py       базовые сценарии
      api/          эндпоинты
    tests/          проверки

## Перенос на рабочий контур

Меняется только `DATABASE_URL`. Логика реестра и API от СУБД не зависит.

## Дальше

Этап 2 — модуль допуска: пять условий и четыре режима.
