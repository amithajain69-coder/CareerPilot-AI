import re
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_postgres_password_requires_explicit_configuration() -> None:
    compose = (REPOSITORY_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    env_template = (REPOSITORY_ROOT / ".env.example").read_text(encoding="utf-8")

    assert re.search(
        r'(?m)^\s+POSTGRES_PASSWORD:\s+"\$\{POSTGRES_PASSWORD:\?[^}]+\}"\s*$',
        compose,
    )
    assert re.search(r"(?m)^POSTGRES_PASSWORD=\s*$", env_template)
    assert "careerpilot_dev" not in compose
    assert "careerpilot_dev" not in env_template


def test_postgres_published_port_is_loopback_only() -> None:
    compose = (REPOSITORY_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert re.search(
        r'(?m)^\s+-\s+"127\.0\.0\.1:\$\{POSTGRES_PORT:-5432\}:5432"\s*$',
        compose,
    )
