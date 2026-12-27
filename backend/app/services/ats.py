import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zipfile import BadZipFile, LargeZipFile, ZipFile, is_zipfile

from pypdf import PdfReader, mult
from pypdf.errors import PdfReadError

from app.core.exceptions import ApiError
from app.schemas.ats import ATSCheck, ATSCheckReport
from app.services.resume_documents import (
    MAX_DOCX_ENTRIES,
    MAX_DOCX_UNCOMPRESSED_BYTES,
)

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAWING_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
VML_NS = "urn:schemas-microsoft-com:vml"
WORD_TAG = f"{{{WORD_NS}}}"

EMAIL_PATTERN = re.compile(
    r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w.-])",
    re.IGNORECASE,
)
PHONE_CANDIDATE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d().\s-]{5,}\d(?!\w)")
YEAR_PATTERN = re.compile(r"\b(?:19|20)\d{2}\b")
DATE_PATTERNS = (
    (
        "numeric_full_date",
        re.compile(
            r"\b(?:(?:0?[1-9]|1[0-2])[/.-](?:0?[1-9]|[12]\d|3[01])[/.-](?:19|20)\d{2}"
            r"|(?:19|20)\d{2}[/.-]\d{1,2}[/.-]\d{1,2})\b"
        ),
    ),
    (
        "month_year",
        re.compile(
            r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
            r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
            r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+(?:19|20)\d{2}\b",
            re.IGNORECASE,
        ),
    ),
    (
        "numeric_month_year",
        re.compile(r"\b(?:0?[1-9]|1[0-2])[/.-](?:19|20)\d{2}\b"),
    ),
    (
        "year_month",
        re.compile(r"\b(?:19|20)\d{2}[/.-](?:0?[1-9]|1[0-2])\b"),
    ),
)

SECTION_HEADINGS: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "professional summary", "profile", "objective"),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment history",
    ),
    "education": ("education", "academic background"),
    "skills": ("skills", "technical skills", "core competencies"),
    "projects": ("projects", "selected projects"),
    "certifications": ("certifications", "licenses", "licenses and certifications"),
    "achievements": ("achievements", "awards", "honors"),
}


@dataclass(frozen=True)
class _LayoutSignals:
    tables: bool = False
    columns: bool = False
    images: bool = False
    headers_footers: bool = False


@dataclass(frozen=True)
class _TextPosition:
    text: str
    x: float
    y: float


def analyze_ats_compatibility(
    extracted_text: str | None,
    storage_key: str,
    content: bytes,
) -> ATSCheckReport:
    extension = PurePosixPath(storage_key).suffix.casefold()
    if extension == ".pdf":
        layout = _inspect_pdf_layout(content)
    elif extension == ".docx":
        layout = _inspect_docx_layout(content)
    else:
        raise ApiError(
            415,
            "unsupported_file_type",
            "Only PDF and DOCX resumes can be checked.",
        )

    text = extracted_text or ""
    checks = {
        "text_extractable": _check_text_extractable(text),
        "contact_details": _check_contact_details(text),
        "section_headings": _check_section_headings(text),
        "date_consistency": _check_date_consistency(text),
        "tables": _check_layout_signal(
            layout.tables,
            found_message="A table was detected in the resume.",
            fix="Replace tables with simple paragraphs and standard section headings.",
        ),
        "columns": _check_layout_signal(
            layout.columns,
            found_message="A multi-column layout was detected.",
            fix="Use a single-column layout and keep reading order linear.",
        ),
        "images": _check_layout_signal(
            layout.images,
            found_message="An image or embedded graphic was detected.",
            fix=(
                "Keep important information as selectable text; "
                "do not place text in images."
            ),
        ),
        "headers_footers": _check_layout_signal(
            layout.headers_footers,
            found_message="Text was detected in a header or footer.",
            fix="Move contact details and other important text into the document body.",
        ),
        "length": _check_length(text),
    }
    scores = {"pass": 100, "warning": 50, "fail": 0}
    estimated_score = round(
        sum(scores[check.status] for check in checks.values()) / len(checks)
    )
    return ATSCheckReport(
        estimated_score=estimated_score,
        checks=checks,
    )


def _check_text_extractable(text: str) -> ATSCheck:
    if text.strip():
        return ATSCheck(
            status="pass",
            message="Resume text is extractable.",
            fix="No fix needed.",
        )
    return ATSCheck(
        status="fail",
        message="No resume text could be extracted.",
        fix="Upload a text-based PDF or DOCX; scanned documents need OCR first.",
    )


def _check_contact_details(text: str) -> ATSCheck:
    has_email = EMAIL_PATTERN.search(text) is not None
    has_phone = _has_phone_number(text)
    if has_email and has_phone:
        return ATSCheck(
            status="pass",
            message="An email address and phone number were found.",
            fix="No fix needed.",
        )
    missing: list[str] = []
    if not has_email:
        missing.append("email address")
    if not has_phone:
        missing.append("phone number")
    if has_email or has_phone:
        return ATSCheck(
            status="warning",
            message=f"Missing contact detail: {', '.join(missing)}.",
            fix=f"Add a reachable {' and '.join(missing)} in the document body.",
        )
    return ATSCheck(
        status="fail",
        message="No email address or phone number was found.",
        fix="Add a reachable email address and phone number in the document body.",
    )


def _has_phone_number(text: str) -> bool:
    for match in PHONE_CANDIDATE_PATTERN.finditer(text):
        candidate = match.group()
        digits = re.sub(r"\D", "", candidate)
        if 7 <= len(digits) <= 15 and not re.fullmatch(
            r"(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}",
            candidate,
        ):
            return True
    return False


def _check_section_headings(text: str) -> ATSCheck:
    lines = {
        re.sub(r"[\s:|]+$", "", re.sub(r"^[\s•*+\-\d.)]+", "", line)).casefold()
        for line in text.splitlines()
    }
    found = [
        category
        for category, headings in SECTION_HEADINGS.items()
        if any(line in headings for line in lines)
    ]
    missing = [
        category
        for category in ("experience", "education", "skills")
        if category not in found
    ]
    if len(found) >= 3:
        return ATSCheck(
            status="pass",
            message=f"Found {len(found)} standard section headings.",
            fix="No fix needed.",
        )
    if found:
        return ATSCheck(
            status="warning",
            message=f"Found only {len(found)} standard section heading(s).",
            fix=f"Add clear headings such as {', '.join(missing)}.",
        )
    return ATSCheck(
        status="fail",
        message="No standard section headings were recognized.",
        fix="Use headings such as Experience, Education, and Skills.",
    )


def _check_date_consistency(text: str) -> ATSCheck:
    formats = _find_date_formats(text)
    if not formats:
        return ATSCheck(
            status="warning",
            message="No recognizable dates were found.",
            fix="Add employment or education dates using a consistent format.",
        )
    if len(formats) == 1:
        return ATSCheck(
            status="pass",
            message="Recognizable dates use a consistent format.",
            fix="No fix needed.",
        )
    if len(formats) == 2:
        return ATSCheck(
            status="warning",
            message="More than one date format was detected.",
            fix="Use one date style throughout, such as Jan 2020 or 01/2020.",
        )
    return ATSCheck(
        status="fail",
        message="Three or more date formats were detected.",
        fix=(
            "Choose one date style and apply it consistently to all roles "
            "and education."
        ),
    )


def _find_date_formats(text: str) -> set[str]:
    formats: set[str] = set()
    occupied_spans: list[tuple[int, int]] = []
    for label, pattern in DATE_PATTERNS:
        for match in pattern.finditer(text):
            if any(
                match.start() < end and match.end() > start
                for start, end in occupied_spans
            ):
                continue
            formats.add(label)
            occupied_spans.append(match.span())
    for match in YEAR_PATTERN.finditer(text):
        if not any(
            match.start() < end and match.end() > start for start, end in occupied_spans
        ):
            formats.add("year")
    return formats


def _check_layout_signal(
    detected: bool,
    *,
    found_message: str,
    fix: str,
) -> ATSCheck:
    if detected:
        return ATSCheck(status="warning", message=found_message, fix=fix)
    return ATSCheck(
        status="pass",
        message="No risky layout signal was detected.",
        fix="No fix needed.",
    )


def _check_length(text: str) -> ATSCheck:
    word_count = len(text.split())
    if 200 <= word_count <= 1000:
        return ATSCheck(
            status="pass",
            message=f"Resume length is about {word_count} words.",
            fix="No fix needed.",
        )
    if 100 <= word_count < 200 or 1000 < word_count <= 1500:
        return ATSCheck(
            status="warning",
            message=f"Resume length is about {word_count} words.",
            fix=(
                "Consider tightening or expanding the resume to roughly 200-1000 words."
            ),
        )
    return ATSCheck(
        status="fail",
        message=f"Resume length is about {word_count} words.",
        fix="Aim for roughly 200-1000 words and prioritize relevant details.",
    )


def _inspect_docx_layout(content: bytes) -> _LayoutSignals:
    if not is_zipfile(BytesIO(content)):
        raise _invalid_stored_document()
    try:
        with ZipFile(BytesIO(content)) as package:
            entries = package.infolist()
            names = package.namelist()
            if (
                len(entries) > MAX_DOCX_ENTRIES
                or sum(entry.file_size for entry in entries)
                > MAX_DOCX_UNCOMPRESSED_BYTES
                or "word/document.xml" not in names
            ):
                raise _invalid_stored_document()
            document_xml = ElementTree.fromstring(package.read("word/document.xml"))
            table_detected = document_xml.find(f".//{WORD_TAG}tbl") is not None
            columns_detected = any(
                int(column.get(f"{WORD_TAG}num", "1")) > 1
                for column in document_xml.findall(f".//{WORD_TAG}cols")
            )
            image_detected = any(
                name.startswith("word/media/") and not name.endswith("/")
                for name in names
            ) or _xml_contains_image(document_xml)
            header_footer_text = False
            for name in names:
                if not (
                    name.startswith(("word/header", "word/footer"))
                    and name.endswith(".xml")
                ):
                    continue
                xml = ElementTree.fromstring(package.read(name))
                image_detected = image_detected or _xml_contains_image(xml)
                if any(
                    (node.text or "").strip() for node in xml.findall(f".//{WORD_TAG}t")
                ):
                    header_footer_text = True
                    break
            return _LayoutSignals(
                tables=table_detected,
                columns=columns_detected,
                images=image_detected,
                headers_footers=header_footer_text,
            )
    except ApiError:
        raise
    except (
        BadZipFile,
        ElementTree.ParseError,
        LargeZipFile,
        KeyError,
        OSError,
        ValueError,
    ) as error:
        raise _invalid_stored_document() from error


def _xml_contains_image(xml: ElementTree.Element) -> bool:
    return (
        xml.find(f".//{{{DRAWING_NS}}}blip") is not None
        or xml.find(f".//{{{VML_NS}}}imagedata") is not None
    )


def _inspect_pdf_layout(content: bytes) -> _LayoutSignals:
    if b"%PDF-" not in content[:1024]:
        raise _invalid_stored_document()
    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise _invalid_stored_document()
        pages: list[tuple[float, float, list[_TextPosition]]] = []
        images_detected = False
        header_footer_text = False
        for page in reader.pages:
            width = float(page.mediabox.width)
            height = float(page.mediabox.height)
            positions: list[_TextPosition] = []
            page.extract_text(visitor_text=_make_pdf_text_capture(positions))
            if bool(page.images):
                images_detected = True
            pages.append((width, height, positions))
            if any(
                position.text.strip()
                and (position.y <= height * 0.08 or position.y >= height * 0.92)
                for position in positions
            ):
                header_footer_text = True
        columns_detected = any(
            _has_pdf_columns(positions, width, height)
            for width, height, positions in pages
        )
        tables_detected = any(
            _has_pdf_table(positions, width, height)
            for width, height, positions in pages
        )
        return _LayoutSignals(
            tables=tables_detected,
            columns=columns_detected,
            images=images_detected,
            headers_footers=header_footer_text,
        )
    except ApiError:
        raise
    except (KeyError, PdfReadError, EOFError, IndexError, OSError, ValueError) as error:
        raise _invalid_stored_document() from error


def _has_pdf_columns(
    positions: Sequence[_TextPosition],
    page_width: float,
    page_height: float,
) -> bool:
    body = [
        position
        for position in positions
        if position.text.strip() and page_height * 0.1 < position.y < page_height * 0.9
    ]
    left_y = [position.y for position in body if position.x < page_width * 0.45]
    right_y = [position.y for position in body if position.x > page_width * 0.5]
    if len(left_y) < 2 or len(right_y) < 2:
        return False
    tolerance = page_height * 0.025
    aligned_rows = {
        round(y / tolerance)
        for y in left_y
        if any(abs(y - other_y) <= tolerance for other_y in right_y)
    }
    return len(aligned_rows) >= 2


def _make_pdf_text_capture(
    positions: list[_TextPosition],
) -> Callable[[str, Sequence[float], Sequence[float], object | None, float], None]:
    def capture_text(
        text: str,
        user_matrix: Sequence[float],
        text_matrix: Sequence[float],
        _font_dictionary: object | None,
        _font_size: float,
    ) -> None:
        full_matrix = mult(list(text_matrix), list(user_matrix))
        positions.append(
            _TextPosition(text, float(full_matrix[4]), float(full_matrix[5]))
        )

    return capture_text


def _has_pdf_table(
    positions: Sequence[_TextPosition],
    page_width: float,
    page_height: float,
) -> bool:
    body = sorted(
        (
            position
            for position in positions
            if position.text.strip()
            and page_height * 0.1 < position.y < page_height * 0.9
        ),
        key=lambda position: position.y,
        reverse=True,
    )
    row_tolerance = max(2.0, page_height * 0.006)
    rows: list[list[_TextPosition]] = []
    for position in body:
        if not rows or abs(rows[-1][0].y - position.y) > row_tolerance:
            rows.append([position])
        else:
            rows[-1].append(position)

    grid_rows = [
        sorted(row, key=lambda position: position.x)
        for row in rows
        if len(row) >= 2 and row[-1].x - row[0].x >= page_width * 0.12
    ]
    if len(grid_rows) < 2:
        return False
    anchor_tolerance = page_width * 0.04
    first_anchor = grid_rows[0][0].x
    last_anchor = grid_rows[0][-1].x
    aligned_rows = sum(
        abs(row[0].x - first_anchor) <= anchor_tolerance
        and abs(row[-1].x - last_anchor) <= anchor_tolerance
        for row in grid_rows
    )
    return aligned_rows >= 2


def _invalid_stored_document() -> ApiError:
    return ApiError(
        422,
        "invalid_stored_document",
        "The stored resume could not be inspected.",
    )
