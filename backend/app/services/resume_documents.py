from io import BytesIO
from pathlib import PurePosixPath
from zipfile import BadZipFile, LargeZipFile, ZipFile, is_zipfile

from docx import Document
from docx.opc.exceptions import OpcError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.exceptions import ApiError

MAX_RESUME_SIZE_BYTES = 5 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_DOCX_ENTRIES = 1000
MAX_EXTRACTED_TEXT_CHARACTERS = 1_000_000


def parse_resume_document(filename: str | None, content: bytes) -> tuple[str, str, str]:
    if len(content) > MAX_RESUME_SIZE_BYTES:
        raise ApiError(413, "file_too_large", "File exceeds the 5 MiB size limit.")

    safe_filename = _display_filename(filename)
    extension = PurePosixPath(safe_filename).suffix.casefold()
    if extension not in {".pdf", ".docx"}:
        raise ApiError(
            415,
            "unsupported_file_type",
            "Only PDF and DOCX files are supported.",
        )

    if extension == ".pdf":
        if b"%PDF-" not in content[:1024]:
            raise ApiError(
                415,
                "unsupported_file_type",
                "The file content does not match its PDF extension.",
            )
        extracted_text = _extract_pdf_text(content)
    else:
        if not content.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
            raise ApiError(
                415,
                "unsupported_file_type",
                "The file content does not match its DOCX extension.",
            )
        _validate_docx_package(content)
        extracted_text = _extract_docx_text(content)

    if not extracted_text.strip():
        raise ApiError(
            422,
            "no_extractable_text",
            "No extractable text was found. "
            "Scanned or image-only files are not supported.",
        )
    return safe_filename, extension[1:], extracted_text


def _display_filename(filename: str | None) -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", maxsplit=1)[-1].strip()
    name = "".join(character for character in name if character.isprintable())
    if not name or name in {".", ".."}:
        raise ApiError(422, "invalid_filename", "A valid filename is required.")
    if len(name) > 255:
        suffix = PurePosixPath(name).suffix
        name = f"{name[: 255 - len(suffix)]}{suffix}"
    return name


def _extract_pdf_text(content: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise ApiError(
                422,
                "encrypted_document",
                "Password-protected PDF files are not supported.",
            )
        parts: list[str] = []
        total_characters = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            total_characters += len(page_text)
            if total_characters > MAX_EXTRACTED_TEXT_CHARACTERS:
                raise ApiError(
                    413,
                    "document_text_too_large",
                    "Extracted document text exceeds the supported size.",
                )
            parts.append(page_text)
        return "\n".join(parts)
    except ApiError:
        raise
    except (KeyError, PdfReadError, EOFError, OSError, ValueError) as error:
        raise ApiError(
            400,
            "invalid_document",
            "The PDF file is corrupted or invalid.",
        ) from error


def _validate_docx_package(content: bytes) -> None:
    if not is_zipfile(BytesIO(content)):
        raise ApiError(
            400, "invalid_document", "The DOCX file is corrupted or invalid."
        )
    try:
        with ZipFile(BytesIO(content)) as package:
            entries = package.infolist()
            if (
                len(entries) > MAX_DOCX_ENTRIES
                or sum(entry.file_size for entry in entries)
                > MAX_DOCX_UNCOMPRESSED_BYTES
            ):
                raise ApiError(
                    413,
                    "document_too_large",
                    "The DOCX file exceeds supported processing limits.",
                )
            names = package.namelist()
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise ApiError(
                    400,
                    "invalid_document",
                    "The DOCX file is corrupted or invalid.",
                )
    except ApiError:
        raise
    except (BadZipFile, LargeZipFile, OSError, ValueError) as error:
        raise ApiError(
            400,
            "invalid_document",
            "The DOCX file is corrupted or invalid.",
        ) from error


def _extract_docx_text(content: bytes) -> str:
    try:
        document = Document(BytesIO(content))
    except (
        BadZipFile,
        KeyError,
        LargeZipFile,
        OpcError,
        OSError,
        SyntaxError,
        ValueError,
    ) as error:
        raise ApiError(
            400,
            "invalid_document",
            "The DOCX file is corrupted or invalid.",
        ) from error

    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    extracted_text = "\n".join(parts)
    if len(extracted_text) > MAX_EXTRACTED_TEXT_CHARACTERS:
        raise ApiError(
            413,
            "document_text_too_large",
            "Extracted document text exceeds the supported size.",
        )
    return extracted_text
