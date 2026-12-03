import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent / "sdk"))
from monitor import TrainingMonitor  # noqa: E402

load_dotenv(Path(__file__).resolve().parent / "backend" / ".env")

API_URL = os.getenv("ML_PULSE_URL", "http://127.0.0.1:8000")
API_KEY = os.getenv("INGEST_API_KEY", "")

if not API_KEY:
    raise RuntimeError("INGEST_API_KEY not found in backend/.env or environment.")

monitor = TrainingMonitor(
    endpoint=API_URL,
    run_name="ResNet18-Pulse-Test",
    total_epochs=5,
    api_key=API_KEY,
)

for epoch in range(1, 6):
    time.sleep(0.5)
    status = "completed" if epoch == 5 else "running"
    monitor.log(
        epoch=epoch,
        metrics={
            "train_loss": round(0.8 / epoch, 4),
            "val_loss": round(0.9 / epoch, 4),
            "train_accuracy": round(0.70 + epoch * 0.05, 4),
            "val_accuracy": round(0.68 + epoch * 0.05, 4),
            "val_precision": round(0.69 + epoch * 0.05, 4),
            "val_recall": round(0.67 + epoch * 0.05, 4),
            "val_f1": round(0.70 + epoch * 0.05, 4),
        },
        status=status,
    )
    print(f"Epoch {epoch}/5 sent ({status})")

monitor.flush()
print(f"Done! Run ID: {monitor.run_id}")
