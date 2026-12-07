"""Run Daily Code Dojo submissions in a short-lived Python process.

Use only with trusted local code and tests. The timeout stops a stalled
worker, but the worker still has the current user's operating system access.
"""

from __future__ import annotations

import ast
import io
import json
import math
import os
import reprlib
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from types import ModuleType

_STDOUT_LIMIT = 64 * 1024
_REPORT_LIMIT = 4 * 1024 * 1024


class _CappedOutput(io.FileIO):
    """Discard excess print output even if a submission loops indefinitely."""

    # One extra byte tells the parent to display the truncation marker.
    remaining = _STDOUT_LIMIT + 1

    def write(self, data: bytes) -> int:
        if self.remaining:
            written = super().write(data[:self.remaining])
            self.remaining -= written
        return len(data)


def _error_message(exc: BaseException) -> str:
    """Keep the exception type and, for syntax errors, the source line."""
    if isinstance(exc, SyntaxError):
        return f"SyntaxError: {exc.msg} (line {exc.lineno})"
    return f"RuntimeError: {type(exc).__name__}: {exc}"


def _snapshot(value: object) -> object:
    """Freeze the output before later calls can mutate it."""
    try:
        return json.loads(json.dumps(value, allow_nan=False))
    except (TypeError, ValueError, OverflowError, RecursionError):
        return reprlib.repr(value)


def _run_assertion(source: str, namespace: dict) -> None:
    """Accept the single assert statement stored by the problem fetcher."""
    tree = ast.parse(source.strip(), filename="<test>")
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assert):
        raise ValueError("Expected one assert statement.")
    code = compile(tree, "<test>", "exec", dont_inherit=True, optimize=0)
    exec(code, namespace.copy())


def _grade_case(number: int, case: dict, function: Callable, namespace: dict) -> dict:
    """Run one case and keep wrong answers distinct from execution errors."""
    result = {
        "case": number, "passed": False, "input": None,
        "expected": None, "actual": None, "error": None,
    }
    try:
        if not isinstance(case, dict):
            raise ValueError("Each test case must be a dictionary.")
        if "assert_expr" in case:
            result.update(input=case["assert_expr"], expected=True)
            try:
                _run_assertion(case["assert_expr"], namespace)
            except AssertionError as exc:
                result.update(actual=False, error=str(exc) or "Assertion failed")
            else:
                result.update(passed=True, actual=True)
        else:
            if not isinstance(case.get("args"), list) or "expected" not in case:
                raise ValueError("Expected an args list and an expected value.")
            result.update(input=case["args"], expected=case["expected"])
            actual = function(*deepcopy(case["args"]))
            result["passed"] = bool(actual == case["expected"])
            result["actual"] = _snapshot(actual)
    except BaseException as exc:
        # SystemExit and KeyboardInterrupt from a submission are failures too.
        result["error"] = _error_message(exc)
    return result


def _worker() -> None:
    """Load and execute the submission only in the child interpreter."""
    sys.stdout = io.TextIOWrapper(
        _CappedOutput(1, "wb", closefd=False), encoding="utf-8", write_through=True
    )
    report_path = Path("results.json").resolve()
    results = []
    error = None
    try:
        request = json.loads(Path("request.json").read_text(encoding="utf-8"))
        module = ModuleType("submission")
        sys.modules[module.__name__] = module
        source = compile(request["code"], "<submission>", "exec", dont_inherit=True)
        exec(source, module.__dict__)
        name = request["func_name"]
        function = module.__dict__.get(name)
        if not callable(function):
            raise NameError(f"Define a callable named {name!r}.")

        for number, case in enumerate(request["cases"], start=1):
            row = _grade_case(number, case, function, module.__dict__)
            results.append(row)
            # A false assertion has actual=False and is a normal wrong answer.
            if row["error"] and row["actual"] is None and error is None:
                error = row["error"]
    except BaseException as exc:
        error = _error_message(exc)

    report = {"results": results, "error": error}
    report_path.write_text(json.dumps(report, allow_nan=False), encoding="utf-8")


def evaluate_code(
    user_code: str, func_name: str, test_cases: list[dict], timeout_sec: float = 2.0
) -> dict:
    """Grade one submission under a single wall-clock limit, including startup.

    Return all_passed, runtime_ms, error, results and stdout. Cases are numbered
    from 1. For an assertion, input is its source and actual is its truth value.
    Wrong answers do not set the top-level error. A timeout discards the
    incomplete report but retains printed output up to the first 64 KiB.
    """
    outcome = {
        "all_passed": False, "runtime_ms": 0.0, "error": None,
        "results": [], "stdout": "",
    }
    try:
        if not isinstance(test_cases, list) or not test_cases:
            raise ValueError("Provide a nonempty list of test cases.")
        if not math.isfinite(timeout_sec) or timeout_sec <= 0:
            raise ValueError("timeout_sec must be finite and positive.")

        request = {"code": user_code, "func_name": func_name, "cases": test_cases}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "request.json").write_text(
                json.dumps(request, allow_nan=False), encoding="utf-8"
            )
            # Avoid forwarding application secrets in environment variables.
            keys = ("SYSTEMROOT", "WINDIR", "PATH", "LANG", "LC_ALL")
            env = {key: os.environ[key] for key in keys if key in os.environ}
            env.update(TEMP=directory, TMP=directory, TMPDIR=directory)
            with tempfile.TemporaryFile() as output:
                start = time.perf_counter()
                try:
                    process = subprocess.run(
                        [
                            sys.executable, "-I", "-S", "-B", "-u", "-X", "utf8",
                            str(Path(__file__).resolve()), "--worker",
                        ],
                        cwd=directory, env=env, stdin=subprocess.DEVNULL,
                        stdout=output, stderr=subprocess.DEVNULL, timeout=timeout_sec,
                    )
                finally:
                    outcome["runtime_ms"] = (time.perf_counter() - start) * 1000
                    output.seek(0)
                    data = output.read(_STDOUT_LIMIT + 1)
                    outcome["stdout"] = data[:_STDOUT_LIMIT].decode("utf-8", "replace")
                    if len(data) > _STDOUT_LIMIT:
                        outcome["stdout"] += "\n[Output truncated]"

            if process.returncode:
                raise ValueError(f"Worker exited with code {process.returncode}.")
            path = root / "results.json"
            if not path.is_file() or path.is_symlink():
                raise ValueError("Worker exited without a grading report.")
            with path.open("rb") as file:
                raw = file.read(_REPORT_LIMIT + 1)
            if len(raw) > _REPORT_LIMIT:
                raise ValueError("Grading report exceeds 4 MiB.")
            report = json.loads(raw)
            rows, error = report["results"], report["error"]
            if not isinstance(rows, list) or not (error is None or isinstance(error, str)):
                raise ValueError("Invalid grading report.")
            passed = (
                error is None and len(rows) == len(test_cases)
                and all(row["passed"] is True for row in rows)
            )
            outcome.update(all_passed=passed, error=error, results=rows)
    except subprocess.TimeoutExpired:
        outcome["error"] = "Time Limit Exceeded"
    except (OSError, ValueError, TypeError, KeyError, OverflowError,
            RecursionError, subprocess.SubprocessError) as exc:
        outcome["error"] = _error_message(exc)
    return outcome


def _self_test() -> None:
    """Check mixed test formats, wrong answers, syntax errors and timeouts."""
    cases = [
        {"args": [3], "expected": 6},
        {"assert_expr": "assert double(-2) == -4"},
    ]
    good = evaluate_code("def double(n):\n    print(n)\n    return 2 * n", "double", cases)
    assert good["all_passed"] and good["error"] is None, good
    assert good["stdout"].splitlines() == ["3", "-2"], good
    print("PASS  All tests passed and stdout was captured.")

    wrong = evaluate_code("def double(n): return 2 * abs(n)", "double", cases)
    assert not wrong["all_passed"] and wrong["error"] is None, wrong
    assert [row["passed"] for row in wrong["results"]] == [True, False], wrong
    print("PASS  Exactly one test failed.")

    syntax = evaluate_code("def double(n) return 2 * n", "double", cases)
    assert not syntax["all_passed"] and syntax["error"].startswith("SyntaxError"), syntax
    print("PASS  Syntax error reported.")

    loop = evaluate_code("def double(n):\n    while True: pass", "double", cases)
    assert not loop["all_passed"] and loop["error"] == "Time Limit Exceeded", loop
    assert 1900 <= loop["runtime_ms"] < 5000, loop
    print(f"PASS  Infinite loop stopped after {loop['runtime_ms']:.0f} ms.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        _worker()
    else:
        _self_test()
