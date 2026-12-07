"""Streamlit interface for Daily Code Dojo. Run with streamlit run app.py."""

from __future__ import annotations

import ast
import sqlite3
from datetime import date, datetime
from time import sleep

import streamlit as st
from streamlit_ace import st_ace

from src.database import (
    backfill_reference_solutions,
    export_accepted_solution,
    get_daily_problem,
    get_problem_bank,
    get_problem_notes,
    get_stats,
    get_submission_history,
    init_db,
    save_problem_notes,
    save_submission,
)
from src.fetcher import SEED_PROBLEMS, fetch_from_huggingface_mbpp, seed_initial_problems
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
        # Refresh a cached daily problem if this page supplied its missing solution.
        daily = st.session_state.get("daily_problem")
        if daily and not daily.get("reference_solution"):
            for problem in get_problem_bank():
                if problem["id"] == daily["id"]:
                    daily["reference_solution"] = problem["reference_solution"]
                    break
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


def show_reference(problem: dict) -> None:
    with st.expander("Reference Solution", expanded=False):
        solution = problem.get("reference_solution")
        if not solution:
            if problem["slug"].startswith("mbpp-"):
                st.caption("Fetch this MBPP batch again to add its reference solution.")
            else:
                st.caption("No reference solution is available for this problem.")
        elif st.toggle("I'm ready to reveal the solution", key=f"reveal_{problem['id']}"):
            st.code(solution, language="python", line_numbers=True, wrap_lines=True)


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


def show_results(report: dict, func_name: str, kind: str) -> None:
    rows = report["results"]
    passed = sum(row["passed"] for row in rows)
    if kind == "custom":
        if report["error"]:
            st.error("Custom run failed.")
        else:
            st.caption(f"Completed in {report['runtime_ms']:.2f} ms · Ungraded")
            st.code(rows[0]["actual"], language="python", wrap_lines=True)
    else:
        if kind == "sample":
            status = "Samples passed" if report["all_passed"] else "Samples failed"
        else:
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
    if kind == "custom":
        return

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


def custom_call(name: str, expression: str) -> str:
    """Format a call or argument list without executing input in Streamlit."""
    try:
        call = ast.parse(f"{name}({expression})", mode="eval").body
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != name:
            raise ValueError
        if len(call.args) == 1 and not call.keywords:
            arg = call.args[0]
            if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == name:
                call = arg
        return ast.unparse(call)
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise ValueError(f"Enter a valid {name}(...) call or its arguments.") from exc


def run_editor(problem: dict, code: str, submit: bool, custom: str) -> None:
    """Route the selected action through the existing two-second runner."""
    state = st.session_state
    name = problem["func_name"]
    cases = problem["test_cases"]
    kind = "submit" if submit else "sample"
    call = ""
    if not submit and custom:
        kind = "custom"
        try:
            call = custom_call(name, custom)
        except ValueError as exc:
            state.pop("last_report", None)
            st.error(str(exc))
            return
        # The runner returns actual values for structured cases. Capture repr in
        # the worker to preserve tuples and sets, and ignore the comparison.
        name = "__dojo_custom_call"
        code += f"\n\ndef {name}():\n    return repr({call})\n"
        cases = [{"args": [], "expected": None}]
    elif not submit:
        cases = cases[:2]

    with st.spinner("Running code…"):
        report = evaluate_code(code, name, cases, timeout_sec=2.0)
    state.last_report = (kind, call, report)
    if not submit:
        return

    try:
        save_submission(problem["id"], code, report["all_passed"], report["runtime_ms"])
    except sqlite3.Error:
        report["warning"] = "The tests ran, but the submission could not be saved."
        return
    if report["all_passed"]:
        try:
            path = export_accepted_solution(problem, code)
            report["export"] = f"solutions/{path.name}"
        except OSError:
            report["warning"] = "Submission saved. Could not export the file to solutions/."
        if problem.get("is_solved") is False:
            state.just_solved_id = problem["id"]
            st.rerun()


def show_editor(problem: dict) -> None:
    state = st.session_state
    if state.get("active_problem_id") != problem["id"] or "editor" not in state:
        state.active_problem_id = problem["id"]
        state.editor = problem["starter_code"]
        state.pop("last_report", None)
        state.pop("pending_run", None)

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
    custom = st.text_input(
        "Custom input (optional)",
        key=f"custom_{problem['id']}",
        placeholder=f"Enter {problem['func_name']}(...) or just the arguments",
        max_chars=4096,
        help="Leave blank to run the first two samples. Run & Submit always uses all saved tests.",
    ).strip()
    disabled = not (code or "").strip()
    sample_col, submit_col = st.columns(2)
    sample = sample_col.button("Run Sample", width="stretch", disabled=disabled)
    submit = submit_col.button("Run & Submit", type="primary", width="stretch", disabled=disabled)
    if sample or submit:
        # Allow Ace's debounced edit to arrive before either action runs.
        state.pending_run = (problem["id"], submit)
        sleep(0.3)
        st.rerun()

    pending = state.pop("pending_run", None)
    if pending and pending[0] == problem["id"] and not disabled:
        run_editor(problem, code, pending[1], custom)

    if "last_report" in state:
        kind, call, report = state.last_report
        labels = {"submit": "Last submission", "sample": "Sample results", "custom": "Custom result"}
        st.markdown(f"**{labels[kind]}**")
        if call:
            st.code(call, language="python", wrap_lines=True)
        if kind != "submit":
            st.caption("Practice only. This run does not count as a submission.")
        if "warning" in report:
            st.warning(report["warning"])
        if "export" in report:
            st.caption(f"Exported to {report['export']}")
        show_results(report, problem["func_name"], kind)


def main() -> None:
    st.set_page_config(page_title="Daily Code Dojo", layout="wide")
    if not st.session_state.get("database_ready"):
        init_db()
        if get_stats()["total"] == 0:
            seed_initial_problems()
        else:
            backfill_reference_solutions(SEED_PROBLEMS)
        st.session_state.database_ready = True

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
            show_reference(problem)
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
