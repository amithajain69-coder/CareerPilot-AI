import html
from dataclasses import dataclass
from importlib.resources import files
from io import BytesIO
from typing import Literal

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.core.exceptions import ApiError
from app.models import GeneratedResume
from app.schemas.parsed_resume import ParsedResume
from app.schemas.tailored_resume import (
    TailoredResumeChange,
    TailoredResumeContent,
    TailoredResumeSelection,
)
from app.services.resume_fact_check import source_safe_parsed_resume

SECTION_TITLES = {
    "summary": "Summary",
    "skills": "Skills",
    "experience": "Experience",
    "education": "Education",
    "projects": "Projects",
    "certifications": "Certifications",
}


@dataclass(frozen=True)
class _ExperienceContent:
    heading: str
    dates: str
    descriptions: list[str]


@dataclass(frozen=True)
class _EducationContent:
    heading: str
    dates: str
    descriptions: list[str]


@dataclass(frozen=True)
class _ProjectContent:
    heading: str
    technologies: list[str]
    description: str


@dataclass(frozen=True)
class _ResumeExportContent:
    name: str
    contact_line: str
    summary: list[str]
    skills: list[str]
    experience: list[_ExperienceContent]
    education: list[_EducationContent]
    projects: list[_ProjectContent]
    certifications: list[str]


def export_approved_resume(
    generated_resume: GeneratedResume,
    file_format: Literal["docx", "pdf"],
) -> bytes:
    content = _load_content(generated_resume.content_json)
    if any(change.status == "pending" for change in content.changes):
        raise ApiError(
            409,
            "generated_resume_changes_unreviewed",
            "Accept or reject every change before exporting the resume.",
        )
    if any(change.status == "accepted" and change.flags for change in content.changes):
        raise ApiError(
            409,
            "generated_resume_change_flagged",
            "A flagged change cannot be included in an exported resume.",
        )
    source_resume = generated_resume.source_resume
    if source_resume.parsed_json is None or source_resume.extracted_text is None:
        raise ApiError(
            422,
            "resume_source_unavailable",
            "The parsed source resume is unavailable for export.",
        )
    parsed_resume = ParsedResume.model_validate(source_resume.parsed_json)
    safe_resume = source_safe_parsed_resume(
        parsed_resume,
        source_resume.extracted_text,
    )
    export_content = _build_export_content(
        safe_resume,
        content.selected_items,
        content.changes,
    )
    if file_format == "docx":
        return _export_docx(export_content)
    return _export_pdf(export_content)


def _build_export_content(
    resume: ParsedResume,
    selected_items: list[TailoredResumeSelection],
    changes: list[TailoredResumeChange],
) -> _ResumeExportContent:
    summary_selected = any(item.section == "summary" for item in selected_items)
    summary_change = _accepted_change(
        changes,
        section="summary",
        source_index=None,
    )
    summary: list[str] = []
    if summary_selected:
        if summary_change is not None:
            summary = [summary_change]
        elif resume.summary:
            summary = [resume.summary]
    selected_skill_indices = _selected_indices(selected_items, "skills")
    skills = [
        (
            _accepted_change(changes, section="skills", source_index=index)
            or resume.skills[index]
        )
        for index in selected_skill_indices
        if index < len(resume.skills) and resume.skills[index]
    ]

    experience: list[_ExperienceContent] = []
    for index in _selected_indices(selected_items, "experience"):
        if index >= len(resume.experience):
            continue
        experience_item = resume.experience[index]
        description = _accepted_change(
            changes,
            section="experience",
            source_index=index,
        )
        experience_entry = _ExperienceContent(
            heading=_join_nonempty(
                experience_item.title,
                experience_item.company,
                experience_item.location,
            ),
            dates=_join_nonempty(
                experience_item.start_date,
                experience_item.end_date,
                separator=" - ",
            ),
            descriptions=(
                [description]
                if description is not None
                else experience_item.description
            ),
        )
        if (
            experience_entry.heading
            or experience_entry.dates
            or experience_entry.descriptions
        ):
            experience.append(experience_entry)

    education: list[_EducationContent] = []
    for index in _selected_indices(selected_items, "education"):
        if index >= len(resume.education):
            continue
        education_item = resume.education[index]
        description = _accepted_change(
            changes,
            section="education",
            source_index=index,
        )
        education_entry = _EducationContent(
            heading=_join_nonempty(
                education_item.degree,
                education_item.field_of_study,
                education_item.institution,
                education_item.location,
            ),
            dates=_join_nonempty(
                education_item.start_date,
                education_item.end_date,
                separator=" - ",
            ),
            descriptions=(
                [description] if description is not None else education_item.description
            ),
        )
        if (
            education_entry.heading
            or education_entry.dates
            or education_entry.descriptions
        ):
            education.append(education_entry)

    projects: list[_ProjectContent] = []
    for index in _selected_indices(selected_items, "projects"):
        if index >= len(resume.projects):
            continue
        project_item = resume.projects[index]
        description = _accepted_change(
            changes,
            section="projects",
            source_index=index,
        )
        project_entry = _ProjectContent(
            heading=project_item.name,
            technologies=project_item.technologies,
            description=(
                description if description is not None else project_item.description
            ),
        )
        if (
            project_entry.heading
            or project_entry.technologies
            or project_entry.description
        ):
            projects.append(project_entry)
    certifications: list[str] = []
    for index in _selected_indices(selected_items, "certifications"):
        if index >= len(resume.certifications):
            continue
        certification = resume.certifications[index]
        accepted_change = _accepted_change(
            changes,
            section="certifications",
            source_index=index,
        )
        if accepted_change is not None:
            certification = accepted_change
        if certification:
            certifications.append(certification)

    contact_values = [
        resume.contact.email,
        resume.contact.phone,
        resume.contact.location,
        resume.contact.linkedin,
        resume.contact.website,
    ]
    return _ResumeExportContent(
        name=resume.contact.name,
        contact_line=" | ".join(value for value in contact_values if value),
        summary=summary,
        skills=skills,
        experience=experience,
        education=education,
        projects=projects,
        certifications=certifications,
    )


def _selected_indices(
    selected_items: list[TailoredResumeSelection],
    section: str,
) -> list[int]:
    return [
        item.source_index
        for item in selected_items
        if item.section == section and item.source_index is not None
    ]


def _accepted_change(
    changes: list[TailoredResumeChange],
    *,
    section: str,
    source_index: int | None = None,
) -> str | None:
    return next(
        (
            change.after
            for change in changes
            if change.section == section
            and change.source_index == source_index
            and change.status == "accepted"
        ),
        None,
    )


def _export_docx(content: _ResumeExportContent) -> bytes:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    normal_style = document.styles["Normal"]
    normal_style.font.name = "Arial"
    normal_style.font.size = Pt(10)
    normal_style.paragraph_format.space_after = Pt(3)

    if content.name:
        name = document.add_heading(content.name, level=0)
        name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if content.contact_line:
        contact = document.add_paragraph(content.contact_line)
        contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_docx_section(document, "summary", content.summary)
    _add_docx_section(document, "skills", content.skills)
    if content.experience:
        document.add_heading(SECTION_TITLES["experience"], level=1)
        for experience_item in content.experience:
            if experience_item.heading:
                document.add_paragraph(experience_item.heading, style="Heading 3")
            if experience_item.dates:
                document.add_paragraph(experience_item.dates)
            for description in experience_item.descriptions:
                document.add_paragraph(description, style="List Bullet")
    if content.education:
        document.add_heading(SECTION_TITLES["education"], level=1)
        for education_item in content.education:
            if education_item.heading:
                document.add_paragraph(education_item.heading, style="Heading 3")
            if education_item.dates:
                document.add_paragraph(education_item.dates)
            for description in education_item.descriptions:
                document.add_paragraph(description, style="List Bullet")
    if content.projects:
        document.add_heading(SECTION_TITLES["projects"], level=1)
        for project_item in content.projects:
            if project_item.heading:
                document.add_paragraph(project_item.heading, style="Heading 3")
            if project_item.technologies:
                document.add_paragraph(", ".join(project_item.technologies))
            if project_item.description:
                document.add_paragraph(project_item.description, style="List Bullet")
    _add_docx_section(document, "certifications", content.certifications)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _add_docx_section(document: DocxDocument, key: str, items: list[str]) -> None:
    if not items:
        return
    document.add_heading(SECTION_TITLES[key], level=1)
    if key in {"skills", "certifications"}:
        for item in items:
            document.add_paragraph(item, style="List Bullet")
    else:
        for item in items:
            document.add_paragraph(item)


def _export_pdf(content: _ResumeExportContent) -> bytes:
    _register_pdf_fonts()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ResumeTitle",
        parent=styles["Title"],
        fontName="CareerPilotVeraBold",
        fontSize=18,
        leading=22,
        alignment=TA_CENTER,
        spaceAfter=4,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=styles["Normal"],
        fontName="CareerPilotVera",
        fontSize=9,
        leading=12,
        alignment=TA_CENTER,
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "ResumeSectionHeading",
        parent=styles["Heading2"],
        fontName="CareerPilotVeraBold",
        fontSize=11,
        leading=14,
        spaceBefore=9,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "ResumeBody",
        parent=styles["BodyText"],
        fontName="CareerPilotVera",
        fontSize=9,
        leading=12,
        spaceAfter=3,
    )
    subheading_style = ParagraphStyle(
        "ResumeSubheading",
        parent=body_style,
        fontName="CareerPilotVeraBold",
        spaceBefore=3,
    )
    story: list[Paragraph | Spacer] = []
    if content.name:
        story.append(Paragraph(_escape(content.name), title_style))
    if content.contact_line:
        story.append(Paragraph(_escape(content.contact_line), contact_style))
    _add_pdf_section(story, "summary", content.summary, heading_style, body_style)
    _add_pdf_section(story, "skills", content.skills, heading_style, body_style)
    if content.experience:
        story.append(Paragraph(SECTION_TITLES["experience"], heading_style))
        for experience_item in content.experience:
            if experience_item.heading:
                story.append(
                    Paragraph(_escape(experience_item.heading), subheading_style)
                )
            if experience_item.dates:
                story.append(Paragraph(_escape(experience_item.dates), body_style))
            story.extend(
                _pdf_bullet(description, body_style)
                for description in experience_item.descriptions
            )
    if content.education:
        story.append(Paragraph(SECTION_TITLES["education"], heading_style))
        for education_item in content.education:
            if education_item.heading:
                story.append(
                    Paragraph(_escape(education_item.heading), subheading_style)
                )
            if education_item.dates:
                story.append(Paragraph(_escape(education_item.dates), body_style))
            story.extend(
                _pdf_bullet(description, body_style)
                for description in education_item.descriptions
            )
    if content.projects:
        story.append(Paragraph(SECTION_TITLES["projects"], heading_style))
        for project_item in content.projects:
            if project_item.heading:
                story.append(Paragraph(_escape(project_item.heading), subheading_style))
            if project_item.technologies:
                story.append(
                    Paragraph(_escape(", ".join(project_item.technologies)), body_style)
                )
            if project_item.description:
                story.append(_pdf_bullet(project_item.description, body_style))
    _add_pdf_section(
        story,
        "certifications",
        content.certifications,
        heading_style,
        body_style,
        bullets=True,
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="Tailored Resume",
    )
    document.build(story)
    return buffer.getvalue()


def _add_pdf_section(
    story: list[Paragraph | Spacer],
    key: str,
    items: list[str],
    heading_style: ParagraphStyle,
    body_style: ParagraphStyle,
    *,
    bullets: bool = False,
) -> None:
    if not items:
        return
    story.append(Paragraph(SECTION_TITLES[key], heading_style))
    for item in items:
        if bullets:
            story.append(_pdf_bullet(item, body_style))
        else:
            story.append(Paragraph(_escape(item), body_style))


def _pdf_bullet(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(f"- {_escape(text)}", style)


def _register_pdf_fonts() -> None:
    registered = set(pdfmetrics.getRegisteredFontNames())
    font_directory = files("reportlab").joinpath("fonts")
    regular_name = "CareerPilotVera"
    bold_name = "CareerPilotVeraBold"
    if regular_name not in registered:
        pdfmetrics.registerFont(
            TTFont(regular_name, str(font_directory.joinpath("Vera.ttf")))
        )
    if bold_name not in registered:
        pdfmetrics.registerFont(
            TTFont(bold_name, str(font_directory.joinpath("VeraBd.ttf")))
        )


def _escape(value: str) -> str:
    return html.escape(value, quote=False).replace("\n", "<br/>")


def _join_nonempty(
    *values: str,
    separator: str = " | ",
) -> str:
    return separator.join(value for value in values if value)


def _load_content(
    content_json: dict[str, object] | list[object],
) -> TailoredResumeContent:
    try:
        return TailoredResumeContent.model_validate(content_json)
    except ValueError as error:
        raise ApiError(
            422,
            "generated_resume_invalid",
            "The generated resume content could not be exported.",
        ) from error
