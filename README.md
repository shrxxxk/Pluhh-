# Pluhh- (Kaggle Mobile Monitor)

Real-time remote monitoring for your deep learning training workflows on Kaggle, viewable from a mobile-first web dashboard.

> **Catatan:** Ini adalah aplikasi monitoring eksternal (bukan plugin resmi Kaggle) yang terhubung ke Kaggle Notebook melalui Python SDK (`kaggle-monitor`).

## Struktur Project

```text
Pluhh-/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── models.py
│   │   └── schemas.py
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx
│   ├── .env.example
│   ├── .env.local
│   └── package.json
├── sdk/
│   ├── kaggle_monitor/
│   │   ├── __init__.py
│   │   └── monitor.py
│   └── setup.py
├── .gitignore
└── test_monitor.py
```

## Menjalankan Secara Lokal (Windows PowerShell)

### 1. Aktifkan Virtual Environment & Konfigurasi Secret

```powershell
.\venv\Scripts\Activate.ps1
```

File `backend/.env` sudah berisi konfigurasi lokal (`DATABASE_URL=sqlite:///./monitor.db`) beserta `MONITOR_API_KEY` dan `DASHBOARD_TOKEN` acak. Jangan pernah commit file `.env` ke GitHub.

### 2. Jalankan Backend FastAPI (Terminal 1)

```powershell
.\venv\Scripts\Activate.ps1
cd backend
uvicorn app.main:app --reload
```

API docs tersedia di `http://127.0.0.1:8000/docs`.

### 3. Jalankan Frontend Next.js (Terminal 2)

```powershell
cd frontend
npm run dev
```

Dashboard tersedia di `http://localhost:3000`. Masukkan nilai `DASHBOARD_TOKEN` dari `backend/.env` untuk membuka dashboard.

### 4. Jalankan Simulasi Training SDK (Terminal 3)

```powershell
.\venv\Scripts\Activate.ps1
python test_monitor.py
```

## Penggunaan di Kaggle Notebook

1. Aktifkan **Internet** di Kaggle Notebook Settings.
2. Tambahkan **Kaggle Secret** bernama `MONITOR_API_KEY` dengan nilai yang sama dengan `MONITOR_API_KEY` backend.
3. Install SDK dari repository GitHub kamu:

```python
!pip install git+https://github.com/USERNAME/REPO.git#subdirectory=sdk
```

4. Kirim metrik training per epoch:

```python
from kaggle_secrets import UserSecretsClient
from kaggle_monitor import Monitor

secrets = UserSecretsClient()
API_KEY = secrets.get_secret("MONITOR_API_KEY")
API_URL = "https://URL-BACKEND-RENDER"

monitor = Monitor(api_url=API_URL, api_key=API_KEY)
monitor.start(project="Image Classification", model="ConvNeXt-Tiny", epochs=20)

try:
    for epoch in range(1, 21):
        # ... proses training & validasi ...
        monitor.log(
            {
                "train_loss": float(train_loss),
                "train_accuracy": float(train_acc),
                "val_loss": float(val_loss),
                "val_accuracy": float(val_acc),
                "val_precision": float(val_prec),
                "val_recall": float(val_rec),
                "val_f1": float(val_f1),
            },
            epoch=epoch,
        )
    monitor.finish()
except Exception:
    monitor.fail()
    raise
```

## Deployment Singkat

- **Database (Neon):** Buat PostgreSQL database dan salin connection string sebagai `DATABASE_URL` di Render.
- **Backend (Render):** Root Directory `backend`, Build `pip install -r requirements.txt`, Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set env vars `DATABASE_URL`, `MONITOR_API_KEY`, `DASHBOARD_TOKEN`, dan `CORS_ORIGINS=https://NAMA-PROJECT.vercel.app`.
- **Frontend (Vercel):** Root Directory `frontend`, Framework Next.js, set env var `NEXT_PUBLIC_API_URL=https://URL-BACKEND-RENDER`.
