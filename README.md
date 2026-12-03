# Pluhh- — ML Pulse (Live Kaggle & Google Colab Training Monitor)

A mobile-first web dashboard for monitoring machine learning training runs **in real time** across **Kaggle Notebooks**, **Google Colab**, and local GPU machines.

Instead of relying on slow UI polling, `ML Pulse` uses a non-blocking background telemetry logger (`TrainingMonitor`) inside your training loop that streams metrics and heartbeats to a FastAPI backend, which broadcasts live updates over WebSockets to a Next.js + Recharts dashboard.

> **Branches:**
> - `main` — **ML Pulse** (FastAPI + SQLite WAL + WebSocket + Stale-Run Watchdog + Next.js Recharts Dashboard + Kaggle/Colab SDK)
> - `mockup` — Earlier prototype/mockup MVP

---

## Architecture

```text
Kaggle Notebook / Google Colab (TrainingMonitor daemon thread)
        │  HTTPS POST /api/ingest (Bearer Token)
        ▼
FastAPI Backend (SQLite WAL + 30s Stale-Run Watchdog + WS Manager)
        │  WSS /ws/runs
        ▼
Next.js Mobile-First Dashboard (Tailwind + Recharts)
```

## Project Structure

```text
Pluhh-/
├── backend/
│   ├── main.py              # FastAPI app, SQLite WAL, WebSocket manager, watchdog
│   ├── requirements.txt     # fastapi[standard], aiosqlite, pydantic, python-dotenv
│   └── .env.example         # Backend environment variable template
├── frontend/
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx         # Next.js dashboard, WebSocket client, Recharts charts
│   ├── .env.example         # NEXT_PUBLIC_API_URL template
│   ├── .env.local
│   ├── next.config.ts
│   ├── package.json
│   └── tsconfig.json
├── sdk/
│   ├── monitor.py           # Non-blocking TrainingMonitor for Kaggle & Colab
│   └── setup.py
├── .gitignore
├── README.md
└── test_pulse.py            # Local end-to-end simulation script
```

---

## Local Development (Windows PowerShell)

### 1. Backend Setup (Terminal 1)

```powershell
.\venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
cd backend
uvicorn main:app --reload
```

- `backend/.env` is already generated for local use (`DB_PATH=runs.db`, `INGEST_API_KEY`, `STALE_THRESHOLD_SEC=300`). Never commit `.env` to Git.
- API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Next.js Setup (Terminal 2)

```powershell
cd frontend
npm install
npm run dev
```

- Open `http://localhost:3000` (or `http://<YOUR-LAN-IP>:3000` from your phone on the same Wi-Fi using `npm run dev -- --hostname 0.0.0.0`).

### 3. Run Local Simulation (Terminal 3)

```powershell
.\venv\Scripts\Activate.ps1
pip install -e ./sdk
python test_pulse.py
```

---

## Usage in Kaggle & Google Colab

1. Store your backend `INGEST_API_KEY` (from `backend/.env` or your deployed host) as a secret named **`ML_PULSE_KEY`**:
   - **Kaggle:** Add-ons → Secrets → Add Secret (`ML_PULSE_KEY`) → centang akses untuk notebook, dan aktifkan **Internet** di Notebook Settings.
   - **Google Colab:** Sidebar Secrets (ikon kunci) → Add new secret (`ML_PULSE_KEY`) → aktifkan toggle **Notebook access**.
2. Install the SDK in the first cell of your notebook:

```python
!pip install -q git+https://github.com/shrxxxk/Pluhh-.git#subdirectory=sdk
```

3. Use `TrainingMonitor` in your training loop (recommended with `with` so `completed` / `failed` + `flush()` are handled automatically):

```python
from monitor import TrainingMonitor

with TrainingMonitor(
    endpoint="https://YOUR-PUBLIC-BACKEND-URL",
    run_name="ResNet18-v2",
    total_epochs=20,
) as monitor:
    for epoch in range(1, 21):
        # ... train & validate ...
        monitor.log(
            epoch=epoch,
            metrics={
                "train_loss": 0.312,
                "val_loss": 0.289,
                "train_accuracy": 0.895,
                "val_accuracy": 0.914,
            },
        )
```

- `TrainingMonitor` auto-detects `kaggle`, `colab`, or `local`, reads `ML_PULSE_KEY`, captures CUDA VRAM (`torch.cuda.memory_allocated()`), retries transient network errors, and sends a background heartbeat every 60s so long epochs never falsely trigger `stalled`.
- If a runtime silently disconnects, the backend watchdog marks the run as **`stalled`** after `STALE_THRESHOLD_SEC` (default: 300s).

---

## Testing from Kaggle/Colab Right Now (Cloudflare Tunnel)

Before deploying to the cloud, you can expose your local backend (`127.0.0.1:8000`) over HTTPS in one command using Cloudflare Tunnel (no account required):

```powershell
winget install Cloudflare.cloudflared
cloudflared tunnel --url http://127.0.0.1:8000
```

Copy the generated `https://....trycloudflare.com` URL and pass it as `endpoint=` in Kaggle/Colab while your local backend and Next.js frontend are running.

---

## Production Deployment

- **Backend (`backend/`):** Deploy on a persistent host (Railway, Render with persistent disk, Fly.io, or VPS using `backend/Dockerfile` or `backend/Procfile`) so the `asyncio` stale-run watchdog stays alive. Set `INGEST_API_KEY`, `DB_PATH`, and `STALE_THRESHOLD_SEC`.
- **Frontend (`frontend/`):** Deploy Next.js to Vercel with `NEXT_PUBLIC_API_URL=https://YOUR-BACKEND-URL`. Serve over HTTPS/WSS in production.
