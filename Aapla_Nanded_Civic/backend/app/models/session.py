from datetime import datetime
from sqlalchemy import Index, Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped,mapped_column
from app.database import Base

class CivicSession(Base):
    __tablename__="civic_sessions"
    __table_args__=(Index("ix_civic_sessions_expiry","expires_at"),)
    digest: Mapped[str]=mapped_column(String(64),primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    mfa: Mapped[bool]=mapped_column(Boolean,nullable=False)
    revoked: Mapped[bool]=mapped_column(Boolean,nullable=False,default=False,server_default="0")
