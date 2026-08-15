"""Dataset, column, and record models."""
from __future__ import annotations

import uuid

from sqlalchemy import JSON, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Dataset(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "datasets"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # csv|xlsx|json|jsonl
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    encoding: Mapped[str | None] = mapped_column(String(64), nullable=True)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    columns: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    column_mappings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="UPLOADING", index=True, nullable=False)
    schema_valid: Mapped[bool] = mapped_column(default=True, nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    project: Mapped[Project] = relationship(back_populates="datasets")  # noqa: F821
    records: Mapped[list[Record]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )


class DatasetColumn(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "dataset_columns"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    data_type: Mapped[str] = mapped_column(String(50), default="string", nullable=False)
    mapped_to: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Record(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "records"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    original_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    normalized_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True, nullable=False)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("records.id", ondelete="SET NULL"), nullable=True
    )
    duplicate_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    duplicate_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    dataset: Mapped[Dataset] = relationship(back_populates="records")
    decision: Mapped[RecordDecision | None] = relationship(
        back_populates="record", uselist=False, cascade="all, delete-orphan"
    )


class RecordDecision(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "record_decisions"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    record_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("records.id", ondelete="CASCADE"), index=True, nullable=False, unique=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    decision: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    decision_reason: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    failed_rules: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    passed_rules: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    processing_version: Mapped[str] = mapped_column(String(64), default="1.0.0", nullable=False)
    ai_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_action: Mapped[str | None] = mapped_column(String(30), nullable=True)

    record: Mapped[Record] = relationship(back_populates="decision")


# Indexes for tenant-scoped lookups
Index("ix_records_org_dataset_status", "organization_id", "dataset_id", "status")
Index("ix_decisions_org_dataset_decision", "organization_id", "dataset_id", "decision")
