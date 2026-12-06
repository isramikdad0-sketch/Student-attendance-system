"""Automated tests for SQLite database operations and Pandas analytics."""

from __future__ import annotations

from pathlib import Path
import pytest

import analytics
import db


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_sams.db"
    db.init_db(db_file)
    return db_file


def test_seed_and_idempotency(temp_db: Path) -> None:
    seeded_first = db.seed_sample_data(temp_db)
    seeded_second = db.seed_sample_data(temp_db)

    assert seeded_first is True
    assert seeded_second is False

    students = db.list_students(temp_db)
    subjects = db.list_subjects(temp_db)
    attendance = db.list_attendance(db_path=temp_db)
    marks = db.list_marks(db_path=temp_db)

    assert len(students) == 12
    assert len(subjects) == 5
    assert len(attendance) == 12 * 5 * 18
    assert len(marks) == 12 * 5 * 4


def test_student_and_subject_crud_and_cascade(temp_db: Path) -> None:
    stu_id = db.add_student("CS901", "Test Student", "test@campus.edu", "CS", 2, db_path=temp_db)
    subj_id = db.add_subject("CS101", "Intro CS", "CS", 2, 4, db_path=temp_db)

    db.upsert_attendance_batch(
        subj_id,
        "2026-02-01",
        [{"student_id": stu_id, "status": "Present", "remarks": "On time"}],
        db_path=temp_db,
    )
    db.upsert_mark(
        stu_id,
        subj_id,
        "Midterm",
        "Midterm",
        40.0,
        50.0,
        0.5,
        "2026-02-10",
        db_path=temp_db,
    )

    assert len(db.list_attendance(db_path=temp_db)) == 1
    assert len(db.list_marks(db_path=temp_db)) == 1

    db.update_student(stu_id, "CS901", "Updated Student", None, "CS", 3, db_path=temp_db)
    updated = db.list_students(temp_db)[0]
    assert updated["name"] == "Updated Student"
    assert updated["semester"] == 3

    db.delete_student(stu_id, db_path=temp_db)
    assert db.list_students(temp_db) == []
    assert db.list_attendance(db_path=temp_db) == []
    assert db.list_marks(db_path=temp_db) == []


def test_attendance_and_weighted_marks_analytics(temp_db: Path) -> None:
    s1 = db.add_student("R01", "Alice", None, "CS", 4, db_path=temp_db)
    s2 = db.add_student("R02", "Bob", None, "CS", 4, db_path=temp_db)
    subj = db.add_subject("CS401", "DBMS", "CS", 4, 4, db_path=temp_db)

    # Alice: Present + Late = 1.5 / 2 = 75.0%
    # Bob: Absent + Absent = 0 / 2 = 0.0%
    db.upsert_attendance_batch(
        subj,
        "2026-03-01",
        [
            {"student_id": s1, "status": "Present"},
            {"student_id": s2, "status": "Absent"},
        ],
        db_path=temp_db,
    )
    db.upsert_attendance_batch(
        subj,
        "2026-03-02",
        [
            {"student_id": s1, "status": "Late"},
            {"student_id": s2, "status": "Absent"},
        ],
        db_path=temp_db,
    )

    # Alice: 18/20 (90%, w=0.2) + 80/100 (80%, w=0.8) -> 0.2*90 + 0.8*80 = 82.0% -> B+ (3.5)
    # Bob: 8/20 (40%, w=0.2) + 40/100 (40%, w=0.8) -> 40.0% -> F (0.0)
    db.upsert_marks_batch(
        subj,
        "Quiz 1",
        "Internal",
        20.0,
        0.2,
        "2026-03-05",
        [
            {"student_id": s1, "marks_obtained": 18.0},
            {"student_id": s2, "marks_obtained": 8.0},
        ],
        db_path=temp_db,
    )
    db.upsert_marks_batch(
        subj,
        "Final",
        "Final",
        100.0,
        0.8,
        "2026-03-15",
        [
            {"student_id": s1, "marks_obtained": 80.0},
            {"student_id": s2, "marks_obtained": 40.0},
        ],
        db_path=temp_db,
    )

    dfs = analytics.load_dataframes(temp_db)
    overview = analytics.compute_student_overview(
        dfs["students"], dfs["attendance"], dfs["marks"], attendance_threshold=75.0, marks_threshold=60.0
    )

    alice = overview[overview["roll_number"] == "R01"].iloc[0]
    bob = overview[overview["roll_number"] == "R02"].iloc[0]

    assert alice["attendance_pct"] == 75.0
    assert alice["avg_marks_pct"] == 82.0
    assert alice["overall_grade"] == "B+"
    assert alice["gpa"] == 3.5
    assert alice["risk_status"] == "Watchlist"  # 75.0 is within +5% of 75.0 threshold
    assert alice["rank"] == 1

    assert bob["attendance_pct"] == 0.0
    assert bob["avg_marks_pct"] == 40.0
    assert bob["overall_grade"] == "F"
    assert bob["gpa"] == 0.0
    assert bob["risk_status"] == "At Risk"
    assert bob["rank"] == 2


def test_marks_validation_rejects_out_of_range(temp_db: Path) -> None:
    s1 = db.add_student("R01", "Alice", None, "CS", 4, db_path=temp_db)
    subj = db.add_subject("CS401", "DBMS", "CS", 4, 4, db_path=temp_db)

    with pytest.raises(ValueError):
        db.upsert_mark(s1, subj, "Quiz", "Internal", 25.0, 20.0, 0.2, "2026-03-01", db_path=temp_db)


def test_streamlit_all_pages_render_without_exceptions(
    temp_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("SAMS_DB_PATH", str(temp_db))
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert len(at.exception) == 0

    radio = at.sidebar.radio[0]
    for option in radio.options:
        radio.set_value(option).run()
        assert len(at.exception) == 0, f"Exception on page {option}: {at.exception}"

