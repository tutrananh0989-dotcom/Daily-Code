# Daily Code Dojo

Daily Code Dojo is a local Python practice workspace for algorithms, technical interviews, and data science.

## Overview & Tech Stack

- **Backend** — [`server.py`](server.py) serves the workspace and its API with FastAPI. SQLite stores problems, submissions, personal notes, and mock interview history in `data/dojo.db`.
- **Frontend** — [`static/index.html`](static/index.html) provides a dark-mode workspace with Monaco Editor and a plain-text editor fallback. The page loads Monaco from a CDN.
- **Grading** — [`src/runner.py`](src/runner.py) executes Python in a separate subprocess with a time limit and captures stdout. Run only trusted code. The subprocess has the local user's operating-system permissions.
- **Data science** — The grader and exercise generator use `numpy`, `pandas`, `matplotlib`, and `scikit-learn`.

## Key Features

### Coding Workspace

- **Daily Challenge and Problem Bank** — Open the daily problem or browse by difficulty, solved status, and track. Fetch algorithm exercises from MBPP or generate new data science exercises locally.
- **Editor and Console** — Use **Run Sample** to check the first two cases. **Submit** runs the full test suite, records the attempt, and exports passing code to `solutions/`. Both run in isolated Python subprocesses. The Console displays case results and stdout.
- **Review** — Keep per-problem **Personal Notes**, revisit attempts in **Submissions**, and reveal the reference solution when ready. If a problem is already solved, its available reference solution opens directly.

### Interview & Study Modes

- **Interview Focus Timer** — The workspace timer uses difficulty targets of 10, 15, 30, and 45 minutes for Basic, Easy, Medium, and Hard problems.
- **Mock Interview** — Work through two problems in 45 minutes, with an unsolved Easy and Medium preferred when available. The mode locks notes, solutions, and resources. Its scorecard shows the outcome and time spent per problem. SQLite saves results for **Past Mock Interviews**.
- **Structured Study Roadmap** — Follow four stages in order: Python Core & Strings, Hash Maps, Sets & Structures, Core Algorithms, and Data Science Libraries. **Continue Learning** recommends the first unsolved problem in the earliest stage with work remaining.

### Data Science & AI Track

- **Library tracks** — Practice NumPy, Pandas, Matplotlib, and Scikit-Learn with seeded exercises and a procedural generator built from 24 blueprints.
- **Custom grading** — Numerical results support tolerance-based comparisons. The Console shows cell-level diffs for matrices and DataFrames, plus PNG previews for Matplotlib figures.
- **DS Library Guides** — Explore concepts and syntax examples, jump straight to each library's filtered exercises, and preview SciPy and PyTorch as next steps.

### Analytics & Resources

- **Analytics** — Review passed submissions in the 90-day activity heatmap and track mastery by difficulty and category.
- **Learning Resources & Docs** — Browse curated references and save custom bookmarks in your browser.

## Project Structure

```text
daily-code-dojo/
|-- server.py          # FastAPI routes and startup initialization
|-- requirements.txt  # Python dependencies
|-- src/
|   |-- database.py    # SQLite storage, progress queries, and solution exports
|   |-- fetcher.py     # Seed exercises, dataset importers, and procedural generation
|   `-- runner.py      # Subprocess grading and Console result generation
|-- static/
|   `-- index.html     # Browser workspace, editor, and dialogs
|-- data/
|   `-- dojo.db        # Local SQLite database created at startup
`-- solutions/        # Python files exported from passing submissions
```

## Setup & Running Locally

### 1. Clone the Repository

```bash
git clone https://github.com/tutrananh0989-dotcom/Daily-Code.git
cd Daily-Code
```

### 2. Create & Activate Virtual Environment

**Windows PowerShell**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

*Note: If PowerShell blocks script execution, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once and retry.*

**Windows Command Prompt (CMD)**

```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**Git Bash / Linux / macOS**

```bash
python -m venv venv
source venv/Scripts/activate  # On Linux/macOS: source venv/bin/activate
```

*Note: On Linux/macOS, replace `python` with `python3` if `python` is not mapped to Python 3.*

### 3. Install Dependencies & Start the Server

`requirements.txt` currently omits FastAPI and Uvicorn, so install them alongside Pydantic v2 before starting the server:

```bash
python -m pip install -r requirements.txt
python -m pip install fastapi uvicorn "pydantic>=2"
python -m uvicorn server:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser (`data/dojo.db` and starter problems are initialized automatically on first launch; existing databases preserve saved progress).

### Troubleshooting (Windows)

If binding to port `8000` fails with `[WinError 10013]` (for example, due to a reserved Windows/Hyper-V port range or another local service), start the server on a different port instead:

```bash
python -m uvicorn server:app --reload --port 8001
```

Then open [http://127.0.0.1:8001](http://127.0.0.1:8001) in your browser.

## Version Control Notes

Git tracks the `.gitkeep` placeholders in `data/` and `solutions/`. `.gitignore` excludes the database, accepted-solution exports, and other contents of those directories, as well as `venv/`. Back up your local database and exports separately if you want to move them to another machine.
