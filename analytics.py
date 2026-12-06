"""Pandas analytics, grading, and risk-detection engine for student attendance and performance."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

import db

GRADE_SCALE: list[tuple[float, str, float]] = [
    (90.0, "A+", 4.0),
    (85.0, "A", 3.8),
    (80.0, "B+", 3.5),
    (75.0, "B", 3.2),
    (70.0, "C+", 2.8),
    (60.0, "C", 2.4),
    (50.0, "D", 2.0),
    (0.0, "F", 0.0),
]

STATUS_WEIGHTS = {
    "Present": 1.0,
    "Late": 0.5,
    "Absent": 0.0,
}


def assign_grade(percentage: float | None) -> tuple[str, float]:
    """Map a percentage score (0-100) to a letter grade and 4.0-scale grade points."""
    if percentage is None or pd.isna(percentage):
        return ("N/A", 0.0)
    for cutoff, letter, points in GRADE_SCALE:
        if float(percentage) >= cutoff:
            return (letter, points)
    return ("F", 0.0)


def load_dataframes(db_path: Path | str | None = None) -> dict[str, pd.DataFrame]:
    """Load students, subjects, attendance, and marks tables into Pandas DataFrames."""
    students_df = pd.DataFrame(db.list_students(db_path))
    subjects_df = pd.DataFrame(db.list_subjects(db_path))
    attendance_df = pd.DataFrame(db.list_attendance(db_path=db_path))
    marks_df = pd.DataFrame(db.list_marks(db_path=db_path))

    if students_df.empty:
        students_df = pd.DataFrame(
            columns=["id", "roll_number", "name", "email", "department", "semester", "created_at"]
        )
    if subjects_df.empty:
        subjects_df = pd.DataFrame(
            columns=["id", "code", "name", "department", "semester", "credits"]
        )
    if attendance_df.empty:
        attendance_df = pd.DataFrame(
            columns=[
                "id",
                "student_id",
                "roll_number",
                "student_name",
                "department",
                "subject_id",
                "subject_code",
                "subject_name",
                "date",
                "status",
                "remarks",
            ]
        )
    else:
        attendance_df["date"] = pd.to_datetime(attendance_df["date"])

    if marks_df.empty:
        marks_df = pd.DataFrame(
            columns=[
                "id",
                "student_id",
                "roll_number",
                "student_name",
                "department",
                "subject_id",
                "subject_code",
                "subject_name",
                "credits",
                "assessment_name",
                "assessment_type",
                "marks_obtained",
                "max_marks",
                "weightage",
                "recorded_at",
            ]
        )
    else:
        marks_df["recorded_at"] = pd.to_datetime(marks_df["recorded_at"])

    return {
        "students": students_df,
        "subjects": subjects_df,
        "attendance": attendance_df,
        "marks": marks_df,
    }


def compute_attendance_summary(
    attendance_df: pd.DataFrame, group_cols: list[str]
) -> pd.DataFrame:
    """Aggregate attendance counts and effective percentage grouped by `group_cols`."""
    expected_cols = group_cols + [
        "total_classes",
        "present_count",
        "late_count",
        "absent_count",
        "effective_attended",
        "attendance_pct",
    ]
    if attendance_df.empty:
        return pd.DataFrame(columns=expected_cols)

    df = attendance_df.copy()
    df["is_present"] = (df["status"] == "Present").astype(int)
    df["is_late"] = (df["status"] == "Late").astype(int)
    df["is_absent"] = (df["status"] == "Absent").astype(int)
    df["credit"] = df["status"].map(STATUS_WEIGHTS).fillna(0.0)

    grouped = (
        df.groupby(group_cols, as_index=False)
        .agg(
            total_classes=("status", "count"),
            present_count=("is_present", "sum"),
            late_count=("is_late", "sum"),
            absent_count=("is_absent", "sum"),
            effective_attended=("credit", "sum"),
        )
    )
    grouped["attendance_pct"] = (
        (grouped["effective_attended"] / grouped["total_classes"]) * 100.0
    ).round(1)
    return grouped


def compute_subject_performance(marks_df: pd.DataFrame) -> pd.DataFrame:
    """Compute weighted percentage and grade per (student_id, subject_id)."""
    cols = [
        "student_id",
        "subject_id",
        "assessments_count",
        "raw_obtained",
        "raw_max",
        "marks_pct",
        "letter_grade",
        "grade_points",
        "credits",
    ]
    if marks_df.empty:
        return pd.DataFrame(columns=cols)

    df = marks_df.copy()
    df["pct_component"] = (df["marks_obtained"] / df["max_marks"]) * 100.0
    df["weighted_score"] = df["pct_component"] * df["weightage"]

    agg = (
        df.groupby(["student_id", "subject_id"], as_index=False)
        .agg(
            assessments_count=("assessment_name", "count"),
            raw_obtained=("marks_obtained", "sum"),
            raw_max=("max_marks", "sum"),
            weighted_sum=("weighted_score", "sum"),
            weight_total=("weightage", "sum"),
            credits=("credits", "first"),
        )
    )
    agg["marks_pct"] = (agg["weighted_sum"] / agg["weight_total"]).round(1)
    grades = agg["marks_pct"].apply(assign_grade)
    agg["letter_grade"] = [g[0] for g in grades]
    agg["grade_points"] = [g[1] for g in grades]
    return agg[cols]


def classify_risk(
    attendance_pct: float | None,
    marks_pct: float | None,
    attendance_threshold: float = 75.0,
    marks_threshold: float = 60.0,
) -> str:
    """Categorize student standing as On Track, Watchlist, At Risk, or Insufficient Data."""
    has_att = attendance_pct is not None and not pd.isna(attendance_pct)
    has_marks = marks_pct is not None and not pd.isna(marks_pct)
    if not has_att and not has_marks:
        return "No Data"

    if (has_att and attendance_pct < attendance_threshold) or (
        has_marks and marks_pct < marks_threshold
    ):
        return "At Risk"

    if (has_att and attendance_pct < attendance_threshold + 5.0) or (
        has_marks and marks_pct < marks_threshold + 5.0
    ):
        return "Watchlist"

    return "On Track"


def compute_student_overview(
    students_df: pd.DataFrame,
    attendance_df: pd.DataFrame,
    marks_df: pd.DataFrame,
    attendance_threshold: float = 75.0,
    marks_threshold: float = 60.0,
) -> pd.DataFrame:
    """Build a per-student KPI table combining attendance, GPA, marks, rank, and risk."""
    if students_df.empty:
        return pd.DataFrame(
            columns=[
                "id",
                "roll_number",
                "name",
                "email",
                "department",
                "semester",
                "total_classes",
                "present_count",
                "late_count",
                "absent_count",
                "attendance_pct",
                "subjects_graded",
                "avg_marks_pct",
                "gpa",
                "overall_grade",
                "risk_status",
                "rank",
            ]
        )

    att_summary = compute_attendance_summary(attendance_df, ["student_id"])
    subj_perf = compute_subject_performance(marks_df)

    if not subj_perf.empty:
        subj_perf["credit_points"] = subj_perf["grade_points"] * subj_perf["credits"]
        marks_summary = (
            subj_perf.groupby("student_id", as_index=False)
            .agg(
                subjects_graded=("subject_id", "count"),
                avg_marks_pct=("marks_pct", "mean"),
                total_credit_points=("credit_points", "sum"),
                total_credits=("credits", "sum"),
            )
        )
        marks_summary["avg_marks_pct"] = marks_summary["avg_marks_pct"].round(1)
        marks_summary["gpa"] = (
            marks_summary["total_credit_points"] / marks_summary["total_credits"]
        ).round(2)
    else:
        marks_summary = pd.DataFrame(
            columns=["student_id", "subjects_graded", "avg_marks_pct", "gpa"]
        )

    merged = students_df.merge(
        att_summary, left_on="id", right_on="student_id", how="left"
    ).drop(columns=["student_id"], errors="ignore")

    merged = merged.merge(
        marks_summary[["student_id", "subjects_graded", "avg_marks_pct", "gpa"]],
        left_on="id",
        right_on="student_id",
        how="left",
    ).drop(columns=["student_id"], errors="ignore")

    for int_col in ("total_classes", "present_count", "late_count", "absent_count", "subjects_graded"):
        merged[int_col] = merged[int_col].fillna(0).astype(int)

    merged["overall_grade"] = merged["avg_marks_pct"].apply(lambda x: assign_grade(x)[0])
    merged["risk_status"] = merged.apply(
        lambda r: classify_risk(
            r["attendance_pct"],
            r["avg_marks_pct"],
            attendance_threshold=attendance_threshold,
            marks_threshold=marks_threshold,
        ),
        axis=1,
    )

    # Rank students with available marks (1 = highest avg_marks_pct)
    merged["rank"] = (
        merged["avg_marks_pct"]
        .rank(method="min", ascending=False, na_option="bottom")
        .astype(int)
    )
    return merged.sort_values(["rank", "roll_number"]).reset_index(drop=True)


def compute_subject_overview(
    subjects_df: pd.DataFrame,
    attendance_df: pd.DataFrame,
    marks_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build a per-subject summary with attendance rate, mean marks, pass rate, and spread."""
    if subjects_df.empty:
        return pd.DataFrame(
            columns=[
                "id",
                "code",
                "name",
                "department",
                "semester",
                "credits",
                "total_records",
                "attendance_pct",
                "students_evaluated",
                "avg_marks_pct",
                "min_marks_pct",
                "max_marks_pct",
                "pass_rate_pct",
            ]
        )

    att_summary = compute_attendance_summary(attendance_df, ["subject_id"]).rename(
        columns={"total_classes": "total_records"}
    )
    subj_perf = compute_subject_performance(marks_df)

    if not subj_perf.empty:
        subj_perf["passed"] = (subj_perf["marks_pct"] >= 50.0).astype(int)
        perf_summary = (
            subj_perf.groupby("subject_id", as_index=False)
            .agg(
                students_evaluated=("student_id", "count"),
                avg_marks_pct=("marks_pct", "mean"),
                min_marks_pct=("marks_pct", "min"),
                max_marks_pct=("marks_pct", "max"),
                passed_count=("passed", "sum"),
            )
        )
        perf_summary["avg_marks_pct"] = perf_summary["avg_marks_pct"].round(1)
        perf_summary["min_marks_pct"] = perf_summary["min_marks_pct"].round(1)
        perf_summary["max_marks_pct"] = perf_summary["max_marks_pct"].round(1)
        perf_summary["pass_rate_pct"] = (
            (perf_summary["passed_count"] / perf_summary["students_evaluated"]) * 100.0
        ).round(1)
    else:
        perf_summary = pd.DataFrame(
            columns=[
                "subject_id",
                "students_evaluated",
                "avg_marks_pct",
                "min_marks_pct",
                "max_marks_pct",
                "pass_rate_pct",
            ]
        )

    merged = subjects_df.merge(
        att_summary[["subject_id", "total_records", "attendance_pct"]],
        left_on="id",
        right_on="subject_id",
        how="left",
    ).drop(columns=["subject_id"], errors="ignore")

    merged = merged.merge(
        perf_summary[
            [
                "subject_id",
                "students_evaluated",
                "avg_marks_pct",
                "min_marks_pct",
                "max_marks_pct",
                "pass_rate_pct",
            ]
        ],
        left_on="id",
        right_on="subject_id",
        how="left",
    ).drop(columns=["subject_id"], errors="ignore")

    merged["total_records"] = merged["total_records"].fillna(0).astype(int)
    merged["students_evaluated"] = merged["students_evaluated"].fillna(0).astype(int)
    return merged.sort_values("code").reset_index(drop=True)


def compute_student_subject_matrix(
    students_df: pd.DataFrame,
    subjects_df: pd.DataFrame,
    attendance_df: pd.DataFrame,
    marks_df: pd.DataFrame,
) -> pd.DataFrame:
    """Return a full (student, subject) breakdown with attendance and marks metrics."""
    att_by_pair = compute_attendance_summary(attendance_df, ["student_id", "subject_id"])
    perf_by_pair = compute_subject_performance(marks_df)

    if students_df.empty or subjects_df.empty:
        return pd.DataFrame()

    # Cross join students x subjects, or focus on pairs that have at least one record
    pairs = pd.concat(
        [
            att_by_pair[["student_id", "subject_id"]],
            perf_by_pair[["student_id", "subject_id"]],
        ],
        ignore_index=True,
    ).drop_duplicates()

    if pairs.empty:
        return pd.DataFrame()

    matrix = (
        pairs.merge(
            students_df[["id", "roll_number", "name", "department", "semester"]].rename(
                columns={"id": "student_id", "name": "student_name"}
            ),
            on="student_id",
            how="left",
        )
        .merge(
            subjects_df[["id", "code", "name", "credits"]].rename(
                columns={"id": "subject_id", "code": "subject_code", "name": "subject_name"}
            ),
            on="subject_id",
            how="left",
        )
        .merge(
            att_by_pair[
                [
                    "student_id",
                    "subject_id",
                    "total_classes",
                    "present_count",
                    "late_count",
                    "absent_count",
                    "attendance_pct",
                ]
            ],
            on=["student_id", "subject_id"],
            how="left",
        )
        .merge(
            perf_by_pair[
                [
                    "student_id",
                    "subject_id",
                    "assessments_count",
                    "marks_pct",
                    "letter_grade",
                    "grade_points",
                ]
            ],
            on=["student_id", "subject_id"],
            how="left",
        )
    )
    return matrix.sort_values(["roll_number", "subject_code"]).reset_index(drop=True)


def compute_attendance_trend(attendance_df: pd.DataFrame) -> pd.DataFrame:
    """Compute daily attendance rate (%) across all classes."""
    if attendance_df.empty:
        return pd.DataFrame(columns=["date", "total_classes", "attendance_pct"])
    trend = compute_attendance_summary(attendance_df, ["date"])
    return trend.sort_values("date").reset_index(drop=True)
