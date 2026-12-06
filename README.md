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

## Public Hosting & Faculty Access Control (Streamlit Community Cloud)

- **Public View-Only Mode**: Anyone with the public link can view dashboards, attendance logs, marks ledgers, and student report cards without modifying data.
- **Faculty Sign-In**: Only signed-in faculty can mark/edit attendance, record/edit marks, manage students/subjects, delete records, or reset demo data.

### Configure Faculty Credentials
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` locally (or paste it into **Streamlit Community Cloud → App Settings → Secrets**):

```toml
[faculty_users]
faculty1 = "your-strong-password"
```

Optionally generate a PBKDF2-SHA256 hash instead of storing plaintext:

```powershell
.\.venv\Scripts\python.exe -c "import auth; print(auth.hash_password('your-strong-password'))"
```

### Deploy Steps
1. Push this repository to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io/) and sign in with GitHub.
3. Select this repository, branch `main`, and main file path `app.py`.
4. Add `[faculty_users]` in **App Settings → Secrets** and click **Deploy**.


