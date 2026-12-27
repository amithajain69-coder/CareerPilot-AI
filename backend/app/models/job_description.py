import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.analysis import Analysis
    from app.models.generated_resume import GeneratedResume
    from app.models.user import User


class JobDescription(TimestampMixin, Base):
    __tablename__ = "job_descriptions"
    __table_args__ = (
        Index("ix_job_descriptions_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)

    owner: Mapped["User"] = relationship(back_populates="job_descriptions")
    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="job_description",
        passive_deletes=True,
    )
    generated_resumes: Mapped[list["GeneratedResume"]] = relationship(
        back_populates="job_description",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
