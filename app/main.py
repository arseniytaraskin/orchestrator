from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.scenarios import router as scenarios_router
from app.db import init_db
from app.seed import seed_scenarios
from app.api.queue import router as queue_router
from app.api.admission import router as admission_router
from app.migrate import add_missing_columns

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_scenarios()
    yield


app = FastAPI(
    title="Оркестратор обработки обращений",
    version="0.1.1",
    lifespan=lifespan,
)

    
app = FastAPI(title="Оркестратор обработки обращений", version="0.2.0", lifespan=lifespan)
app.include_router(health_router)
app.include_router(scenarios_router)
app.include_router(admission_router)
app.include_router(queue_router)
