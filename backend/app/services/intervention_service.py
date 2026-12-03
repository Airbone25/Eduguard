from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import InterventionStatus, InterventionUpdateKind
from app.core.exceptions import APIError
from app.core.permissions import authorized_student, teacher_course_ids, teacher_has_course_access
from app.models import (
    Intervention,
    InterventionUpdate,
    RiskPrediction,
    StudentProfile,
    User,
)
from app.models.intervention import OPEN_STATUSES
from app.schemas.intervention import (
    OPEN_ACTION_STATUSES,
    ActionComplete,
    ActionItemUpdate,
    ActionSummary,
    GoalEvaluation,
    InterventionCreate,
    InterventionEvaluation,
    InterventionOutcomeCreate,
    InterventionPatch,
    InterventionReminder,
    ReminderFeed,
    TemplateOutcome,
    normalize_actions,
    summarize_actions,
    with_due_dates,
)
from app.services.common import audit, tenant_row, transaction
from app.services.recommendation_service import available_templates
from app.services.student_progress_service import progress_for_student
from app.services.weekly_record_service import authorized_enrollment

ALLOWED_TRANSITIONS = {
    InterventionStatus.PLANNED: {InterventionStatus.ACTIVE, InterventionStatus.CANCELLED},
    InterventionStatus.ACTIVE: {InterventionStatus.CANCELLED},
    InterventionStatus.COMPLETED: set(),
    InterventionStatus.CANCELLED: set(),
}

AT_RISK_MARGIN = 5.0
GOAL_METRICS = ("attendance_target", "assessment_avg_score_target")


def authorized_intervention(
    db: Session, teacher: User, intervention_id: UUID, *, lock: bool = False
) -> Intervention:
    """Tenant row plus a live assignment check, so a revoked assignment loses access."""
    row = tenant_row(db, Intervention, teacher.school_id, intervention_id, lock=lock)
    if not teacher_has_course_access(db, teacher, row.course_offering_id):
        raise APIError(404, "INTERVENTION_NOT_FOUND", "Intervention not found.")
    return row


def append_update(
    db: Session,
    teacher: User,
    intervention: Intervention,
    kind: InterventionUpdateKind,
    note: str | None,
    details: dict | None = None,
) -> InterventionUpdate:
    # The caller holds the parent row lock, so this stays unique and ordered.
    sequence = db.scalar(
        select(func.coalesce(func.max(InterventionUpdate.sequence), 0)).where(
            InterventionUpdate.school_id == teacher.school_id,
            InterventionUpdate.intervention_id == intervention.id,
        )
    )
    row = InterventionUpdate(
        school_id=teacher.school_id,
        intervention_id=intervention.id,
        author_user_id=teacher.id,
        sequence=sequence + 1,
        kind=kind,
        note=note,
        details=details or {},
    )
    db.add(row)
    return row


def prepare_actions(values: object, start_date: date) -> list[dict]:
    """Normalize any plan source into stored action objects with concrete due dates."""
    actions = with_due_dates(normalize_actions(values), start_date)
    for action in actions:
        if not action.get("source"):
            block = action.get("block")
            action["source"] = f"block:{block}" if block else "manual"
    return actions


def _find_action(row: Intervention, action_id: str) -> tuple[list[dict], int]:
    actions = normalize_actions(row.plan_steps)
    for index, action in enumerate(actions):
        if str(action.get("id")) == str(action_id):
            return actions, index
    raise APIError(404, "ACTION_NOT_FOUND", "Action not found on this intervention.")


def decorate(row: Intervention, evaluation: InterventionEvaluation | None = None) -> Intervention:
    """Attach computed, non-persisted response fields for the API schema."""
    summary = summarize_actions(row.plan_steps)
    row.action_summary = ActionSummary(**summary)
    if evaluation is not None:
        row.goal_evaluation = evaluation
    return row


def evaluate_intervention(
    db: Session, teacher: User, row: Intervention, as_of: date | None = None
) -> InterventionEvaluation | None:
    targets = {
        key: float(value)
        for key, value in (row.goal_definition or {}).items()
        if key in GOAL_METRICS and value is not None
    }
    if not targets:
        return None
    day = as_of or datetime.now(UTC).date()
    try:
        progress = progress_for_student(
            db, teacher.school_id, row.student_id, row.course_offering_id, day
        )
    except APIError:
        return InterventionEvaluation(
            as_of_date=day, goals=[], goals_met=False, at_risk=True
        )
    course = next(
        (item for item in progress.courses if item.course.id == row.course_offering_id), None
    )
    if course is None:
        return None
    goals = []
    for key, target in targets.items():
        current = (
            course.attendance.current
            if key == "attendance_target"
            else course.academic.current
        )
        current_value = float(current) if current is not None else None
        met = current_value is not None and current_value >= target
        at_risk = not met and (current_value is None or current_value < target - AT_RISK_MARGIN)
        goals.append(
            GoalEvaluation(
                metric_key=key,
                target=target,
                current=current_value,
                met=met,
                at_risk=at_risk,
            )
        )
    return InterventionEvaluation(
        as_of_date=day,
        goals=goals,
        goals_met=bool(goals) and all(goal.met for goal in goals),
        at_risk=any(goal.at_risk for goal in goals),
    )


def _has_evaluation_marker(db: Session, row: Intervention, marker: str) -> bool:
    rows = db.scalars(
        select(InterventionUpdate).where(
            InterventionUpdate.school_id == row.school_id,
            InterventionUpdate.intervention_id == row.id,
        )
    ).all()
    return any((update.details or {}).get("marker") == marker for update in rows)


def create_intervention(
    db: Session, teacher: User, student_id: UUID, data: InterventionCreate
) -> Intervention:
    authorized_enrollment(db, teacher, student_id, data.course_offering_id)
    template = next(
        (
            row
            for row in available_templates(db, teacher.school_id)
            if row.id == data.template_id
        ),
        None,
    )
    if data.template_id is not None and template is None:
        raise APIError(422, "INVALID_TEMPLATE", "Template is not available to this school.")
    prediction = None
    if data.prediction_id is not None:
        prediction = db.scalar(
            select(RiskPrediction).where(
                RiskPrediction.school_id == teacher.school_id,
                RiskPrediction.id == data.prediction_id,
                RiskPrediction.student_id == student_id,
                RiskPrediction.course_offering_id == data.course_offering_id,
            )
        )
        if prediction is None:
            raise APIError(
                422,
                "INVALID_PREDICTION",
                "Prediction does not belong to this student and course.",
            )

    rec = None
    if prediction is not None:
        for item in prediction.recommendations or []:
            if data.template_id is not None and str(item.get("template_id")) == str(
                data.template_id
            ):
                rec = item
                break
            if data.template_id is None and item.get("name") == data.title:
                rec = item
                break
        if rec is None and prediction.recommendations:
            # Fallback: first dynamic recommendation if this is a personalized plan.
            first = prediction.recommendations[0]
            if first.get("source") == "dynamic_rules" and data.template_id is None:
                rec = first

    goal_definition = dict(data.goal_definition)
    if not goal_definition and template is not None:
        goal_definition = dict(template.default_goal_definition or {})
    if not goal_definition and rec is not None:
        goal_definition = dict(rec.get("default_goal_definition") or {})

    plan_source = [item.model_dump(mode="json") for item in data.plan_steps]
    if not plan_source and template is not None:
        plan_source = list(template.steps or [])
    if not plan_source and rec is not None:
        plan_source = list(rec.get("actions") or rec.get("steps") or [])
    plan_steps = prepare_actions(plan_source, data.start_date)

    success_metric = data.success_metric
    if success_metric is None and template is not None:
        success_metric = template.success_metric
    if success_metric is None and rec is not None:
        success_metric = rec.get("success_metric")

    recommendation_accepted = None
    if prediction is not None:
        if template is not None:
            recommendation_accepted = any(
                str(item.get("template_id")) == str(template.id)
                for item in (prediction.recommendations or [])
            )
        elif rec is not None:
            recommendation_accepted = True

    with transaction(db):
        row = Intervention(
            school_id=teacher.school_id,
            student_id=student_id,
            course_offering_id=data.course_offering_id,
            template_id=data.template_id,
            prediction_id=data.prediction_id,
            title=data.title,
            frequency=data.frequency,
            status=data.status,
            start_date=data.start_date,
            review_date=data.review_date,
            visibility_to_student=data.visibility_to_student,
            goal_definition=goal_definition,
            plan_steps=plan_steps,
            success_metric=success_metric,
            recommendation_accepted=recommendation_accepted,
            created_by=teacher.id,
        )
        db.add(row)
        db.flush()
        append_update(
            db,
            teacher,
            row,
            InterventionUpdateKind.CREATED,
            f"Intervention '{row.title}' created.",
            {
                "status": row.status.value,
                "prediction_id": str(row.prediction_id) if row.prediction_id else None,
                "template_id": str(row.template_id) if row.template_id else None,
                "visibility_to_student": row.visibility_to_student,
                "goal_definition": row.goal_definition,
                "frequency": row.frequency,
                "recommendation_accepted": row.recommendation_accepted,
                "plan_source": rec.get("source") if rec else ("template" if template else "manual"),
                "focus_areas": rec.get("focus_areas", []) if rec else [],
            },
        )
        audit(
            db,
            teacher,
            "intervention.created",
            "intervention",
            row.id,
            {
                "student_id": str(student_id),
                "course_offering_id": str(row.course_offering_id),
                "status": row.status.value,
            },
        )
    return decorate(row, evaluate_intervention(db, teacher, row))


def list_interventions(
    db: Session,
    teacher: User,
    student_id: UUID,
    course_id: UUID | None,
    status: InterventionStatus | None,
    limit: int,
    offset: int,
) -> list[Intervention]:
    authorized_student(db, teacher, student_id)
    course_ids = teacher_course_ids(db, teacher)
    if not course_ids:
        return []
    if course_id is not None:
        authorized_enrollment(db, teacher, student_id, course_id)
        course_ids = [course_id]
    query = select(Intervention).where(
        Intervention.school_id == teacher.school_id,
        Intervention.student_id == student_id,
        Intervention.course_offering_id.in_(course_ids),
    )
    if status is not None:
        query = query.where(Intervention.status == status)
    return [
        decorate(row)
        for row in db.scalars(
            query.order_by(Intervention.start_date.desc(), Intervention.id)
            .limit(limit)
            .offset(offset)
        )
    ]


def get_intervention(db: Session, teacher: User, intervention_id: UUID) -> Intervention:
    row = authorized_intervention(db, teacher, intervention_id)
    return decorate(row, evaluate_intervention(db, teacher, row))


def teacher_interventions(
    db: Session,
    teacher: User,
    course_id: UUID | None,
    status: InterventionStatus | None,
    limit: int,
    offset: int,
):
    course_ids = teacher_course_ids(db, teacher)
    if course_id is not None:
        if course_id not in course_ids:
            raise APIError(404, "COURSE_NOT_FOUND", "Course not found.")
        course_ids = [course_id]
    query = select(Intervention).where(
        Intervention.school_id == teacher.school_id,
        Intervention.course_offering_id.in_(course_ids),
    )
    if status is not None:
        query = query.where(Intervention.status == status)
    return [
        decorate(row)
        for row in db.scalars(
            query.order_by(Intervention.start_date.desc(), Intervention.id)
            .limit(limit)
            .offset(offset)
        )
    ]


def patch_intervention(
    db: Session, teacher: User, intervention_id: UUID, data: InterventionPatch
) -> Intervention:
    changes = data.model_dump(exclude_unset=True)
    with transaction(db):
        row = authorized_intervention(db, teacher, intervention_id, lock=True)
        if "status" in changes:
            target = changes.pop("status")
            if target is InterventionStatus.COMPLETED:
                raise APIError(
                    422,
                    "INVALID_STATUS_TRANSITION",
                    "Use the complete action to finish an intervention.",
                )
            if target not in ALLOWED_TRANSITIONS[row.status]:
                raise APIError(
                    422,
                    "INVALID_STATUS_TRANSITION",
                    f"Cannot move an intervention from {row.status.value} to {target.value}.",
                )
            append_update(
                db,
                teacher,
                row,
                InterventionUpdateKind.STATUS_CHANGE,
                f"Status changed from {row.status.value} to {target.value}.",
                {"from": row.status.value, "to": target.value},
            )
            row.status = target
        for field, value in changes.items():
            if field == "plan_steps":
                value = [action.model_dump(mode="json") for action in value]
            setattr(row, field, value)
        if "plan_steps" in changes:
            append_update(
                db,
                teacher,
                row,
                InterventionUpdateKind.NOTE,
                "Plan steps updated.",
                {"count": len(changes["plan_steps"])},
            )
        if row.review_date is not None and row.review_date < row.start_date:
            raise APIError(422, "INVALID_REVIEW_DATE", "review_date precedes start_date.")
        audit(
            db,
            teacher,
            "intervention.updated",
            "intervention",
            row.id,
            {"fields": sorted(data.model_fields_set)},
        )
    return decorate(row, evaluate_intervention(db, teacher, row))


def add_update(db: Session, teacher: User, intervention_id: UUID, note: str) -> InterventionUpdate:
    with transaction(db):
        row = authorized_intervention(db, teacher, intervention_id, lock=True)
        update = append_update(db, teacher, row, InterventionUpdateKind.NOTE, note)
        db.flush()
        audit(
            db,
            teacher,
            "intervention.note_added",
            "intervention",
            row.id,
            {"update_id": str(update.id)},
        )
    return update


def list_updates(
    db: Session, teacher: User, intervention_id: UUID, limit: int, offset: int
) -> list[InterventionUpdate]:
    authorized_intervention(db, teacher, intervention_id)
    return list(
        db.scalars(
            select(InterventionUpdate)
            .where(
                InterventionUpdate.school_id == teacher.school_id,
                InterventionUpdate.intervention_id == intervention_id,
            )
            .order_by(InterventionUpdate.sequence)
            .limit(limit)
            .offset(offset)
        )
    )


def complete_intervention(db: Session, teacher: User, intervention_id: UUID) -> Intervention:
    with transaction(db):
        row = tenant_row(db, Intervention, teacher.school_id, intervention_id, lock=True)
        if not teacher_has_course_access(db, teacher, row.course_offering_id):
            raise APIError(404, "INTERVENTION_NOT_FOUND", "Intervention not found.")
        if row.status is InterventionStatus.COMPLETED:
            raise APIError(409, "ALREADY_COMPLETED", "Intervention is already completed.")
        if row.status is InterventionStatus.CANCELLED:
            raise APIError(
                422, "INVALID_STATUS_TRANSITION", "A cancelled intervention cannot be completed."
            )
        append_update(
            db,
            teacher,
            row,
            InterventionUpdateKind.COMPLETED,
            f"Intervention '{row.title}' completed.",
            {"from": row.status.value, "completed_at": datetime.now(UTC).isoformat()},
        )
        row.status = InterventionStatus.COMPLETED
        row.completed_at = datetime.now(UTC)
        audit(db, teacher, "intervention.completed", "intervention", row.id, {})
    return decorate(row)


def record_outcome(
    db: Session,
    teacher: User,
    intervention_id: UUID,
    data: InterventionOutcomeCreate,
) -> Intervention:
    with transaction(db):
        row = authorized_intervention(db, teacher, intervention_id, lock=True)
        if row.status is not InterventionStatus.COMPLETED:
            raise APIError(
                422,
                "INTERVENTION_NOT_COMPLETED",
                "Outcome can only be recorded for a completed plan.",
            )
        if row.outcome_recorded_at is not None:
            raise APIError(409, "OUTCOME_ALREADY_RECORDED", "Outcome was already recorded.")

        end_day = (
            row.completed_at.date() if row.completed_at is not None else datetime.now(UTC).date()
        )

        def measurement(day):
            try:
                progress = progress_for_student(
                    db, teacher.school_id, row.student_id, row.course_offering_id, day
                )
            except APIError:
                return None
            return next(
                (
                    course
                    for course in progress.courses
                    if course.course.id == row.course_offering_id
                ),
                None,
            )

        start = measurement(row.start_date)
        end = measurement(end_day)
        attendance_before = data.attendance_before if data.attendance_before is not None else (
            start.attendance.current if start is not None else None
        )
        attendance_after = data.attendance_after if data.attendance_after is not None else (
            end.attendance.current if end is not None else None
        )
        score_before = data.score_before if data.score_before is not None else (
            start.academic.current if start is not None else None
        )
        score_after = data.score_after if data.score_after is not None else (
            end.academic.current if end is not None else None
        )
        attendance_delta = (
            float(attendance_after) - float(attendance_before)
            if attendance_before is not None and attendance_after is not None
            else None
        )
        score_delta = (
            float(score_after) - float(score_before)
            if score_before is not None and score_after is not None
            else None
        )
        if attendance_delta is None and score_delta is None:
            raise APIError(
                422,
                "OUTCOME_DATA_UNAVAILABLE",
                "Supply before and after measurements for attendance or score.",
            )
        row.outcome_attendance_delta = attendance_delta
        row.outcome_score_delta = score_delta
        row.outcome_recorded_at = datetime.now(UTC)
        details = {
            "attendance_delta": attendance_delta,
            "score_delta": score_delta,
        }
        append_update(
            db,
            teacher,
            row,
            InterventionUpdateKind.NOTE,
            "Outcome measurements recorded.",
            details,
        )
        audit(db, teacher, "intervention.outcome_recorded", "intervention", row.id, details)
    return decorate(row)


def update_action(
    db: Session,
    teacher: User,
    intervention_id: UUID,
    action_id: str,
    data: ActionItemUpdate,
) -> Intervention:
    changes = data.model_dump(exclude_unset=True, mode="json")
    with transaction(db):
        row = authorized_intervention(db, teacher, intervention_id, lock=True)
        actions, index = _find_action(row, action_id)
        action = dict(actions[index])
        if action.get("status") == "done" and changes.get("status") != "done":
            raise APIError(
                409, "ACTION_ALREADY_COMPLETED", "Completed actions cannot be reopened."
            )
        for field, value in changes.items():
            action[field] = value
        if changes.get("status") == "done":
            action["completed_at"] = datetime.now(UTC).isoformat()
            action["completed_by"] = str(teacher.id)
        elif "status" in changes:
            action["completed_at"] = None
            action["completed_by"] = None
        actions[index] = action
        row.plan_steps = actions
        append_update(
            db,
            teacher,
            row,
            InterventionUpdateKind.NOTE,
            f"Action updated: {action['title']}",
            {"action_id": action["id"], "changes": changes},
        )
        audit(
            db,
            teacher,
            "intervention.action_updated",
            "intervention",
            row.id,
            {"action_id": action["id"]},
        )
    return decorate(row, evaluate_intervention(db, teacher, row))


def complete_action(
    db: Session,
    teacher: User,
    intervention_id: UUID,
    action_id: str,
    data: ActionComplete,
) -> Intervention:
    with transaction(db):
        row = authorized_intervention(db, teacher, intervention_id, lock=True)
        actions, index = _find_action(row, action_id)
        action = dict(actions[index])
        if action.get("status") == "done":
            raise APIError(409, "ACTION_ALREADY_COMPLETED", "Action is already completed.")
        if action.get("status") == "skipped":
            raise APIError(422, "ACTION_SKIPPED", "A skipped action cannot be completed.")
        action["status"] = "done"
        action["completed_at"] = datetime.now(UTC).isoformat()
        action["completed_by"] = str(teacher.id)
        if data.evidence is not None:
            action["evidence"] = data.evidence
        actions[index] = action
        row.plan_steps = actions
        append_update(
            db,
            teacher,
            row,
            InterventionUpdateKind.NOTE,
            f"Action completed: {action['title']}",
            {"action_id": action["id"], "evidence": action.get("evidence")},
        )
        audit(
            db,
            teacher,
            "intervention.action_completed",
            "intervention",
            row.id,
            {"action_id": action["id"]},
        )
    return decorate(row, evaluate_intervention(db, teacher, row))


def reminders(
    db: Session, teacher: User, course_id: UUID | None = None
) -> ReminderFeed:
    today = datetime.now(UTC).date()
    course_ids = teacher_course_ids(db, teacher)
    if course_id is not None:
        if course_id not in course_ids:
            raise APIError(404, "COURSE_NOT_FOUND", "Course not found.")
        course_ids = [course_id]
    if not course_ids:
        return ReminderFeed(as_of_date=today, counts={}, reminders=[])
    rows = db.scalars(
        select(Intervention).where(
            Intervention.school_id == teacher.school_id,
            Intervention.course_offering_id.in_(course_ids),
            Intervention.status.in_(OPEN_STATUSES),
        )
    ).all()
    student_ids = {row.student_id for row in rows}
    names: dict[UUID, str] = {}
    if student_ids:
        pairs = db.execute(
            select(StudentProfile, User)
            .join(User, User.id == StudentProfile.user_id)
            .where(
                StudentProfile.school_id == teacher.school_id,
                StudentProfile.id.in_(student_ids),
            )
        ).all()
        names = {
            profile.id: f"{user.first_name} {user.last_name}".strip()
            for profile, user in pairs
        }
    items: list[InterventionReminder] = []
    for row in rows:
        student_name = names.get(row.student_id, "Student")
        for action in normalize_actions(row.plan_steps):
            due = action.get("due_date")
            if not due or action.get("status") not in OPEN_ACTION_STATUSES:
                continue
            try:
                due_day = date.fromisoformat(str(due))
            except ValueError:
                continue
            if due_day < today:
                items.append(
                    InterventionReminder(
                        intervention_id=row.id,
                        student_id=row.student_id,
                        student_name=student_name,
                        course_offering_id=row.course_offering_id,
                        title=row.title,
                        kind="overdue_action",
                        message=f"'{action['title']}' was due {due_day.isoformat()}.",
                        due_date=due_day,
                        action_id=action["id"],
                    )
                )
        if row.review_date is not None and row.review_date < today:
            items.append(
                InterventionReminder(
                    intervention_id=row.id,
                    student_id=row.student_id,
                    student_name=student_name,
                    course_offering_id=row.course_offering_id,
                    title=row.title,
                    kind="review_due",
                    message=f"Review was due {row.review_date.isoformat()}.",
                    due_date=row.review_date,
                )
            )
        evaluation = evaluate_intervention(db, teacher, row, today)
        if evaluation is not None and evaluation.at_risk:
            for goal in evaluation.goals:
                if not goal.at_risk:
                    continue
                current = "no data" if goal.current is None else f"{goal.current:.0f}"
                items.append(
                    InterventionReminder(
                        intervention_id=row.id,
                        student_id=row.student_id,
                        student_name=student_name,
                        course_offering_id=row.course_offering_id,
                        title=row.title,
                        kind="goal_at_risk",
                        message=(
                            f"{goal.metric_key} is {current} against a target of "
                            f"{goal.target:.0f}."
                        ),
                    )
                )
    counts: dict[str, int] = {}
    for item in items:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    items.sort(key=lambda item: (item.due_date is None, item.due_date or today))
    return ReminderFeed(as_of_date=today, counts=counts, reminders=items)


def evaluate_open_interventions(
    db: Session, teacher: User, student_course_pairs: list[tuple[UUID, UUID]]
) -> None:
    """Append a one-time timeline marker when a tracked goal is met or at risk."""
    for student_id, course_id in set(student_course_pairs):
        rows = db.scalars(
            select(Intervention).where(
                Intervention.school_id == teacher.school_id,
                Intervention.student_id == student_id,
                Intervention.course_offering_id == course_id,
                Intervention.status.in_(OPEN_STATUSES),
            )
        ).all()
        for row in rows:
            evaluation = evaluate_intervention(db, teacher, row)
            if evaluation is None:
                continue
            if evaluation.goals_met:
                marker, message = "goal_met", "Goal met — ready to complete."
            elif evaluation.at_risk:
                marker, message = "goal_at_risk", "A tracked goal is at risk."
            else:
                continue
            if _has_evaluation_marker(db, row, marker):
                continue
            append_update(
                db,
                teacher,
                row,
                InterventionUpdateKind.NOTE,
                message,
                {"marker": marker, "evaluation": evaluation.model_dump(mode="json")},
            )
            audit(
                db,
                teacher,
                "intervention.goal_evaluated",
                "intervention",
                row.id,
                {"marker": marker},
            )
    db.flush()


def template_outcomes(
    db: Session, teacher: User, course_id: UUID | None
) -> list[TemplateOutcome]:
    course_ids = teacher_course_ids(db, teacher)
    if course_id is not None:
        if course_id not in course_ids:
            raise APIError(404, "COURSE_NOT_FOUND", "Course not found.")
        course_ids = [course_id]
    rows = db.scalars(
        select(Intervention).where(
            Intervention.school_id == teacher.school_id,
            Intervention.course_offering_id.in_(course_ids),
        )
    ).all()
    names = {row.id: row.name for row in available_templates(db, teacher.school_id)}
    grouped = {}
    for row in rows:
        key = row.template_id
        group = grouped.setdefault(
            key,
            {
                "plans": 0,
                "suggestions": 0,
                "accepted": 0,
                "completed": 0,
                "attendance": [],
                "score": [],
            },
        )
        group["plans"] += 1
        if row.recommendation_accepted is not None:
            group["suggestions"] += 1
            group["accepted"] += int(row.recommendation_accepted)
        group["completed"] += int(row.status is InterventionStatus.COMPLETED)
        if row.outcome_attendance_delta is not None:
            group["attendance"].append(float(row.outcome_attendance_delta))
        if row.outcome_score_delta is not None:
            group["score"].append(float(row.outcome_score_delta))

    def average(values):
        return round(sum(values) / len(values), 4) if values else None

    return [
        TemplateOutcome(
            template_id=key,
            name=names.get(key, "Removed template") if key is not None else "Without a template",
            plans=group["plans"],
            suggestions=group["suggestions"],
            accepted=group["accepted"],
            completed=group["completed"],
            measured=len(group["attendance"]),
            average_attendance_delta=average(group["attendance"]),
            average_score_delta=average(group["score"]),
        )
        for key, group in grouped.items()
    ]
