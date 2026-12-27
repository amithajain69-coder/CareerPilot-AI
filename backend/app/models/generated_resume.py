import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.job_description import JobDescription
    from app.models.resume import Resume


class GeneratedResume(TimestampMixin, Base):
    __tablename__ = "generated_resumes"
    __table_args__ = (
        Index("ix_generated_resumes_source_created", "source_resume_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_resume_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_description_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_descriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    content_json: Mapped[dict[str, Any] | list[Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    source_resume: Mapped["Resume"] = relationship(back_populates="generated_resumes")
    job_description: Mapped["JobDescription"] = relationship(
        back_populates="generated_resumes",
    )
