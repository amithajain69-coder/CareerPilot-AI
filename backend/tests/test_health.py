import io
import json
import logging

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest import MonkeyPatch

from app.core.config import Settings, get_settings
from app.core.logging import JsonFormatter
from app.main import app, create_app

validation_router = APIRouter()


@validation_router.get("/api/v1/test-validation/{item_id}")
async def validation_endpoint(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}


@validation_router.get("/api/v1/test-error")
async def error_endpoint() -> None:
    raise RuntimeError("private exception details")


app.include_router(validation_router)
client = TestClient(app)


def test_health_check_returns_ok() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]


def test_not_found_uses_standard_error_format() -> None:
    response = client.get("/api/v1/not-found")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not found",
            "request_id": response.headers["x-request-id"],
        }
    }


def test_validation_error_uses_standard_error_format() -> None:
    response = client.get("/api/v1/test-validation/not-an-integer")

    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "validation_error",
            "message": "Request validation failed",
            "request_id": response.headers["x-request-id"],
        }
    }
    assert "not-an-integer" not in response.text


def test_unhandled_error_uses_standard_error_format() -> None:
    test_client = TestClient(app, raise_server_exceptions=False)

    response = test_client.get("/api/v1/test-error")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_server_error",
            "message": "An unexpected error occurred",
            "request_id": response.headers["x-request-id"],
        }
    }
    assert "private exception details" not in response.text


def test_request_logs_are_structured_and_exclude_query_data() -> None:
    logger = logging.getLogger("careerpilot")
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    try:
        response = client.get("/api/v1/health?email=private@example.com")
    finally:
        logger.removeHandler(handler)

    log_entry = json.loads(output.getvalue())
    assert response.status_code == 200
    assert response.headers["x-request-id"] == log_entry["request_id"]
    assert log_entry["method"] == "GET"
    assert log_entry["status_code"] == 200
    assert "private@example.com" not in output.getvalue()


def test_settings_parse_comma_separated_cors_origins(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://example.com, https://app.example.com",
    )

    settings = Settings(_env_file=None)

    assert settings.allowed_origins == [
        "https://example.com",
        "https://app.example.com",
    ]


def test_settings_reject_short_jwt_secret(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "short")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_cors_allows_only_configured_origins(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://trusted.example")
    get_settings.cache_clear()
    try:
        test_client = TestClient(create_app())
        allowed_response = test_client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://trusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        denied_response = test_client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )
    finally:
        get_settings.cache_clear()

    assert (
        allowed_response.headers["access-control-allow-origin"]
        == "https://trusted.example"
    )
    assert "access-control-allow-origin" not in denied_response.headers
