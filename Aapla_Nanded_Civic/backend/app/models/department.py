from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    sla_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48, server_default="48")
    grievances: Mapped[list["Grievance"]] = relationship(back_populates="department")
