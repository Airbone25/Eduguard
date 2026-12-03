MAX_SIGNALS = 5
ATTENDANCE_FLOOR = 90
SCORE_FLOOR = 60
STUDY_HOURS_FLOOR = 6


def bounded(value: float) -> float:
    return min(1.0, max(0.0, value))


def explanation_signals(features: dict[str, float | None]) -> list[dict]:
    """Measured observations, independent of the final probability; never causal claims."""
    signals = []
    for feature, threshold, factor, label in [
        ("attendance_change_4wk", -8, "attendance", "Attendance"),
        ("score_change_4wk", -10, "avg_score", "Assessment average"),
    ]:
        value = features.get(feature)
        if value is not None and value <= threshold:
            signals.append(
                {
                    "code": feature,
                    "factor": factor,
                    "direction": "down",
                    "severity": min(1.0, abs(value) / 20),
                    "message": f"{label} decreased by {abs(value):.1f} points over four weeks.",
                }
            )
    streak = features.get("late_submission_streak")
    if streak is not None and streak >= 2:
        signals.append(
            {
                "code": "late_submission_streak",
                "factor": "late_submissions",
                "direction": "up",
                "severity": min(1.0, streak / 4),
                "message": (
                    f"Late submissions were recorded in {int(streak)} consecutive observed weeks."
                ),
            }
        )
    participation = features.get("participation_rate")
    if participation is not None and participation < 40:
        signals.append(
            {
                "code": "low_participation",
                "factor": "participation",
                "direction": "low",
                "severity": bounded((40 - participation) / 40),
                "message": (
                    f"Participation was recorded for {participation:.1f}% "
                    "of opportunities this week."
                ),
            }
        )
    days = features.get("days_since_last_login")
    if days is not None and days >= 7:
        signals.append(
            {
                "code": "lms_inactivity",
                "factor": "lms",
                "direction": "up",
                "severity": min(1.0, days / 14),
                "message": f"The recorded time since the last LMS login is {int(days)} days.",
            }
        )
    attendance = features.get("attendance_percent")
    if attendance is not None and attendance < ATTENDANCE_FLOOR:
        signals.append(
            {
                "code": "low_attendance",
                "factor": "attendance",
                "direction": "low",
                "severity": bounded((ATTENDANCE_FLOOR - attendance) / 40),
                "message": f"Attendance is {attendance:.1f}% of classes held.",
            }
        )
    score = features.get("avg_score")
    if score is not None and score < SCORE_FLOOR:
        signals.append(
            {
                "code": "low_assessment_average",
                "factor": "avg_score",
                "direction": "low",
                "severity": bounded((SCORE_FLOOR - score) / SCORE_FLOOR),
                "message": f"Assessment average is {score:.1f} in the most recent observed week.",
            }
        )
    hours = features.get("study_hours_weekly")
    if hours is not None and hours < STUDY_HOURS_FLOOR:
        signals.append(
            {
                "code": "low_study_hours",
                "factor": "study_hours",
                "direction": "low",
                "severity": bounded((STUDY_HOURS_FLOOR - hours) / STUDY_HOURS_FLOOR),
                "message": f"Weekly study hours were recorded as {hours:.1f}.",
            }
        )
    return sorted(signals, key=lambda s: (-s["severity"], s["code"]))[:MAX_SIGNALS]
