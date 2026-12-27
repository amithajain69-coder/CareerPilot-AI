import sqlite3
import uuid

from sqlalchemy import create_engine, delete, event, func, select
from sqlalchemy.orm import Session

from app.models import Analysis, Base, GeneratedResume, JobDescription, Resume, User


def _enable_sqlite_foreign_keys(
    dbapi_connection: sqlite3.Connection,
    _: object,
) -> None:
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


def test_deleting_user_cascades_through_all_owned_data() -> None:
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    Base.metadata.create_all(engine)

    user_id = uuid.uuid4()
    with Session(engine) as session:
        user = User(id=user_id, email="user@example.com")
        resume = Resume(
            owner=user,
            filename="resume.pdf",
            storage_key="users/resume.pdf",
        )
        job_description = JobDescription(
            owner=user,
            title="Engineer",
            company="Example Co",
            raw_text="Role description",
        )
        session.add_all(
            [
                user,
                Analysis(
                    resume=resume,
                    job_description=job_description,
                    analysis_type="match",
                ),
                GeneratedResume(
                    source_resume=resume,
                    job_description=job_description,
                    content_json={"sections": []},
                ),
            ]
        )
        session.commit()

        session.execute(delete(User).where(User.id == user_id))
        session.commit()

        for model in (User, Resume, JobDescription, Analysis, GeneratedResume):
            count = session.scalar(select(func.count()).select_from(model))
            assert count == 0

    engine.dispose()


def test_deleting_job_description_keeps_analysis_and_clears_optional_link() -> None:
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(email="user@example.com")
        resume = Resume(
            owner=user,
            filename="resume.pdf",
            storage_key="users/resume.pdf",
        )
        job_description = JobDescription(
            owner=user,
            title="Engineer",
            raw_text="Role description",
        )
        analysis = Analysis(
            resume=resume,
            job_description=job_description,
            analysis_type="match",
        )
        session.add_all([user, analysis])
        session.commit()
        analysis_id = analysis.id
        job_description_id = job_description.id

        session.execute(
            delete(JobDescription).where(JobDescription.id == job_description_id)
        )
        session.commit()
        session.expire_all()

        persisted_analysis = session.get(Analysis, analysis_id)
        assert persisted_analysis is not None
        assert persisted_analysis.job_description_id is None
        assert session.get(Resume, resume.id) is not None

    engine.dispose()
