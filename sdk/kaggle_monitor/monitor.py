import requests


class Monitor:
    """Lightweight SDK client to report Kaggle training metrics to the monitor backend."""

    def __init__(self, api_url: str, api_key: str):
        self.api_url = api_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"X-API-Key": api_key})
        self.run_id: str | None = None

    def start(self, project: str, model: str, epochs: int) -> str:
        """Start a new training run and return its run_id."""
        response = self.session.post(
            f"{self.api_url}/v1/runs",
            json={
                "project": project,
                "model": model,
                "epochs": epochs,
            },
            timeout=15,
        )
        response.raise_for_status()
        self.run_id = response.json()["run_id"]
        print(f"Monitoring started: {self.run_id}")
        return self.run_id

    def log(self, metrics: dict, epoch: int) -> None:
        """Send epoch metrics for the active training run."""
        if not self.run_id:
            raise RuntimeError("Start monitoring first")

        response = self.session.post(
            f"{self.api_url}/v1/runs/{self.run_id}/metrics",
            json={
                "epoch": epoch,
                "metrics": metrics,
            },
            timeout=15,
        )
        response.raise_for_status()

    def finish(self) -> None:
        """Mark the active training run as completed."""
        if not self.run_id:
            return

        response = self.session.post(
            f"{self.api_url}/v1/runs/{self.run_id}/finish",
            timeout=15,
        )
        response.raise_for_status()
        print("Training completed!")

    def fail(self) -> None:
        """Mark the active training run as failed."""
        if not self.run_id:
            return

        response = self.session.post(
            f"{self.api_url}/v1/runs/{self.run_id}/fail",
            timeout=15,
        )
        response.raise_for_status()
        print("Training marked as failed.")
