"""Service configuration, loaded from the environment and an optional ``.env`` file.

Environment variables take precedence over ``.env``. Empty values count as unset,
so a copied ``.env.example`` with blank placeholders behaves like "not configured".

Facts about the target environment that are not yet confirmed (model context
window, Jira issue type names, custom field IDs) are settings with defaults, so
confirming them never needs a code change. From milestone 4 on, the Jira mapping
values here are only the seed for the versioned settings edited in the UI.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_CONTEXT_TOKENS = 8192


class LLMProvider(StrEnum):
    VLLM = "vllm"
    FAKE = "fake"


class JiraFlavor(StrEnum):
    CLOUD = "cloud"
    DATACENTER = "datacenter"


class ConfigError(Exception):
    """Startup configuration is invalid. The message names every bad setting, never a value."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("Invalid configuration:\n" + "\n".join(f"  - {p}" for p in problems))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    # --- LLM ---------------------------------------------------------------
    llm_provider: LLMProvider = LLMProvider.VLLM
    vllm_base_url: str | None = Field(None, validate_default=True)
    vllm_api_key: SecretStr | None = None
    vllm_model: str | None = Field(None, validate_default=True)
    vllm_max_context_tokens: int = Field(32768, ge=MIN_CONTEXT_TOKENS)
    llm_max_concurrency: int = Field(4, ge=1)
    llm_temperature: float = Field(0.2, ge=0.0, le=2.0)
    llm_max_output_tokens: int = Field(8192, ge=1)
    llm_timeout_seconds: float = Field(180.0, gt=0)
    # Qwen3-family chat templates emit "thinking" unless disabled; off by default
    # because it costs tokens and fights constrained JSON output.
    vllm_enable_thinking: bool = False

    # --- Jira ----------------------------------------------------------------
    # Not required to start; per-flavor credentials are checked when the Jira
    # layer is first used (milestone 3).
    jira_flavor: JiraFlavor | None = None
    jira_base_url: str | None = None
    jira_default_project: str | None = None
    jira_email: str | None = None
    jira_api_token: SecretStr | None = None
    jira_pat: SecretStr | None = None
    jira_story_points_field: str | None = None
    jira_epic_link_field: str | None = None
    jira_epic_name_field: str | None = None  # Data Center: epics require "Epic Name"
    jira_link_type: str = "Blocks"
    jira_issue_type_epic: str = "Epic"
    jira_issue_type_story: str = "Story"
    jira_issue_type_task: str = "Task"
    jira_issue_type_spike: str = "Spike"
    jira_issue_type_bug: str = "Bug"
    jira_issue_type_subtask: str = "Sub-task"

    # --- Storage -------------------------------------------------------------
    database_path: Path = Path("data/spec2backlog.db")

    # --- UI -------------------------------------------------------------------
    frontend_dist_dir: Path | None = None

    # --- Fake model script (LLM_PROVIDER=fake only; e2e tests) --------------------
    llm_fake_script: Path | None = None

    @field_validator("llm_fake_script")
    @classmethod
    def _fake_script(cls, value: Path | None) -> Path | None:
        if value is None:
            return value
        import json

        try:
            data = json.loads(value.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ValueError(f"{value} does not exist") from None
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"{value} is not valid JSON ({exc})") from None
        if not (isinstance(data, dict) and isinstance(data.get("epics"), list) and isinstance(data.get("tickets"), dict)):
            raise ValueError('must be a JSON object with an "epics" list and a "tickets" object keyed by epic ID')
        return value

    # --- Seeding and logging ----------------------------------------------------
    seed_content_dir: Path | None = None  # holds prompts/ and rules/; None = the source checkout
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["text", "json"] = "text"

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("seed_content_dir")
    @classmethod
    def _seed_dir(cls, value: Path | None) -> Path | None:
        if value is not None and not ((value / "rules" / "breakdown.md").is_file() and (value / "prompts").is_dir()):
            raise ValueError(f"{value} must contain rules/breakdown.md and prompts/")
        return value

    @field_validator("frontend_dist_dir")
    @classmethod
    def _built_ui(cls, value: Path | None) -> Path | None:
        if value is not None and not (value / "index.html").is_file():
            raise ValueError(f"{value} has no index.html; build the UI with `npm run build` in frontend/")
        return value

    @field_validator("vllm_base_url", "vllm_model")
    @classmethod
    def _required_for_vllm(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None and info.data.get("llm_provider") == LLMProvider.VLLM:
            raise ValueError("required when LLM_PROVIDER=vllm")
        return value

    @field_validator("llm_max_output_tokens")
    @classmethod
    def _output_fits_context(cls, value: int, info: ValidationInfo) -> int:
        context = info.data.get("vllm_max_context_tokens")
        if context is not None and value >= context:
            raise ValueError(f"must be smaller than VLLM_MAX_CONTEXT_TOKENS ({context})")
        return value

    def jira_missing_settings(self) -> list[str]:
        """Settings Jira needs for the selected flavor that are not set (checked on first use)."""
        missing = []
        if self.jira_flavor is None:
            missing.append("JIRA_FLAVOR")
        if not self.jira_base_url:
            missing.append("JIRA_BASE_URL")
        if self.jira_flavor is JiraFlavor.CLOUD:
            if not self.jira_email:
                missing.append("JIRA_EMAIL")
            if self.jira_api_token is None:
                missing.append("JIRA_API_TOKEN")
        elif self.jira_flavor is JiraFlavor.DATACENTER and self.jira_pat is None:
            missing.append("JIRA_PAT")
        return missing

    @property
    def jira_issue_types(self) -> dict[str, str]:
        """Backlog schema vocabulary -> Jira issue type name."""
        return {
            "Epic": self.jira_issue_type_epic,
            "Story": self.jira_issue_type_story,
            "Task": self.jira_issue_type_task,
            "Spike": self.jira_issue_type_spike,
            "Bug": self.jira_issue_type_bug,
            "Sub-task": self.jira_issue_type_subtask,
        }


def load_settings(**overrides: Any) -> Settings:
    """Load settings, turning validation failures into one secret-free ConfigError."""
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        problems = []
        for err in exc.errors(include_input=False, include_url=False):
            name = str(err["loc"][0]).upper() if err["loc"] else "<settings>"
            problems.append(f"{name}: {err['msg'].removeprefix('Value error, ')}")
        raise ConfigError(problems) from None
