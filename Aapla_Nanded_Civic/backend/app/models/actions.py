"""Transactional action ledger, private inbox, delivery outbox and escalation state."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class CaseAction(Base):
    __tablename__="case_actions"
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    event_key: Mapped[str]=mapped_column(String(64),unique=True,nullable=False)
    grievance_id: Mapped[int]=mapped_column(ForeignKey("grievances.id"),index=True)
    department_id: Mapped[int]=mapped_column(ForeignKey("departments.id"))
    kind: Mapped[str]=mapped_column(String(48))
    case_status: Mapped[str]=mapped_column(String(100))
    actor: Mapped[str]=mapped_column(String(24))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())

class CaseNotification(Base):
    __tablename__="case_notifications"
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    action_id: Mapped[str]=mapped_column(ForeignKey("case_actions.id"),index=True)
    recipient_id: Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    read_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    __table_args__=(UniqueConstraint("action_id","recipient_id",name="uq_case_notification_recipient"),)

class ActionDelivery(Base):
    __tablename__="action_deliveries"
    __table_args__=(Index("ix_action_deliveries_due","state","next_attempt_at","id"),)
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    delivery_key: Mapped[str]=mapped_column(String(64),unique=True,nullable=False)
    action_id: Mapped[str]=mapped_column(ForeignKey("case_actions.id"),index=True)
    notification_id: Mapped[str|None]=mapped_column(ForeignKey("case_notifications.id"))
    channel: Mapped[str]=mapped_column(String(24))
    destination: Mapped[str]=mapped_column(String(160))
    state: Mapped[str]=mapped_column(String(24),index=True)
    attempts: Mapped[int]=mapped_column(Integer,default=0,server_default="0")
    next_attempt_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    last_error: Mapped[str|None]=mapped_column(String(100))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class MockDeliveryReceipt(Base):
    __tablename__="mock_delivery_receipts"
    delivery_id: Mapped[str]=mapped_column(ForeignKey("action_deliveries.id"),primary_key=True)
    channel: Mapped[str]=mapped_column(String(24))
    destination: Mapped[str]=mapped_column(String(160))
    payload: Mapped[dict]=mapped_column(JSON)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())

class CaseEscalation(Base):
    __tablename__="case_escalations"
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    grievance_id: Mapped[int]=mapped_column(ForeignKey("grievances.id"),index=True)
    action_id: Mapped[str]=mapped_column(ForeignKey("case_actions.id"))
    reason: Mapped[str]=mapped_column(String(48))
    cycle: Mapped[int]=mapped_column(Integer,default=0)
    state: Mapped[str]=mapped_column(String(24),index=True)
    acknowledged_by: Mapped[int|None]=mapped_column(ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    __table_args__=(UniqueConstraint("grievance_id","reason","cycle",name="uq_case_escalation_cycle"),)

class DemoTraceShare(Base):
    __tablename__="demo_trace_shares"
    token_hash: Mapped[str]=mapped_column(String(64),primary_key=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    snapshot: Mapped[dict]=mapped_column(JSON)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
