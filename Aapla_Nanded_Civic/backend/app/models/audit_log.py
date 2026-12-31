import hashlib
import json
from sqlalchemy import event, inspect, select, text
from sqlalchemy.orm import Session
from datetime import datetime
from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AiAuditLog(Base):
    __tablename__ = "ai_audit_logs"

    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", server_default="")
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", server_default="")

    id: Mapped[int] = mapped_column(primary_key=True)
    log_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    grievance_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    agent: Mapped[str] = mapped_column(String(120), nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    human_approval: Mapped[str] = mapped_column(String(120), nullable=False)
    actor: Mapped[str] = mapped_column(String(150), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def audit_digest(row) -> str:
    fields = [row.prev_hash, row.log_code, row.grievance_code, row.agent, row.decision, row.human_approval, row.actor]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


@event.listens_for(Session, "before_flush")
def _chain(session, context, instances):
    rows = [o for o in session.new if isinstance(o, AiAuditLog)]
    if not rows:
        return
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(7001)"))  # one writer extends the chain at a time
    with session.no_autoflush:
        prev = session.scalar(select(AiAuditLog.entry_hash).order_by(AiAuditLog.id.desc()).limit(1)) or ""
    for row in sorted(rows, key=lambda o: inspect(o).insert_order or 0):
        row.prev_hash = prev
        prev = row.entry_hash = audit_digest(row)
