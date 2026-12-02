import os
import uuid
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .auth import verify_api_key, verify_dashboard_token
from .database import Base, engine, get_db
from .models import Metric, TrainingRun
from .schemas import MetricCreate, RunCreate

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Kaggle Mobile Monitor API",
    version="1.0.0",
)

# Saat lokal, izinkan localhost. Saat deploy, tambahkan domain Vercel via CORS_ORIGINS.
cors_origins_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000")
allow_origins = [
    origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)


def _serialize_run(run: TrainingRun) -> dict:
    return {
        "id": run.id,
        "project": run.project,
        "model": run.model,
        "status": run.status,
        "current_epoch": run.current_epoch,
        "total_epochs": run.total_epochs,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


def _get_running_run(run_id: str, db: Session) -> TrainingRun:
    run = db.query(TrainingRun).filter(TrainingRun.id == run_id).first()
    if not run:
        raise HTTPException(404, "Run not found")
    if run.status != "running":
        raise HTTPException(409, "Run is not running")
    return run


@app.get("/")
def health():
    return {"message": "Kaggle Monitor API is running"}


# Endpoint untuk Kaggle SDK.
@app.post("/v1/runs", dependencies=[Depends(verify_api_key)])
def create_run(payload: RunCreate, db: Session = Depends(get_db)):
    run = TrainingRun(
        id=str(uuid.uuid4()),
        project=payload.project,
        model=payload.model,
        total_epochs=payload.epochs,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    return {"run_id": run.id, "status": run.status}


@app.post("/v1/runs/{run_id}/metrics", dependencies=[Depends(verify_api_key)])
def add_metric(
    run_id: str,
    payload: MetricCreate,
    db: Session = Depends(get_db),
):
    run = _get_running_run(run_id, db)

    if payload.epoch > run.total_epochs:
        raise HTTPException(422, "Epoch exceeds total epochs")

    metric = Metric(
        run_id=run_id,
        epoch=payload.epoch,
        values=payload.metrics,
    )

    run.current_epoch = max(run.current_epoch, payload.epoch)
    db.add(metric)
    db.commit()

    return {"message": "Metric recorded"}


@app.post("/v1/runs/{run_id}/finish", dependencies=[Depends(verify_api_key)])
def finish_run(run_id: str, db: Session = Depends(get_db)):
    run = _get_running_run(run_id, db)

    run.status = "completed"
    run.finished_at = datetime.now(timezone.utc)
    db.commit()

    return {"status": run.status}


@app.post("/v1/runs/{run_id}/fail", dependencies=[Depends(verify_api_key)])
def fail_run(run_id: str, db: Session = Depends(get_db)):
    run = _get_running_run(run_id, db)

    run.status = "failed"
    run.finished_at = datetime.now(timezone.utc)
    db.commit()

    return {"status": run.status}


# Endpoint yang digunakan dashboard.
@app.get("/v1/runs", dependencies=[Depends(verify_dashboard_token)])
def list_runs(db: Session = Depends(get_db)):
    runs = (
        db.query(TrainingRun)
        .order_by(TrainingRun.started_at.desc())
        .limit(50)
        .all()
    )
    return [_serialize_run(r) for r in runs]


@app.get("/v1/runs/{run_id}", dependencies=[Depends(verify_dashboard_token)])
def get_run(run_id: str, db: Session = Depends(get_db)):
    run = db.query(TrainingRun).filter(TrainingRun.id == run_id).first()
    if not run:
        raise HTTPException(404, "Run not found")

    return _serialize_run(run)


@app.get(
    "/v1/runs/{run_id}/metrics",
    dependencies=[Depends(verify_dashboard_token)],
)
def get_metrics(run_id: str, db: Session = Depends(get_db)):
    run = db.query(TrainingRun).filter(TrainingRun.id == run_id).first()
    if not run:
        raise HTTPException(404, "Run not found")

    metrics = (
        db.query(Metric)
        .filter(Metric.run_id == run_id)
        .order_by(Metric.epoch.asc())
        .all()
    )

    return [
        {
            "epoch": m.epoch,
            "metrics": m.values,
            "created_at": m.created_at,
        }
        for m in metrics
    ]
