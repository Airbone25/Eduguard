from sqlalchemy import select

from app.models import InterventionTemplate
from app.services.explanation_service import explanation_signals
from app.services.recommendation_service import recommend


def test_explanations_are_deterministic_and_grounded():
    features = {
        "attendance_change_4wk": -12,
        "score_change_4wk": -15,
        "late_submission_streak": 3,
        "participation_rate": 20,
    }
    signals = explanation_signals(features)
    assert signals == explanation_signals(dict(reversed(list(features.items()))))
    assert len(signals) == 4
    assert any("12.0 points" in signal["message"] for signal in signals)
    assert explanation_signals({}) == []
    absolute = explanation_signals(
        {"attendance_percent": 68, "avg_score": 54, "study_hours_weekly": 3.5}
    )
    assert {signal["code"] for signal in absolute} == {
        "low_attendance",
        "low_assessment_average",
        "low_study_hours",
    }


def test_recommendation_ranking_and_school_override(client, db, demo, school_b, auth_headers):
    attendance = [{"factor": "attendance", "severity": 1, "message": "Measured attendance decline"}]
    scores = [{"factor": "avg_score", "severity": 1, "message": "Measured score decline"}]
    first = recommend(db, demo.id, attendance, {"attendance_percent": 72.0})[0]
    assert first["source"] == "dynamic_rules"
    assert "attendance" in first["name"].lower() or "personalized" in first["name"].lower()
    assert first["match_score"] >= 0.15
    assert first["breakdown"][0]["factor"] == "attendance"
    assert any("72" in step or "attendance" in step.lower() for step in first["steps"])
    assert first["default_goal_definition"].get("attendance_target") is not None

    score_first = recommend(db, demo.id, scores, {"avg_score": 55.0})[0]
    assert score_first["source"] == "dynamic_rules"
    assert "academic" in score_first["name"].lower() or "score" in " ".join(score_first["focus_areas"])
    assert any("55" in step or "70" in step or "assessment" in step.lower() for step in score_first["steps"])

    combined = recommend(
        db,
        demo.id,
        attendance + scores,
        {"attendance_percent": 68.0, "avg_score": 54.0},
    )[0]
    assert combined["source"] == "dynamic_rules"
    assert set(combined["focus_areas"]) >= {"attendance", "avg_score"}
    assert len(combined["steps"]) >= 3

    assert (
        recommend(
            db,
            demo.id,
            [{"factor": "attendance", "severity": 0.1, "message": "Small decline"}],
            {"attendance_percent": 88.0},
        )
        == []
    )
    headers = auth_headers()
    # Template admin still works as fallback catalog.
    default = db.scalar(select(InterventionTemplate).where(InterventionTemplate.school_id.is_(None)))
    assert default is not None
    assert (
        client.patch(
            f"/api/v1/admin/intervention-templates/{default.id}",
            headers=headers,
            json={"description": "Updated description"},
        ).status_code
        == 404
    )
    created = client.post(
        "/api/v1/admin/intervention-templates",
        headers=headers,
        json={
            "name": "Custom attendance plan",
            "description": "School template",
            "tags": {"attendance": 1},
            "steps": ["Step 1"],
            "success_metric": "Improve attendance",
            "default_goal_definition": {"attendance_target": 90},
            "is_active": True,
        },
    )
    assert created.status_code == 201
    assert (
        client.patch(
            f"/api/v1/admin/intervention-templates/{created.json()['id']}",
            headers=auth_headers("admin", "school-b"),
            json={"is_active": False},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/admin/intervention-templates", headers=auth_headers("teacher")
        ).status_code
        == 403
    )
