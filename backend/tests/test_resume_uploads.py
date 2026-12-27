from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from typing import TypeVar
from uuid import uuid4
from zipfile import ZipFile

import pytest
from docx import Document
from httpx import AsyncClient
from pydantic import BaseModel
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.dependencies.llm import get_llm_client
from app.core.config import get_settings
from app.core.security import create_access_token
from app.main import app
from app.models import User
from app.schemas.parsed_resume import ParsedResume
from app.services.llm.client import LLMResult, LLMUsage
from app.services.resume_documents import MAX_RESUME_SIZE_BYTES
from app.storage.dependencies import get_resume_storage
from app.storage.local import LocalResumeStorage

T = TypeVar("T", bound=BaseModel)


class FakeStructuredLLM:
    async def generate_structured(
        self,
        *,
        response_model: type[T],
        prompt_version: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult[T]:
        del prompt_version, system_prompt, user_prompt
        parsed = response_model.model_validate(
            ParsedResume(summary="Parsed by test fake").model_dump()
        )
        return LLMResult(
            output=parsed,
            model="fake-model",
            prompt_version="fake.v1",
            usage=LLMUsage(input_tokens=12, output_tokens=8),
        )


@pytest.fixture
async def resume_test_context(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], Path]]:
    client, session_factory = auth_test_client
    app.dependency_overrides[get_resume_storage] = lambda: LocalResumeStorage(tmp_path)
    app.dependency_overrides[get_llm_client] = lambda: FakeStructuredLLM()
    try:
        yield client, session_factory, tmp_path
    finally:
        app.dependency_overrides.pop(get_resume_storage, None)
        app.dependency_overrides.pop(get_llm_client, None)


async def _access_token(
    session_factory: async_sessionmaker[AsyncSession],
) -> str:
    async with session_factory() as session:
        user = User(email=f"{uuid4()}@example.com")
        session.add(user)
        await session.commit()
        return create_access_token(user.id, get_settings())


def _pdf_bytes(text: str | None = "Resume text") -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text is not None:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_reference = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_reference})}
        )
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(content)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _docx_bytes(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _corrupt_docx_bytes() -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as package:
        package.writestr("[Content_Types].xml", "<Types>")
        package.writestr("word/document.xml", "<document>")
    return buffer.getvalue()


@pytest.mark.anyio
async def test_resume_upload_list_view_delete_and_path_isolation(
    resume_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        Path,
    ],
) -> None:
    client, session_factory, storage_root = resume_test_context
    token = await _access_token(session_factory)
    headers = {"Authorization": f"Bearer {token}"}
    pdf_content = _pdf_bytes()
    pdf_content += b" " * (MAX_RESUME_SIZE_BYTES - len(pdf_content))

    uploaded = await client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("..\\private\\resume.pdf", pdf_content, "application/pdf")},
    )

    assert uploaded.status_code == 201
    resume = uploaded.json()
    assert resume["filename"] == "resume.pdf"
    assert resume["extracted_text"] == "Resume text"
    assert resume["parsed_json"]["summary"] == "Parsed by test fake"
    assert resume["storage_key"].endswith(".pdf")
    assert len(resume["storage_key"].split(".")[0]) == 32
    stored_path = storage_root / resume["storage_key"]
    assert stored_path.is_file()
    assert stored_path.read_bytes() == pdf_content

    listed = await client.get("/api/v1/resumes", headers=headers)
    viewed = await client.get(
        f"/api/v1/resumes/{resume['id']}",
        headers=headers,
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [resume["id"]]
    assert viewed.status_code == 200
    assert viewed.json()["extracted_text"] == "Resume text"

    deleted = await client.delete(
        f"/api/v1/resumes/{resume['id']}",
        headers=headers,
    )
    assert deleted.status_code == 204
    assert not stored_path.exists()
    assert (await client.get("/api/v1/resumes", headers=headers)).json() == []


@pytest.mark.anyio
async def test_resume_upload_accepts_docx_and_extracts_text(
    resume_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        Path,
    ],
) -> None:
    client, session_factory, _ = resume_test_context
    token = await _access_token(session_factory)

    response = await client.post(
        "/api/v1/resumes",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("resume.docx", _docx_bytes("DOCX resume text"))},
    )

    assert response.status_code == 201
    assert response.json()["extracted_text"] == "DOCX resume text"
    assert response.json()["parsed_json"]["summary"] == "Parsed by test fake"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("filename", "content_kind", "expected_status", "expected_code"),
    [
        (
            "resume.pdf",
            "oversized",
            413,
            "file_too_large",
        ),
        ("resume.pdf", "wrong-type", 415, "unsupported_file_type"),
        ("resume.pdf", "corrupt", 400, "invalid_document"),
        ("resume.docx", "corrupt-docx", 400, "invalid_document"),
    ],
)
async def test_resume_upload_rejects_invalid_files_with_standard_errors(
    resume_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        Path,
    ],
    filename: str,
    content_kind: str,
    expected_status: int,
    expected_code: str,
) -> None:
    client, session_factory, _ = resume_test_context
    token = await _access_token(session_factory)
    content = {
        "oversized": b"x" * (MAX_RESUME_SIZE_BYTES + 1),
        "wrong-type": b"not a PDF",
        "corrupt": b"%PDF-1.7\ncorrupt",
        "corrupt-docx": _corrupt_docx_bytes(),
    }[content_kind]

    response = await client.post(
        "/api/v1/resumes",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": (filename, content)},
    )

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]


@pytest.mark.anyio
async def test_resume_upload_rejects_scanned_pdf_and_cross_owner_access(
    resume_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        Path,
    ],
) -> None:
    client, session_factory, storage_root = resume_test_context
    owner_token = await _access_token(session_factory)
    other_token = await _access_token(session_factory)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    scanned = await client.post(
        "/api/v1/resumes",
        headers=owner_headers,
        files={"file": ("scanned.pdf", _pdf_bytes(None), "application/pdf")},
    )
    assert scanned.status_code == 422
    assert scanned.json()["error"]["code"] == "no_extractable_text"
    assert "Scanned or image-only" in scanned.json()["error"]["message"]

    uploaded = await client.post(
        "/api/v1/resumes",
        headers=owner_headers,
        files={"file": ("owner.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert uploaded.status_code == 201
    resume = uploaded.json()
    stored_path = storage_root / resume["storage_key"]

    assert (await client.get("/api/v1/resumes", headers=other_headers)).json() == []
    assert (
        await client.get(
            f"/api/v1/resumes/{resume['id']}",
            headers=other_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/resumes/{resume['id']}",
            headers=other_headers,
        )
    ).status_code == 404
    assert stored_path.exists()
