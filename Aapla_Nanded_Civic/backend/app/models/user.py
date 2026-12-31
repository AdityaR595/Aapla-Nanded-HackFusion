from datetime import datetime
from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(180), unique=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="citizen", index=True)
    department_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ward: Mapped[str | None] = mapped_column(String(150), nullable=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="mr")
    auth_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="username_password")
    digilocker_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    digilocker_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    provider_subject: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(150), nullable=True)
    can_review_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    adult_attested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invite_digest: Mapped[str | None] = mapped_column(String(64))
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approval_reference: Mapped[str | None] = mapped_column(String(160))
    access_version: Mapped[int] = mapped_column(nullable=False,default=0,server_default="0")
    provider_issuer: Mapped[str | None] = mapped_column(String(255))
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean,nullable=False,default=False,server_default="0")
    notify_email: Mapped[bool] = mapped_column(Boolean,nullable=False,default=False,server_default="0")
    notification_email_verified: Mapped[str | None] = mapped_column(String(180))
