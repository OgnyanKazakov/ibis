"""Review checks: the limits behind the UI's non-blocking backlog warnings."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ReviewChecks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_tickets_per_epic: int = Field(12, ge=1, le=100, description="Warn when an epic has more tickets than this.")
    near_duplicate_similarity: float = Field(
        0.85,
        ge=0.5,
        le=1.0,
        description="Warn when two summaries are at least this similar (0.5–1.0; 1.0 means only exact duplicates).",
    )
