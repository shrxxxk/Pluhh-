from typing import Any

from pydantic import BaseModel, Field


class RunCreate(BaseModel):
    """Payload to start a new training run."""

    project: str = Field(min_length=1, max_length=150)
    model: str = Field(min_length=1, max_length=150)
    epochs: int = Field(gt=0, le=100000)


class MetricCreate(BaseModel):
    """Payload to record metrics for a specific epoch."""

    epoch: int = Field(gt=0)
    metrics: dict[str, Any]
