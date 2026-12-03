from __future__ import annotations

from dataclasses import dataclass

MIN_SCORE = 0.15
MAX_PLANS = 3


@dataclass(frozen=True)
class Block:
    factor: str
    title: str
    description: str
    weight: float
    step_templates: tuple[str, ...]
    success_template: str
    goal_templates: dict[str, float]
    action_type: str = "custom"
    owner: str = "teacher"
    metric_key: str | None = None
    due_offsets: tuple[int, ...] = (0, 3, 14)


BLOCKS: dict[str, Block] = {
    "attendance": Block(
        "attendance",
        "Attendance recovery",
        "Rebuild class presence with predictable check-ins and short-term attendance targets.",
        1.0,
        (
            "Start a {cadence} attendance check-in; review attendance at each touchpoint.",
            "Contact the student the same day a class is missed and record the reason.",
            "Set a 2-week attendance target of {attendance_target:.0f}% "
            "(current {attendance:.0f}%) and review progress weekly.",
        ),
        "Attendance reaches at least {attendance_target:.0f}% of classes held "
        "over the next 4 weeks.",
        {"attendance_target": 90.0},
        action_type="check_in",
        metric_key="attendance_target",
        due_offsets=(0, 1, 14),
    ),
    "avg_score": Block(
        "avg_score",
        "Academic support",
        "Target the specific score gap with guided practice and short feedback loops.",
        1.0,
        (
            "Hold a {cadence} review of recent assessments; focus on the weakest topics first.",
            "Assign one targeted practice task before each check-in and review mistakes together.",
            "Set a 4-week assessment target of {score_target:.0f}% "
            "(current {score:.0f}%) and track each assessment.",
        ),
        "Assessment average improves to at least {score_target:.0f}% within 4 weeks.",
        {"assessment_avg_score_target": 70.0},
        action_type="review",
        metric_key="assessment_avg_score_target",
        due_offsets=(0, 3, 14),
    ),
    "late_submissions": Block(
        "late_submissions",
        "Assignment routine",
        "Reduce late work by making deadlines visible and checking progress before due dates.",
        0.9,
        (
            "Create a shared assignment tracker for the next 2 weeks with "
            "due dates and checkpoints.",
            "Check progress 48 hours before each deadline and confirm the "
            "next submission step.",
            "Aim for no late submissions for 2 consecutive weeks "
            "(currently {late} late submission(s) in the latest week).",
        ),
        "All assignments are submitted on time for 2 consecutive weeks.",
        {},
        action_type="practice",
        due_offsets=(0, 2, 14),
    ),
    "study_hours": Block(
        "study_hours",
        "Study routine",
        "Build a realistic weekly study routine and verify it with small, measurable goals.",
        0.7,
        (
            "Plan {study_target:.0f} weekly study hours in fixed slots "
            "(current {study_hours:.1f}h).",
            "Use a short checklist per session and review completion at each {cadence} check-in.",
            "Adjust the plan after 2 weeks if study hours or scores do not improve.",
        ),
        "Weekly study hours reach at least {study_target:.0f} and assessment "
        "scores trend upward over 4 weeks.",
        {},
        action_type="practice",
        due_offsets=(0, 3, 14),
    ),
    "participation": Block(
        "participation",
        "Class participation",
        "Increase low-stakes participation so the student gets feedback "
        "during class, not only after assessments.",
        0.7,
        (
            "Set one small participation goal per class (answer, ask, or share one step).",
            "Use a {cadence} check-in to review participation opportunities and barriers.",
            "Track participation rate toward 60%+ (current {participation:.0f}%).",
        ),
        "Participation reaches at least 60% of recorded opportunities within 4 weeks.",
        {},
        action_type="practice",
        due_offsets=(0, 2, 14),
    ),
    "lms": Block(
        "lms",
        "Learning platform re-engagement",
        "Restore regular LMS activity so missed resources and announcements do not accumulate.",
        0.6,
        (
            "Schedule 3 short LMS sessions per week and log in during the first session together.",
            "Check announcements, missing resources, and upcoming tasks at each session.",
            "Reduce days since last login below 3 days and maintain it for "
            "2 weeks (current {days_since_login:.0f} days).",
        ),
        "LMS login recency stays below 3 days for 2 consecutive weeks.",
        {},
        action_type="reminder",
        due_offsets=(0, 2, 7),
    ),
}


def _num(features: dict, key: str) -> float | None:
    value = features.get(key)
    return float(value) if isinstance(value, (int, float)) else None


def _context(features: dict) -> dict:
    attendance = _num(features, "attendance_percent")
    score = _num(features, "avg_score")
    late = _num(features, "late_submissions")
    study = _num(features, "study_hours_weekly")
    participation = _num(features, "participation_rate")
    days_since_login = _num(features, "days_since_last_login")
    attendance_target = min(95.0, max(75.0, (attendance or 75.0) + 10.0))
    score_target = min(85.0, max(60.0, (score or 55.0) + 10.0))
    study_target = 6.0 if (study or 0.0) < 6.0 else min(10.0, (study or 6.0) + 1.0)
    cadence = (
        "twice-weekly"
        if (attendance is not None and attendance < 75)
        or (score is not None and score < 50)
        else "weekly"
    )
    return {
        "attendance": attendance if attendance is not None else 0.0,
        "score": score if score is not None else 0.0,
        "late": int(late) if late is not None else 0,
        "study_hours": study if study is not None else 0.0,
        "participation": participation if participation is not None else 0.0,
        "days_since_login": days_since_login if days_since_login else 0.0,
        "attendance_target": attendance_target,
        "score_target": score_target,
        "study_target": study_target,
        "cadence": cadence,
    }


def _personalize(template: str, ctx: dict) -> str:
    try:
        return template.format(**ctx)
    except Exception:
        return template


def _actions_for(blocks: list[Block], ctx: dict) -> list[dict]:
    """Turn selected action blocks into concrete, trackable actions."""
    actions: list[dict] = []
    for block in blocks:
        for index, step_tpl in enumerate(block.step_templates):
            cadence = (
                ctx["cadence"]
                if block.action_type in ("check_in", "review", "reminder")
                else None
            )
            actions.append(
                {
                    "title": _personalize(step_tpl, ctx),
                    "type": block.action_type,
                    "owner": block.owner,
                    "cadence": cadence,
                    "metric_key": block.metric_key,
                    "offset_days": block.due_offsets[min(index, len(block.due_offsets) - 1)],
                    "block": block.factor,
                }
            )
            if len(actions) >= 6:
                return actions
    return actions


def _selected_blocks(signals: list[dict]) -> list[tuple[Block, dict, float]]:
    strongest: dict[str, dict] = {}
    for signal in signals:
        factor = signal.get("factor")
        if factor not in BLOCKS:
            continue
        current = strongest.get(factor)
        if current is None or signal.get("severity", 0) > current.get("severity", 0):
            strongest[factor] = signal
    selected = []
    for factor, signal in strongest.items():
        block = BLOCKS[factor]
        severity = float(signal.get("severity", 0) or 0)
        score = severity * block.weight
        if score >= MIN_SCORE:
            selected.append((block, signal, score))
    return sorted(selected, key=lambda item: (-item[2], item[0].factor))


def _plan_name(factors: list[str]) -> str:
    labels = {
        "attendance": "attendance",
        "avg_score": "academic recovery",
        "late_submissions": "assignment routine",
        "study_hours": "study routine",
        "participation": "participation",
        "lms": "LMS re-engagement",
    }
    picked = [labels[f] for f in factors[:3] if f in labels]
    if not picked:
        return "Personalized support plan"
    if len(picked) == 1:
        return f"Personalized {picked[0]} plan"
    return f"Personalized {' + '.join(picked)} plan"


def recommend_dynamic(signals: list[dict], features: dict | None = None) -> list[dict]:
    features = features or {}
    selected = _selected_blocks(signals)
    if not selected:
        return []

    ctx = _context(features)
    primary = selected[:3]
    factors = [block.factor for block, _, _ in primary]
    actions = _actions_for([block for block, _, _ in primary], ctx)
    steps = [action["title"] for action in actions]

    goals: dict[str, float] = {}
    for block, _, _ in primary:
        for key, default in block.goal_templates.items():
            if key == "attendance_target":
                goals[key] = ctx["attendance_target"]
            elif key == "assessment_avg_score_target":
                goals[key] = ctx["score_target"]
            else:
                goals.setdefault(key, default)

    breakdown = []
    for block, signal, score in primary:
        breakdown.append(
            {
                "factor": block.factor,
                "signal": signal.get("code", block.factor),
                "severity": round(float(signal.get("severity", 0) or 0), 6),
                "weight": block.weight,
                "contribution": round(score, 6),
                "message": signal.get("message", ""),
            }
        )

    total = sum(score for _, _, score in primary)
    reason = max(primary, key=lambda item: item[2])[1].get(
        "message", "Measured signals indicate support is needed."
    )
    top = primary[0][0]
    plan = {
        "template_id": None,
        "name": _plan_name(factors),
        "description": "Built from measured student signals by combining targeted action blocks.",
        "match_score": round(min(1.0, total), 6),
        "reason": reason,
        "breakdown": breakdown,
        "steps": steps[:6],
        "actions": actions,
        "success_metric": _personalize(top.success_template, ctx),
        "default_goal_definition": goals,
        "source": "dynamic_rules",
        "focus_areas": factors,
    }

    plans = [plan]
    # Add focused single-block alternatives when multiple issues exist.
    for block, signal, score in selected[1:MAX_PLANS]:
        ctx_local = ctx
        alt_goals = {}
        for key, default in block.goal_templates.items():
            if key == "attendance_target":
                alt_goals[key] = ctx_local["attendance_target"]
            elif key == "assessment_avg_score_target":
                alt_goals[key] = ctx_local["score_target"]
            else:
                alt_goals[key] = default
        plans.append(
            {
                "template_id": None,
                "name": f"Focused {block.title.lower()} plan",
                "description": block.description,
                "match_score": round(min(1.0, score), 6),
                "reason": signal.get("message", ""),
                "breakdown": [
                    {
                        "factor": block.factor,
                        "signal": signal.get("code", block.factor),
                        "severity": round(float(signal.get("severity", 0) or 0), 6),
                        "weight": block.weight,
                        "contribution": round(score, 6),
                        "message": signal.get("message", ""),
                    }
                ],
                "steps": [_personalize(s, ctx_local) for s in block.step_templates],
                "actions": _actions_for([block], ctx_local),
                "success_metric": _personalize(block.success_template, ctx_local),
                "default_goal_definition": alt_goals,
                "source": "dynamic_rules",
                "focus_areas": [block.factor],
            }
        )
        if len(plans) >= MAX_PLANS:
            break
    return plans
