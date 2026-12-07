"""Streamlit interface for Daily Code Dojo. Run with streamlit run app.py."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from time import sleep

import streamlit as st
from streamlit_ace import st_ace

from src.database import (
    get_daily_problem,
    get_problem_bank,
    get_problem_notes,
    get_stats,
    get_submission_history,
    init_db,
    save_problem_notes,
    save_submission,
)
from src.fetcher import fetch_from_huggingface_mbpp, seed_initial_problems
from src.runner import evaluate_code


DAILY = "Today's Daily Challenge"
BANK = "Problem Bank"
LEVEL_COLORS = {"Basic": "blue", "Easy": "green", "Medium": "orange", "Hard": "red"}
PAGE_SIZE = 10


def show_progress() -> None:
    stats = get_stats()
    solved, streak = st.columns(2)
    solved.metric("Solved", f"{stats['solved']}/{stats['total']}", border=True)
    days = stats["streak"]
    streak.metric("Daily Streak", f"{days} {'day' if days == 1 else 'days'}", border=True)


def fetch_problems() -> None:
    offset = st.session_state.setdefault("mbpp_offset", 0)
    if st.button("Fetch 10 More Problems", width="stretch"):
        with st.spinner("Fetching problems from Hugging Face…"):
            added = fetch_from_huggingface_mbpp(limit=PAGE_SIZE, offset=offset)
        # Duplicate and invalid rows still occupy positions in the source dataset.
        st.session_state.mbpp_offset = offset + PAGE_SIZE
        if added:
            st.success(f"Added {added} new {'problem' if added == 1 else 'problems'}.")
        else:
            st.info("No problems were added. This batch may be unavailable or already saved.")


def select_problem() -> dict | None:
    mode = st.radio("Practice mode", [DAILY, BANK])
    if mode == DAILY:
        # Importing new rows changes the database rotation. Keep today's work open.
        today = date.today()
        if st.session_state.get("daily_date") != today:
            st.session_state.daily_problem = get_daily_problem()
            st.session_state.daily_date = today
        return st.session_state.daily_problem

    state = st.session_state
    level = st.selectbox("Difficulty", ["All", *LEVEL_COLORS])
    solved_id = state.pop("just_solved_id", None)
    if solved_id is not None and state.get("bank_status") == "Unsolved":
        # Keep the accepted solution and its notes open for review.
        state.bank_status = "All"
        st.caption("Status changed to All so you can review your solution.")
    status = st.selectbox("Status", ["All", "Unsolved", "Solved"], key="bank_status")
    by_id = {p["id"]: p for p in get_problem_bank(level, status)}
    if not by_id:
        return None

    def problem_label(problem_id: int) -> str:
        problem = by_id[problem_id]
        prefix = "✓ " if problem["is_solved"] else ""
        return f"{prefix}{problem_id}. {problem['title']}"

    if solved_id in by_id:
        state.bank_problem_id = solved_id
    elif state.get("bank_problem_id") not in by_id:
        state.pop("bank_problem_id", None)
    selected_id = st.selectbox(
        "Problem", list(by_id), format_func=problem_label, key="bank_problem_id"
    )
    return by_id[selected_id]


def function_call(name: str, args: list) -> str:
    return f"{name}({', '.join(map(repr, args))})"


def show_problem(problem: dict) -> None:
    st.subheader(problem["title"])
    level = problem["difficulty"]
    with st.container(horizontal=True):
        st.badge(level, color=LEVEL_COLORS[level])
        st.badge(problem["category"], color="gray")
    st.markdown(problem["description"])
    st.markdown("**Sample tests**")
    for case in problem["test_cases"][:2]:
        if "assert_expr" in case:
            sample = case["assert_expr"]
        else:
            call = function_call(problem["func_name"], case["args"])
            sample = f"assert {call} == {case['expected']!r}"
        st.code(sample, language="python", wrap_lines=True)


def show_notes(problem_id: int) -> None:
    """Keep unsaved drafts separate when switching between problems."""
    with st.expander("Personal Notes"):
        drafts = st.session_state.setdefault("note_drafts", {})
        key = f"notes_{problem_id}"
        if key not in st.session_state:
            st.session_state[key] = (
                drafts[problem_id] if problem_id in drafts else get_problem_notes(problem_id)
            )

        def remember_draft() -> None:
            drafts[problem_id] = st.session_state[key]

        notes = st.text_area(
            "Notes",
            key=key,
            on_change=remember_draft,
            height=180,
            label_visibility="collapsed",
            placeholder="Algorithm idea\nTime complexity\nSpace complexity\nLessons learned",
        )
        if st.button("Save Notes", key=f"save_notes_{problem_id}"):
            try:
                save_problem_notes(problem_id, notes)
            except sqlite3.Error:
                st.error("Could not save your notes. Your draft is still here. Try again.")
            else:
                drafts.pop(problem_id, None)
                st.success("Notes saved." if notes.strip() else "Notes cleared.")
        elif problem_id in drafts:
            st.caption("Unsaved changes. Save your notes before closing this session.")


def history_label(attempt: dict) -> str:
    when = datetime.fromisoformat(attempt["submitted_at"])
    status = "Accepted" if attempt["passed"] else "Failed"
    runtime = attempt["runtime_ms"]
    return f"#{attempt['id']} · {status} · {runtime:.2f} ms · {when:%Y-%m-%d %H:%M:%S}"


def show_history(problem_id: int) -> None:
    history = get_submission_history(problem_id)
    with st.expander(f"Submission history ({len(history)})"):
        if not history:
            st.caption("Your submissions for this problem will appear here.")
            return
        attempt = st.selectbox("View submission", history, format_func=history_label)
        st.code(attempt["code"], language="python", line_numbers=True, wrap_lines=True)


def show_results(report: dict, func_name: str) -> None:
    rows = report["results"]
    passed = sum(row["passed"] for row in rows)
    status = "Accepted" if report["all_passed"] else "Failed"
    summary = f"**{status}** · {report['runtime_ms']:.2f} ms"
    if rows:
        summary += f" · {passed}/{len(rows)} tests passed"
    banner = st.success if report["all_passed"] else st.error
    banner(summary)
    if report["error"]:
        st.code(report["error"], language=None, wrap_lines=True)
    if report["stdout"]:
        st.markdown("**Console Output**")
        st.code(report["stdout"], language=None, wrap_lines=True)

    first_failure = next((row["case"] for row in rows if not row["passed"]), None)
    for row in rows:
        verdict = "Passed" if row["passed"] else "Failed"
        with st.expander(
            f"Test {row['case']} · {verdict}", expanded=row["case"] == first_failure
        ):
            if isinstance(row["input"], str):
                st.code(row["input"], language="python", wrap_lines=True)
            elif isinstance(row["input"], list):
                call = function_call(func_name, row["input"])
                details = f"{call}\nExpected: {row['expected']!r}"
                if not row["error"]:
                    details += f"\nActual:   {row['actual']!r}"
                st.code(details, language=None, wrap_lines=True)
            if row["error"]:
                st.code(row["error"], language=None, wrap_lines=True)


def show_editor(problem: dict) -> None:
    state = st.session_state
    if state.get("active_problem_id") != problem["id"] or "editor" not in state:
        state.active_problem_id = problem["id"]
        state.editor = problem["starter_code"]
        state.pop("last_report", None)
        state.pop("pending_submit", None)

    st.subheader("Python editor")
    code = st_ace(
        value=state.editor,
        key=f"ace_{problem['id']}",
        language="python",
        theme="monokai",
        keybinding="vscode",
        height=350,
        tab_size=4,
        font_size=14,
        show_gutter=True,
        show_print_margin=False,
        wrap=False,
        auto_update=True,
    )
    if code is not None:
        state.editor = code

    st.caption("2-second time limit. Only run code and tests you trust on this computer.")
    if st.button("Run & Submit", type="primary", disabled=not (code or "").strip()):
        # Ace sends edits after 200 ms. Let the latest edit trigger the grading rerun.
        state.pending_submit = problem["id"]
        sleep(0.3)
        st.rerun()

    if state.pop("pending_submit", None) == problem["id"] and code and code.strip():
        with st.spinner("Running tests…"):
            report = evaluate_code(
                code, problem["func_name"], problem["test_cases"], timeout_sec=2.0
            )
            state.last_report = report
            try:
                save_submission(problem["id"], code, report["all_passed"], report["runtime_ms"])
            except sqlite3.Error:
                st.warning("The tests ran, but the submission could not be saved.")
            else:
                if report["all_passed"] and problem.get("is_solved") is False:
                    # Refresh the bank label only after the first saved pass.
                    state.just_solved_id = problem["id"]
                    st.rerun()

    if "last_report" in state:
        st.markdown("**Last submission**")
        show_results(state.last_report, problem["func_name"])


def main() -> None:
    st.set_page_config(page_title="Daily Code Dojo", layout="wide")
    init_db()
    if get_stats()["total"] == 0:
        seed_initial_problems()

    st.title("Daily Code Dojo")
    with st.sidebar:
        st.subheader("Your progress")
        progress = st.container()
        fetch_problems()
        st.divider()
        problem = select_problem()

    if problem is None:
        st.info("No problems match these filters. Try another difficulty or status.")
    else:
        left, right = st.columns([1, 1.3], gap="large")
        with left:
            show_problem(problem)
            show_notes(problem["id"])
        with right:
            show_editor(problem)
        # Read after grading so the new attempt appears on the same run.
        with left:
            show_history(problem["id"])
    with progress:
        show_progress()


if __name__ == "__main__":
    try:
        main()
    except (sqlite3.Error, OSError):
        st.error("Could not access the local database. Check that the data folder is writable.")
