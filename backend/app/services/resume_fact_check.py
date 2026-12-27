import re
from dataclasses import dataclass

from app.schemas.parsed_resume import ParsedResume, ResumeContact
from app.schemas.tailored_resume import (
    ResumeFactClaim,
    ResumeFactFlag,
    ResumeFactKind,
    ResumeFlagKind,
    TailoredResumeChangeDraft,
)
from app.services.skill_normalization import normalize_skill_text

WORD_BOUNDARY_LEFT = r"(?<![a-z0-9])"
WORD_BOUNDARY_RIGHT = r"(?![a-z0-9])"
NUMBER_PATTERN = re.compile(
    r"(?<![a-z0-9])(?P<prefix>[$€£])?\s*"
    r"(?P<number>\d[\d,]*(?:\.\d+)?)"
    r"(?P<suffix>\s*(?:%|percent|k|m|b|thousand|million|billion)?)",
    re.IGNORECASE,
)
NUMBER_WORD_PATTERN = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|million|billion|first|second|"
    r"third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\b",
    re.IGNORECASE,
)
DATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "iso_date",
        re.compile(
            r"\b((?:19|20)\d{2})[-/](0?[1-9]|1[0-2])[-/]"
            r"(0?[1-9]|[12]\d|3[01])\b"
        ),
    ),
    (
        "numeric_date",
        re.compile(
            r"\b(0?[1-9]|1[0-2])[-/.](0?[1-9]|[12]\d|3[01])"
            r"[-/.]((?:19|20)\d{2})\b"
        ),
    ),
    (
        "month_year",
        re.compile(
            r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
            r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
            r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+"
            r"((?:19|20)\d{2})\b",
            re.IGNORECASE,
        ),
    ),
    (
        "numeric_month_year",
        re.compile(r"\b(0?[1-9]|1[0-2])[/.-]((?:19|20)\d{2})\b"),
    ),
    (
        "year_month",
        re.compile(r"\b((?:19|20)\d{2})[/.-](0?[1-9]|1[0-2])\b"),
    ),
)
YEAR_PATTERN = re.compile(r"\b(?:19|20)\d{2}\b")
MONTH_NUMBERS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
MAX_FACT_FLAGS_PER_CHANGE = 30


@dataclass(frozen=True)
class _DateClaim:
    value: str
    normalized: tuple[int, int | None, int | None]
    span: tuple[int, int]


@dataclass(frozen=True)
class _NumberClaim:
    value: str
    normalized: tuple[str, str, str]
    span: tuple[int, int]


def check_source_resume_facts(
    parsed_resume: ParsedResume,
    source_text: str,
) -> list[ResumeFactFlag]:
    flags: list[ResumeFactFlag] = []
    for skill in parsed_resume.skills:
        if not _contains_skill(source_text, skill):
            flags.append(
                _fact_flag(
                    "skill", skill, "This parsed skill is absent from the source."
                )
            )
    for experience in parsed_resume.experience:
        if experience.company and not _contains_text(source_text, experience.company):
            flags.append(
                _fact_flag(
                    "employer",
                    experience.company,
                    "This parsed employer is absent from the source.",
                )
            )
        if experience.title and not _contains_text(source_text, experience.title):
            flags.append(
                _fact_flag(
                    "role",
                    experience.title,
                    "This parsed role is absent from the source.",
                )
            )
        for date in (experience.start_date, experience.end_date):
            flags.extend(_check_parsed_date(date, source_text))
    for education in parsed_resume.education:
        if education.institution and not _contains_text(
            source_text,
            education.institution,
        ):
            flags.append(
                _fact_flag(
                    "organization",
                    education.institution,
                    "This parsed institution is absent from the source.",
                )
            )
        for date in (education.start_date, education.end_date):
            flags.extend(_check_parsed_date(date, source_text))
    source_numbers = _number_claims(source_text)
    for item in _parsed_text_values(parsed_resume):
        for claim in _number_claims(item):
            if claim.normalized not in {number.normalized for number in source_numbers}:
                flags.append(
                    _fact_flag(
                        "number",
                        claim.value,
                        "This parsed number is absent from the source.",
                    )
                )
    return _deduplicate_flags(flags)


def source_safe_parsed_resume(
    parsed_resume: ParsedResume,
    source_text: str,
) -> ParsedResume:
    contact = ResumeContact.model_validate(
        {
            field: (
                value
                if isinstance(value, str) and _contains_text(source_text, value)
                else ""
            )
            for field, value in parsed_resume.contact.model_dump().items()
        }
    )
    return ParsedResume(
        contact=contact,
        summary=(
            parsed_resume.summary
            if _contains_text(source_text, parsed_resume.summary)
            else ""
        ),
        skills=[
            skill if _contains_skill(source_text, skill) else ""
            for skill in parsed_resume.skills
        ],
        experience=[
            experience.model_copy(
                update={
                    "title": (
                        experience.title
                        if _contains_text(source_text, experience.title)
                        else ""
                    ),
                    "company": (
                        experience.company
                        if _contains_text(source_text, experience.company)
                        else ""
                    ),
                    "location": (
                        experience.location
                        if _contains_text(source_text, experience.location)
                        else ""
                    ),
                    "start_date": (
                        experience.start_date
                        if _supported_date(source_text, experience.start_date)
                        else ""
                    ),
                    "end_date": (
                        experience.end_date
                        if _supported_date(source_text, experience.end_date)
                        else ""
                    ),
                    "description": [
                        description
                        for description in experience.description
                        if _contains_text(source_text, description)
                    ],
                }
            )
            for experience in parsed_resume.experience
        ],
        education=[
            education.model_copy(
                update={
                    "institution": (
                        education.institution
                        if _contains_text(source_text, education.institution)
                        else ""
                    ),
                    "degree": (
                        education.degree
                        if _contains_text(source_text, education.degree)
                        else ""
                    ),
                    "field_of_study": (
                        education.field_of_study
                        if _contains_text(source_text, education.field_of_study)
                        else ""
                    ),
                    "location": (
                        education.location
                        if _contains_text(source_text, education.location)
                        else ""
                    ),
                    "start_date": (
                        education.start_date
                        if _supported_date(source_text, education.start_date)
                        else ""
                    ),
                    "end_date": (
                        education.end_date
                        if _supported_date(source_text, education.end_date)
                        else ""
                    ),
                    "description": [
                        description
                        for description in education.description
                        if _contains_text(source_text, description)
                    ],
                }
            )
            for education in parsed_resume.education
        ],
        projects=[
            project.model_copy(
                update={
                    "name": (
                        project.name
                        if _contains_text(source_text, project.name)
                        else ""
                    ),
                    "description": (
                        project.description
                        if _contains_text(source_text, project.description)
                        else ""
                    ),
                    "technologies": [
                        technology
                        for technology in project.technologies
                        if _contains_skill(source_text, technology)
                    ],
                    "url": (
                        project.url if _contains_text(source_text, project.url) else ""
                    ),
                }
            )
            for project in parsed_resume.projects
        ],
        certifications=[
            certification if _contains_text(source_text, certification) else ""
            for certification in parsed_resume.certifications
        ],
    )


def check_tailored_change(
    change: TailoredResumeChangeDraft,
    parsed_resume: ParsedResume,
    source_text: str,
) -> list[ResumeFactFlag]:
    flags: list[ResumeFactFlag] = []
    source_item = _source_item(change, parsed_resume)
    if source_item is None:
        flags.append(
            _fact_flag(
                "source_evidence",
                change.before,
                "The change does not identify an existing source section item.",
            )
        )
    elif change.before not in source_item:
        flags.append(
            _fact_flag(
                "source_evidence",
                change.before,
                "The before text does not match the selected parsed-resume item.",
            )
        )
    if change.before not in source_text:
        flags.append(
            _fact_flag(
                "source_evidence",
                change.before,
                "The before text is not an exact excerpt from the original resume.",
            )
        )

    claims = list(change.claims)
    if change.section == "skills":
        claims.append(_claim("skill", change.after))
    for claim in claims:
        source_match = (
            _contains_skill(source_text, claim.value)
            if claim.kind == "skill"
            else _contains_text(source_text, claim.value)
        )
        if not source_match:
            flags.append(
                _fact_flag(
                    claim.kind,
                    claim.value,
                    f"This {claim.kind} is not present in the original resume.",
                )
            )

    source_dates = {claim.normalized for claim in _date_claims(source_text)}
    for date in _date_claims(change.after):
        if date.normalized not in source_dates:
            flags.append(
                _fact_flag(
                    "date", date.value, "This date is not present in the source."
                )
            )
    source_numbers = {claim.normalized for claim in _number_claims(source_text)}
    for number in _number_claims(change.after):
        if number.normalized not in source_numbers:
            flags.append(
                _fact_flag(
                    "number",
                    number.value,
                    "This number is not present in the original resume.",
                )
            )
    source_number_words = _number_words(source_text)
    for word in _number_words(change.after):
        if word not in source_number_words:
            flags.append(
                _fact_flag(
                    "number",
                    word,
                    "This number word is not present in the original resume.",
                )
            )
    return _deduplicate_flags(flags)[:MAX_FACT_FLAGS_PER_CHANGE]


def _source_item(
    change: TailoredResumeChangeDraft,
    parsed_resume: ParsedResume,
) -> str | None:
    if change.section == "summary":
        return parsed_resume.summary if change.source_index is None else None
    if change.section == "skills":
        if change.source_index is None or not (
            0 <= change.source_index < len(parsed_resume.skills)
        ):
            return None
        return parsed_resume.skills[change.source_index]
    if change.source_index is None:
        return None
    if change.section == "experience":
        if not 0 <= change.source_index < len(parsed_resume.experience):
            return None
        return "\n".join(parsed_resume.experience[change.source_index].description)
    if change.section == "education":
        if not 0 <= change.source_index < len(parsed_resume.education):
            return None
        return "\n".join(parsed_resume.education[change.source_index].description)
    if change.section == "projects":
        if not 0 <= change.source_index < len(parsed_resume.projects):
            return None
        return parsed_resume.projects[change.source_index].description
    if change.section == "certifications":
        if not 0 <= change.source_index < len(parsed_resume.certifications):
            return None
        return parsed_resume.certifications[change.source_index]
    return None


def _parsed_text_values(parsed_resume: ParsedResume) -> list[str]:
    values: list[str] = [
        *parsed_resume.contact.model_dump().values(),
        parsed_resume.summary,
        *parsed_resume.skills,
        *parsed_resume.certifications,
    ]
    for experience in parsed_resume.experience:
        values.extend(
            [
                experience.title,
                experience.company,
                experience.location,
                *experience.description,
            ]
        )
    for education in parsed_resume.education:
        values.extend(
            [
                education.institution,
                education.degree,
                education.field_of_study,
                education.location,
                *education.description,
            ]
        )
    for project in parsed_resume.projects:
        values.extend(
            [project.name, project.description, *project.technologies, project.url]
        )
    return [value for value in values if value]


def _check_parsed_date(value: str, source_text: str) -> list[ResumeFactFlag]:
    if not value:
        return []
    if value.casefold() in {"present", "current", "now"}:
        if _has_current_date(source_text):
            return []
        return [
            _fact_flag(
                "date",
                value,
                "This parsed date is absent from the source.",
            )
        ]
    if _date_claims(value):
        source_dates = {claim.normalized for claim in _date_claims(source_text)}
        missing = [
            claim
            for claim in _date_claims(value)
            if claim.normalized not in source_dates
        ]
        return [
            _fact_flag(
                "date", claim.value, "This parsed date is absent from the source."
            )
            for claim in missing
        ]
    if not _contains_text(source_text, value):
        return [
            _fact_flag("date", value, "This parsed date is absent from the source.")
        ]
    return []


def _supported_date(source_text: str, value: str) -> bool:
    if not value:
        return False
    return not _check_parsed_date(value, source_text)


def _has_current_date(source_text: str) -> bool:
    return (
        re.search(
            r"\b(present|current|now)\b",
            source_text,
            re.IGNORECASE,
        )
        is not None
    )


def _contains_text(source_text: str, value: str) -> bool:
    return (
        " ".join(value.split()).casefold() in " ".join(source_text.split()).casefold()
    )


def _contains_skill(source_text: str, skill: str) -> bool:
    normalized_source = normalize_skill_text(source_text).casefold()
    normalized_skill = normalize_skill_text(skill).casefold().strip()
    if not normalized_skill:
        return False
    pattern = WORD_BOUNDARY_LEFT + re.escape(normalized_skill) + WORD_BOUNDARY_RIGHT
    return re.search(pattern, normalized_source) is not None


def _date_claims(text: str) -> list[_DateClaim]:
    claims: list[_DateClaim] = []
    occupied: list[tuple[int, int]] = []
    for kind, pattern in DATE_PATTERNS:
        for match in pattern.finditer(text):
            if _overlaps(match.span(), occupied):
                continue
            if kind == "iso_date":
                year, month, day = (int(value) for value in match.groups())
            elif kind == "numeric_date":
                month, day, year = (int(value) for value in match.groups())
            elif kind == "month_year":
                month_name, year_value = match.groups()
                year = int(year_value)
                month = MONTH_NUMBERS[month_name.casefold().rstrip(".")]
                day = None
            elif kind == "numeric_month_year":
                month_value, year_value = match.groups()
                year, month, day = int(year_value), int(month_value), None
            else:
                year_value, month_value = match.groups()
                year, month, day = int(year_value), int(month_value), None
            if kind in {"iso_date", "numeric_date"}:
                normalized = (year, month, day)
            else:
                normalized = (year, month, None)
            claims.append(_DateClaim(match.group(), normalized, match.span()))
            occupied.append(match.span())
    for match in YEAR_PATTERN.finditer(text):
        if not _overlaps(match.span(), occupied):
            claims.append(
                _DateClaim(
                    match.group(), (int(match.group()), None, None), match.span()
                )
            )
    return claims


def _number_claims(text: str) -> list[_NumberClaim]:
    date_spans = [claim.span for claim in _date_claims(text)]
    claims: list[_NumberClaim] = []
    for match in NUMBER_PATTERN.finditer(text):
        if _overlaps(match.span(), date_spans) and not (
            match.group("prefix") or match.group("suffix").strip()
        ):
            continue
        prefix = (match.group("prefix") or "").strip()
        number = match.group("number").replace(",", "")
        suffix = match.group("suffix").strip().casefold()
        normalized = (prefix, number, suffix)
        claims.append(_NumberClaim(match.group().strip(), normalized, match.span()))
    return claims


def _number_words(text: str) -> set[str]:
    return {match.group().casefold() for match in NUMBER_WORD_PATTERN.finditer(text)}


def _overlaps(span: tuple[int, int], spans: list[tuple[int, int]]) -> bool:
    return any(span[0] < end and span[1] > start for start, end in spans)


def _claim(kind: ResumeFactKind, value: str) -> ResumeFactClaim:
    return ResumeFactClaim(kind=kind, value=value)


def _fact_flag(
    kind: ResumeFlagKind,
    value: str,
    message: str,
) -> ResumeFactFlag:
    return ResumeFactFlag(kind=kind, value=value, message=message)


def _deduplicate_flags(flags: list[ResumeFactFlag]) -> list[ResumeFactFlag]:
    seen: set[tuple[str, str]] = set()
    result: list[ResumeFactFlag] = []
    for flag in flags:
        key = (flag.kind, flag.value.casefold())
        if key not in seen:
            seen.add(key)
            result.append(flag)
    return result
