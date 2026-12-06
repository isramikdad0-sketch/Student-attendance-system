# Student Attendance & Performance Management System

A web-based system built with **Python, Streamlit, SQLite, and Pandas** (with interactive Plotly visualizations) to manage student and subject-wise attendance, assessment marks, GPA standings, and early-risk analytics.

## Features

- **SQLite Relational Database (`db.py`)**:
  - Normalized tables for `students`, `subjects`, `attendance`, and `marks` with foreign-key cascading and uniqueness constraints.
  - Pre-seeded with realistic demo data on first launch (plus one-click reset/reseed in the sidebar).
- **Pandas Analytics & Grading Engine (`analytics.py`)**:
  - Subject-wise and student-wise attendance percentage aggregation (`Present = 1.0`, `Late = 0.5`, `Absent = 0.0`).
  - Weighted assessment scoring, letter grades (`A+` to `F`), credit-weighted 4.0 GPA, class ranking, and configurable early-risk classification (`On Track`, `Watchlist`, `At Risk`).
- **Interactive Streamlit Dashboards (`app.py`)**:
  - **Overview Dashboard**: KPI summary cards, subject-wise attendance vs. marks comparison, attendance-performance correlation scatter plot, daily attendance trend, grade distribution, leaderboard, and at-risk alerts.
  - **Attendance Manager**: Bulk daily attendance entry/editing per subject (`st.data_editor`), defaulter alerts, filtered logs, and CSV export.
  - **Marks & Assessments**: Bulk score recording/editing with max-marks validation, weightage support, score distribution box plots, and CSV export.
  - **Student & Subject Directory**: Full CRUD management for students and subjects.
  - **Student Report Card**: Individual student deep-dive with rank, GPA, subject breakdown chart, assessment history, and downloadable CSV report card.

## Setup & Run

```powershell
# 1. Create and activate virtual environment (already set up if .venv exists)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the Streamlit app
streamlit run app.py
```

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Public Hosting (Streamlit Community Cloud)

1. Push this repository to GitHub (public or private).
2. Go to [share.streamlit.io](https://share.streamlit.io/) and sign in with GitHub.
3. Click **Create app** (or **New app**), select this repository, branch `main`, and main file path `app.py`.
4. Click **Deploy** — Streamlit Cloud installs `requirements.txt` and automatically initializes & seeds the SQLite database on first launch.

