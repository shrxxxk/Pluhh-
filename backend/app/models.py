from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .database import Base


class TrainingRun(Base):
    """Represents a single Kaggle training experiment run."""

    __tablename__ = "training_runs"

    id = Column(String, primary_key=True)
    project = Column(String, nullable=False)
    model = Column(String, nullable=False)
    total_epochs = Column(Integer, nullable=False)
    current_epoch = Column(Integer, default=0)
    status = Column(String, default="running", nullable=False)

    started_at = Column(DateTime(timezone=True), server_default=func.now())
    finished_at = Column(DateTime(timezone=True), nullable=True)

    metrics = relationship(
        "Metric",
        back_populates="run",
        cascade="all, delete-orphan",
    )


class Metric(Base):
    """Stores epoch-level metric payloads for a training run."""

    __tablename__ = "metrics"

    id = Column(Integer, primary_key=True)
    run_id = Column(String, ForeignKey("training_runs.id"), nullable=False)
    epoch = Column(Integer, nullable=False)
    values = Column(JSON, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    run = relationship("TrainingRun", back_populates="metrics")
