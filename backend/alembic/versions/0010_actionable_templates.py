"""Add actionable template guidance, recommendation acceptance and outcome tracking."""

from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0010_actionable_templates"
down_revision = "0009_frequency"
branch_labels = None
depends_on = None

GUIDANCE = {
    "Morning attendance check-in": (
        [
            "Greet the student at the door and record attendance.",
            "Follow up on the same day when a class is missed.",
            "Review the four-week attendance total with the student.",
        ],
        "Attendance reaches at least 90% of classes held within four weeks.",
        {"attendance_target": 90},
    ),
    "One-on-one subject review": (
        [
            "Review the three most recent assessments with the student.",
            "Identify two topics with the largest score drops.",
            "Agree on one practice task before the next check-in.",
        ],
        "Assessment average improves by at least 10 points within four weeks.",
        {"assessment_avg_score_target": 70},
    ),
    "Peer tutoring": (
        [
            "Pair the student with a peer who has a strong record in the subject.",
            "Schedule two supervised tutoring sessions per week.",
            "Record attendance and a short practice result after each session.",
        ],
        "Assessment average improves by at least 8 points and participation reaches 60%.",
        {"assessment_avg_score_target": 70, "attendance_target": 90},
    ),
    "Assignment planner": (
        [
            "List every assignment due in the next two weeks.",
            "Set a submission date for each item with the student.",
            "Check the planner against completed work every Friday.",
        ],
        "All assignments are submitted on time for two consecutive weeks.",
        {},
    ),
    "Study group": (
        [
            "Place the student in a small group for the target subject.",
            "Set an agenda and a practice task for each meeting.",
            "Record participation and assessment changes after four weeks.",
        ],
        "Participation reaches at least 60% of opportunities within four weeks.",
        {"attendance_target": 90},
    ),
    "Deadline reminder plan": (
        [
            "Send a reminder two days before each deadline.",
            "Confirm that the student has acknowledged the reminder.",
            "Escalate a missed reminder to the form tutor the same day.",
        ],
        "Late submissions fall to zero for two consecutive weeks.",
        {},
    ),
    "Study timetable review": (
        [
            "Review the student's current weekly study timetable.",
            "Reserve two additional supervised study blocks per week.",
            "Compare logged study hours and scores after four weeks.",
        ],
        "Weekly study hours reach at least 6 and scores improve by 5 points.",
        {},
    ),
}


def upgrade() -> None:
    op.add_column(
        "intervention_templates", sa.Column("steps", JSONB, nullable=False, server_default="[]")
    )
    op.add_column(
        "intervention_templates", sa.Column("success_metric", sa.String(200), nullable=True)
    )
    op.add_column(
        "intervention_templates",
        sa.Column("default_goal_definition", JSONB, nullable=False, server_default="{}"),
    )
    op.add_column(
        "interventions", sa.Column("plan_steps", JSONB, nullable=False, server_default="[]")
    )
    op.add_column("interventions", sa.Column("success_metric", sa.String(200), nullable=True))
    op.add_column(
        "interventions", sa.Column("recommendation_accepted", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "interventions", sa.Column("outcome_attendance_delta", sa.Numeric(8, 4), nullable=True)
    )
    op.add_column(
        "interventions", sa.Column("outcome_score_delta", sa.Numeric(8, 4), nullable=True)
    )
    op.add_column(
        "interventions",
        sa.Column("outcome_recorded_at", sa.DateTime(timezone=True), nullable=True),
    )

    templates = sa.table(
        "intervention_templates",
        sa.column("id", sa.Uuid()),
        sa.column("steps", JSONB),
        sa.column("success_metric", sa.String(200)),
        sa.column("default_goal_definition", JSONB),
    )
    for name, (steps, metric, goals) in GUIDANCE.items():
        template_id = uuid5(NAMESPACE_URL, "eduguard:template:" + name)
        op.execute(
            templates.update()
            .where(templates.c.id == template_id)
            .values(steps=steps, success_metric=metric, default_goal_definition=goals)
        )


def downgrade() -> None:
    op.drop_column("interventions", "outcome_recorded_at")
    op.drop_column("interventions", "outcome_score_delta")
    op.drop_column("interventions", "outcome_attendance_delta")
    op.drop_column("interventions", "recommendation_accepted")
    op.drop_column("interventions", "success_metric")
    op.drop_column("interventions", "plan_steps")
    op.drop_column("intervention_templates", "default_goal_definition")
    op.drop_column("intervention_templates", "success_metric")
    op.drop_column("intervention_templates", "steps")
