import re

SKILL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "JavaScript": ("JavaScript", "JS"),
    "PostgreSQL": ("PostgreSQL", "Postgres"),
    "TypeScript": ("TypeScript",),
    "Node.js": ("Node.js", "NodeJS"),
    "React": ("React", "React.js", "ReactJS"),
    "Kubernetes": ("Kubernetes", "K8s"),
    "Amazon Web Services": ("Amazon Web Services", "AWS"),
    "Google Cloud Platform": ("Google Cloud Platform", "GCP"),
    "C#": ("C#", "C Sharp"),
    "C++": ("C++", "CPP"),
}
SKILL_ALIAS_PATTERNS = tuple(
    (
        re.compile(
            r"(?<![a-z0-9])" + re.escape(alias.casefold()) + r"(?![a-z0-9])",
            re.IGNORECASE,
        ),
        canonical,
    )
    for canonical, variants in SKILL_SYNONYMS.items()
    for alias in variants
)


def normalize_skill_text(text: str) -> str:
    normalized = text
    for pattern, canonical in SKILL_ALIAS_PATTERNS:
        normalized = pattern.sub(canonical, normalized)
    return normalized
