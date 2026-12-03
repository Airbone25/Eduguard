from typing import Annotated
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.schemas.auth import StrictInput
from app.schemas.intervention import GoalTarget, validate_goals
from app.schemas.school import ORMResponse

Weight = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Step = Annotated[str, Field(min_length=1, max_length=500)]


def supported_factors(value):
    if not value or set(value) - {
        "attendance",
        "avg_score",
        "late_submissions",
        "study_hours",
        "participation",
        "lms",
    }:
        raise ValueError("Use supported recommendation factors")
    return value


class TemplateCreate(StrictInput):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    tags: dict[str, Weight]
    default_duration_days: int | None = Field(default=None, ge=1, le=365)
    is_active: bool = True
    steps: list[Step] = Field(default_factory=list, max_length=10)
    success_metric: str | None = Field(default=None, max_length=200)
    default_goal_definition: dict[str, GoalTarget] = Field(default_factory=dict)

    @field_validator("tags")
    @classmethod
    def validate_factors(cls, value):
        return supported_factors(value)

    @field_validator("default_goal_definition")
    @classmethod
    def validate_default_goals(cls, value):
        return validate_goals(value)


class TemplatePatch(StrictInput):
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    tags: dict[str, Weight] | None = None
    default_duration_days: int | None = Field(default=None, ge=1, le=365)
    is_active: bool | None = None
    steps: list[Step] | None = Field(default=None, max_length=10)
    success_metric: str | None = Field(default=None, max_length=200)
    default_goal_definition: dict[str, GoalTarget] | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field")
        for field in self.model_fields_set - {"default_duration_days", "success_metric"}:
            if getattr(self, field) is None:
                raise ValueError("Only duration and success metric may be null")
        if self.tags is not None:
            supported_factors(self.tags)
        if self.default_goal_definition is not None:
            validate_goals(self.default_goal_definition)
        return self


class TemplateResponse(TemplateCreate, ORMResponse):
    id: UUID
    school_id: UUID | None
