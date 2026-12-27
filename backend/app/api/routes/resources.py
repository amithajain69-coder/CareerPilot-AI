import asyncio
import uuid
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.llm import get_llm_client, get_llm_client_factory
from app.core.config import Settings, get_settings
from app.core.database import SessionFactory, get_session, get_session_factory
from app.core.exceptions import ApiError
from app.models import User
from app.schemas.ats import ATSCheckReport
from app.schemas.company_suggestions import (
    CompanySuggestionReport,
    CompanySuggestionRequest,
)
from app.schemas.job_match import JobMatchRequest
from app.schemas.resources import (
    AnalysisResponse,
    GeneratedResumeResponse,
    JobDescriptionCreate,
    JobDescriptionResponse,
    ResumeResponse,
)
from app.schemas.tailored_resume import (
    GenerateTailoredResumeRequest,
    ReviewResumeChangeRequest,
)
from app.services.analyses import AnalysisService, run_analysis_task
from app.services.ats import analyze_ats_compatibility
from app.services.company_suggestions import CompanySuggestionsAnalyzer
from app.services.job_matching import JOB_MATCH_ANALYSIS_TYPE, run_job_match_task
from app.services.llm.client import LLMClientFactory
from app.services.llm.interface import StructuredLLM
from app.services.resources import ResourceService
from app.services.resume_documents import MAX_RESUME_SIZE_BYTES
from app.services.resume_export import export_approved_resume
from app.services.resumes import ResumeService
from app.services.tailored_resumes import TailoredResumeService
from app.storage.dependencies import get_resume_storage
from app.storage.interface import ResumeStorage

router = APIRouter(tags=["resources"])


@router.post("/resumes", response_model=ResumeResponse, status_code=201)
async def upload_resume(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    storage: Annotated[ResumeStorage, Depends(get_resume_storage)],
    llm_client: Annotated[StructuredLLM, Depends(get_llm_client)],
    file: Annotated[UploadFile, File()],
) -> ResumeResponse:
    try:
        content = await file.read(MAX_RESUME_SIZE_BYTES + 1)
        resume = await ResumeService(session, storage).upload(
            user.id,
            file.filename,
            content,
            llm_client,
        )
    finally:
        await file.close()
    return ResumeResponse.model_validate(resume)


@router.get("/resumes", response_model=list[ResumeResponse])
async def list_resumes(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ResumeResponse]:
    resumes = await ResourceService(session).list_resumes(
        user.id, offset=offset, limit=limit
    )
    return [ResumeResponse.model_validate(resume) for resume in resumes]


@router.get("/resumes/{resource_id}", response_model=ResumeResponse)
async def get_resume(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ResumeResponse:
    resume = await ResourceService(session).get_resume(resource_id, user.id)
    if resume is None:
        raise HTTPException(status_code=404)
    return ResumeResponse.model_validate(resume)


@router.get(
    "/resumes/{resource_id}/ats-check",
    response_model=ATSCheckReport,
)
async def get_resume_ats_check(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    storage: Annotated[ResumeStorage, Depends(get_resume_storage)],
) -> ATSCheckReport:
    resume = await ResourceService(session).get_resume(resource_id, user.id)
    if resume is None:
        raise HTTPException(status_code=404)
    try:
        content = await storage.read(resume.storage_key)
    except OSError as error:
        raise ApiError(
            503,
            "resume_file_unavailable",
            "The stored resume file is unavailable for ATS analysis.",
        ) from error
    return await asyncio.to_thread(
        analyze_ats_compatibility,
        resume.extracted_text,
        resume.storage_key,
        content,
    )


@router.delete("/resumes/{resource_id}", status_code=204)
async def delete_resume(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    storage: Annotated[ResumeStorage, Depends(get_resume_storage)],
) -> Response:
    deleted = await ResumeService(session, storage).delete(resource_id, user.id)
    if not deleted:
        raise HTTPException(status_code=404)
    return Response(status_code=204)


@router.post(
    "/resumes/{resource_id}/analyses",
    response_model=AnalysisResponse,
    status_code=202,
)
async def create_resume_analysis(
    resource_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    session_factory: Annotated[SessionFactory, Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_client_factory: Annotated[
        LLMClientFactory,
        Depends(get_llm_client_factory),
    ],
) -> AnalysisResponse:
    analysis = await AnalysisService(session).create(
        owner_id=user.id,
        resume_id=resource_id,
        daily_limit=settings.analysis_daily_limit,
    )
    if analysis is None:
        raise HTTPException(status_code=404)
    background_tasks.add_task(
        run_analysis_task,
        analysis_id=analysis.id,
        session_factory=session_factory,
        llm_client_factory=llm_client_factory,
        score_weights=settings.analysis_score_weights,
    )
    return AnalysisResponse.model_validate(analysis)


@router.post(
    "/resumes/{resource_id}/matches",
    response_model=AnalysisResponse,
    status_code=202,
)
async def create_job_match(
    resource_id: uuid.UUID,
    request: JobMatchRequest,
    background_tasks: BackgroundTasks,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    session_factory: Annotated[SessionFactory, Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_client_factory: Annotated[
        LLMClientFactory,
        Depends(get_llm_client_factory),
    ],
) -> AnalysisResponse:
    analysis = await AnalysisService(session).create(
        owner_id=user.id,
        resume_id=resource_id,
        daily_limit=settings.analysis_daily_limit,
        analysis_type=JOB_MATCH_ANALYSIS_TYPE,
        job_description_id=request.job_description_id,
    )
    if analysis is None:
        raise HTTPException(status_code=404)
    background_tasks.add_task(
        run_job_match_task,
        analysis_id=analysis.id,
        session_factory=session_factory,
        llm_client_factory=llm_client_factory,
    )
    return AnalysisResponse.model_validate(analysis)


@router.post(
    "/job-descriptions",
    response_model=JobDescriptionResponse,
    status_code=201,
)
async def create_job_description(
    request: JobDescriptionCreate,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobDescriptionResponse:
    job_description = await ResourceService(session).create_job_description(
        owner_id=user.id,
        title=request.title,
        company=request.company,
        raw_text=request.raw_text,
    )
    return JobDescriptionResponse.model_validate(job_description)


@router.get(
    "/job-descriptions/{resource_id}",
    response_model=JobDescriptionResponse,
)
async def get_job_description(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobDescriptionResponse:
    job_description = await ResourceService(session).get_job_description(
        resource_id,
        user.id,
    )
    if job_description is None:
        raise HTTPException(status_code=404)
    return JobDescriptionResponse.model_validate(job_description)


@router.post(
    "/job-descriptions/{resource_id}/company-suggestions",
    response_model=CompanySuggestionReport,
)
async def get_company_focused_suggestions(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    llm_client: Annotated[StructuredLLM, Depends(get_llm_client)],
    request: CompanySuggestionRequest | None = None,
) -> CompanySuggestionReport:
    job_description = await ResourceService(session).get_job_description(
        resource_id,
        user.id,
    )
    if job_description is None:
        raise HTTPException(status_code=404)
    return await CompanySuggestionsAnalyzer(llm_client).suggest(
        company_name=job_description.company,
        job_title=job_description.title,
        job_description=job_description.raw_text,
        company_notes=request.notes if request is not None else "",
    )


@router.get("/analyses/{resource_id}", response_model=AnalysisResponse)
async def get_analysis(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AnalysisResponse:
    analysis = await ResourceService(session).get_analysis(resource_id, user.id)
    if analysis is None:
        raise HTTPException(status_code=404)
    return AnalysisResponse.model_validate(analysis)


@router.get(
    "/generated-resumes/{resource_id}",
    response_model=GeneratedResumeResponse,
)
async def get_generated_resume(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GeneratedResumeResponse:
    generated_resume = await ResourceService(session).get_generated_resume(
        resource_id,
        user.id,
    )
    if generated_resume is None:
        raise HTTPException(status_code=404)
    return GeneratedResumeResponse.model_validate(generated_resume)


@router.post(
    "/resumes/{resource_id}/generated-resumes",
    response_model=GeneratedResumeResponse,
    status_code=201,
)
async def create_tailored_resume(
    resource_id: uuid.UUID,
    request: GenerateTailoredResumeRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    llm_client: Annotated[StructuredLLM, Depends(get_llm_client)],
) -> GeneratedResumeResponse:
    generated_resume = await TailoredResumeService(session).create(
        owner_id=user.id,
        resume_id=resource_id,
        job_description_id=request.job_description_id,
        llm_client=llm_client,
    )
    if generated_resume is None:
        raise HTTPException(status_code=404)
    return GeneratedResumeResponse.model_validate(generated_resume)


@router.patch(
    "/generated-resumes/{resource_id}/changes/{change_id}",
    response_model=GeneratedResumeResponse,
)
async def review_tailored_resume_change(
    resource_id: uuid.UUID,
    change_id: uuid.UUID,
    request: ReviewResumeChangeRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GeneratedResumeResponse:
    generated_resume = await TailoredResumeService(session).decide_change(
        owner_id=user.id,
        generated_resume_id=resource_id,
        change_id=change_id,
        decision=request.decision,
    )
    if generated_resume is None:
        raise HTTPException(status_code=404)
    return GeneratedResumeResponse.model_validate(generated_resume)


@router.get("/generated-resumes/{resource_id}/export")
async def export_tailored_resume(
    resource_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    file_format: Annotated[Literal["docx", "pdf"], Query(alias="format")],
) -> Response:
    generated_resume = await ResourceService(session).get_generated_resume(
        resource_id,
        user.id,
    )
    if generated_resume is None:
        raise HTTPException(status_code=404)
    content = export_approved_resume(generated_resume, file_format)
    media_types = {
        "docx": (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        "pdf": "application/pdf",
    }
    return Response(
        content=content,
        media_type=media_types[file_format],
        headers={
            "Content-Disposition": (
                f'attachment; filename="tailored-resume.{file_format}"'
            )
        },
    )
