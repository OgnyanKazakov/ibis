from pathlib import Path

import pytest

from conftest import REPO_ROOT
from spec2backlog.config import ConfigError, JiraFlavor, LLMProvider, Settings, load_settings


# --- LLM settings ------------------------------------------------------------


def test_env_overrides_dotenv(monkeypatch: pytest.MonkeyPatch, isolated_env: Path) -> None:
    (isolated_env / ".env").write_text("LLM_PROVIDER=vllm\nVLLM_BASE_URL=http://a/v1\nVLLM_MODEL=a\n")
    monkeypatch.setenv("VLLM_MODEL", "b")
    settings = load_settings()
    assert settings.vllm_model == "b"
    assert settings.vllm_base_url == "http://a/v1"  # still read from .env


def test_swapping_model_and_url_needs_no_code(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VLLM_BASE_URL", "http://other-box:9000/v1")
    monkeypatch.setenv("VLLM_MODEL", "qwen-next")
    settings = load_settings()
    assert settings.llm_provider is LLMProvider.VLLM
    assert (settings.vllm_base_url, settings.vllm_model) == ("http://other-box:9000/v1", "qwen-next")


def test_missing_model_for_vllm_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "vllm")
    monkeypatch.setenv("VLLM_BASE_URL", "http://vllm:8000/v1")
    with pytest.raises(ConfigError, match="VLLM_MODEL"):
        load_settings()


def test_fake_provider_needs_no_vllm_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    settings = load_settings()
    assert settings.llm_provider is LLMProvider.FAKE
    assert settings.vllm_model is None


def test_too_small_context_window_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("VLLM_MAX_CONTEXT_TOKENS", "1000")
    with pytest.raises(ConfigError) as exc:
        load_settings()
    assert "VLLM_MAX_CONTEXT_TOKENS" in str(exc.value)
    assert "8192" in str(exc.value)


def test_empty_values_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("JIRA_FLAVOR", "")
    monkeypatch.setenv("LLM_MAX_CONCURRENCY", "")
    settings = load_settings()
    assert settings.jira_flavor is None
    assert settings.llm_max_concurrency == 4


# --- Jira settings -----------------------------------------------------------


def test_invalid_jira_flavor_lists_allowed_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("JIRA_FLAVOR", "server")
    with pytest.raises(ConfigError) as exc:
        load_settings()
    message = str(exc.value)
    assert "JIRA_FLAVOR" in message and "cloud" in message and "datacenter" in message


def test_starts_without_any_jira_settings() -> None:
    settings = load_settings(llm_provider="fake")
    assert settings.jira_flavor is None
    assert settings.jira_base_url is None


def test_datacenter_flavor_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_FLAVOR", "datacenter")
    assert load_settings(llm_provider="fake").jira_flavor is JiraFlavor.DATACENTER


def test_unconfirmed_facts_have_documented_defaults() -> None:
    settings = load_settings(llm_provider="fake")
    assert settings.vllm_max_context_tokens == 32768
    assert settings.llm_max_concurrency == 4
    assert settings.jira_issue_types == {
        "Epic": "Epic",
        "Story": "Story",
        "Task": "Task",
        "Spike": "Spike",
        "Bug": "Bug",
        "Sub-task": "Sub-task",
    }


def test_spike_can_be_mapped_to_task(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_ISSUE_TYPE_SPIKE", "Task")
    assert load_settings(llm_provider="fake").jira_issue_types["Spike"] == "Task"


# --- Fail fast & secrets -----------------------------------------------------


def test_all_invalid_settings_reported_together(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MAX_CONCURRENCY", "0")
    monkeypatch.setenv("JIRA_FLAVOR", "server")
    with pytest.raises(ConfigError) as exc:
        load_settings()  # provider defaults to vllm with no model/url: also invalid
    names = {p.split(":")[0] for p in exc.value.problems}
    assert {"LLM_MAX_CONCURRENCY", "JIRA_FLAVOR", "VLLM_MODEL", "VLLM_BASE_URL"} <= names


def test_secret_never_in_error_output(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "tok-SUPER-SECRET-123"
    monkeypatch.setenv("JIRA_API_TOKEN", secret)
    monkeypatch.setenv("JIRA_PAT", secret)
    monkeypatch.setenv("VLLM_API_KEY", secret)
    monkeypatch.setenv("JIRA_FLAVOR", "server")
    monkeypatch.setenv("VLLM_MAX_CONTEXT_TOKENS", "not-a-number")
    with pytest.raises(ConfigError) as exc:
        load_settings()
    assert secret not in str(exc.value)
    assert exc.value.__cause__ is None and exc.value.__suppress_context__


def test_secrets_hidden_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_API_TOKEN", "tok-SUPER-SECRET-123")
    settings = load_settings(llm_provider="fake")
    assert "tok-SUPER-SECRET-123" not in repr(settings)
    assert settings.jira_api_token is not None
    assert settings.jira_api_token.get_secret_value() == "tok-SUPER-SECRET-123"


# --- .env.example ------------------------------------------------------------


def test_env_example_lists_every_setting() -> None:
    lines = (REPO_ROOT / ".env.example").read_text().splitlines()
    keys = {ln.split("=", 1)[0].strip() for ln in lines if "=" in ln and not ln.lstrip().startswith("#")}
    expected = {name.upper() for name in Settings.model_fields}
    assert keys == expected


def test_dotenv_is_git_ignored() -> None:
    patterns = (REPO_ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in patterns


# --- Generation settings -----------------------------------------------------


def test_generation_defaults() -> None:
    settings = load_settings(llm_provider="fake")
    assert settings.llm_temperature == 0.2
    assert settings.llm_max_output_tokens == 8192
    assert settings.llm_timeout_seconds == 180
    assert settings.vllm_enable_thinking is False


def test_output_budget_must_fit_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "40000")
    monkeypatch.setenv("VLLM_MAX_CONTEXT_TOKENS", "32768")
    with pytest.raises(ConfigError, match="LLM_MAX_OUTPUT_TOKENS"):
        load_settings(llm_provider="fake")


@pytest.mark.parametrize(("name", "value"), [("LLM_TEMPERATURE", "3"), ("LLM_TIMEOUT_SECONDS", "0")])
def test_generation_ranges(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match=name):
        load_settings(llm_provider="fake")


def test_thinking_flag_parses_bool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VLLM_ENABLE_THINKING", "true")
    assert load_settings(llm_provider="fake").vllm_enable_thinking is True


# --- Jira creation settings --------------------------------------------------


def test_jira_creation_defaults() -> None:
    settings = load_settings(llm_provider="fake")
    assert settings.jira_link_type == "Blocks"
    assert settings.database_path == Path("data/spec2backlog.db")
    assert settings.jira_epic_name_field is None


def test_missing_settings_cloud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_FLAVOR", "cloud")
    monkeypatch.setenv("JIRA_EMAIL", "bot@example.com")
    assert load_settings(llm_provider="fake").jira_missing_settings() == ["JIRA_BASE_URL", "JIRA_API_TOKEN"]


def test_missing_settings_datacenter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_FLAVOR", "datacenter")
    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.internal")
    assert load_settings(llm_provider="fake").jira_missing_settings() == ["JIRA_PAT"]


def test_missing_settings_unconfigured() -> None:
    assert load_settings(llm_provider="fake").jira_missing_settings() == ["JIRA_FLAVOR", "JIRA_BASE_URL"]


def test_missing_settings_complete(monkeypatch: pytest.MonkeyPatch) -> None:
    for k, v in {"JIRA_FLAVOR": "datacenter", "JIRA_BASE_URL": "https://j", "JIRA_PAT": "p"}.items():
        monkeypatch.setenv(k, v)
    assert load_settings(llm_provider="fake").jira_missing_settings() == []


# --- Seeding folder and logging settings ------------------------------------------


def test_logging_settings_defaults_and_validation() -> None:
    s = load_settings(llm_provider="fake")
    assert (s.log_level, s.log_format, s.seed_content_dir) == ("INFO", "text", None)
    assert load_settings(llm_provider="fake", log_level="debug").log_level == "DEBUG"
    with pytest.raises(ConfigError) as err:
        load_settings(llm_provider="fake", log_format="xml")
    assert "LOG_FORMAT" in str(err.value) and "json" in str(err.value)


def test_seed_content_dir_must_hold_seed_files(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as err:
        load_settings(llm_provider="fake", seed_content_dir=tmp_path)
    assert "SEED_CONTENT_DIR" in str(err.value) and "rules/breakdown.md" in str(err.value)


def test_seeding_uses_seed_content_dir(tmp_path: Path) -> None:
    import shutil

    from conftest import REPO_ROOT
    from spec2backlog.versions.seed import seed_config
    from spec2backlog.versions.store import ConfigStore

    app = tmp_path / "app"
    shutil.copytree(REPO_ROOT / "prompts", app / "prompts")
    (app / "rules").mkdir()
    (app / "rules" / "breakdown.md").write_text("Rules from the image folder")
    settings = load_settings(llm_provider="fake", seed_content_dir=app)
    store = ConfigStore(tmp_path / "app.db")
    seed_config(store, settings)
    assert store.require_active("rules").content == "Rules from the image folder"
