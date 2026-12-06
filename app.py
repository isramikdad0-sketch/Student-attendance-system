"""Interactive Streamlit application for Student Attendance and Performance Management."""

from __future__ import annotations

from datetime import date
import sqlite3

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import analytics
import auth
import db

st.set_page_config(
    page_title="Student Attendance & Performance System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 14px 18px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .risk-badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
    }
    .risk-on-track { background: #DCFCE7; color: #166534; }
    .risk-watchlist { background: #FEF9C3; color: #854D0E; }
    .risk-at-risk { background: #FEE2E2; color: #991B1B; }
    .risk-no-data { background: #E2E8F0; color: #334155; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

RISK_COLOR_MAP = {
    "On Track": "#16A34A",
    "Watchlist": "#D97706",
    "At Risk": "#DC2626",
    "No Data": "#64748B",
}


def ensure_initialized() -> None:
    """Initialize SQLite schema and seed demo records on first run."""
    if "db_initialized" not in st.session_state:
        db.init_db()
        db.seed_sample_data()
        st.session_state["db_initialized"] = True


def risk_badge_html(status: str) -> str:
    cls_map = {
        "On Track": "risk-on-track",
        "Watchlist": "risk-watchlist",
        "At Risk": "risk-at-risk",
        "No Data": "risk-no-data",
    }
    cls = cls_map.get(status, "risk-no-data")
    return f'<span class="risk-badge {cls}">{status}</span>'


def filter_dataframes(
    data: dict[str, pd.DataFrame],
    dept_filter: list[str],
    sem_filter: list[int],
) -> dict[str, pd.DataFrame]:
    """Filter all DataFrames consistently by department and semester."""
    students_df = data["students"]
    subjects_df = data["subjects"]
    attendance_df = data["attendance"]
    marks_df = data["marks"]

    if dept_filter:
        students_df = students_df[students_df["department"].isin(dept_filter)]
        subjects_df = subjects_df[subjects_df["department"].isin(dept_filter)]
    if sem_filter:
        students_df = students_df[students_df["semester"].isin(sem_filter)]
        subjects_df = subjects_df[subjects_df["semester"].isin(sem_filter)]

    valid_student_ids = set(students_df["id"].tolist())
    valid_subject_ids = set(subjects_df["id"].tolist())

    if not attendance_df.empty:
        attendance_df = attendance_df[
            attendance_df["student_id"].isin(valid_student_ids)
            & attendance_df["subject_id"].isin(valid_subject_ids)
        ]
    if not marks_df.empty:
        marks_df = marks_df[
            marks_df["student_id"].isin(valid_student_ids)
            & marks_df["subject_id"].isin(valid_subject_ids)
        ]

    return {
        "students": students_df.reset_index(drop=True),
        "subjects": subjects_df.reset_index(drop=True),
        "attendance": attendance_df.reset_index(drop=True),
        "marks": marks_df.reset_index(drop=True),
    }


def render_overview_dashboard(
    filtered: dict[str, pd.DataFrame],
    att_threshold: float,
    marks_threshold: float,
) -> None:
    st.title("🎓 Student Attendance & Performance Dashboard")
    st.caption(
        "Real-time analytics across attendance, weighted assessments, GPA standings, and early-risk alerts."
    )

    students_df = filtered["students"]
    subjects_df = filtered["subjects"]
    attendance_df = filtered["attendance"]
    marks_df = filtered["marks"]

    student_overview = analytics.compute_student_overview(
        students_df,
        attendance_df,
        marks_df,
        attendance_threshold=att_threshold,
        marks_threshold=marks_threshold,
    )
    subject_overview = analytics.compute_subject_overview(
        subjects_df, attendance_df, marks_df
    )

    overall_att = (
        student_overview["attendance_pct"].dropna().mean()
        if not student_overview.empty
        else None
    )
    overall_marks = (
        student_overview["avg_marks_pct"].dropna().mean()
        if not student_overview.empty
        else None
    )
    overall_gpa = (
        student_overview["gpa"].dropna().mean() if not student_overview.empty else None
    )
    at_risk_count = (
        int((student_overview["risk_status"] == "At Risk").sum())
        if not student_overview.empty
        else 0
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Students", len(students_df), f"{len(subjects_df)} Subjects")
    c2.metric(
        "Avg Attendance",
        f"{overall_att:.1f}%" if overall_att is not None and not pd.isna(overall_att) else "N/A",
        f"Target ≥ {att_threshold:.0f}%",
    )
    c3.metric(
        "Avg Marks",
        f"{overall_marks:.1f}%" if overall_marks is not None and not pd.isna(overall_marks) else "N/A",
        f"Target ≥ {marks_threshold:.0f}%",
    )
    c4.metric(
        "Mean GPA",
        f"{overall_gpa:.2f} / 4.0" if overall_gpa is not None and not pd.isna(overall_gpa) else "N/A",
        f"{len(marks_df)} Marks Logged",
    )
    c5.metric(
        "At-Risk Students",
        at_risk_count,
        "Below threshold" if at_risk_count > 0 else "All clear",
        delta_color="inverse",
    )

    st.divider()

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Subject-Wise Attendance vs. Marks")
        if subject_overview.empty:
            st.info("No subject records available for the selected filters.")
        else:
            melted = subject_overview.melt(
                id_vars=["code", "name"],
                value_vars=["attendance_pct", "avg_marks_pct"],
                var_name="Metric",
                value_name="Percentage",
            )
            melted["Metric"] = melted["Metric"].map(
                {"attendance_pct": "Attendance %", "avg_marks_pct": "Average Marks %"}
            )
            fig_subj = px.bar(
                melted,
                x="code",
                y="Percentage",
                color="Metric",
                barmode="group",
                hover_data=["name"],
                color_discrete_map={
                    "Attendance %": "#2563EB",
                    "Average Marks %": "#10B981",
                },
                labels={"code": "Subject Code", "Percentage": "Percentage (%)"},
            )
            fig_subj.add_hline(
                y=att_threshold,
                line_dash="dot",
                line_color="#DC2626",
                annotation_text=f"Attendance Min ({att_threshold:.0f}%)",
            )
            fig_subj.update_layout(
                height=360,
                margin=dict(l=10, r=10, t=20, b=10),
                yaxis=dict(range=[0, 105]),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_subj, width="stretch")

    with col_right:
        st.subheader("Attendance vs. Academic Performance")
        scatter_df = student_overview.dropna(subset=["attendance_pct", "avg_marks_pct"])
        if scatter_df.empty:
            st.info("Need both attendance and marks data to plot correlation.")
        else:
            corr = scatter_df["attendance_pct"].corr(scatter_df["avg_marks_pct"])
            fig_scatter = px.scatter(
                scatter_df,
                x="attendance_pct",
                y="avg_marks_pct",
                color="risk_status",
                size="total_classes",
                hover_name="name",
                hover_data={
                    "roll_number": True,
                    "department": True,
                    "gpa": True,
                    "overall_grade": True,
                    "total_classes": False,
                },
                color_discrete_map=RISK_COLOR_MAP,
                labels={
                    "attendance_pct": "Attendance (%)",
                    "avg_marks_pct": "Average Marks (%)",
                    "risk_status": "Standing",
                },
            )
            fig_scatter.add_vline(x=att_threshold, line_dash="dash", line_color="#94A3B8")
            fig_scatter.add_hline(y=marks_threshold, line_dash="dash", line_color="#94A3B8")
            fig_scatter.update_layout(
                height=360,
                margin=dict(l=10, r=10, t=20, b=10),
                xaxis=dict(range=[0, 105]),
                yaxis=dict(range=[0, 105]),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_scatter, width="stretch")
            if not pd.isna(corr):
                st.caption(f"Pearson correlation between attendance & marks: **r = {corr:.2f}**")

    col_trend, col_dist = st.columns(2)

    with col_trend:
        st.subheader("Daily Attendance Trend")
        trend_df = analytics.compute_attendance_trend(attendance_df)
        if trend_df.empty:
            st.info("No attendance logs available yet.")
        else:
            fig_trend = px.area(
                trend_df,
                x="date",
                y="attendance_pct",
                markers=True,
                labels={"date": "Session Date", "attendance_pct": "Attendance (%)"},
            )
            fig_trend.update_traces(
                line_color="#2563EB", fillcolor="rgba(37, 99, 235, 0.14)"
            )
            fig_trend.add_hline(y=att_threshold, line_dash="dot", line_color="#DC2626")
            fig_trend.update_layout(
                height=320,
                margin=dict(l=10, r=10, t=20, b=10),
                yaxis=dict(range=[0, 105]),
            )
            st.plotly_chart(fig_trend, width="stretch")

    with col_dist:
        st.subheader("Grade Distribution")
        graded = student_overview[student_overview["overall_grade"] != "N/A"]
        if graded.empty:
            st.info("No graded students yet.")
        else:
            grade_order = [g[1] for g in analytics.GRADE_SCALE]
            counts = (
                graded["overall_grade"]
                .value_counts()
                .reindex(grade_order, fill_value=0)
                .reset_index()
            )
            counts.columns = ["Grade", "Students"]
            fig_grade = px.bar(
                counts,
                x="Grade",
                y="Students",
                color="Grade",
                text="Students",
                color_discrete_sequence=px.colors.qualitative.Safe,
            )
            fig_grade.update_layout(
                height=320,
                margin=dict(l=10, r=10, t=20, b=10),
                showlegend=False,
            )
            st.plotly_chart(fig_grade, width="stretch")

    st.divider()

    st.subheader("Student Performance Leaderboard & Risk Alerts")
    if student_overview.empty:
        st.info("No students match the current filter.")
    else:
        display_df = student_overview[
            [
                "rank",
                "roll_number",
                "name",
                "department",
                "semester",
                "attendance_pct",
                "avg_marks_pct",
                "gpa",
                "overall_grade",
                "risk_status",
            ]
        ].rename(
            columns={
                "rank": "Rank",
                "roll_number": "Roll No",
                "name": "Student Name",
                "department": "Department",
                "semester": "Sem",
                "attendance_pct": "Attendance %",
                "avg_marks_pct": "Avg Marks %",
                "gpa": "GPA",
                "overall_grade": "Grade",
                "risk_status": "Status",
            }
        )
        st.dataframe(
            display_df,
            width="stretch",
            hide_index=True,
            column_config={
                "Attendance %": st.column_config.ProgressColumn(
                    "Attendance %", format="%.1f%%", min_value=0, max_value=100
                ),
                "Avg Marks %": st.column_config.ProgressColumn(
                    "Avg Marks %", format="%.1f%%", min_value=0, max_value=100
                ),
                "GPA": st.column_config.NumberColumn("GPA", format="%.2f"),
            },
        )
        csv_bytes = display_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download Student Summary (CSV)",
            data=csv_bytes,
            file_name="student_performance_summary.csv",
            mime="text/csv",
        )

        at_risk_df = student_overview[student_overview["risk_status"] == "At Risk"]
        if not at_risk_df.empty:
            with st.expander(f"⚠️ View {len(at_risk_df)} At-Risk Student(s)", expanded=True):
                for _, row in at_risk_df.iterrows():
                    reasons = []
                    if pd.notna(row["attendance_pct"]) and row["attendance_pct"] < att_threshold:
                        reasons.append(f"Attendance {row['attendance_pct']:.1f}% < {att_threshold:.0f}%")
                    if pd.notna(row["avg_marks_pct"]) and row["avg_marks_pct"] < marks_threshold:
                        reasons.append(f"Marks {row['avg_marks_pct']:.1f}% < {marks_threshold:.0f}%")
                    st.warning(
                        f"**{row['name']} ({row['roll_number']})** — {row['department']} | "
                        + " • ".join(reasons)
                    )


def render_attendance_logs(
    students_df: pd.DataFrame,
    subjects_df: pd.DataFrame,
    att_threshold: float,
    is_faculty: bool,
) -> None:
    """Render filterable attendance summary, ledger, CSV export, and faculty-only delete."""
    f1, f2, f3 = st.columns(3)
    subj_filter_map = {"All Subjects": None}
    subj_filter_map.update(
        {f"{r['code']} — {r['name']}": int(r["id"]) for _, r in subjects_df.iterrows()}
    )
    stu_filter_map = {"All Students": None}
    stu_filter_map.update(
        {f"{r['roll_number']} — {r['name']}": int(r["id"]) for _, r in students_df.iterrows()}
    )

    chosen_subj = f1.selectbox("Filter by Subject", list(subj_filter_map.keys()))
    chosen_stu = f2.selectbox("Filter by Student", list(stu_filter_map.keys()))
    chosen_status = f3.multiselect(
        "Status Filter",
        list(db.ATTENDANCE_STATUSES),
        default=list(db.ATTENDANCE_STATUSES),
    )

    logs = db.list_attendance(
        subject_id=subj_filter_map[chosen_subj],
        student_id=stu_filter_map[chosen_stu],
    )
    logs_df = pd.DataFrame(logs)
    if not logs_df.empty and chosen_status:
        logs_df = logs_df[logs_df["status"].isin(chosen_status)]

    if logs_df.empty:
        st.info("No matching attendance logs found.")
        return

    summary_df = analytics.compute_attendance_summary(
        logs_df, ["roll_number", "student_name", "subject_code", "subject_name"]
    )
    below_thresh = summary_df[summary_df["attendance_pct"] < att_threshold]
    if not below_thresh.empty:
        st.warning(
            f"{len(below_thresh)} student-subject pair(s) are below {att_threshold:.0f}% attendance."
        )

    st.subheader("Aggregated Attendance Summary")
    st.dataframe(
        summary_df.rename(
            columns={
                "roll_number": "Roll No",
                "student_name": "Student",
                "subject_code": "Code",
                "subject_name": "Subject",
                "total_classes": "Classes",
                "present_count": "Present",
                "late_count": "Late",
                "absent_count": "Absent",
                "attendance_pct": "Attendance %",
            }
        )[
            [
                "Roll No",
                "Student",
                "Code",
                "Subject",
                "Classes",
                "Present",
                "Late",
                "Absent",
                "Attendance %",
            ]
        ],
        width="stretch",
        hide_index=True,
    )

    st.subheader("Detailed Attendance Ledger")
    st.dataframe(
        logs_df[
            [
                "id",
                "date",
                "subject_code",
                "roll_number",
                "student_name",
                "status",
                "remarks",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    st.download_button(
        "Download Attendance Logs (CSV)",
        data=logs_df.to_csv(index=False).encode("utf-8"),
        file_name="attendance_logs.csv",
        mime="text/csv",
    )

    if is_faculty:
        with st.expander("Delete an Attendance Record"):
            del_id = st.number_input("Attendance Record ID", min_value=1, step=1)
            if st.button("Delete Attendance Entry"):
                db.delete_attendance(int(del_id))
                st.success(f"Deleted attendance record #{int(del_id)}.")
                st.rerun()


def render_attendance_manager(
    data: dict[str, pd.DataFrame], att_threshold: float
) -> None:
    st.title("🗓️ Attendance Management")
    students_df = data["students"]
    subjects_df = data["subjects"]
    is_faculty = auth.is_faculty_authenticated()

    if students_df.empty or subjects_df.empty:
        st.warning("No student or subject records available.")
        return

    if not is_faculty:
        st.info(
            "🔒 Read-only public view. Sign in as **Faculty** in the sidebar to mark, edit, or delete attendance."
        )
        render_attendance_logs(students_df, subjects_df, att_threshold, is_faculty=False)
        return

    tab_mark, tab_logs = st.tabs(["Mark / Edit Daily Attendance", "Attendance Logs & Defaulters"])

    with tab_mark:
        subj_options = {
            f"{row['code']} — {row['name']}": int(row["id"])
            for _, row in subjects_df.iterrows()
        }
        c1, c2, c3 = st.columns([2, 1, 1])
        selected_subj_label = c1.selectbox("Subject", list(subj_options.keys()))
        selected_subj_id = subj_options[selected_subj_label]
        selected_date = c2.date_input("Class Date", value=date.today())
        bulk_default = c3.selectbox(
            "Default Status (for new entries)",
            list(db.ATTENDANCE_STATUSES),
            index=0,
        )

        existing = db.list_attendance(
            subject_id=selected_subj_id,
            start_date=selected_date.isoformat(),
            end_date=selected_date.isoformat(),
        )
        existing_map = {item["student_id"]: item for item in existing}

        if existing:
            st.info(
                f"Loaded {len(existing)} existing attendance record(s) for "
                f"**{selected_subj_label}** on **{selected_date.isoformat()}**. Edits will update them."
            )

        editor_rows = []
        for _, stu in students_df.iterrows():
            sid = int(stu["id"])
            prev = existing_map.get(sid)
            editor_rows.append(
                {
                    "student_id": sid,
                    "Roll No": stu["roll_number"],
                    "Student Name": stu["name"],
                    "Department": stu["department"],
                    "Status": prev["status"] if prev else bulk_default,
                    "Remarks": prev["remarks"] if prev else "",
                }
            )

        editor_df = pd.DataFrame(editor_rows)
        edited_df = st.data_editor(
            editor_df,
            width="stretch",
            hide_index=True,
            disabled=["student_id", "Roll No", "Student Name", "Department"],
            column_config={
                "student_id": None,
                "Status": st.column_config.SelectboxColumn(
                    "Status",
                    options=list(db.ATTENDANCE_STATUSES),
                    required=True,
                ),
                "Remarks": st.column_config.TextColumn("Remarks"),
            },
            key=f"att_editor_{selected_subj_id}_{selected_date.isoformat()}",
        )

        if st.button("💾 Save Attendance", type="primary"):
            payload = [
                {
                    "student_id": int(r["student_id"]),
                    "status": r["Status"],
                    "remarks": r["Remarks"] or "",
                }
                for _, r in edited_df.iterrows()
            ]
            count = db.upsert_attendance_batch(
                subject_id=selected_subj_id,
                attendance_date=selected_date.isoformat(),
                entries=payload,
            )
            st.success(f"Saved {count} attendance records for {selected_date.isoformat()}.")
            st.rerun()

    with tab_logs:
        render_attendance_logs(students_df, subjects_df, att_threshold, is_faculty=True)


def render_marks_ledger(
    students_df: pd.DataFrame,
    subjects_df: pd.DataFrame,
    is_faculty: bool,
) -> None:
    """Render filterable marks box plots, ledger table, CSV export, and faculty-only delete."""
    f1, f2, f3 = st.columns(3)
    subj_map = {"All Subjects": None}
    subj_map.update(
        {f"{r['code']} — {r['name']}": int(r["id"]) for _, r in subjects_df.iterrows()}
    )
    stu_map = {"All Students": None}
    stu_map.update(
        {f"{r['roll_number']} — {r['name']}": int(r["id"]) for _, r in students_df.iterrows()}
    )

    sel_subj = f1.selectbox("Filter Subject", list(subj_map.keys()), key="ledger_subj")
    sel_stu = f2.selectbox("Filter Student", list(stu_map.keys()), key="ledger_stu")
    sel_types = f3.multiselect(
        "Assessment Type", list(db.ASSESSMENT_TYPES), default=list(db.ASSESSMENT_TYPES)
    )

    marks_records = db.list_marks(
        subject_id=subj_map[sel_subj],
        student_id=stu_map[sel_stu],
    )
    marks_df = pd.DataFrame(marks_records)
    if not marks_df.empty and sel_types:
        marks_df = marks_df[marks_df["assessment_type"].isin(sel_types)]

    if marks_df.empty:
        st.info("No marks records match the selected filters.")
        return

    marks_df["percentage"] = (
        (marks_df["marks_obtained"] / marks_df["max_marks"]) * 100.0
    ).round(1)

    fig_box = px.box(
        marks_df,
        x="subject_code",
        y="percentage",
        color="assessment_type",
        points="all",
        hover_data=["student_name", "assessment_name"],
        labels={
            "subject_code": "Subject",
            "percentage": "Score (%)",
            "assessment_type": "Type",
        },
        title="Score Distribution Across Subjects & Assessment Types",
    )
    fig_box.update_layout(height=360, yaxis=dict(range=[0, 105]))
    st.plotly_chart(fig_box, width="stretch")

    st.dataframe(
        marks_df[
            [
                "id",
                "recorded_at",
                "subject_code",
                "roll_number",
                "student_name",
                "assessment_name",
                "assessment_type",
                "marks_obtained",
                "max_marks",
                "percentage",
                "weightage",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    st.download_button(
        "Download Marks Ledger (CSV)",
        data=marks_df.to_csv(index=False).encode("utf-8"),
        file_name="marks_ledger.csv",
        mime="text/csv",
    )

    if is_faculty:
        with st.expander("Delete a Mark Entry"):
            mark_del_id = st.number_input("Mark Record ID", min_value=1, step=1)
            if st.button("Delete Mark Entry"):
                db.delete_mark(int(mark_del_id))
                st.success(f"Deleted mark record #{int(mark_del_id)}.")
                st.rerun()


def render_marks_manager(data: dict[str, pd.DataFrame]) -> None:
    st.title("📝 Marks & Assessments Management")
    students_df = data["students"]
    subjects_df = data["subjects"]
    is_faculty = auth.is_faculty_authenticated()

    if students_df.empty or subjects_df.empty:
        st.warning("No student or subject records available.")
        return

    if not is_faculty:
        st.info(
            "🔒 Read-only public view. Sign in as **Faculty** in the sidebar to record, edit, or delete marks."
        )
        render_marks_ledger(students_df, subjects_df, is_faculty=False)
        return

    tab_entry, tab_ledger = st.tabs(["Record / Edit Assessment Marks", "Marks Ledger & Distribution"])

    with tab_entry:
        subj_options = {
            f"{row['code']} — {row['name']}": int(row["id"])
            for _, row in subjects_df.iterrows()
        }
        c1, c2, c3 = st.columns([2, 1.5, 1])
        selected_subj_label = c1.selectbox("Subject", list(subj_options.keys()), key="marks_subj")
        selected_subj_id = subj_options[selected_subj_label]
        assessment_name = c2.text_input("Assessment Name", value="Quiz 1")
        assessment_type = c3.selectbox("Type", list(db.ASSESSMENT_TYPES))

        c4, c5, c6 = st.columns(3)
        max_marks = c4.number_input("Max Marks", min_value=1.0, max_value=1000.0, value=100.0, step=5.0)
        weightage = c5.number_input("Weightage", min_value=0.05, max_value=10.0, value=0.25, step=0.05)
        recorded_at = c6.date_input("Assessment Date", value=date.today(), key="marks_date")

        existing_marks = db.list_marks(subject_id=selected_subj_id)
        existing_for_assessment = {
            m["student_id"]: m
            for m in existing_marks
            if m["assessment_name"].strip().lower() == assessment_name.strip().lower()
        }

        if existing_for_assessment:
            st.info(
                f"Loaded existing scores for **{assessment_name}** ({len(existing_for_assessment)} student(s)). "
                "Saving will update these records."
            )

        rows = []
        for _, stu in students_df.iterrows():
            sid = int(stu["id"])
            prev = existing_for_assessment.get(sid)
            default_score = (
                min(float(prev["marks_obtained"]), float(max_marks))
                if prev
                else round(float(max_marks) * 0.75, 1)
            )
            rows.append(
                {
                    "student_id": sid,
                    "Roll No": stu["roll_number"],
                    "Student Name": stu["name"],
                    "Marks Obtained": default_score,
                }
            )

        marks_editor = st.data_editor(
            pd.DataFrame(rows),
            width="stretch",
            hide_index=True,
            disabled=["student_id", "Roll No", "Student Name"],
            column_config={
                "student_id": None,
                "Marks Obtained": st.column_config.NumberColumn(
                    "Marks Obtained",
                    min_value=0.0,
                    max_value=float(max_marks),
                    step=0.5,
                    required=True,
                ),
            },
            key=f"marks_editor_{selected_subj_id}_{assessment_name}",
        )

        if st.button("💾 Save Assessment Marks", type="primary"):
            if not assessment_name.strip():
                st.error("Please provide an assessment name.")
            else:
                try:
                    entries = [
                        {
                            "student_id": int(r["student_id"]),
                            "marks_obtained": float(r["Marks Obtained"]),
                        }
                        for _, r in marks_editor.iterrows()
                    ]
                    saved = db.upsert_marks_batch(
                        subject_id=selected_subj_id,
                        assessment_name=assessment_name.strip(),
                        assessment_type=assessment_type,
                        max_marks=float(max_marks),
                        weightage=float(weightage),
                        recorded_at=recorded_at.isoformat(),
                        entries=entries,
                    )
                    st.success(f"Saved marks for {saved} student(s) in '{assessment_name}'.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with tab_ledger:
        render_marks_ledger(students_df, subjects_df, is_faculty=True)


def render_directory() -> None:
    st.title("👥 Student & Subject Directory")
    is_faculty = auth.is_faculty_authenticated()
    if not is_faculty:
        st.info(
            "🔒 Read-only public view. Sign in as **Faculty** in the sidebar to add, edit, or delete students and subjects."
        )

    tab_students, tab_subjects = st.tabs(["Students", "Subjects"])

    with tab_students:
        students = db.list_students()
        if is_faculty:
            col_form, col_list = st.columns([1, 2])
        else:
            col_form = None
            col_list = st.container()

        if is_faculty and col_form is not None:
            with col_form:
                st.subheader("Add New Student")
                with st.form("add_student_form", clear_on_submit=True):
                    roll_no = st.text_input("Roll Number *", placeholder="CS2024-013")
                    stu_name = st.text_input("Full Name *", placeholder="Priya Nair")
                    stu_email = st.text_input("Email", placeholder="priya.nair@campus.edu")
                    stu_dept = st.text_input("Department *", value="Computer Science")
                    stu_sem = st.number_input("Semester *", min_value=1, max_value=12, value=4)
                    submitted = st.form_submit_button("Add Student", type="primary")
                    if submitted:
                        if not roll_no.strip() or not stu_name.strip() or not stu_dept.strip():
                            st.error("Roll Number, Full Name, and Department are required.")
                        else:
                            try:
                                db.add_student(roll_no, stu_name, stu_email, stu_dept, int(stu_sem))
                                st.success(f"Added student {stu_name} ({roll_no}).")
                                st.rerun()
                            except sqlite3.IntegrityError as exc:
                                st.error(f"Could not add student (duplicate roll number or email): {exc}")

                if students:
                    st.subheader("Edit / Delete Student")
                    stu_lookup = {f"{s['roll_number']} — {s['name']}": s for s in students}
                    chosen_stu = st.selectbox("Select Student", list(stu_lookup.keys()))
                    target = stu_lookup[chosen_stu]
                    with st.form("edit_student_form"):
                        e_roll = st.text_input("Roll Number", value=target["roll_number"])
                        e_name = st.text_input("Full Name", value=target["name"])
                        e_email = st.text_input("Email", value=target["email"] or "")
                        e_dept = st.text_input("Department", value=target["department"])
                        e_sem = st.number_input(
                            "Semester", min_value=1, max_value=12, value=int(target["semester"])
                        )
                        b1, b2 = st.columns(2)
                        update_btn = b1.form_submit_button("Update")
                        delete_btn = b2.form_submit_button("Delete", type="secondary")

                        if update_btn:
                            try:
                                db.update_student(
                                    target["id"], e_roll, e_name, e_email, e_dept, int(e_sem)
                                )
                                st.success("Student updated.")
                                st.rerun()
                            except sqlite3.IntegrityError as exc:
                                st.error(f"Update failed: {exc}")
                        if delete_btn:
                            db.delete_student(target["id"])
                            st.warning(f"Deleted student {target['name']} and their records.")
                            st.rerun()

        with col_list:
            st.subheader(f"Registered Students ({len(students)})")
            if students:
                st.dataframe(pd.DataFrame(students), width="stretch", hide_index=True)
            else:
                st.info("No students registered yet.")

    with tab_subjects:
        subjects = db.list_subjects()
        if is_faculty:
            col_form, col_list = st.columns([1, 2])
        else:
            col_form = None
            col_list = st.container()

        if is_faculty and col_form is not None:
            with col_form:
                st.subheader("Add New Subject")
                with st.form("add_subject_form", clear_on_submit=True):
                    code = st.text_input("Subject Code *", placeholder="CS404")
                    name = st.text_input("Subject Name *", placeholder="Machine Learning")
                    dept = st.text_input("Department *", value="Computer Science")
                    sem = st.number_input("Semester *", min_value=1, max_value=12, value=4)
                    credits = st.number_input("Credits *", min_value=1, max_value=10, value=4)
                    if st.form_submit_button("Add Subject", type="primary"):
                        if not code.strip() or not name.strip() or not dept.strip():
                            st.error("Code, Name, and Department are required.")
                        else:
                            try:
                                db.add_subject(code, name, dept, int(sem), int(credits))
                                st.success(f"Added subject {code.upper()} — {name}.")
                                st.rerun()
                            except sqlite3.IntegrityError as exc:
                                st.error(f"Subject code already exists: {exc}")

                if subjects:
                    st.subheader("Edit / Delete Subject")
                    subj_lookup = {f"{s['code']} — {s['name']}": s for s in subjects}
                    chosen_subj = st.selectbox("Select Subject", list(subj_lookup.keys()))
                    target_s = subj_lookup[chosen_subj]
                    with st.form("edit_subject_form"):
                        e_code = st.text_input("Code", value=target_s["code"])
                        e_name = st.text_input("Name", value=target_s["name"])
                        e_dept = st.text_input("Department", value=target_s["department"])
                        e_sem = st.number_input(
                            "Semester", min_value=1, max_value=12, value=int(target_s["semester"])
                        )
                        e_cred = st.number_input(
                            "Credits", min_value=1, max_value=10, value=int(target_s["credits"])
                        )
                        b1, b2 = st.columns(2)
                        if b1.form_submit_button("Update"):
                            try:
                                db.update_subject(
                                    target_s["id"], e_code, e_name, e_dept, int(e_sem), int(e_cred)
                                )
                                st.success("Subject updated.")
                                st.rerun()
                            except sqlite3.IntegrityError as exc:
                                st.error(f"Update failed: {exc}")
                        if b2.form_submit_button("Delete", type="secondary"):
                            db.delete_subject(target_s["id"])
                            st.warning(f"Deleted subject {target_s['code']}.")
                            st.rerun()

        with col_list:
            st.subheader(f"Subjects Catalog ({len(subjects)})")
            if subjects:
                st.dataframe(pd.DataFrame(subjects), width="stretch", hide_index=True)
            else:
                st.info("No subjects configured yet.")


def render_student_report_card(
    data: dict[str, pd.DataFrame],
    att_threshold: float,
    marks_threshold: float,
) -> None:
    st.title("📄 Student Report Card & Deep-Dive")
    students_df = data["students"]
    subjects_df = data["subjects"]
    attendance_df = data["attendance"]
    marks_df = data["marks"]

    if students_df.empty:
        st.info("No students found.")
        return

    overview = analytics.compute_student_overview(
        students_df,
        attendance_df,
        marks_df,
        attendance_threshold=att_threshold,
        marks_threshold=marks_threshold,
    )

    stu_map = {
        f"{r['roll_number']} — {r['name']} ({r['department']})": int(r["id"])
        for _, r in overview.sort_values("roll_number").iterrows()
    }
    selected_label = st.selectbox("Select Student", list(stu_map.keys()))
    selected_id = stu_map[selected_label]

    stu_row = overview[overview["id"] == selected_id].iloc[0]

    st.markdown(
        f"### {stu_row['name']} (`{stu_row['roll_number']}`) &nbsp; "
        f"{risk_badge_html(stu_row['risk_status'])}",
        unsafe_allow_html=True,
    )
    st.caption(
        f"Department: **{stu_row['department']}** | Semester: **{stu_row['semester']}** | "
        f"Email: {stu_row['email'] or 'N/A'}"
    )

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Class Rank", f"#{int(stu_row['rank'])} / {len(overview)}")
    m2.metric(
        "Attendance",
        f"{stu_row['attendance_pct']:.1f}%" if pd.notna(stu_row["attendance_pct"]) else "N/A",
        f"{int(stu_row['present_count'])}P / {int(stu_row['late_count'])}L / {int(stu_row['absent_count'])}A",
    )
    m3.metric(
        "Average Marks",
        f"{stu_row['avg_marks_pct']:.1f}%" if pd.notna(stu_row["avg_marks_pct"]) else "N/A",
    )
    m4.metric("GPA", f"{stu_row['gpa']:.2f}" if pd.notna(stu_row["gpa"]) else "N/A")
    m5.metric("Overall Grade", stu_row["overall_grade"])

    st.divider()

    matrix = analytics.compute_student_subject_matrix(
        students_df[students_df["id"] == selected_id],
        subjects_df,
        attendance_df[attendance_df["student_id"] == selected_id],
        marks_df[marks_df["student_id"] == selected_id],
    )

    if matrix.empty:
        st.info("No subject-wise attendance or marks records for this student yet.")
        return

    c_chart, c_table = st.columns([1.1, 1.3])
    with c_chart:
        st.subheader("Subject-Wise Breakdown")
        melted = matrix.melt(
            id_vars=["subject_code", "subject_name"],
            value_vars=["attendance_pct", "marks_pct"],
            var_name="Metric",
            value_name="Percentage",
        )
        melted["Metric"] = melted["Metric"].map(
            {"attendance_pct": "Attendance %", "marks_pct": "Weighted Marks %"}
        )
        fig = px.bar(
            melted,
            x="subject_code",
            y="Percentage",
            color="Metric",
            barmode="group",
            hover_data=["subject_name"],
            color_discrete_map={
                "Attendance %": "#2563EB",
                "Weighted Marks %": "#10B981",
            },
        )
        fig.add_hline(y=att_threshold, line_dash="dot", line_color="#DC2626")
        fig.update_layout(height=340, yaxis=dict(range=[0, 105]))
        st.plotly_chart(fig, width="stretch")

    with c_table:
        st.subheader("Subject Summary Table")
        report_cols = matrix[
            [
                "subject_code",
                "subject_name",
                "credits",
                "total_classes",
                "attendance_pct",
                "assessments_count",
                "marks_pct",
                "letter_grade",
            ]
        ].rename(
            columns={
                "subject_code": "Code",
                "subject_name": "Subject",
                "credits": "Credits",
                "total_classes": "Classes",
                "attendance_pct": "Attendance %",
                "assessments_count": "Assessments",
                "marks_pct": "Marks %",
                "letter_grade": "Grade",
            }
        )
        st.dataframe(report_cols, width="stretch", hide_index=True)
        st.download_button(
            "Download Student Report Card (CSV)",
            data=report_cols.to_csv(index=False).encode("utf-8"),
            file_name=f"report_card_{stu_row['roll_number']}.csv",
            mime="text/csv",
        )

    st.subheader("Individual Assessment History")
    stu_marks = marks_df[marks_df["student_id"] == selected_id].copy()
    if not stu_marks.empty:
        stu_marks["percentage"] = (
            (stu_marks["marks_obtained"] / stu_marks["max_marks"]) * 100.0
        ).round(1)
        st.dataframe(
            stu_marks[
                [
                    "recorded_at",
                    "subject_code",
                    "subject_name",
                    "assessment_name",
                    "assessment_type",
                    "marks_obtained",
                    "max_marks",
                    "percentage",
                    "weightage",
                ]
            ].sort_values("recorded_at", ascending=False),
            width="stretch",
            hide_index=True,
        )


def render_faculty_auth_sidebar() -> None:
    """Render Faculty sign-in / sign-out controls in the sidebar."""
    st.subheader("Access Control")
    faculty_user = auth.get_current_faculty_user()

    if faculty_user:
        st.success(f"🔓 Faculty Mode: **{faculty_user}**")
        if st.button("Sign Out", width="stretch"):
            auth.sign_out_faculty()
            st.rerun()
        return

    st.caption("🔒 Public View-Only Mode (edits disabled)")
    configured_users = auth.get_configured_faculty_users()
    with st.expander("Faculty Sign In"):
        if not configured_users:
            st.warning(
                "No `[faculty_users]` configured in Streamlit Secrets yet. "
                "Add faculty credentials in App Settings → Secrets to enable editing."
            )
            return

        with st.form("faculty_login_form", clear_on_submit=False):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign In", type="primary", width="stretch"):
                if auth.authenticate_faculty(username, password):
                    auth.sign_in_faculty(username)
                    st.success("Signed in as Faculty.")
                    st.rerun()
                else:
                    st.error("Invalid faculty username or password.")


def main() -> None:
    ensure_initialized()
    data = analytics.load_dataframes()

    with st.sidebar:
        st.markdown("## 🎓 Academic Pulse")
        st.caption("Attendance & Performance Manager")
        page = st.radio(
            "Navigation",
            [
                "Overview Dashboard",
                "Attendance Manager",
                "Marks & Assessments",
                "Student & Subject Directory",
                "Student Report Card",
            ],
            label_visibility="collapsed",
        )

        st.divider()
        render_faculty_auth_sidebar()

        st.divider()
        st.subheader("Filters & Thresholds")
        all_depts = sorted(
            set(data["students"]["department"].dropna().tolist())
            | set(data["subjects"]["department"].dropna().tolist())
        )
        all_sems = sorted(
            set(data["students"]["semester"].dropna().astype(int).tolist())
            | set(data["subjects"]["semester"].dropna().astype(int).tolist())
        )

        dept_filter = st.multiselect("Department", all_depts, default=all_depts)
        sem_filter = st.multiselect("Semester", all_sems, default=all_sems)
        att_threshold = st.slider("Min Attendance %", 50.0, 95.0, 75.0, 1.0)
        marks_threshold = st.slider("Min Marks %", 35.0, 85.0, 60.0, 1.0)

        st.divider()
        st.caption(
            f"SQLite Records: **{len(data['students'])}** students • "
            f"**{len(data['subjects'])}** subjects • "
            f"**{len(data['attendance'])}** attendance • "
            f"**{len(data['marks'])}** marks"
        )
        if auth.is_faculty_authenticated():
            if st.button("🔄 Reset & Reseed Demo Data", width="stretch"):
                db.seed_sample_data(force=True)
                st.success("Database reseeded with sample records.")
                st.rerun()

    filtered = filter_dataframes(data, dept_filter, sem_filter)

    if page == "Overview Dashboard":
        render_overview_dashboard(filtered, att_threshold, marks_threshold)
    elif page == "Attendance Manager":
        render_attendance_manager(filtered, att_threshold)
    elif page == "Marks & Assessments":
        render_marks_manager(filtered)
    elif page == "Student & Subject Directory":
        render_directory()
    elif page == "Student Report Card":
        render_student_report_card(filtered, att_threshold, marks_threshold)


if __name__ == "__main__":
    main()
