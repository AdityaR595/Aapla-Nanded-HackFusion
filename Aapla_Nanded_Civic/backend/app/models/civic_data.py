"""Synthetic knowledge base, deliberately separate from live service records."""
from datetime import date, datetime
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class DatasetManifest(Base):
    __tablename__ = "demo_dataset_manifest"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32),nullable=False,server_default="SYNTHETIC_DEMO")
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    file_hashes: Mapped[str] = mapped_column(Text, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (CheckConstraint("id = 1", name="ck_demo_manifest_singleton"),)


class CivicDepartment(Base):
    __tablename__ = "demo_departments"
    department_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    department_name: Mapped[str] = mapped_column(String(200), unique=True)
    service_scope: Mapped[str] = mapped_column(Text)
    jurisdiction_type: Mapped[str] = mapped_column(String(100))
    jurisdiction_mapping: Mapped[str] = mapped_column(Text)
    contact_email_demo: Mapped[str] = mapped_column(String(320))
    contact_channel: Mapped[str] = mapped_column(String(200))
    mock_webhook_id: Mapped[str] = mapped_column(String(100), unique=True)
    notes: Mapped[str] = mapped_column(Text)


class CivicJurisdiction(Base):
    __tablename__ = "demo_jurisdictions"
    department_id: Mapped[str] = mapped_column(ForeignKey("demo_departments.department_id"), primary_key=True)
    taluka: Mapped[str] = mapped_column(String(100), primary_key=True)
    taluka_key: Mapped[str] = mapped_column(String(100), index=True)


class CategoryPolicy(Base):
    __tablename__ = "demo_category_policies"
    category_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    category: Mapped[str] = mapped_column(String(200))
    subcategory: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str] = mapped_column(ForeignKey("demo_departments.department_id"), index=True)
    default_assignee: Mapped[str] = mapped_column(String(240))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    default_priority: Mapped[str] = mapped_column(String(16))
    auto_resolution_allowed: Mapped[bool] = mapped_column(Boolean)
    policy_note: Mapped[str] = mapped_column(Text)
    __table_args__ = (
        CheckConstraint("sla_days > 0", name="ck_demo_policy_sla"),
        CheckConstraint("NOT auto_resolution_allowed OR (NOT sensitive AND NOT identity_hiding)", name="ck_demo_policy_protected"),
    )


class HistoricalCase(Base):
    __tablename__ = "demo_historical_cases"
    grievance_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    complaint_text: Mapped[str] = mapped_column(Text)
    category_id: Mapped[str] = mapped_column(ForeignKey("demo_category_policies.category_id"))
    department_id: Mapped[str] = mapped_column(ForeignKey("demo_departments.department_id"))
    taluka: Mapped[str] = mapped_column(String(100))
    locality: Mapped[str] = mapped_column(String(200))
    submission_date: Mapped[date] = mapped_column(Date)
    resolution_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32))
    resolution_text: Mapped[str] = mapped_column(Text)
    citizen_feedback: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(16))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    resolution_actor: Mapped[str] = mapped_column(String(32))
    ai_auto_closed: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (
        CheckConstraint("sla_days > 0", name="ck_demo_history_sla"),
        CheckConstraint("resolution_date IS NULL OR resolution_date >= submission_date", name="ck_demo_history_dates"),
        CheckConstraint("NOT ai_auto_closed OR (NOT sensitive AND NOT identity_hiding)", name="ck_demo_history_protected"),
        Index("ix_demo_history_category_date", "category_id", "submission_date"),
        Index("ix_demo_history_dept_taluka", "department_id", "taluka"),
    )


class HistoricalEmbedding(Base):
    """Versioned vectors for non-protected synthetic precedent, never live complaints."""
    __tablename__ = "demo_case_embeddings"
    grievance_id: Mapped[str] = mapped_column(ForeignKey("demo_historical_cases.grievance_id", ondelete="CASCADE"), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    from sqlalchemy import JSON
    embedding: Mapped[list] = mapped_column(JSON, nullable=False)
