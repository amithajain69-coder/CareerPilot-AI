import struct
import zlib
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from httpx import AsyncClient
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.security import create_access_token
from app.main import app
from app.models import Resume, User
from app.schemas.ats import ATSCheck
from app.services.ats import (
    _check_contact_details,
    _check_length,
    _check_section_headings,
    _check_text_extractable,
    analyze_ats_compatibility,
)
from app.storage.dependencies import get_resume_storage
from app.storage.local import LocalResumeStorage

ATS_TEXT = (
    "Jordan Lee\njordan.lee@example.com\n+1 (555) 123-4567\n"
    "Professional Summary\nExperience\nEducation\nSkills\n"
    "Jan 2020 - Mar 2022\nBuilt reliable services."
)


def _check_status(check: ATSCheck) -> str:
    return check.status


def _png_bytes() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
        + chunk(b"IEND", b"")
    )


def _docx_bytes(
    text: str,
    *,
    table: bool = False,
    columns: bool = False,
    image: bool = False,
    header_text: str = "",
    footer_text: str = "",
) -> bytes:
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    if table:
        document.add_table(rows=2, cols=2)
    if columns:
        columns_element = OxmlElement("w:cols")
        columns_element.set(qn("w:num"), "2")
        document.sections[0]._sectPr.append(columns_element)
    if image:
        document.add_picture(BytesIO(_png_bytes()))
    if header_text:
        document.sections[0].header.paragraphs[0].text = header_text
    if footer_text:
        document.sections[0].footer.paragraphs[0].text = footer_text
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pdf_bytes(
    placements: list[tuple[float, float, str]],
    *,
    image: bool = False,
) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    resources = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    stream = DecodedStreamObject()
    chunks = []
    for x, y, text in placements:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        chunks.append(f"BT /F1 12 Tf {x} {y} Td ({escaped}) Tj ET")
    if image:
        image_stream = DecodedStreamObject()
        image_stream.set_data(b"\xff\x00\x00")
        image_stream.update(
            {
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/Width"): NumberObject(1),
                NameObject("/Height"): NumberObject(1),
                NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
                NameObject("/BitsPerComponent"): NumberObject(8),
            }
        )
        resources[NameObject("/XObject")] = DictionaryObject(
            {NameObject("/Im0"): writer._add_object(image_stream)}
        )
        chunks.append("q 1 0 0 1 72 72 cm /Im0 Do Q")
    stream.set_data("\n".join(chunks).encode("ascii"))
    page[NameObject("/Resources")] = resources
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Resume text", "pass"),
        (" \n\t ", "fail"),
    ],
)
def test_text_extractability_rule(text: str, expected: str) -> None:
    assert _check_status(_check_text_extractable(text)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("jordan@example.com +1 555 123 4567", "pass"),
        ("jordan@example.com", "warning"),
        ("+1 555 123 4567", "warning"),
        ("No contact details", "fail"),
        ("jordan@example.com 2020-2022", "warning"),
    ],
)
def test_contact_details_rule(text: str, expected: str) -> None:
    assert _check_status(_check_contact_details(text)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Experience\nEducation\nSkills", "pass"),
        ("Experience", "warning"),
        ("No headings", "fail"),
    ],
)
def test_standard_section_headings_rule(text: str, expected: str) -> None:
    assert _check_status(_check_section_headings(text)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Jan 2020\nMar 2022", "pass"),
        ("01/2020\n02/2022", "pass"),
        ("Jan 2020\n02/2022", "warning"),
        ("Jan 2020\n02/2022\n2023-03", "fail"),
        ("No dates here", "warning"),
    ],
)
def test_date_consistency_rule(text: str, expected: str) -> None:
    report = analyze_ats_compatibility(
        text,
        "resume.docx",
        _docx_bytes(text),
    )
    assert report.checks["date_consistency"].status == expected


def test_docx_detects_tables_columns_images_and_header_footer_text() -> None:
    content = _docx_bytes(
        ATS_TEXT,
        table=True,
        columns=True,
        image=True,
        header_text="Header contact information",
        footer_text="Page 1",
    )

    report = analyze_ats_compatibility(ATS_TEXT, "resume.docx", content)

    for name in ("tables", "columns", "images", "headers_footers"):
        assert report.checks[name].status == "warning"
        assert report.checks[name].fix


def test_pdf_detects_columns_without_treating_them_as_a_table() -> None:
    content = _pdf_bytes(
        [
            (50, 700, "Left first"),
            (320, 690, "Right first"),
            (50, 650, "Left second"),
            (320, 640, "Right second"),
            (50, 500, "Body content"),
        ]
    )

    report = analyze_ats_compatibility(ATS_TEXT, "resume.pdf", content)

    assert report.checks["columns"].status == "warning"
    assert report.checks["tables"].status == "pass"


def test_pdf_detects_tables_images_and_header_footer_text() -> None:
    content = _pdf_bytes(
        [
            (50, 740, "Header"),
            (50, 700, "Name"),
            (300, 700, "Date"),
            (50, 680, "Engineer"),
            (300, 680, "2020-2022"),
            (50, 500, "Body text"),
            (50, 45, "Footer"),
        ],
        image=True,
    )

    report = analyze_ats_compatibility(ATS_TEXT, "resume.pdf", content)

    assert report.checks["tables"].status == "warning"
    assert report.checks["images"].status == "warning"
    assert report.checks["headers_footers"].status == "warning"


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (0, "fail"),
        (99, "fail"),
        (100, "warning"),
        (199, "warning"),
        (200, "pass"),
        (1000, "pass"),
        (1001, "warning"),
        (1500, "warning"),
        (1501, "fail"),
    ],
)
def test_reasonable_length_rule(count: int, expected: str) -> None:
    assert _check_status(_check_length("word " * count)) == expected


def test_ats_total_is_labeled_as_an_estimate_and_every_check_has_a_fix() -> None:
    report = analyze_ats_compatibility(
        ATS_TEXT,
        "resume.docx",
        _docx_bytes(ATS_TEXT),
    )

    assert 0 <= report.estimated_score <= 100
    assert "Estimate only" in report.estimate_note
    assert set(report.checks) == {
        "text_extractable",
        "contact_details",
        "section_headings",
        "date_consistency",
        "tables",
        "columns",
        "images",
        "headers_footers",
        "length",
    }
    assert all(
        check.status in {"pass", "warning", "fail"} for check in report.checks.values()
    )
    assert all(check.fix for check in report.checks.values())


@pytest.fixture
async def ats_test_context(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], Path]]:
    client, session_factory = auth_test_client
    app.dependency_overrides[get_resume_storage] = lambda: LocalResumeStorage(tmp_path)
    try:
        yield client, session_factory, tmp_path
    finally:
        app.dependency_overrides.pop(get_resume_storage, None)


@pytest.mark.anyio
async def test_ats_endpoint_uses_owned_resume_and_stored_file(
    ats_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        Path,
    ],
) -> None:
    client, session_factory, storage_root = ats_test_context
    user_id = uuid4()
    storage_key = f"{uuid4().hex}.docx"
    async with session_factory() as session:
        user = User(id=user_id, email=f"{user_id}@example.com")
        resume = Resume(
            owner=user,
            filename="resume.docx",
            storage_key=storage_key,
            extracted_text=ATS_TEXT,
        )
        session.add_all([user, resume])
        await session.commit()
        resume_id = resume.id
    token = create_access_token(user_id, get_settings())
    stored_file = LocalResumeStorage(storage_root)
    await stored_file.save(storage_key, _docx_bytes(ATS_TEXT))

    response = await client.get(
        f"/api/v1/resumes/{resume_id}/ats-check",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["estimate_note"].startswith("Estimate only")
    assert response.json()["checks"]["text_extractable"]["status"] == "pass"

    other_user = User(email=f"{uuid4()}@example.com")
    async with session_factory() as session:
        session.add(other_user)
        await session.commit()
        other_token = create_access_token(other_user.id, get_settings())
    foreign = await client.get(
        f"/api/v1/resumes/{resume_id}/ats-check",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert foreign.status_code == 404
