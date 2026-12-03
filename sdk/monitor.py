import os
import sys
import threading
import time
import uuid

import requests


class TrainingMonitor:
    """Lightweight, non-blocking telemetry logger for Kaggle, Colab, and local runs."""

    def __init__(
        self,
        endpoint: str,
        run_name: str,
        total_epochs: int | None = None,
        api_key: str | None = None,
        heartbeat_interval: float = 60.0,
    ):
        base = endpoint.rstrip("/")
        self.ingest_url = f"{base}/api/ingest"
        self.heartbeat_url = f"{base}/api/heartbeat"
        self.run_id = f"{run_name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:6]}"
        self.run_name = run_name
        self.total_epochs = total_epochs
        self.platform = self._detect_platform()
        self.api_key = (api_key or self._load_secret("ML_PULSE_KEY")).strip()
        self.heartbeat_interval = heartbeat_interval

        self._threads: list[threading.Thread] = []
        self._last_epoch = 0
        self._last_metrics: dict[str, float] = {}
        self._stop_heartbeat = threading.Event()
        self._heartbeat_started = False
        self._finished = False

        if not self.api_key:
            print(
                "[Monitor] Warning: ML_PULSE_KEY is empty. "
                "Set it in Kaggle/Colab Secrets or pass api_key=..."
            )

    def _detect_platform(self) -> str:
        if "KAGGLE_KERNEL_RUN_TYPE" in os.environ:
            return "kaggle"
        if (
            "COLAB_RELEASE_TAG" in os.environ
            or "COLAB_GPU" in os.environ
            or "COLAB_BACKEND_VERSION" in os.environ
            or "google.colab" in sys.modules
        ):
            return "colab"
        return "local"

    def _load_secret(self, name: str) -> str:
        if self.platform == "kaggle":
            try:
                from kaggle_secrets import UserSecretsClient

                return UserSecretsClient().get_secret(name) or ""
            except Exception as exc:
                print(f"[Monitor] Warning: could not read Kaggle secret '{name}' ({exc})")
        elif self.platform == "colab":
            try:
                from google.colab import userdata

                return userdata.get(name) or ""
            except Exception as exc:
                print(f"[Monitor] Warning: could not read Colab secret '{name}' ({exc})")
        return os.getenv(name, "")

    def _gpu_mem_mb(self) -> float | None:
        try:
            import torch

            if torch.cuda.is_available():
                return round(torch.cuda.memory_allocated() / (1024**2), 1)
        except Exception:
            pass
        return None

    def _post_with_retry(self, url: str, payload: dict):
        headers = {"Authorization": f"Bearer {self.api_key}"}
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = requests.post(url, json=payload, headers=headers, timeout=8)
                resp.raise_for_status()
                return
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
        print(f"[Monitor] Warning: failed to send telemetry to {url} ({last_exc})")

    def _send_async(self, url: str, payload: dict):
        t = threading.Thread(
            target=self._post_with_retry,
            args=(url, payload),
            daemon=True,
        )
        t.start()
        self._threads = [th for th in self._threads if th.is_alive()]
        self._threads.append(t)

    def _start_heartbeat(self):
        if self._heartbeat_started or self.heartbeat_interval <= 0:
            return
        self._heartbeat_started = True

        def _loop():
            while not self._stop_heartbeat.wait(self.heartbeat_interval):
                self._post_with_retry(
                    self.heartbeat_url,
                    {"run_id": self.run_id, "gpu_mem_mb": self._gpu_mem_mb()},
                )

        threading.Thread(target=_loop, daemon=True).start()

    def flush(self, timeout: float = 5.0):
        """Wait briefly for in-flight telemetry threads before process exit."""
        for t in list(self._threads):
            t.join(timeout=timeout)

    def close(self):
        """Stop background heartbeat and flush pending requests."""
        self._stop_heartbeat.set()
        self.flush()

    def log(
        self,
        epoch: int,
        metrics: dict[str, float],
        status: str = "running",
        step: int | None = None,
    ):
        """Send epoch/step metrics asynchronously without blocking training."""
        self._last_epoch = epoch
        self._last_metrics = dict(metrics)

        if status == "running":
            self._start_heartbeat()
        else:
            self._finished = True
            self._stop_heartbeat.set()

        self._send_async(
            self.ingest_url,
            {
                "run_id": self.run_id,
                "run_name": self.run_name,
                "platform": self.platform,
                "status": status,
                "epoch": epoch,
                "total_epochs": self.total_epochs,
                "step": step,
                "metrics": metrics,
                "gpu_mem_mb": self._gpu_mem_mb(),
            },
        )

    def finish(self, epoch: int | None = None, metrics: dict[str, float] | None = None):
        """Mark run as completed and flush pending telemetry."""
        if self._finished:
            return
        self.log(
            epoch=epoch if epoch is not None else self._last_epoch,
            metrics=metrics if metrics is not None else self._last_metrics,
            status="completed",
        )
        self.close()

    def fail(self, epoch: int | None = None, metrics: dict[str, float] | None = None):
        """Mark run as failed and flush pending telemetry."""
        if self._finished:
            return
        self.log(
            epoch=epoch if epoch is not None else self._last_epoch,
            metrics=metrics if metrics is not None else self._last_metrics,
            status="failed",
        )
        self.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.fail()
        elif not self._finished and self._last_epoch > 0:
            self.finish()
        else:
            self.close()
        return False
