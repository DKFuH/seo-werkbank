"""Shared input models for backlink edits and MCP proposals."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

BacklinkCategory = Literal["editorial", "self_published", "press_release", "directory", "partner", "comment",
                           "social", "owned", "unlinked_mention", "spam"]


class BacklinkAssessmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: BacklinkCategory | None = None
    acquisition: Literal["organic", "self_published", "paid", "partner"] | None = None
    relevance: Literal["low", "medium", "high"] | None = None
    editorial: bool | None = None
    domain_rating: float | None = Field(None, ge=0, le=100)
    rating_provider: str | None = Field(None, max_length=80)


class BacklinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_url: str = Field(min_length=1, max_length=2048)
    target_url: str | None = Field(None, max_length=2048)
    anchor: str | None = Field(None, max_length=500)
    assessment: BacklinkAssessmentIn = Field(default_factory=BacklinkAssessmentIn)
