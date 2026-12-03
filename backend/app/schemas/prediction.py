from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.auth import StrictInput


class PredictionRequest(StrictInput):
    course_offering_id: UUID
    as_of_date: date


class ClassPredictionRequest(StrictInput):
    as_of_date: date


class Signal(BaseModel):
    code: str
    factor: str
    direction: str
    severity: float = Field(ge=0, le=1)
    message: str


class RecommendationFactor(BaseModel):
    factor: str
    signal: str
    severity: float
    weight: float
    contribution: float


class RecommendationAction(BaseModel):
    title: str
    type: str = "custom"
    owner: str = "teacher"
    cadence: str | None = None
    metric_key: str | None = None
    offset_days: int = 0
    block: str | None = None


class Recommendation(BaseModel):
    template_id: UUID | None = None
    name: str
    description: str = ""
    match_score: float
    reason: str
    breakdown: list[RecommendationFactor] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    actions: list[RecommendationAction] = Field(default_factory=list)
    success_metric: str | None = None
    default_goal_definition: dict[str, float] = Field(default_factory=dict)
    source: str = "template"
    focus_areas: list[str] = Field(default_factory=list)


class FeatureContribution(BaseModel):
    name: str
    value: float | None
    contribution: float


class WhatIfRequest(StrictInput):
    prediction_id: UUID
    overrides: dict[str, float]


class WhatIfResponse(BaseModel):
    prediction_id: UUID
    baseline_probability: float
    baseline_support_level: Literal["doing_well", "watch", "priority_support"]
    probability: float
    support_level: Literal["doing_well", "watch", "priority_support"]
    delta: float
    applied_overrides: dict[str, float]


class ForecastPoint(BaseModel):
    week_start: date
    horizon: int = Field(ge=1, le=52)
    risk_probability: float
    band_low: float
    band_high: float


class ForecastResponse(BaseModel):
    student_id: UUID
    course_offering_id: UUID
    as_of_date: date
    history_weeks: int
    horizon_weeks: int
    band_level: float
    model_version: str
    method: str
    points: list[ForecastPoint]


class PredictionResponse(BaseModel):
    id: UUID
    student_id: UUID
    course_offering_id: UUID
    as_of_date: date
    created_at: datetime
    model_version_id: UUID
    model_version: str
    feature_snapshot_id: UUID
    feature_version: str
    risk_probability: float
    risk_level: Literal["low", "medium", "high"]
    at_risk: bool
    support_level: Literal["doing_well", "watch", "priority_support"]
    signals: list[Signal]
    recommendations: list[Recommendation]
    contributions: list[FeatureContribution]
