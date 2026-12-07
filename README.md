# Daily Code Dojo

A lightweight, local-first Python coding practice web app inspired by LeetCode. Built with **Streamlit** and **SQLite**, it lets you solve daily algorithm challenges, pull fresh problems from public internet datasets, run your code safely in an isolated process, and track your progress offline.

## Key Features

- **Daily Challenge & Problem Bank:** Practice a deterministic daily problem or browse the full problem bank filtered by difficulty (`Basic`, `Easy`, `Medium`, `Hard`).
- **Curated & Internet-Sourced Problems:** Comes preloaded with structured seed problems and supports fetching additional Python tasks directly from the public Hugging Face `MBPP` dataset API (and external JSON sources).
- **Isolated Code Runner:** Executes submitted Python code in a separate `subprocess` with a 2-second timeout (`Time Limit Exceeded` protection) and captures console `print()` output independently from test results.
- **Local Progress Persistence:** Stores problems, submission code, pass/fail status, runtime (ms), and daily streaks in a local SQLite database (`data/dojo.db`).

## Tech Stack

- **Language:** Python 3
- **UI Framework:** Streamlit
- **Database:** SQLite (`sqlite3` built-in)
- **Data Fetching:** `requests` (Hugging Face Datasets Server REST API)
- **Execution Sandbox:** Python `subprocess` & `tempfile`

## Project Structure

```text
daily-code-dojo/
├── app.py                  # Streamlit UI entry point
├── requirements.txt        # Python dependencies
├── .gitignore
├── data/
│   └── dojo.db             # Local SQLite database (auto-generated on first run)
└── src/
    ├── __init__.py
    ├── database.py         # SQLite schema, CRUD operations, and streak tracking
    ├── fetcher.py          # Seed problems and internet dataset importers
    └── runner.py           # Isolated subprocess test runner with timeout handling
```

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/tutrananh0989-dotcom/Daily-Code.git
cd daily-code-dojo
```

### 2. Create and activate a virtual environment

**Windows (Git Bash):**
```bash
python -m venv venv
source venv/Scripts/activate
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Launch the app

```bash
python -m streamlit run app.py
```

Open the local URL shown in your terminal (default: `http://localhost:8501`). On first launch, the app automatically initializes `data/dojo.db` and seeds the starter problem set.

## Module Verification

Each backend module includes a standalone smoke test you can run from the project root:

```bash
python -m src.database
python -m src.fetcher
python -m src.runner
```

## Planned Enhancements

- Syntax-highlighted code editor integration (`streamlit-ace`)
- Dedicated **Solved & History** review dashboard
- Automatic export of accepted solutions to `solutions/<difficulty>/<slug>.py`
- Per-problem personal notes for algorithm patterns and complexity analysis
