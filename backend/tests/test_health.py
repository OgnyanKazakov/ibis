import pytest
from fastapi.testclient import TestClient

from spec2backlog.config import ConfigError, load_settings
from spec2backlog.main import create_app

SECRET = "tok-SUPER-SECRET-123"


def test_health_with_fake_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_API_TOKEN", SECRET)
    monkeypatch.setenv("VLLM_API_KEY", SECRET)
    monkeypatch.setenv("JIRA_FLAVOR", "cloud")
    monkeypatch.setenv("VLLM_MODEL", "qwen-test")
    app = create_app(load_settings(llm_provider="fake"))

    response = TestClient(app).get("/api/health")  # outbound calls would hit the network block

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "llm_provider": "fake",
        "model": "qwen-test",
        "jira_flavor": "cloud",
    }
    assert SECRET not in response.text


def test_health_without_jira(fake_settings) -> None:  # type: ignore[no-untyped-def]
    body = TestClient(create_app(fake_settings)).get("/api/health").json()
    assert body["jira_flavor"] is None


def test_app_creation_fails_fast_on_bad_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_FLAVOR", "server")
    with pytest.raises(ConfigError, match="JIRA_FLAVOR"):
        create_app()
