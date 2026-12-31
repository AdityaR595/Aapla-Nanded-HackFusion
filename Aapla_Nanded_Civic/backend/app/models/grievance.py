from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


from sqlalchemy import JSON

class AgentSwitch(Base):
    __tablename__="agent_switch"
    name: Mapped[str]=mapped_column(String(32),primary_key=True)
    enabled: Mapped[bool]=mapped_column(Boolean)

class Receipt(Base):
    __tablename__="processing_receipt"
    id: Mapped[int]=mapped_column(primary_key=True)
    owner: Mapped[int]=mapped_column(ForeignKey("users.id"))
    purpose: Mapped[str]=mapped_column(String(200))
    at: Mapped[datetime]=mapped_column(DateTime,server_default=func.now())

class Grievance(Base):
    operations: Mapped[dict | None]=mapped_column(JSON)
    policy_answers: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    __tablename__ = "grievances"
    __table_args__ = (
        Index("ix_grievances_citizen_id_id", "citizen_id", "id"),
        Index("ix_grievances_assigned_worker_id_id", "assigned_worker_id", "id"),
        Index("ix_grievances_department_id_id", "department_id", "id"),
        Index("ix_grievances_status_id", "status", "id"),
        Index("ix_grievances_dept_ward_status","department_id","ward","status","id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    linked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="English", server_default="English")
    category: Mapped[str] = mapped_column(String(120), nullable=False, default="General Civic Issue", server_default="General Civic Issue")
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="Medium", server_default="Medium")
    status: Mapped[str] = mapped_column(String(100), nullable=False, default="Submitted", server_default="Submitted")

    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False)
    ward: Mapped[str | None] = mapped_column(String(150), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    citizen_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    citizen_name: Mapped[str | None] = mapped_column(String(150), nullable=True)

    assigned_worker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_worker_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    work_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    work_order_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    before_photo: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_photo: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    sla_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_risk_score: Mapped[int] = mapped_column(Integer, nullable=False, default=35, server_default="35")
    is_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    ai_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    ai_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    similar_cases_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    duplicate_group_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    human_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    citizen_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    citizen_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    timeline_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    department: Mapped["Department"] = relationship(back_populates="grievances")
