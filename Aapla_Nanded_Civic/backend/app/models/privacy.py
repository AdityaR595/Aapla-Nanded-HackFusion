from datetime import datetime
from sqlalchemy import String, Text, DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped,mapped_column
from app.database import Base

class PrivacyRequest(Base):
    __tablename__="privacy_requests"
    __table_args__=(Index("ix_privacy_requests_owner_id","owner_id","id"),)
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    owner_id:Mapped[int]=mapped_column(ForeignKey("users.id"),nullable=False)
    purpose:Mapped[str]=mapped_column(String(32),nullable=False)
    state:Mapped[str]=mapped_column(String(24),nullable=False,default="open",server_default="open")
    note:Mapped[str]=mapped_column(Text,nullable=False)
    decision:Mapped[str|None]=mapped_column(Text)
    reviewer_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    reviewed_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
