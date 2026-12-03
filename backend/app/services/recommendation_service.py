from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import InterventionTemplate
from app.services.action_plan_service import recommend_dynamic

MIN_MATCH_SCORE = 0.15
MAX_RECOMMENDATIONS = 3


def available_templates(db: Session, school_id: UUID) -> list[InterventionTemplate]:
    rows = db.scalars(
        select(InterventionTemplate)
        .where(
            or_(
                InterventionTemplate.school_id == school_id,
                InterventionTemplate.school_id.is_(None),
            )
        )
        .order_by(InterventionTemplate.name)
    ).all()
    by_name = {row.name: row for row in rows if row.school_id is None}
    by_name.update({row.name: row for row in rows if row.school_id == school_id})
    return [by_name[name] for name in sorted(by_name)]


def _template_recommendations(db: Session, school_id: UUID, signals: list[dict]) -> list[dict]:
    strongest = {}
    for signal in signals:
        factor = signal["factor"]
        current = strongest.get(factor)
        if current is None or signal["severity"] > current["severity"]:
            strongest[factor] = signal
    result = []
    for template in available_templates(db, school_id):
        if not template.is_active:
            continue
        matches = []
        for factor, weight in template.tags.items():
            signal = strongest.get(factor)
            if signal is None or weight <= 0:
                continue
            matches.append(
                {
                    "factor": factor,
                    "signal": signal.get("code", factor),
                    "severity": round(signal["severity"], 6),
                    "weight": weight,
                    "contribution": signal["severity"] * weight,
                    "message": signal["message"],
                }
            )
        score = sum(match["contribution"] for match in matches)
        if score <= MIN_MATCH_SCORE:
            continue
        reason = max(matches, key=lambda match: match["contribution"])["message"]
        breakdown = [
            {key: value for key, value in match.items() if key != "message"} for match in matches
        ]
        result.append(
            {
                "template_id": str(template.id),
                "name": template.name,
                "description": template.description,
                "match_score": round(score, 6),
                "reason": reason,
                "breakdown": breakdown,
                "steps": list(template.steps or []),
                "success_metric": template.success_metric,
                "default_goal_definition": dict(template.default_goal_definition or {}),
                "source": "template",
                "focus_areas": [m["factor"] for m in matches],
            }
        )
    return sorted(result, key=lambda row: (-row["match_score"], row["name"]))


def recommend(
    db: Session,
    school_id: UUID,
    signals: list[dict],
    features: dict | None = None,
) -> list[dict]:
    """Generate plans from composable action blocks.

    Templates remain an explicit catalogue for manual plans, but they no longer
    drive automatic recommendations: action blocks are the single generator.
    """
    return recommend_dynamic(signals, features or {})[:MAX_RECOMMENDATIONS]
