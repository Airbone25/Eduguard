from datetime import date, datetime
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.enums import InterventionStatus, InterventionUpdateKind
from app.schemas.auth import StrictInput
from app.schemas.school import ORMResponse

GoalTarget = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
GOAL_KEYS = {"assessment_avg_score_target", "attendance_target"}
GOAL_METRICS = ("attendance_target", "assessment_avg_score_target")
Title = Annotated[str, Field(min_length=1, max_length=200, pattern=r".*\S.*")]

ActionType = Literal[
    "check_in", "contact", "practice", "meeting", "reminder", "review", "custom"
]
ActionOwner = Literal["teacher", "student"]
ActionStatus = Literal["pending", "in_progress", "done", "skipped"]
ActionCadence = Literal["once", "daily", "weekly", "twice-weekly", "biweekly"]
MetricKey = Literal["attendance_target", "assessment_avg_score_target"]

OPEN_ACTION_STATUSES = ("pending", "in_progress")


def validate_goals(value: dict) -> dict:
    if set(value) - GOAL_KEYS:
        raise ValueError("Use supported goal targets")
    for target in value.values():
        if not isinstance(target, (int, float)) or isinstance(target, bool):
            raise ValueError("Goal targets must be numbers")
    return value


def _action_id(text: str, index: int) -> str:
    return uuid5(NAMESPACE_URL, f"eduguard:action:{index}:{text}").hex[:12]


def normalize_action(value: object, index: int = 0) -> dict:
    """Coerce a legacy string, loose dict, or ActionItem into a stored action dict."""
    if isinstance(value, ActionItem):
        return value.model_dump(mode="json")
    if isinstance(value, str):
        text = value.strip() or f"Step {index + 1}"
        return ActionItem(
            id=_action_id(text, index), title=text, type="custom", source="manual"
        ).model_dump(mode="json")
    if isinstance(value, dict):
        item = dict(value)
        item.setdefault("id", _action_id(str(item.get("title", f"step-{index}")), index))
        item.setdefault("type", "custom")
        item.setdefault("owner", "teacher")
        item.setdefault("status", "pending")
        item.setdefault("title", f"Step {index + 1}")
        return ActionItem.model_validate(item).model_dump(mode="json")
    raise ValueError("Unsupported action item")


def normalize_actions(values: object) -> list[dict]:
    if not values:
        return []
    if not isinstance(values, (list, tuple)):
        raise ValueError("Actions must be a list")
    normalized: list[dict] = []
    seen: set[str] = set()
    for index, value in enumerate(values):
        action = normalize_action(value, index)
        action_id = str(action["id"])
        if action_id in seen:
            action_id = f"{action_id}-{index}"
            action["id"] = action_id
        seen.add(action_id)
        normalized.append(action)
    return normalized


def summarize_actions(values: object, today: date | None = None) -> dict:
    today = today or date.today()
    actions = normalize_actions(values)
    counts = {"pending": 0, "in_progress": 0, "done": 0, "skipped": 0}
    overdue = 0
    for action in actions:
        status = action.get("status", "pending")
        counts[status] = counts.get(status, 0) + 1
        due = action.get("due_date")
        if isinstance(due, str):
            try:
                due = date.fromisoformat(due)
            except ValueError:
                due = None
        if status in OPEN_ACTION_STATUSES and due is not None and due < today:
            overdue += 1
    total = len(actions)
    done = counts["done"]
    return {
        "total": total,
        "done": done,
        "pending": counts["pending"],
        "in_progress": counts["in_progress"],
        "skipped": counts["skipped"],
        "overdue": overdue,
        "completion_percent": round(done / total * 100, 1) if total else 0.0,
    }


def with_due_dates(actions: list[dict], start_date: date) -> list[dict]:
    """Resolve recommended action offsets into concrete due dates."""
    from datetime import timedelta

    resolved = []
    for action in actions:
        item = dict(action)
        offset = item.pop("offset_days", None)
        if item.get("due_date") is None and offset is not None:
            item["due_date"] = (start_date + timedelta(days=int(offset))).isoformat()
        resolved.append(normalize_action(item, len(resolved)))
    return resolved


class ActionItem(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    block: str | None = Field(default=None, max_length=50)
    type: ActionType = "custom"
    title: Title
    owner: ActionOwner = "teacher"
    status: ActionStatus = "pending"
    due_date: date | None = None
    cadence: ActionCadence | None = None
    metric_key: MetricKey | None = None
    offset_days: int | None = Field(default=None, ge=0, le=365)
    evidence: str | None = Field(default=None, max_length=2000)
    completed_at: datetime | None = None
    completed_by: UUID | None = None
    source: str | None = Field(default=None, max_length=100)


class ActionItemUpdate(StrictInput):
    title: Title | None = None
    owner: ActionOwner | None = None
    status: ActionStatus | None = None
    due_date: date | None = None
    cadence: ActionCadence | None = None
    evidence: str | None = Field(default=None, max_length=2000)
    metric_key: MetricKey | None = None

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field")
        for field in ("title", "owner", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} may not be null")
        return self


class ActionComplete(StrictInput):
    evidence: str | None = Field(default=None, max_length=2000)


class GoalEvaluation(BaseModel):
    metric_key: str
    target: float
    current: float | None = None
    met: bool
    at_risk: bool


class InterventionEvaluation(BaseModel):
    as_of_date: date
    goals: list[GoalEvaluation]
    goals_met: bool
    at_risk: bool


class ActionSummary(BaseModel):
    total: int = 0
    done: int = 0
    pending: int = 0
    in_progress: int = 0
    skipped: int = 0
    overdue: int = 0
    completion_percent: float = 0.0


class InterventionCreate(StrictInput):
    frequency: str | None = Field(default=None, max_length=200)
    course_offering_id: UUID
    title: Title
    start_date: date
    template_id: UUID | None = None
    prediction_id: UUID | None = None
    review_date: date | None = None
    visibility_to_student: bool = False
    goal_definition: dict[str, GoalTarget] = Field(default_factory=dict)
    plan_steps: list[ActionItem] = Field(default_factory=list, max_length=20)
    success_metric: str | None = Field(default=None, max_length=200)
    status: InterventionStatus = InterventionStatus.PLANNED

    @field_validator("goal_definition")
    @classmethod
    def supported_goals(cls, value):
        return validate_goals(value)

    @field_validator("plan_steps", mode="before")
    @classmethod
    def normalize_steps(cls, value):
        return normalize_actions(value)

    @model_validator(mode="after")
    def validate_window(self):
        if self.review_date is not None and self.review_date < self.start_date:
            raise ValueError("review_date cannot precede start_date")
        if self.status is InterventionStatus.COMPLETED:
            raise ValueError("Create an intervention in an open state")
        return self


class InterventionPatch(StrictInput):
    frequency: str | None = Field(default=None, max_length=200)
    title: Title | None = None
    review_date: date | None = None
    status: InterventionStatus | None = None
    visibility_to_student: bool | None = None
    goal_definition: dict[str, GoalTarget] | None = None
    plan_steps: list[ActionItem] | None = Field(default=None, max_length=20)

    @field_validator("plan_steps", mode="before")
    @classmethod
    def normalize_steps(cls, value):
        if value is None:
            return None
        return normalize_actions(value)

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field")
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} may not be null")
        if self.goal_definition is not None:
            validate_goals(self.goal_definition)
        return self


class InterventionUpdateCreate(StrictInput):
    note: Annotated[str, Field(min_length=1, max_length=5000, pattern=r".*\S.*")]


class InterventionResponse(ORMResponse):
    frequency: str | None = None
    id: UUID
    school_id: UUID
    student_id: UUID
    course_offering_id: UUID
    template_id: UUID | None
    prediction_id: UUID | None
    title: str
    status: InterventionStatus
    start_date: date
    review_date: date | None
    completed_at: datetime | None
    visibility_to_student: bool
    goal_definition: dict
    plan_steps: list[ActionItem] = Field(default_factory=list)
    success_metric: str | None = None
    recommendation_accepted: bool | None = None
    outcome_attendance_delta: float | None = None
    outcome_score_delta: float | None = None
    outcome_recorded_at: datetime | None = None
    action_summary: ActionSummary | None = None
    goal_evaluation: InterventionEvaluation | None = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime

    @field_validator("plan_steps", mode="before")
    @classmethod
    def normalize_steps(cls, value):
        return normalize_actions(value)


class InterventionUpdateResponse(BaseModel):
    id: UUID
    intervention_id: UUID
    author_user_id: UUID
    sequence: int
    kind: InterventionUpdateKind
    note: str | None
    details: dict
    created_at: datetime


class InterventionOutcomeCreate(StrictInput):
    attendance_before: GoalTarget | None = None
    attendance_after: GoalTarget | None = None
    score_before: GoalTarget | None = None
    score_after: GoalTarget | None = None

    @model_validator(mode="after")
    def validate_outcome(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one measurement")
        if (self.attendance_after is not None) == (self.attendance_before is None):
            raise ValueError("Provide both attendance measurements")
        if (self.score_after is not None) == (self.score_before is None):
            raise ValueError("Provide both score measurements")
        return self


class TemplateOutcome(BaseModel):
    template_id: UUID | None
    name: str
    plans: int
    suggestions: int
    accepted: int
    completed: int
    measured: int
    average_attendance_delta: float | None
    average_score_delta: float | None


class InterventionReminder(BaseModel):
    intervention_id: UUID
    student_id: UUID
    student_name: str
    course_offering_id: UUID
    title: str
    kind: Literal["overdue_action", "review_due", "goal_at_risk"]
    message: str
    due_date: date | None = None
    action_id: str | None = None


class ReminderFeed(BaseModel):
    as_of_date: date
    counts: dict[str, int]
    reminders: list[InterventionReminder]
