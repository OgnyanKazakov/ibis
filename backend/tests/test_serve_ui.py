from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spec2backlog.config import ConfigError, load_settings
from spec2backlog.llm import FakeLLMClient
from spec2backlog.main import create_app

INDEX = "<!doctype html><title>Spec-to-Backlog</title><div id=root></div>"


def built_ui(tmp_path: Path) -> Path:
    dist = tmp_path / "site" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX)
    (dist / "assets" / "app-1234.js").write_text("console.log('ui')")
    (tmp_path / "site" / "secret.txt").write_text("outside the dist folder")
    return dist


def ui_client(tmp_path: Path) -> TestClient:
    settings = load_settings(llm_provider="fake", frontend_dist_dir=built_ui(tmp_path))
    return TestClient(create_app(settings, FakeLLMClient()))


def test_client_route_gets_index(tmp_path: Path) -> None:
    api = ui_client(tmp_path)
    for path in ("/", "/drafts/abc", "/drafts/abc/whatever"):
        response = api.get(path)
        assert response.status_code == 200 and response.text == INDEX
        assert response.headers["content-type"].startswith("text/html")


def test_asset_served(tmp_path: Path) -> None:
    response = ui_client(tmp_path).get("/assets/app-1234.js")
    assert response.status_code == 200 and response.text == "console.log('ui')"


def test_api_routes_unaffected(tmp_path: Path) -> None:
    api = ui_client(tmp_path)
    assert api.get("/api/health").json()["status"] == "ok"
    for method in ("get", "post", "delete"):
        response = api.request(method, "/api/nope")
        assert response.status_code == 404 and response.json() == {"detail": "Not Found"}


@pytest.mark.parametrize("path", ["/../secret.txt", "/assets/..%2F..%2Fsecret.txt", "/%2e%2e/secret.txt"])
def test_dot_dot_does_not_escape(tmp_path: Path, path: str) -> None:
    response = ui_client(tmp_path).get(path)
    assert "outside the dist folder" not in response.text


def test_not_set_serves_only_api(tmp_path: Path) -> None:
    api = TestClient(create_app(load_settings(llm_provider="fake"), FakeLLMClient()))
    assert api.get("/").status_code == 404
    assert api.get("/drafts/abc").status_code == 404
    assert api.get("/api/health").status_code == 200


def test_missing_build_fails_startup(tmp_path: Path) -> None:
    empty = tmp_path / "dist"
    empty.mkdir()
    with pytest.raises(ConfigError) as err:
        load_settings(llm_provider="fake", frontend_dist_dir=empty)
    assert "FRONTEND_DIST_DIR" in str(err.value) and "index.html" in str(err.value)
