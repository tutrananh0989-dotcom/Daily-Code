"""SQLite storage for Daily Code Dojo. Call init_db() at application startup."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "dojo.db"


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    """Commit successful writes, roll back failures, and always close the connection."""
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db


def _ensure_storage_dirs() -> Path:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    solutions_dir = DB_PATH.parent.parent / "solutions"
    solutions_dir.mkdir(parents=True, exist_ok=True)
    return solutions_dir


def init_db() -> None:
    """Initialize storage and upgrade older databases without replacing rows."""
    _ensure_storage_dirs()
    with _connection() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS problems (
                id INTEGER PRIMARY KEY,
                slug TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                difficulty TEXT NOT NULL
                    CHECK (difficulty IN ('Basic', 'Easy', 'Medium', 'Hard')),
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                func_name TEXT NOT NULL,
                starter_code TEXT NOT NULL,
                test_cases TEXT NOT NULL,
                reference_solution TEXT
            );

            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY,
                problem_id INTEGER NOT NULL REFERENCES problems(id),
                code TEXT NOT NULL,
                passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
                runtime_ms REAL NOT NULL,
                submitted_at TEXT NOT NULL,
                duration_seconds INTEGER,
                score TEXT
            );

            CREATE TABLE IF NOT EXISTS problem_notes (
                problem_id INTEGER PRIMARY KEY REFERENCES problems(id) ON DELETE CASCADE,
                notes TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS mock_interviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                completed_at TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL,
                total_problems INTEGER NOT NULL,
                solved_count INTEGER NOT NULL,
                problems_json TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_submission_history
                ON submissions (problem_id, submitted_at DESC, id DESC);
            CREATE INDEX IF NOT EXISTS idx_passed_submissions
                ON submissions (submitted_at DESC, problem_id) WHERE passed = 1;
        """)
        # Serialize the check and ALTER if two sessions open an old database.
        db.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(problems)")}
        if "reference_solution" not in columns:
            db.execute("ALTER TABLE problems ADD COLUMN reference_solution TEXT")
        submissions = {row["name"] for row in db.execute("PRAGMA table_info(submissions)")}
        for name, sql_type in (("duration_seconds", "INTEGER"), ("score", "TEXT")):
            if name not in submissions:
                try:
                    db.execute(f"ALTER TABLE submissions ADD COLUMN {name} {sql_type}")
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise


_FILL_REFERENCE = """
    UPDATE problems SET reference_solution = :reference_solution
    WHERE slug = :slug AND func_name = :func_name
      AND (reference_solution IS NULL OR trim(reference_solution) = '')
"""


def backfill_reference_solutions(problems: Iterable[dict]) -> None:
    """Fill missing editorials for existing problems without inserting new rows."""
    with _connection() as db:
        db.executemany(_FILL_REFERENCE, (p for p in problems if p.get("reference_solution")))


def upsert_problem(problem: dict, *, unique_title: bool = False) -> bool:
    """Count only new slugs and optionally skip titles already in the bank."""
    cases = problem["test_cases"]
    if isinstance(cases, str):
        cases = json.loads(cases)
    values = {"reference_solution": None, **problem, "test_cases": json.dumps(cases, allow_nan=False),
              "unique_title": unique_title}
    with _connection() as db:
        cursor = db.execute("""
            INSERT INTO problems (
                slug, title, difficulty, category, description,
                func_name, starter_code, test_cases, reference_solution
            ) SELECT :slug, :title, :difficulty, :category, :description,
                :func_name, :starter_code, :test_cases, :reference_solution
            WHERE NOT :unique_title OR NOT EXISTS (SELECT 1 FROM problems WHERE title = :title)
            ON CONFLICT(slug) DO NOTHING
        """, values)
        inserted = cursor.rowcount == 1
        if not inserted and not unique_title and values["reference_solution"]:
            db.execute(_FILL_REFERENCE, values)
        return inserted


def _problem_dict(row: sqlite3.Row) -> dict:
    """Decode stored test cases for the runner."""
    problem = dict(row)
    problem["test_cases"] = json.loads(problem["test_cases"])
    return problem


_TRACKS = ("All", "Algorithms", "OOP", "Data Science", "NumPy", "Pandas", "Matplotlib", "Scikit-Learn")
_TRACK_FILTER = """
    (:track = 'All'
        OR (:track = 'Algorithms' AND trim(p.category) NOT LIKE 'Data Science%'
            AND p.category <> 'Python - OOP')
        OR (:track = 'OOP' AND p.category = 'Python - OOP')
        OR (:track = 'Data Science' AND trim(p.category) LIKE 'Data Science%')
        OR (:track IN ('NumPy', 'Pandas', 'Matplotlib', 'Scikit-Learn')
            AND trim(p.category) = ('Data Science - ' || :track) COLLATE NOCASE))
"""


def get_all_problems(difficulty: str = "All", track: str = "All") -> list[dict]:
    """Return problems in ID order, optionally filtered by difficulty and track."""
    if track not in _TRACKS:
        raise ValueError("Unknown problem track.")
    with _connection() as db:
        rows = db.execute(f"""
            SELECT p.* FROM problems AS p
            WHERE (:difficulty = 'All' OR p.difficulty = :difficulty)
              AND {_TRACK_FILTER}
            ORDER BY p.id
        """, {"difficulty": difficulty, "track": track})
        return [_problem_dict(row) for row in rows]


def get_problem_bank(difficulty: str = "All", status: str = "All", track: str = "All") -> list[dict]:
    """Filter the bank by difficulty, solved status, and curriculum track."""
    if status not in ("All", "Unsolved", "Solved"):
        raise ValueError("Status must be All, Unsolved, or Solved.")
    if track not in _TRACKS:
        raise ValueError("Unknown problem track.")
    with _connection() as db:
        rows = db.execute(f"""
            WITH solved AS (
                SELECT DISTINCT problem_id FROM submissions WHERE passed = 1
            )
            SELECT p.*, s.problem_id IS NOT NULL AS is_solved
            FROM problems AS p
            LEFT JOIN solved AS s ON s.problem_id = p.id
            WHERE (:difficulty = 'All' OR p.difficulty = :difficulty)
              AND (:status = 'All' OR (s.problem_id IS NOT NULL) = (:status = 'Solved'))
              AND {_TRACK_FILTER}
            ORDER BY p.id
        """, {"difficulty": difficulty, "status": status, "track": track})
        return [
            {**_problem_dict(row), "is_solved": bool(row["is_solved"])}
            for row in rows
        ]


_ROADMAP_STAGES = (
    (1, "Python Core & Strings", "Practice Python fundamentals with strings, arrays, and arithmetic."),
    (2, "Hash Maps, Sets & Structures", "Use dictionaries, sets, stacks, queues, and linked lists to organize data."),
    (3, "Object-Oriented Programming (OOP Basics)", "Build classes, manage instance state, and extend behavior with inheritance."),
    (4, "Core Algorithms", "Work through searching, sorting, recursion, and algorithms for trees and graphs."),
    (5, "Data Science Libraries", "Work with arrays, tables, charts, and machine learning using NumPy, Pandas, Matplotlib, and Scikit-Learn."),
)
_ROADMAP_CATEGORY_PATTERNS = (
    (2, re.compile(r"\b(?:hash (?:maps?|tables?)|sets?|dictionar(?:y|ies)|stacks?|queues?|linked lists?)\b")),
    (4, re.compile(
        r"\b(?:dynamic programming|sliding windows?|two pointers?|binary search(?:es)?|"
        r"sort(?:ing)?|recursion|trees?|graphs?)\b"
    )),
    (1, re.compile(r"\b(?:strings?|arrays?|math(?:ematics)?|basics?)\b")),
)


def _roadmap_stage_number(category: str, difficulty: str) -> int:
    category = re.sub(r"[\W_]+", " ", category.casefold()).strip()
    if category == "python oop":
        return 3
    if category.startswith("data science"):
        return 5
    # Specific topics take precedence over general topics in combined categories.
    for stage_number, pattern in _ROADMAP_CATEGORY_PATTERNS:
        if pattern.search(category):
            return stage_number
    return 4 if difficulty in ("Medium", "Hard") else 1


def get_roadmap_progress() -> dict:
    """Group problems by study stage and recommend the first unsolved exercise."""
    groups: dict[int, list[dict]] = {number: [] for number, _, _ in _ROADMAP_STAGES}
    with _connection() as db:
        rows = db.execute("""
            WITH solved AS (
                SELECT DISTINCT problem_id FROM submissions WHERE passed = 1
            )
            SELECT p.id, p.title, p.difficulty, p.category, s.problem_id IS NOT NULL AS is_solved
            FROM problems AS p
            LEFT JOIN solved AS s ON s.problem_id = p.id
            ORDER BY CASE p.difficulty
                WHEN 'Basic' THEN 1 WHEN 'Easy' THEN 2 WHEN 'Medium' THEN 3 WHEN 'Hard' THEN 4
            END, p.id
        """)
        for row in rows:
            problem = dict(row)
            problem["is_solved"] = bool(row["is_solved"])
            groups[_roadmap_stage_number(problem["category"], problem["difficulty"])].append(problem)

    stages = []
    active_stage_number = None
    recommended_problem = None
    for number, title, description in _ROADMAP_STAGES:
        problems = groups[number]
        total = len(problems)
        solved_count = sum(problem["is_solved"] for problem in problems)
        next_problem = next((problem for problem in problems if not problem["is_solved"]), None)
        status = "upcoming"
        if total and solved_count == total:
            status = "completed"
        elif next_problem is not None and active_stage_number is None:
            active_stage_number = number
            recommended_problem = next_problem
            status = "in_progress"
        stages.append({
            "stage_number": number,
            "title": title,
            "description": description,
            "solved_count": solved_count,
            "total_count": total,
            "percent": solved_count * 100 // total if total else 0,
            "status": status,
            "next_problem": next_problem,
            "problems": problems,
        })
    return {
        "stages": stages,
        "active_stage_number": active_stage_number,
        "recommended_problem": recommended_problem,
    }


def save_mock_interview(
    duration_seconds: int, total_problems: int, solved_count: int, problems: list[dict]
) -> dict:
    completed_at = datetime.now(timezone.utc).isoformat()
    with _connection() as db:
        cursor = db.execute("""
            INSERT INTO mock_interviews (completed_at, duration_seconds, total_problems, solved_count, problems_json)
            VALUES (?, ?, ?, ?, ?)
        """, (completed_at, duration_seconds, total_problems, solved_count, json.dumps(problems)))
        return {
            "id": cursor.lastrowid,
            "completed_at": completed_at,
            "duration_seconds": duration_seconds,
            "total_problems": total_problems,
            "solved_count": solved_count,
            "problems": problems,
        }


def get_mock_interviews(limit: int = 20) -> list[dict]:
    with _connection() as db:
        rows = db.execute("SELECT * FROM mock_interviews ORDER BY id DESC LIMIT ?", (limit,))
        records = []
        for row in rows:
            record = dict(row)
            record["problems"] = json.loads(record.pop("problems_json"))
            records.append(record)
        return records


def get_problem_notes(problem_id: int) -> str:
    """Return the saved text, or an empty string for a problem without notes."""
    with _connection() as db:
        row = db.execute(
            "SELECT notes FROM problem_notes WHERE problem_id = ?", (problem_id,)
        ).fetchone()
        return row["notes"] if row is not None else ""


def save_problem_notes(problem_id: int, notes: str) -> None:
    """Save the note verbatim, or clear it when the editor is empty."""
    with _connection() as db:
        if not notes.strip():
            db.execute("DELETE FROM problem_notes WHERE problem_id = ?", (problem_id,))
            return
        db.execute("""
            INSERT INTO problem_notes (problem_id, notes) VALUES (?, ?)
            ON CONFLICT(problem_id) DO UPDATE SET notes = excluded.notes
        """, (problem_id, notes))


def get_daily_problem() -> dict | None:
    """Rotate through problems in ID order using the local calendar date."""
    with _connection() as db:
        row = db.execute("""
            SELECT * FROM problems ORDER BY id LIMIT 1
            OFFSET (? % MAX(1, (SELECT COUNT(*) FROM problems)))
        """, (date.today().toordinal(),)).fetchone()
        return _problem_dict(row) if row is not None else None


def save_submission(
    problem_id: int, code: str, passed: bool, runtime_ms: float,
    duration_seconds: int | None = None, score: str | None = None,
) -> None:
    """Record an attempt with a local ISO-8601 timestamp."""
    timestamp = datetime.now().isoformat(timespec="microseconds")
    with _connection() as db:
        db.execute("""
            INSERT INTO submissions (problem_id, code, passed, runtime_ms, submitted_at, duration_seconds, score)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (problem_id, code, int(passed), runtime_ms, timestamp, duration_seconds, score))


def export_accepted_solution(problem: dict, code: str) -> Path:
    """Write a unique, Windows-compatible source file for a saved passing attempt."""
    directory = _ensure_storage_dirs()
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", problem["slug"])[:80]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = directory / f"{problem['id']}_{slug}_{timestamp}.py"
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write(code)
    return path


def get_stats() -> dict:
    """Count distinct solved problems and consecutive passing days ending today."""
    today = date.today()
    with _connection() as db:
        counts = db.execute("""
            SELECT (SELECT COUNT(*) FROM problems) AS total,
                   COUNT(DISTINCT problem_id) AS solved
            FROM submissions WHERE passed = 1
        """).fetchone()
        days = db.execute("""
            SELECT DISTINCT substr(submitted_at, 1, 10) AS day
            FROM submissions
            WHERE passed = 1 AND submitted_at < ?
            ORDER BY day DESC
        """, ((today + timedelta(days=1)).isoformat(),))
        streak = 0
        for row in days:
            if row["day"] != (today - timedelta(days=streak)).isoformat():
                break
            streak += 1
        return {"total": counts["total"], "solved": counts["solved"], "streak": streak}


def get_submission_history(limit: int = 100) -> list[dict]:
    """Return the latest attempts across all problems, in submission order."""
    with _connection() as db:
        rows = db.execute("""
            SELECT s.id, s.problem_id, p.title, p.difficulty, p.category, s.passed,
                   s.duration_seconds, s.score, s.runtime_ms, s.submitted_at, s.code
            FROM submissions AS s
            JOIN problems AS p ON p.id = s.problem_id
            ORDER BY s.id DESC
            LIMIT ?
        """, (limit,))
        return [dict(row) for row in rows]


def get_problem_submission_history(problem_id: int) -> list[dict]:
    """Return attempts newest first, using the ID to break timestamp ties."""
    with _connection() as db:
        rows = db.execute("""
            SELECT * FROM submissions WHERE problem_id = ?
            ORDER BY submitted_at DESC, id DESC
        """, (problem_id,))
        return [dict(row) for row in rows]


def _smoke_test() -> None:
    """Exercise the public API against an empty, disposable database."""
    init_db()
    assert get_daily_problem() is None
    assert get_stats() == {"total": 0, "solved": 0, "streak": 0}
    sample = {
        "slug": "double",
        "title": "Double a Number",
        "difficulty": "Basic",
        "category": "Math",
        "description": "Return twice the input number.",
        "func_name": "double",
        "starter_code": "def double(n):\n    pass",
        "test_cases": [{"args": [4], "expected": 8}],
    }
    inserted = upsert_problem(sample)
    duplicate = upsert_problem({**sample, "title": "Changed title"})
    assert inserted and not duplicate
    problems = get_all_problems()
    assert len(problems) == 1
    problem_id = problems[0]["id"]
    assert problems[0] == {"id": problem_id, **sample, "reference_solution": None}
    assert get_all_problems("Basic") == problems
    assert get_all_problems("Hard") == []
    assert get_daily_problem() == problems[0]

    save_submission(problem_id, sample["starter_code"], False, 0.4)
    assert get_stats() == {"total": 1, "solved": 0, "streak": 0}
    assert get_problem_bank("Basic", "Unsolved") == [{**problems[0], "is_solved": False}]
    assert get_problem_bank(status="Solved") == []
    save_submission(problem_id, "def double(n): return 2 * n", True, 0.3)
    history = get_problem_submission_history(problem_id)
    assert [row["passed"] for row in history] == [1, 0]
    assert get_stats() == {"total": 1, "solved": 1, "streak": 1}
    save_submission(problem_id, sample["starter_code"], False, 0.4)
    assert get_problem_bank("Basic", "Solved") == [{**problems[0], "is_solved": True}]
    assert get_problem_bank(status="Unsolved") == []
    assert get_problem_bank("Hard", "Solved") == []

    assert get_problem_notes(problem_id) == ""
    save_problem_notes(problem_id, "Multiply by two.")
    init_db()
    assert get_problem_notes(problem_id) == "Multiply by two."
    solution = "def double(n): return 2 * n"
    assert not upsert_problem({**sample, "reference_solution": solution})
    backfill_reference_solutions([{**sample, "reference_solution": "Do not overwrite"}])
    assert get_daily_problem()["reference_solution"] == solution
    assert len(get_problem_submission_history(problem_id)) == 3
    assert export_accepted_solution(problems[0], solution).read_text(encoding="utf-8") == solution
    save_problem_notes(problem_id, "Time: O(1)\nSpace: O(1)")
    assert get_problem_notes(problem_id) == "Time: O(1)\nSpace: O(1)"
    save_problem_notes(problem_id, "")
    assert get_problem_notes(problem_id) == ""
    print("All database smoke tests passed.")

def get_analytics_data() -> dict:
    today = date.today()
    start = today - timedelta(days=89)
    daily = {(start + timedelta(days=i)).isoformat(): 0 for i in range(90)}

    with _connection() as db:
        db.execute("BEGIN")
        daily.update(db.execute("""
            SELECT substr(submitted_at, 1, 10), COUNT(*)
            FROM submissions
            WHERE passed = 1 AND submitted_at >= ? AND submitted_at < ?
            GROUP BY substr(submitted_at, 1, 10)
        """, (start.isoformat(), (today + timedelta(days=1)).isoformat())))

        def breakdown(field: str) -> list[dict]:
            rows = db.execute(f"""
                WITH solved AS (
                    SELECT DISTINCT problem_id FROM submissions WHERE passed = 1
                )
                SELECT p.{field}, COUNT(s.problem_id) AS solved, COUNT(*) AS total
                FROM problems AS p LEFT JOIN solved AS s ON s.problem_id = p.id
                GROUP BY p.{field}
                ORDER BY solved DESC, p.{field}
            """)
            return [dict(row) for row in rows]

        levels = {row["difficulty"]: row for row in breakdown("difficulty")}
        return {
            "daily_counts": daily,
            "by_difficulty": [
                levels.get(name, {"difficulty": name, "solved": 0, "total": 0})
                for name in ("Basic", "Easy", "Medium", "Hard")
            ],
            "by_category": breakdown("category"),
        }
    
if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    init_db()
    print(f"Database initialized at {DB_PATH}")
    with TemporaryDirectory() as temp_dir:
        DB_PATH = Path(temp_dir) / "data" / "dojo.db"
        _smoke_test()
