import os
import time
from pathlib import Path

from dotenv import load_dotenv
from kaggle_monitor import Monitor

load_dotenv(Path(__file__).resolve().parent / "backend" / ".env")

API_URL = os.getenv("MONITOR_API_URL", "http://127.0.0.1:8000")
API_KEY = os.getenv("MONITOR_API_KEY", "")

if not API_KEY:
    raise RuntimeError(
        "MONITOR_API_KEY belum diset. Isi di backend/.env atau environment variable."
    )

monitor = Monitor(
    api_url=API_URL,
    api_key=API_KEY,
)

monitor.start(
    project="Test Project",
    model="Test CNN",
    epochs=5,
)

try:
    for epoch in range(1, 6):
        time.sleep(1)

        monitor.log(
            {
                "train_loss": round(0.8 / epoch, 4),
                "train_accuracy": round(0.7 + epoch * 0.05, 4),
                "val_loss": round(0.9 / epoch, 4),
                "val_accuracy": round(0.68 + epoch * 0.05, 4),
                "val_precision": round(0.69 + epoch * 0.05, 4),
                "val_recall": round(0.67 + epoch * 0.05, 4),
                "val_f1": round(0.70 + epoch * 0.05, 4),
            },
            epoch=epoch,
        )

        print(f"Epoch {epoch} submitted")

    monitor.finish()
except Exception:
    monitor.fail()
    raise
