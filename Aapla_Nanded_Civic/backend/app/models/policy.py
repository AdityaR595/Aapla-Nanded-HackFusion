from datetime import datetime
from sqlalchemy import JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class PolicyRelease(Base):
    __tablename__ = "policy_releases"
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    snapshot: Mapped[dict] = mapped_column(JSON)
    changes: Mapped[list] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(String(64))
    activated_at: Mapped[datetime] = mapped_column(server_default=func.now())

