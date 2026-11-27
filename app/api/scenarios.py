from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.registry import ScenarioExists, ScenarioNotFound, create_scenario, get_by_code, list_all
from app.schemas import ScenarioCreate, ScenarioRead

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.post("", response_model=ScenarioRead, status_code=201)
def register(data: ScenarioCreate, db: Session = Depends(get_db)):
    try:
        return create_scenario(db, data)
    except ScenarioExists:
        raise HTTPException(status_code=409, detail="сценарий с таким кодом уже есть")


@router.get("", response_model=list[ScenarioRead])
def index(db: Session = Depends(get_db)):
    return list_all(db)


@router.get("/{code}", response_model=ScenarioRead)
def show(code: str, db: Session = Depends(get_db)):
    try:
        return get_by_code(db, code)
    except ScenarioNotFound:
        raise HTTPException(status_code=404, detail="сценарий не найден")
