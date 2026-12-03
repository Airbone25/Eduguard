import argparse
import csv
import random
import warnings
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import text

from app.core.config import get_settings
from app.core.enums import InterventionStatus, InterventionUpdateKind, Role
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal
from app.ml.model_loader import load_model
from app.models import (
    Classroom,
    CourseOffering,
    CourseTeacher,
    Enrollment,
    Intervention,
    InterventionTemplate,
    InterventionUpdate,
    RiskPrediction,
    School,
    StudentProfile,
    Subject,
    TeacherProfile,
    User,
    WeeklyRecord,
)
from app.services.prediction_service import predict_class

warnings.filterwarnings("ignore", message="Skipping features without any observed values")

SCHOOL_NAME = "Spring Days School"
SCHOOL_SLUG = "spring-days"
ADMIN_EMAIL = "admin@springdays.edu"
ADMIN_PASSWORD = "admin123"
TEACHER_PASSWORD = "teacher123"
STUDENT_PASSWORD = "student123"
ACADEMIC_YEAR = "2026"
SEED = 20261118
CSV_ID_FIELDS = [
    "roll_number",
    "student_name",
    "subject_code",
    "week_start",
]
CSV_FIELDS = CSV_ID_FIELDS + [
    "classes_held",
    "classes_attended",
    "study_hours_weekly",
    "assessment_avg_score",
    "assessment_count",
    "assignment_count",
    "assignments_completed",
    "late_submissions",
    "last_minute_submissions",
    "assignment_avg_score",
    "quiz_count",
    "quiz_attempt_count",
    "quiz_avg_score",
    "lms_login_count",
    "lms_active_days",
    "avg_lms_session_min",
    "total_lms_time_min",
    "days_since_last_login",
    "participation_count",
    "participation_opportunities",
    "student_confidence_score",
]
CLASS_CONFIG = [
    {
        "name": "Grade 10-A",
        "grade": "10",
        "teacher_email": "teacher1@springdays.edu",
        "teacher_name": ("Maya", "Sharma"),
        "subject": ("MATH", "Mathematics"),
    },
    {
        "name": "Grade 10-B",
        "grade": "10",
        "teacher_email": "teacher2@springdays.edu",
        "teacher_name": ("Arjun", "Mehta"),
        "subject": ("PHY", "Physics"),
    },
    {
        "name": "Grade 10-C",
        "grade": "10",
        "teacher_email": "teacher3@springdays.edu",
        "teacher_name": ("Neha", "Verma"),
        "subject": ("CHEM", "Chemistry"),
    },
]
FIRST_NAMES = [
    "Vivan", "Arshia", "Aanya", "Rohan", "Priya", "Kabir", "Diya", "Aditya",
    "Meera", "Ishaan", "Sana", "Rehan", "Ananya", "Dev", "Riya", "Aarav",
    "Nisha", "Kunal", "Tara", "Siddharth", "Isha", "Veer", "Kavya", "Arjun",
    "Neha", "Zoya", "Agastya", "Sneha", "Ravi", "Simran", "Aditi", "Manav",
    "Naina", "Shaurya", "Kirti", "Raghav", "Pooja", "Ayaan", "Rhea", "Samar",
    "Sia", "Yash", "Nandini", "Vihaan", "Shruti", "Dhruv", "Avni", "Reyansh",
    "Mira", "Ranveer", "Sakshi", "Karthik", "Anvi", "Gautam", "Tanya", "Aryan",
    "Ila", "Daksh", "Suhana", "Aarush",
]
LAST_NAMES = [
    "Gupta", "Verma", "Sharma", "Mehta", "Iyer", "Rao", "Nair", "Kapoor",
    "Malhotra", "Chopra", "Patel", "Shah", "Desai", "Reddy", "Menon", "Joshi",
    "Kulkarni", "Ghosh", "Banerjee", "Sengupta", "Mishra", "Tiwari", "Yadav",
    "Singh", "Kumar", "Pandey", "Bansal", "Aggarwal", "Mittal", "Tandon",
    "Bhatt", "Parikh", "Trivedi", "Raval", "Bhatia", "Chadha", "Kohli", "Bedi",
    "Arora", "Sood", "Thakur", "Rana", "Chauhan", "Bisht", "Rawat", "Shekhawat",
    "Jha", "Sinha", "Roy", "Bose", "Chatterjee", "Mukherjee", "Dutta", "Sarkar",
    "Kar", "Das", "Behera", "Swain", "Patnaik", "Mohanty",
]
TEMPLATE_DEFAULTS = {
    "Morning attendance check-in": (
        {"attendance": 1.0},
        [
            "Greet the student at the door and record attendance.",
            "Follow up on the same day when a class is missed.",
            "Review the four-week attendance total with the student.",
        ],
        "Attendance reaches at least 90% of classes held within four weeks.",
        {"attendance_target": 90},
    ),
    "One-on-one subject review": (
        {"avg_score": 1.0},
        [
            "Review the three most recent assessments with the student.",
            "Identify two topics with the largest score drops.",
            "Agree on one practice task before the next check-in.",
        ],
        "Assessment average improves by at least 10 points within four weeks.",
        {"assessment_avg_score_target": 70},
    ),
    "Peer tutoring": (
        {"avg_score": 0.8, "participation": 0.4},
        [
            "Pair the student with a peer who has a strong record in the subject.",
            "Schedule two supervised tutoring sessions per week.",
            "Record attendance and a short practice result after each session.",
        ],
        "Assessment average improves by at least 8 points and participation reaches 60%.",
        {"assessment_avg_score_target": 70, "attendance_target": 90},
    ),
    "Assignment planner": (
        {"late_submissions": 1.0},
        [
            "List every assignment due in the next two weeks.",
            "Set a submission date for each item with the student.",
            "Check the planner against completed work every Friday.",
        ],
        "All assignments are submitted on time for two consecutive weeks.",
        {},
    ),
    "Study group": (
        {"participation": 0.8, "avg_score": 0.5},
        [
            "Place the student in a small group for the target subject.",
            "Set an agenda and a practice task for each meeting.",
            "Record participation and assessment changes after four weeks.",
        ],
        "Participation reaches at least 60% of opportunities within four weeks.",
        {"attendance_target": 90},
    ),
    "Deadline reminder plan": (
        {"late_submissions": 0.8, "lms": 0.5},
        [
            "Send a reminder two days before each deadline.",
            "Confirm that the student has acknowledged the reminder.",
            "Escalate a missed reminder to the form tutor the same day.",
        ],
        "Late submissions fall to zero for two consecutive weeks.",
        {},
    ),
    "Study timetable review": (
        {"study_hours": 1.0, "avg_score": 0.4},
        [
            "Review the student's current weekly study timetable.",
            "Reserve two additional supervised study blocks per week.",
            "Compare logged study hours and scores after four weeks.",
        ],
        "Weekly study hours reach at least 6 and scores improve by 5 points.",
        {},
    ),
}


def clamp(value, low, high):
    return max(low, min(high, value))


def student_name(index):
    first = FIRST_NAMES[index % len(FIRST_NAMES)]
    last = LAST_NAMES[(index * 7 + index // len(FIRST_NAMES)) % len(LAST_NAMES)]
    return first, last


def seed_templates(db):
    templates = []
    for name, (tags, steps, success_metric, goals) in TEMPLATE_DEFAULTS.items():
        templates.append(
            InterventionTemplate(
                id=uuid5(NAMESPACE_URL, "eduguard:template:" + name),
                name=name,
                description=f"Optional teacher-selected support action: {name}",
                tags=tags,
                default_duration_days=14,
                is_active=True,
                steps=steps,
                success_metric=success_metric,
                default_goal_definition=goals,
            )
        )
    db.add_all(templates)


def seed_interventions(db, course_ids, school_id, assessment_date):
    teacher_ids = {
        email: db.query(User).filter(User.email == email).one().id
        for _, email in course_ids
    }
    created = 0
    for course_id, email in course_ids:
        candidates = [
            prediction
            for prediction in db.query(RiskPrediction)
            .filter(
                RiskPrediction.school_id == school_id,
                RiskPrediction.course_offering_id == UUID(course_id),
            )
            .all()
            if prediction.recommendations
        ]
        candidates.sort(
            key=lambda prediction: (
                prediction.recommendations[0].get("match_score", 0),
                float(prediction.risk_probability),
            ),
            reverse=True,
        )
        for prediction in candidates[:2]:
            recommendation = prediction.recommendations[0]
            intervention = Intervention(
                school_id=school_id,
                student_id=prediction.student_id,
                course_offering_id=prediction.course_offering_id,
                template_id=UUID(recommendation["template_id"])
                if recommendation.get("template_id")
                else None,
                prediction_id=prediction.id,
                title=recommendation["name"],
                frequency="As needed",
                status=InterventionStatus.ACTIVE,
                start_date=assessment_date,
                review_date=assessment_date + timedelta(days=14),
                visibility_to_student=False,
                goal_definition=recommendation.get("default_goal_definition", {}),
                plan_steps=recommendation.get("steps", []),
                success_metric=recommendation.get("success_metric"),
                recommendation_accepted=True,
                created_by=teacher_ids[email],
            )
            db.add(intervention)
            db.flush()
            db.add(
                InterventionUpdate(
                    school_id=school_id,
                    intervention_id=intervention.id,
                    author_user_id=teacher_ids[email],
                    sequence=1,
                    kind=InterventionUpdateKind.CREATED,
                    note=f"Accepted suggested plan: {recommendation['name']}",
                    details={"prediction_id": str(prediction.id)},
                )
            )
            created += 1
    return created


def historical_metrics(rng, risk, week_index):
    classes_held = rng.choice([9, 10, 10, 10])
    attendance = clamp(
        95 - risk * 20 - risk * 0.55 * week_index + rng.gauss(0, 2.2), 55, 100
    )
    classes_attended = min(classes_held, round(classes_held * attendance / 100))
    score = clamp(88 - risk * 30 - risk * 0.9 * week_index + rng.gauss(0, 3), 25, 98)
    assignment_count = 5
    assignments_completed = clamp(
        round(5 - risk * 1.9 + rng.gauss(0, 0.45)), 0, assignment_count
    )
    late_submissions = clamp(
        round(risk * 2.1 + rng.gauss(0, 0.45)), 0, assignments_completed
    )
    participation_opportunities = 10
    participation_count = clamp(
        round(9 - risk * 4.8 + rng.gauss(0, 0.7)), 0, participation_opportunities
    )
    lms_login_count = clamp(round(6 - risk * 3.4 + rng.gauss(0, 0.7)), 0, 8)
    lms_active_days = clamp(round(lms_login_count * 0.8), 0, 7)
    return {
        "classes_held": classes_held,
        "classes_attended": classes_attended,
        "study_hours_weekly": round(clamp(7.5 - risk * 3.2 + rng.gauss(0, 0.8), 0.5, 16), 2),
        "assessment_avg_score": round(score, 2),
        "assessment_count": 2,
        "assignment_count": assignment_count,
        "assignments_completed": assignments_completed,
        "late_submissions": late_submissions,
        "last_minute_submissions": clamp(round(rng.random() * 2), 0, assignment_count),
        "assignment_avg_score": round(clamp(score - rng.uniform(0, 5), 20, 100), 2),
        "quiz_count": 2,
        "quiz_attempt_count": 2,
        "quiz_avg_score": round(clamp(score - rng.uniform(0, 7), 20, 100), 2),
        "lms_login_count": lms_login_count,
        "lms_active_days": lms_active_days,
        "avg_lms_session_min": round(clamp(12 + rng.gauss(0, 4), 2, 90), 2),
        "total_lms_time_min": round(lms_login_count * 12 + rng.uniform(0, 20), 2),
        "days_since_last_login": clamp(round(1 + risk * 5 + rng.gauss(0, 1)), 0, 14),
        "participation_count": participation_count,
        "participation_opportunities": participation_opportunities,
        "student_confidence_score": clamp(round(5 - risk * 2.6 + rng.gauss(0, 0.4)), 1, 5),
    }


def demonstration_metrics(rng, last, student_index):
    values = dict(last)
    if student_index < 10:
        values["classes_attended"] = max(
            0, values["classes_attended"] - rng.choice([2, 3, 4])
        )
        values["assessment_avg_score"] = round(
            clamp(values["assessment_avg_score"] - rng.uniform(10, 18), 20, 100), 2
        )
        values["study_hours_weekly"] = round(
            max(0.5, values["study_hours_weekly"] - rng.uniform(2, 4)), 2
        )
        values["assignments_completed"] = max(1, values["assignments_completed"] - 1)
        values["late_submissions"] = min(
            values["assignments_completed"], values["late_submissions"] + 2
        )
        values["participation_count"] = max(0, values["participation_count"] - rng.choice([3, 4]))
        values["lms_active_days"] = 1
        values["lms_login_count"] = 1
        values["days_since_last_login"] = 8
        values["student_confidence_score"] = 2
    elif student_index < 20:
        values["classes_attended"] = min(values["classes_held"], values["classes_attended"] + 1)
        values["assessment_avg_score"] = round(
            clamp(values["assessment_avg_score"] + rng.uniform(6, 12), 0, 100), 2
        )
        values["study_hours_weekly"] = round(
            min(168, values["study_hours_weekly"] + rng.uniform(1, 3)), 2
        )
        values["late_submissions"] = 0
        values["participation_count"] = min(
            values["participation_opportunities"], values["participation_count"] + 2
        )
        values["lms_active_days"] = 6
        values["days_since_last_login"] = 0
        values["student_confidence_score"] = 5
    else:
        values["assessment_avg_score"] = round(
            clamp(values["assessment_avg_score"] + rng.uniform(-3, 3), 0, 100), 2
        )
        values["study_hours_weekly"] = round(
            max(0.5, values["study_hours_weekly"] + rng.uniform(-0.5, 0.5)), 2
        )
    values["assignment_avg_score"] = round(
        clamp(values["assessment_avg_score"] - rng.uniform(0, 4), 0, 100), 2
    )
    values["quiz_avg_score"] = round(
        clamp(values["assessment_avg_score"] - rng.uniform(0, 6), 0, 100), 2
    )
    return values


def write_demo_csv(path, roll_numbers, names, subject_code, week_start, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for roll_number, name, metrics in zip(roll_numbers, names, rows, strict=True):
            writer.writerow(
                {
                    "roll_number": roll_number,
                    "student_name": name,
                    "subject_code": subject_code,
                    "week_start": week_start.isoformat(),
                    **{field: metrics[field] for field in CSV_FIELDS[len(CSV_ID_FIELDS) :]},
                }
            )


def reset_tables(db):
    table_names = ", ".join(f"public.{table.name}" for table in Base.metadata.sorted_tables)
    db.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))


def seed_school():
    settings = get_settings()
    today = datetime.now(UTC).date()
    current_monday = today - timedelta(days=today.weekday())
    history_start = current_monday - timedelta(weeks=8)
    rng = random.Random(SEED)
    roll_numbers = [f"S{index:03d}" for index in range(1, 121)]
    demo_rolls = roll_numbers[:40]
    demo_names = []
    demo_last_metrics = []

    with SessionLocal.begin() as db:
        reset_tables(db)
        school = School(name=SCHOOL_NAME, slug=SCHOOL_SLUG, domain="springdays.edu")
        db.add(school)
        db.flush()
        seed_templates(db)

        admin = User(
            school_id=school.id,
            email=ADMIN_EMAIL,
            role=Role.SCHOOL_ADMIN,
            first_name="Spring",
            last_name="Admin",
            password_hash=hash_password(ADMIN_PASSWORD),
        )
        db.add(admin)
        db.flush()

        teacher_password = hash_password(TEACHER_PASSWORD)
        student_password = hash_password(STUDENT_PASSWORD)
        course_ids = []
        roll_index = 0

        for class_number, config in enumerate(CLASS_CONFIG):
            first_name, last_name = config["teacher_name"]
            teacher_user = User(
                school_id=school.id,
                email=config["teacher_email"],
                role=Role.TEACHER,
                first_name=first_name,
                last_name=last_name,
                password_hash=teacher_password,
            )
            db.add(teacher_user)
            db.flush()
            teacher = TeacherProfile(
                school_id=school.id,
                user_id=teacher_user.id,
                employee_code=f"SPD-T{class_number + 1:03d}",
            )
            classroom = Classroom(
                school_id=school.id,
                name=config["name"],
                grade_label=config["grade"],
                academic_year=ACADEMIC_YEAR,
            )
            subject_code, subject_name = config["subject"]
            subject = Subject(school_id=school.id, code=subject_code, name=subject_name)
            db.add_all([teacher, classroom, subject])
            db.flush()
            course = CourseOffering(
                school_id=school.id,
                classroom_id=classroom.id,
                subject_id=subject.id,
                academic_year=ACADEMIC_YEAR,
            )
            db.add(course)
            db.flush()
            db.add(
                CourseTeacher(
                    school_id=school.id,
                    course_offering_id=course.id,
                    teacher_id=teacher.id,
                    is_primary=True,
                )
            )
            course_ids.append((str(course.id), config["teacher_email"]))

            for _ in range(40):
                roll_number = roll_numbers[roll_index]
                roll_index += 1
                student_email = f"student{roll_index:03d}@springdays.edu"
                first_name, last_name = student_name(roll_index - 1)
                student_user = User(
                    school_id=school.id,
                    email=student_email,
                    role=Role.STUDENT,
                    first_name=first_name,
                    last_name=last_name,
                    password_hash=student_password,
                )
                db.add(student_user)
                db.flush()
                student = StudentProfile(
                    school_id=school.id,
                    user_id=student_user.id,
                    roll_number=roll_number,
                    grade_label=config["grade"],
                )
                db.add(student)
                db.flush()
                db.add(
                    Enrollment(
                        school_id=school.id,
                        student_id=student.id,
                        course_offering_id=course.id,
                        enrolled_at=date(today.year, 1, 1),
                    )
                )
                risk = min(0.95, max(0.05, rng.betavariate(2.1, 3.2)))
                weekly = [
                    historical_metrics(rng, risk, week_index)
                    for week_index in range(8)
                ]
                for week_index, metrics in enumerate(weekly):
                    db.add(
                        WeeklyRecord(
                            school_id=school.id,
                            student_id=student.id,
                            course_offering_id=course.id,
                            week_start=history_start + timedelta(weeks=week_index),
                            created_by=teacher_user.id,
                            source="manual",
                            **metrics,
                        )
                    )
                if class_number == 0:
                    demo_names.append(f"{first_name} {last_name}")
                    demo_last_metrics.append(weekly[-1])

        db.flush()

    model = load_model(settings.model_bundle_path, settings.model_metadata_path)
    recommendation_count = 0
    intervention_count = 0
    with SessionLocal() as db:
        for course_id, email in course_ids:
            teacher_user = db.query(User).filter(User.email == email).one()
            predict_class(
                db,
                teacher_user,
                UUID(course_id),
                current_monday - timedelta(weeks=1),
                model,
            )
        recommendation_count = sum(
            1 for prediction in db.query(RiskPrediction).all() if prediction.recommendations
        )
        school_id = db.query(School).filter(School.slug == SCHOOL_SLUG).one().id
        intervention_count = seed_interventions(
            db, course_ids, school_id, current_monday - timedelta(weeks=1)
        )
        db.commit()

    output_path = (
        Path(__file__).resolve().parents[2]
        / "output"
        / "spring-days"
        / "weekly-records-demo.csv"
    )
    demo_rows = [
        demonstration_metrics(random.Random(SEED + index), metrics, index)
        for index, metrics in enumerate(demo_last_metrics)
    ]
    write_demo_csv(
        output_path,
        demo_rolls,
        demo_names,
        CLASS_CONFIG[0]["subject"][0],
        current_monday,
        demo_rows,
    )
    return {
        "school": SCHOOL_NAME,
        "slug": SCHOOL_SLUG,
        "teachers": 3,
        "classes": 3,
        "students": 120,
        "weekly_records": 120 * 8,
        "templates": len(TEMPLATE_DEFAULTS),
        "predictions": 120,
        "predictions_with_recommendations": recommendation_count,
        "interventions": intervention_count,
        "csv": str(output_path),
        "latest_history_week": (current_monday - timedelta(weeks=1)).isoformat(),
        "demo_upload_week": current_monday.isoformat(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true", help="Confirm the destructive reset.")
    args = parser.parse_args()
    settings = get_settings()
    if settings.environment != "development":
        raise SystemExit("Refusing to reset a non-development database.")
    if not args.yes:
        raise SystemExit(
            "This deletes every application table in "
            f"{urlsplit(settings.database_url).hostname}. Re-run with --yes to confirm."
        )
    summary = seed_school()
    for key, value in summary.items():
        print(f"{key}: {value}")
    print(f"admin login: {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
    for index in range(1, 4):
        print(
            f"teacher{index} login: teacher{index}@springdays.edu / {TEACHER_PASSWORD}"
        )
    print(f"student login: student001@springdays.edu / {STUDENT_PASSWORD}")


if __name__ == "__main__":
    main()
