import asyncio
import hmac
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

import aiosqlite
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parent / ".env")

DB_PATH = os.getenv("DB_PATH", "runs.db")
API_KEY = os.getenv("INGEST_API_KEY", "change-me-in-production").strip()
STALE_THRESHOLD_SEC = int(os.getenv("STALE_THRESHOLD_SEC", "300"))
CORS_ORIGINS_RAW = os.getenv("CORS_ORIGINS", "*")
ALLOW_ORIGINS = [o.strip() for o in CORS_ORIGINS_RAW.split(",") if o.strip()] or ["*"]


class MetricIngest(BaseModel):
    """Telemetry payload pushed from Kaggle, Colab, or local training loops."""

    run_id: str = Field(min_length=1, max_length=150)
    run_name: str = Field(min_length=1, max_length=150)
    platform: Literal["kaggle", "colab", "local"]
    status: Literal["running", "completed", "failed"] = "running"
    epoch: int = Field(ge=0)
    total_epochs: Optional[int] = Field(default=None, gt=0)
    step: Optional[int] = Field(default=None, ge=0)
    metrics: dict[str, float] = Field(default_factory=dict)
    gpu_mem_mb: Optional[float] = None


class HeartbeatPayload(BaseModel):
    """Lightweight heartbeat payload to keep long-running epochs from stalling."""

    run_id: str = Field(min_length=1, max_length=150)
    gpu_mem_mb: Optional[float] = None


class ConnectionManager:
    """Manages active WebSocket clients and broadcasts live run updates."""

    def __init__(self):
        self.active: set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws: WebSocket):
        self.active.discard(ws)

    async def broadcast(self, message: dict):
        dead = []
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


async def init_db():
    """Initialize SQLite tables in WAL mode for concurrent reads and writes."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                run_name TEXT NOT NULL,
                platform TEXT NOT NULL,
                status TEXT NOT NULL,
                current_epoch INTEGER DEFAULT 0,
                total_epochs INTEGER,
                latest_metrics TEXT DEFAULT '{}',
                gpu_mem_mb REAL,
                started_at REAL NOT NULL,
                last_heartbeat REAL NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS metric_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                epoch INTEGER NOT NULL,
                step INTEGER,
                metrics TEXT NOT NULL,
                timestamp REAL NOT NULL
            )
            """
        )
        await db.commit()


async def stale_run_watchdog():
    """Periodically flag running jobs as stalled when heartbeats stop."""
    while True:
        await asyncio.sleep(30)
        cutoff = time.time() - STALE_THRESHOLD_SEC
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                cursor = await db.execute(
                    "SELECT run_id FROM runs WHERE status = 'running' AND last_heartbeat < ?",
                    (cutoff,),
                )
                stale_ids = [row[0] for row in await cursor.fetchall()]
                if stale_ids:
                    await db.execute(
                        "UPDATE runs SET status = 'stalled' WHERE status = 'running' AND last_heartbeat < ?",
                        (cutoff,),
                    )
                    await db.commit()
                    for rid in stale_ids:
                        await manager.broadcast(
                            {"type": "status_change", "run_id": rid, "status": "stalled"}
                        )
        except Exception as exc:
            print(f"[Watchdog] Error checking stale runs: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    task = asyncio.create_task(stale_run_watchdog())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="ML Pulse Monitor", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOW_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_token(authorization: str = Header(...)):
    """Validate Bearer token for telemetry ingestion."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid API token")
    supplied = authorization.split(" ", 1)[1].strip()
    if not API_KEY or not hmac.compare_digest(supplied, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API token")


@app.get("/")
async def health():
    return {"status": "ok", "service": "ML Pulse Monitor"}


@app.post("/api/ingest", dependencies=[Depends(verify_token)])
async def ingest_metric(payload: MetricIngest):
    now = time.time()
    metrics_json = json.dumps(payload.metrics)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO runs (
                run_id, run_name, platform, status, current_epoch,
                total_epochs, latest_metrics, gpu_mem_mb, started_at, last_heartbeat
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                status = excluded.status,
                current_epoch = excluded.current_epoch,
                total_epochs = COALESCE(excluded.total_epochs, runs.total_epochs),
                latest_metrics = excluded.latest_metrics,
                gpu_mem_mb = COALESCE(excluded.gpu_mem_mb, runs.gpu_mem_mb),
                last_heartbeat = excluded.last_heartbeat
            """,
            (
                payload.run_id,
                payload.run_name,
                payload.platform,
                payload.status,
                payload.epoch,
                payload.total_epochs,
                metrics_json,
                payload.gpu_mem_mb,
                now,
                now,
            ),
        )
        await db.execute(
            "INSERT INTO metric_history (run_id, epoch, step, metrics, timestamp) VALUES (?, ?, ?, ?, ?)",
            (payload.run_id, payload.epoch, payload.step, metrics_json, now),
        )
        await db.commit()

    event = {
        "type": "metric_update",
        "run": {
            "run_id": payload.run_id,
            "run_name": payload.run_name,
            "platform": payload.platform,
            "status": payload.status,
            "current_epoch": payload.epoch,
            "total_epochs": payload.total_epochs,
            "latest_metrics": payload.metrics,
            "gpu_mem_mb": payload.gpu_mem_mb,
            "last_heartbeat": now,
        },
    }
    await manager.broadcast(event)
    return {"ok": True}


@app.post("/api/heartbeat", dependencies=[Depends(verify_token)])
async def heartbeat(payload: HeartbeatPayload):
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE runs
            SET last_heartbeat = ?,
                gpu_mem_mb = COALESCE(?, gpu_mem_mb),
                status = CASE WHEN status = 'stalled' THEN 'running' ELSE status END
            WHERE run_id = ? AND status IN ('running', 'stalled')
            """,
            (now, payload.gpu_mem_mb, payload.run_id),
        )
        await db.commit()
    return {"ok": True, "last_heartbeat": now}


@app.get("/api/runs")
async def list_runs():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM runs ORDER BY last_heartbeat DESC LIMIT 20"
        )
        rows = await cursor.fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["latest_metrics"] = json.loads(item["latest_metrics"])
            result.append(item)
        return result


@app.get("/api/runs/{run_id}/history")
async def get_run_history(run_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT epoch, step, metrics, timestamp FROM metric_history WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        )
        rows = await cursor.fetchall()
        return [
            {
                "epoch": r["epoch"],
                "step": r["step"],
                "metrics": json.loads(r["metrics"]),
                "timestamp": r["timestamp"],
            }
            for r in rows
        ]


@app.websocket("/ws/runs")
async def websocket_runs(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)
