"""Daily Code Dojo for trusted local practice. Start with python server.py."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import sqlite3
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from src import database
from src.fetcher import (
    SEED_PROBLEMS,
    fetch_more_problems,
    seed_data_science_problems,
    seed_initial_problems,
    seed_oop_problems,
)
from src.runner import evaluate_code


STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger(__name__)
ProblemId = Annotated[int, Field(gt=0, le=2**63 - 1)]
Difficulty = Literal["All", "Basic", "Easy", "Medium", "Hard"]
Status = Literal["All", "Unsolved", "Solved"]
Track = Literal["All", "Algorithms", "OOP", "Data Science", "NumPy", "Pandas", "Matplotlib", "Scikit-Learn"]


class FetchRequest(BaseModel):
    limit: int = Field(default=10, gt=0, strict=True)
    offset: int = Field(default=0, ge=0, strict=True)
    topic: Track = "All"


class AssertionCase(BaseModel):
    assert_expr: str = Field(min_length=1)


class ArgumentCase(BaseModel):
    args: list[Any]
    expected: Any = Field(...)
    numpy_args: bool = False
    pandas_args: bool = False
    compare: Literal["exact", "allclose", "plot"] = "exact"


class RunRequest(BaseModel):
    code: str = Field(min_length=1)
    func_name: str = Field(min_length=1)
    test_cases: list[AssertionCase | ArgumentCase] = Field(min_length=1)


class SubmitRequest(BaseModel):
    problem_id: ProblemId
    code: str = Field(min_length=1)
    duration_seconds: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)


class NoteRequest(BaseModel):
    content: str


class MockInterviewProblem(BaseModel):
    id: ProblemId
    title: str = Field(min_length=1)
    difficulty: Literal["Basic", "Easy", "Medium", "Hard"]
    solved: bool = Field(strict=True)
    elapsed_seconds: int = Field(ge=0, strict=True)


class MockInterviewRequest(BaseModel):
    duration_seconds: int = Field(ge=0, le=2**63 - 1, strict=True)
    total_problems: int = Field(gt=0, strict=True)
    solved_count: int = Field(ge=0, strict=True)
    problems: list[MockInterviewProblem]

    @model_validator(mode="after")
    def validate_counts(self):
        if self.total_problems != len(self.problems):
            raise ValueError("Total problems must match the number of problem entries.")
        if self.solved_count != sum(problem.solved for problem in self.problems):
            raise ValueError("Solved count must match the number of solved problem entries.")
        return self


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    database.init_db()
    if database.get_stats()["total"] == 0:
        seed_initial_problems()
    else:
        database.backfill_reference_solutions(SEED_PROBLEMS)
        seed_oop_problems()
        seed_data_science_problems()
    yield


app = FastAPI(title="Daily Code Dojo", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR, check_dir=False), name="static")


@app.exception_handler(sqlite3.Error)
async def database_error(request: Request, exc: sqlite3.Error) -> JSONResponse:
    logger.exception("Database operation failed on %s", request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Database operation failed."})


def require_problem(problem_id: int) -> dict:
    # Reuse the database module's connection and test-case decoder for one indexed lookup.
    with database._connection() as db:
        row = db.execute("SELECT * FROM problems WHERE id = ?", (problem_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Problem not found.")
    return database._problem_dict(row)


@app.get("/", response_class=FileResponse)
def index() -> FileResponse:
    page = STATIC_DIR / "index.html"
    if not page.is_file():
        raise HTTPException(status_code=404, detail="The file static/index.html is missing.")
    return FileResponse(page, media_type="text/html")


@app.get("/api/stats")
def stats() -> dict:
    return database.get_stats()


@app.get("/api/daily")
def daily() -> dict | None:
    return database.get_daily_problem()


@app.get("/api/problems")
def problems(difficulty: Difficulty = "All", status: Status = "All", track: Track = "All") -> list[dict]:
    return database.get_problem_bank(difficulty, status, track)


@app.get("/api/roadmap")
def roadmap() -> dict:
    return database.get_roadmap_progress()


@app.post("/api/mock-interviews", status_code=201)
def save_mock_interview(body: MockInterviewRequest) -> dict:
    return database.save_mock_interview(**body.model_dump())


@app.get("/api/mock-interviews")
def mock_interviews() -> list[dict]:
    return database.get_mock_interviews()


@app.post("/api/fetch")
def fetch(body: FetchRequest) -> dict[str, int]:
    added = fetch_more_problems(count=body.limit, topic=body.topic, offset=body.offset)
    return {"added": added}


@app.post("/api/run")
def run(body: RunRequest) -> dict:
    cases = [case.model_dump() for case in body.test_cases]
    return evaluate_code(body.code, body.func_name, cases)


@app.post("/api/submit")
def submit(body: SubmitRequest) -> dict:
    problem = require_problem(body.problem_id)
    report = evaluate_code(body.code, problem["func_name"], problem["test_cases"])
    passed = report["all_passed"]
    total_cases = len(problem["test_cases"])
    passed_cases = sum(row["passed"] is True for row in report["results"])
    percent = round(100 * passed_cases / total_cases) if total_cases else 0
    score = f"{passed_cases}/{total_cases} ({percent}%)"
    database.save_submission(body.problem_id, body.code, passed, report["runtime_ms"],
                             duration_seconds=body.duration_seconds, score=score)
    report["exported_path"] = None
    if passed:
        try:
            path = database.export_accepted_solution(problem, body.code)
            report["exported_path"] = f"solutions/{path.name}"
        except OSError:
            logger.exception("Could not export the solution for problem %s", body.problem_id)
            report["warning"] = "Submission saved, but the solution file could not be exported."
    return report


@app.get("/api/history")
def submission_history() -> list[dict]:
    return database.get_submission_history()


@app.get("/api/problems/{problem_id}/history")
def history(problem_id: ProblemId) -> list[dict]:
    require_problem(problem_id)
    return database.get_problem_submission_history(problem_id)


@app.get("/api/problems/{problem_id}/note")
def read_note(problem_id: ProblemId) -> dict[str, str]:
    require_problem(problem_id)
    return {"content": database.get_problem_notes(problem_id)}


@app.post("/api/problems/{problem_id}/note")
def write_note(problem_id: ProblemId, body: NoteRequest) -> dict[str, str]:
    require_problem(problem_id)
    database.save_problem_notes(problem_id, body.content)
    return {"content": database.get_problem_notes(problem_id)}

@app.get("/api/analytics")
def analytics() -> dict:
    return database.get_analytics_data()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
