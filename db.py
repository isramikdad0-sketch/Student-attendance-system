"""SQLite database layer for the Student Attendance and Performance Management System."""

from __future__ import annotations

import os
import random
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "student_management.db"

ATTENDANCE_STATUSES = ("Present", "Absent", "Late")
ASSESSMENT_TYPES = ("Internal", "Midterm", "Final", "Assignment", "Lab")


def get_db_path() -> Path:
    """Return the configured SQLite database path."""
    env_path = os.environ.get("SAMS_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys enabled and row factory set."""
    resolved_path = Path(db_path) if db_path is not None else get_db_path()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved_path), detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    """Create database tables and indexes if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                roll_number TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 12),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 12),
                credits INTEGER NOT NULL DEFAULT 3 CHECK (credits BETWEEN 1 AND 10)
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                date TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('Present', 'Absent', 'Late')),
                remarks TEXT NOT NULL DEFAULT '',
                UNIQUE (student_id, subject_id, date)
            );

            CREATE TABLE IF NOT EXISTS marks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                assessment_name TEXT NOT NULL,
                assessment_type TEXT NOT NULL CHECK (
                    assessment_type IN ('Internal', 'Midterm', 'Final', 'Assignment', 'Lab')
                ),
                marks_obtained REAL NOT NULL CHECK (marks_obtained >= 0),
                max_marks REAL NOT NULL CHECK (max_marks > 0),
                weightage REAL NOT NULL DEFAULT 1.0 CHECK (weightage > 0),
                recorded_at TEXT NOT NULL,
                CHECK (marks_obtained <= max_marks),
                UNIQUE (student_id, subject_id, assessment_name)
            );

            CREATE INDEX IF NOT EXISTS idx_attendance_student_subject
                ON attendance (student_id, subject_id);
            CREATE INDEX IF NOT EXISTS idx_attendance_date
                ON attendance (date);
            CREATE INDEX IF NOT EXISTS idx_marks_student_subject
                ON marks (student_id, subject_id);
            """
        )


def is_database_empty(db_path: Path | str | None = None) -> bool:
    """Return True when the students and subjects tables contain no rows."""
    with get_connection(db_path) as conn:
        student_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        subject_count = conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
    return student_count == 0 and subject_count == 0


def seed_sample_data(db_path: Path | str | None = None, force: bool = False) -> bool:
    """Populate realistic sample students, subjects, attendance, and marks.

    Returns True if data was seeded, False if skipped because tables already have data.
    """
    init_db(db_path)
    if not force and not is_database_empty(db_path):
        return False

    rng = random.Random(42)

    sample_students = [
        ("CS2024-001", "Aarav Sharma", "aarav.sharma@campus.edu", "Computer Science", 4),
        ("CS2024-002", "Diya Nair", "diya.nair@campus.edu", "Computer Science", 4),
        ("CS2024-003", "Rohan Verma", "rohan.verma@campus.edu", "Computer Science", 4),
        ("CS2024-004", "Meera Iyer", "meera.iyer@campus.edu", "Computer Science", 4),
        ("CS2024-005", "Kabir Khan", "kabir.khan@campus.edu", "Computer Science", 4),
        ("CS2024-006", "Ananya Patel", "ananya.patel@campus.edu", "Computer Science", 4),
        ("DS2024-007", "Vikram Rao", "vikram.rao@campus.edu", "Data Science", 4),
        ("DS2024-008", "Sneha Kulkarni", "sneha.kulkarni@campus.edu", "Data Science", 4),
        ("DS2024-009", "Arjun Menon", "arjun.menon@campus.edu", "Data Science", 4),
        ("DS2024-010", "Zoya Siddiqui", "zoya.siddiqui@campus.edu", "Data Science", 4),
        ("CS2024-011", "Ishaan Gupta", "ishaan.gupta@campus.edu", "Computer Science", 4),
        ("DS2024-012", "Neha Joshi", "neha.joshi@campus.edu", "Data Science", 4),
    ]

    sample_subjects = [
        ("CS401", "Database Management Systems", "Computer Science", 4, 4),
        ("CS402", "Operating Systems", "Computer Science", 4, 4),
        ("CS403", "Design & Analysis of Algorithms", "Computer Science", 4, 4),
        ("DS401", "Statistical Learning", "Data Science", 4, 4),
        ("DS402", "Data Visualization & BI", "Data Science", 4, 3),
    ]

    # Individual student profiles (attendance_tendency, academic_baseline) so charts show meaningful patterns
    student_profiles = {
        "CS2024-001": (0.94, 88),
        "CS2024-002": (0.97, 92),
        "CS2024-003": (0.64, 56),
        "CS2024-004": (0.89, 81),
        "CS2024-005": (0.71, 63),
        "CS2024-006": (0.91, 86),
        "DS2024-007": (0.83, 74),
        "DS2024-008": (0.95, 90),
        "DS2024-009": (0.58, 49),
        "DS2024-010": (0.87, 79),
        "CS2024-011": (0.78, 70),
        "DS2024-012": (0.92, 84),
    }

    assessments = [
        ("Quiz 1", "Internal", 20.0, 0.15, 45),
        ("Assignment 1", "Assignment", 25.0, 0.15, 35),
        ("Midterm Exam", "Midterm", 50.0, 0.30, 22),
        ("Final Exam", "Final", 100.0, 0.40, 5),
    ]

    with get_connection(db_path) as conn:
        if force:
            conn.execute("DELETE FROM marks")
            conn.execute("DELETE FROM attendance")
            conn.execute("DELETE FROM students")
            conn.execute("DELETE FROM subjects")

        conn.executemany(
            "INSERT INTO students (roll_number, name, email, department, semester) VALUES (?, ?, ?, ?, ?)",
            sample_students,
        )
        conn.executemany(
            "INSERT INTO subjects (code, name, department, semester, credits) VALUES (?, ?, ?, ?, ?)",
            sample_subjects,
        )

        student_rows = conn.execute("SELECT id, roll_number FROM students").fetchall()
        subject_rows = conn.execute("SELECT id, code FROM subjects").fetchall()

        today = date.today()
        # Generate 18 instructional days over the last 6 weeks (3 days/week)
        session_dates: list[str] = []
        cursor = today - timedelta(days=42)
        while cursor <= today and len(session_dates) < 18:
            if cursor.weekday() in (0, 2, 4):  # Mon, Wed, Fri
                session_dates.append(cursor.isoformat())
            cursor += timedelta(days=1)

        attendance_records: list[tuple[int, int, str, str, str]] = []
        for stu in student_rows:
            att_prob, _ = student_profiles[stu["roll_number"]]
            for subj in subject_rows:
                for day_str in session_dates:
                    roll = rng.random()
                    if roll < att_prob - 0.06:
                        status = "Present"
                        remarks = ""
                    elif roll < att_prob:
                        status = "Late"
                        remarks = "Arrived 10 mins late"
                    else:
                        status = "Absent"
                        remarks = "Unexcused" if rng.random() > 0.3 else "Medical leave"
                    attendance_records.append((stu["id"], subj["id"], day_str, status, remarks))

        conn.executemany(
            "INSERT INTO attendance (student_id, subject_id, date, status, remarks) VALUES (?, ?, ?, ?, ?)",
            attendance_records,
        )

        mark_records: list[tuple[int, int, str, str, float, float, float, str]] = []
        for stu in student_rows:
            _, base_pct = student_profiles[stu["roll_number"]]
            for idx, subj in enumerate(subject_rows):
                subj_offset = ((idx % 3) - 1) * 3.0
                for a_name, a_type, max_m, weight, days_ago in assessments:
                    pct = max(25.0, min(99.0, base_pct + subj_offset + rng.gauss(0, 6.0)))
                    score = round((pct / 100.0) * max_m, 1)
                    score = min(max_m, max(0.0, score))
                    rec_date = (today - timedelta(days=days_ago)).isoformat()
                    mark_records.append(
                        (stu["id"], subj["id"], a_name, a_type, score, max_m, weight, rec_date)
                    )

        conn.executemany(
            """
            INSERT INTO marks (
                student_id, subject_id, assessment_name, assessment_type,
                marks_obtained, max_marks, weightage, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            mark_records,
        )

    return True


# ---------------------------------------------------------------------------
# Student CRUD
# ---------------------------------------------------------------------------

def list_students(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return all students ordered by roll number."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, roll_number, name, email, department, semester, created_at "
            "FROM students ORDER BY roll_number"
        ).fetchall()
    return [dict(r) for r in rows]


def add_student(
    roll_number: str,
    name: str,
    email: str | None,
    department: str,
    semester: int,
    db_path: Path | str | None = None,
) -> int:
    """Insert a new student and return the created row ID."""
    clean_email = email.strip() if email and email.strip() else None
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO students (roll_number, name, email, department, semester) VALUES (?, ?, ?, ?, ?)",
            (roll_number.strip(), name.strip(), clean_email, department.strip(), int(semester)),
        )
        return int(cur.lastrowid)


def update_student(
    student_id: int,
    roll_number: str,
    name: str,
    email: str | None,
    department: str,
    semester: int,
    db_path: Path | str | None = None,
) -> None:
    """Update an existing student record."""
    clean_email = email.strip() if email and email.strip() else None
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE students
            SET roll_number = ?, name = ?, email = ?, department = ?, semester = ?
            WHERE id = ?
            """,
            (
                roll_number.strip(),
                name.strip(),
                clean_email,
                department.strip(),
                int(semester),
                int(student_id),
            ),
        )


def delete_student(student_id: int, db_path: Path | str | None = None) -> None:
    """Delete a student and cascade delete their attendance and marks."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM students WHERE id = ?", (int(student_id),))


# ---------------------------------------------------------------------------
# Subject CRUD
# ---------------------------------------------------------------------------

def list_subjects(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return all subjects ordered by code."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, code, name, department, semester, credits FROM subjects ORDER BY code"
        ).fetchall()
    return [dict(r) for r in rows]


def add_subject(
    code: str,
    name: str,
    department: str,
    semester: int,
    credits: int,
    db_path: Path | str | None = None,
) -> int:
    """Insert a new subject and return the created row ID."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO subjects (code, name, department, semester, credits) VALUES (?, ?, ?, ?, ?)",
            (code.strip().upper(), name.strip(), department.strip(), int(semester), int(credits)),
        )
        return int(cur.lastrowid)


def update_subject(
    subject_id: int,
    code: str,
    name: str,
    department: str,
    semester: int,
    credits: int,
    db_path: Path | str | None = None,
) -> None:
    """Update an existing subject record."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE subjects
            SET code = ?, name = ?, department = ?, semester = ?, credits = ?
            WHERE id = ?
            """,
            (code.strip().upper(), name.strip(), department.strip(), int(semester), int(credits), int(subject_id)),
        )


def delete_subject(subject_id: int, db_path: Path | str | None = None) -> None:
    """Delete a subject and cascade delete related attendance and marks."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM subjects WHERE id = ?", (int(subject_id),))


# ---------------------------------------------------------------------------
# Attendance CRUD
# ---------------------------------------------------------------------------

def upsert_attendance_batch(
    subject_id: int,
    attendance_date: str,
    entries: list[dict[str, Any]],
    db_path: Path | str | None = None,
) -> int:
    """Insert or update attendance records for a subject on a given date.

    Each entry dict must contain `student_id`, `status`, and optional `remarks`.
    Returns the number of processed records.
    """
    rows = [
        (
            int(item["student_id"]),
            int(subject_id),
            attendance_date,
            item["status"],
            str(item.get("remarks", "")).strip(),
        )
        for item in entries
    ]
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO attendance (student_id, subject_id, date, status, remarks)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (student_id, subject_id, date)
            DO UPDATE SET status = excluded.status, remarks = excluded.remarks
            """,
            rows,
        )
    return len(rows)


def list_attendance(
    subject_id: int | None = None,
    student_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Query joined attendance records with optional filters."""
    clauses: list[str] = []
    params: list[Any] = []

    if subject_id is not None:
        clauses.append("a.subject_id = ?")
        params.append(int(subject_id))
    if student_id is not None:
        clauses.append("a.student_id = ?")
        params.append(int(student_id))
    if start_date is not None:
        clauses.append("a.date >= ?")
        params.append(start_date)
    if end_date is not None:
        clauses.append("a.date <= ?")
        params.append(end_date)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT
            a.id,
            a.student_id,
            s.roll_number,
            s.name AS student_name,
            s.department,
            a.subject_id,
            sub.code AS subject_code,
            sub.name AS subject_name,
            a.date,
            a.status,
            a.remarks
        FROM attendance a
        JOIN students s ON s.id = a.student_id
        JOIN subjects sub ON sub.id = a.subject_id
        {where_sql}
        ORDER BY a.date DESC, sub.code ASC, s.roll_number ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def delete_attendance(attendance_id: int, db_path: Path | str | None = None) -> None:
    """Delete a single attendance record by ID."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM attendance WHERE id = ?", (int(attendance_id),))


# ---------------------------------------------------------------------------
# Marks CRUD
# ---------------------------------------------------------------------------

def upsert_mark(
    student_id: int,
    subject_id: int,
    assessment_name: str,
    assessment_type: str,
    marks_obtained: float,
    max_marks: float,
    weightage: float,
    recorded_at: str,
    db_path: Path | str | None = None,
) -> None:
    """Insert or update a student's assessment mark for a subject."""
    if marks_obtained < 0 or max_marks <= 0 or marks_obtained > max_marks:
        raise ValueError("Marks obtained must be between 0 and max_marks (with max_marks > 0).")
    if weightage <= 0:
        raise ValueError("Weightage must be positive.")

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO marks (
                student_id, subject_id, assessment_name, assessment_type,
                marks_obtained, max_marks, weightage, recorded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (student_id, subject_id, assessment_name)
            DO UPDATE SET
                assessment_type = excluded.assessment_type,
                marks_obtained = excluded.marks_obtained,
                max_marks = excluded.max_marks,
                weightage = excluded.weightage,
                recorded_at = excluded.recorded_at
            """,
            (
                int(student_id),
                int(subject_id),
                assessment_name.strip(),
                assessment_type,
                float(marks_obtained),
                float(max_marks),
                float(weightage),
                recorded_at,
            ),
        )


def upsert_marks_batch(
    subject_id: int,
    assessment_name: str,
    assessment_type: str,
    max_marks: float,
    weightage: float,
    recorded_at: str,
    entries: list[dict[str, Any]],
    db_path: Path | str | None = None,
) -> int:
    """Bulk insert or update assessment marks for multiple students in one subject."""
    if max_marks <= 0 or weightage <= 0:
        raise ValueError("max_marks and weightage must be positive.")

    rows = []
    for item in entries:
        obtained = float(item["marks_obtained"])
        if obtained < 0 or obtained > max_marks:
            raise ValueError(
                f"Invalid score {obtained} for student_id={item['student_id']} (max {max_marks})."
            )
        rows.append(
            (
                int(item["student_id"]),
                int(subject_id),
                assessment_name.strip(),
                assessment_type,
                obtained,
                float(max_marks),
                float(weightage),
                recorded_at,
            )
        )

    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO marks (
                student_id, subject_id, assessment_name, assessment_type,
                marks_obtained, max_marks, weightage, recorded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (student_id, subject_id, assessment_name)
            DO UPDATE SET
                assessment_type = excluded.assessment_type,
                marks_obtained = excluded.marks_obtained,
                max_marks = excluded.max_marks,
                weightage = excluded.weightage,
                recorded_at = excluded.recorded_at
            """,
            rows,
        )
    return len(rows)


def list_marks(
    subject_id: int | None = None,
    student_id: int | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Query joined marks records with optional filters."""
    clauses: list[str] = []
    params: list[Any] = []

    if subject_id is not None:
        clauses.append("m.subject_id = ?")
        params.append(int(subject_id))
    if student_id is not None:
        clauses.append("m.student_id = ?")
        params.append(int(student_id))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT
            m.id,
            m.student_id,
            s.roll_number,
            s.name AS student_name,
            s.department,
            m.subject_id,
            sub.code AS subject_code,
            sub.name AS subject_name,
            sub.credits,
            m.assessment_name,
            m.assessment_type,
            m.marks_obtained,
            m.max_marks,
            m.weightage,
            m.recorded_at
        FROM marks m
        JOIN students s ON s.id = m.student_id
        JOIN subjects sub ON sub.id = m.subject_id
        {where_sql}
        ORDER BY m.recorded_at DESC, sub.code ASC, s.roll_number ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def delete_mark(mark_id: int, db_path: Path | str | None = None) -> None:
    """Delete a single mark entry by ID."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM marks WHERE id = ?", (int(mark_id),))
