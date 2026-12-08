"""Run Daily Code Dojo submissions in a short-lived Python process.

Use only with trusted local code and tests. The timeout stops a stalled
worker, but the worker still has the current user's operating system access.
"""

from __future__ import annotations

import ast
import base64
import io
import json
import math
import os
import reprlib
import site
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
_TABLE_ROWS = 50
_TABLE_COLUMNS = 20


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


def _table_dimensions(value: object) -> tuple[int, int] | None:
    if isinstance(value, list) and value and all(
        isinstance(row, list) and row and all(cell is None or isinstance(cell, (str, bool, int, float)) for cell in row)
        for row in value
    ):
        return len(value), max(len(row) for row in value)
    if isinstance(value, dict) and value and all(isinstance(column, list) for column in value.values()):
        rows = len(next(iter(value.values())))
        if all(len(column) == rows for column in value.values()):
            return rows, len(value)
    return None


def _snapshot(value: object, *, cap_table: bool = True) -> object:
    """Freeze the output before later calls can mutate it."""
    dimensions = _table_dimensions(value) if cap_table else None
    if dimensions is not None and (dimensions[0] > _TABLE_ROWS or dimensions[1] > _TABLE_COLUMNS):
        return reprlib.repr(value)
    try:
        return json.loads(json.dumps(value, allow_nan=False))
    except (TypeError, ValueError, OverflowError, RecursionError):
        # A cell with a non-JSON value, such as a Pandas timestamp, can still be shown as text in its table.
        if dimensions is not None and isinstance(value, list):
            return [[_snapshot(cell, cap_table=False) for cell in row] for row in value]
        if dimensions is not None and isinstance(value, dict) and all(isinstance(key, str) for key in value):
            return {key: [_snapshot(cell, cap_table=False) for cell in column] for key, column in value.items()}
        return reprlib.repr(value)


def _axes(value: object):
    axes_type = getattr(sys.modules.get("matplotlib.axes"), "Axes", ())
    figure_type = getattr(sys.modules.get("matplotlib.figure"), "Figure", ())
    if isinstance(value, axes_type):
        return value
    if isinstance(value, figure_type) and value.axes:
        return value.axes[0]
    return None


def _plot_preview(value: object) -> str | None:
    figure_type = getattr(sys.modules.get("matplotlib.figure"), "Figure", ())
    ax = _axes(value)
    fig = value if isinstance(value, figure_type) else ax.figure if ax is not None else None
    if fig is None:
        return None

    import matplotlib.pyplot as plt

    try:
        with io.BytesIO() as buf:
            fig.savefig(buf, format="png", bbox_inches="tight", dpi=110)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        # A rendering failure should not affect the grade.
        return None
    finally:
        plt.close(fig)


def _native(value: object) -> object:
    """Convert scientific results into data the grading report can serialize."""
    pd = sys.modules.get("pandas")
    if pd is not None:
        if isinstance(value, pd.DataFrame):
            return _native(value.to_dict(orient="list"))
        if isinstance(value, pd.Series):
            return _native(value.tolist())
        if value is pd.NA or value is pd.NaT:
            return None
    np = sys.modules.get("numpy")
    if np is not None:
        if isinstance(value, np.ndarray):
            return _native(value.tolist())
        if isinstance(value, np.floating):
            value = float(value)
        elif isinstance(value, np.generic):
            value = value.item()
    ax = _axes(value)
    if ax is not None:
        return {"title": ax.get_title(), "xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(),
                "lines": len(ax.lines), "bars": len(ax.patches)}
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, dict):
        return {key: _native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_native(item) for item in value]
    return value


def _allclose(actual, expected, np) -> bool:
    """Compare matching table and array shapes, allowing tolerance only for numbers."""
    if isinstance(actual, dict) and isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            _allclose(actual[key], expected[key], np) for key in expected
        )
    if isinstance(actual, list) and isinstance(expected, list):
        return len(actual) == len(expected) and all(_allclose(a, b, np) for a, b in zip(actual, expected))
    if type(actual) in (int, float) and type(expected) in (int, float):
        return bool(np.isclose(actual, expected))
    return type(actual) is type(expected) and actual == expected


def _plot_details(ax, fields) -> dict:
    from matplotlib.collections import PathCollection
    from matplotlib.colors import to_hex
    from matplotlib.patches import Rectangle

    bars = [patch for patch in ax.patches if isinstance(patch, Rectangle)]
    details = {"title": ax.get_title(), "xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(),
               "num_lines": len(ax.lines), "has_legend": ax.get_legend() is not None,
               "line_y": [line.get_ydata() for line in ax.lines],
               "bar_heights": [bar.get_height() for bar in bars]}
    if "line_x" in fields:
        details["line_x"] = [line.get_xdata() for line in ax.lines]
    if "bar_positions" in fields:
        details["bar_positions"] = [[bar.get_x(), bar.get_width()] for bar in bars]
    if "bar_colors" in fields:
        details["bar_colors"] = [to_hex(bar.get_facecolor()) for bar in bars]
    if "tick_labels" in fields:
        details["tick_labels"] = [label.get_text() for label in ax.get_xticklabels()]
    if "scatter_xy" in fields:
        details["scatter_xy"] = [points.get_offsets() for points in ax.collections
                                 if isinstance(points, PathCollection)]
    if "subplots" in fields:
        details["subplots"] = [_plot_details(other, {"line_x"}) for other in ax.figure.axes if other is not ax]
    if "legend_labels" in fields:
        legend = ax.get_legend()
        details["legend_labels"] = [text.get_text() for text in legend.get_texts()] if legend else []
    return _native(details)


def _plot_matches(value: object, expected: dict) -> bool:
    import numpy as np

    ax = _axes(value)
    if ax is None or not isinstance(expected, dict):
        return False

    def same_numeric_data(actual, wanted) -> bool:
        try:
            actual, wanted = np.asarray(actual, dtype=float), np.asarray(wanted, dtype=float)
        except (TypeError, ValueError):
            return False
        return actual.shape == wanted.shape and bool(np.allclose(actual, wanted, equal_nan=True))

    details = _plot_details(ax, expected)
    if any(not _allclose(details[key], expected[key], np)
           for key in details.keys() & expected.keys() if key not in ("line_y", "bar_heights")):
        return False
    if "line_y" in expected:
        actual_lines = details["line_y"]
        wanted = expected["line_y"]
        if not isinstance(wanted, list):
            return False
        if len(actual_lines) == 1 and wanted and not isinstance(wanted[0], list):
            wanted = [wanted]
        if len(actual_lines) != len(wanted) or not all(
            same_numeric_data(actual, line) for actual, line in zip(actual_lines, wanted)
        ):
            return False
    if "bar_heights" in expected:
        if not same_numeric_data(details["bar_heights"], expected["bar_heights"]):
            return False
    return True


def _case_args(case: dict) -> list:
    args = deepcopy(case["args"])
    if case.get("pandas_args"):
        import pandas as pd
        args = [pd.DataFrame(arg) if isinstance(arg, dict) else arg for arg in args]
    if case.get("numpy_args"):
        import numpy as np
        args = [np.asarray(arg) if isinstance(arg, list) else arg for arg in args]
    return args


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
    actual = None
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
            expected = case["expected"]
            mode = case.get("compare", "exact")
            result.update(input=case["args"], expected=_snapshot(expected, cap_table=mode != "plot"), compare=mode)
            actual = function(*_case_args(case))
            native = _native(actual)
            result["actual"] = _snapshot(native, cap_table=mode != "plot")
            if mode == "plot":
                result["passed"] = _plot_matches(actual, expected)
            elif mode == "allclose":
                import numpy as np
                result["passed"] = _allclose(native, expected, np)
            else:
                result["passed"] = bool(actual == expected)
    except BaseException as exc:
        # SystemExit and KeyboardInterrupt from a submission are failures too.
        result["error"] = _error_message(exc)
    preview = _plot_preview(actual)
    if preview is not None:
        result["plot_image_base64"] = preview
    return result


def _worker() -> None:
    """Load and execute the submission only in the child interpreter."""
    os.environ.setdefault("MPLBACKEND", "Agg")
    sys.stdout = io.TextIOWrapper(
        _CappedOutput(1, "wb", closefd=False), encoding="utf-8", write_through=True
    )
    report_path = Path("results.json").resolve()
    results = []
    error = None
    try:
        request = json.loads(Path("request.json").read_text(encoding="utf-8"))
        sys.path.extend(request.get("library_paths", []))
        module = ModuleType("submission")
        sys.modules[module.__name__] = module
        source = compile(request["code"], "<submission>", "exec", dont_inherit=True)
        exec(source, module.__dict__)
        name = request["func_name"]
        # This stored name can refer to a class. Assertion tests call it from
        # the submission namespace, while argument tests call it directly.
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
    payload = json.dumps(report, allow_nan=False).encode("utf-8")
    if len(payload) > _REPORT_LIMIT and any("plot_image_base64" in row for row in results):
        excess = len(payload) - _REPORT_LIMIT
        for row in reversed(results):
            excess -= len(row.pop("plot_image_base64", ""))
            if excess <= 0:
                break
        payload = json.dumps(report, allow_nan=False).encode("utf-8")
    report_path.write_bytes(payload)


def evaluate_code(
    user_code: str, func_name: str, test_cases: list[dict], timeout_sec: float | None = None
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
        uses_libraries = any(isinstance(case, dict) and (
            case.get("numpy_args") or case.get("pandas_args") or case.get("compare") in ("allclose", "plot")
        ) for case in test_cases)
        if timeout_sec is None:
            timeout_sec = 15.0 if uses_libraries else 2.0
        if not math.isfinite(timeout_sec) or timeout_sec <= 0:
            raise ValueError("timeout_sec must be finite and positive.")

        request = {"code": user_code, "func_name": func_name, "cases": test_cases}
        if uses_libraries:
            # The isolated worker skips site startup. Add the parent's installed package directories only.
            library_paths = site.getsitepackages()
            if site.ENABLE_USER_SITE:
                library_paths.append(site.getusersitepackages())
            request["library_paths"] = [path for path in sys.path if path in library_paths]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "request.json").write_text(
                json.dumps(request, allow_nan=False), encoding="utf-8"
            )
            # Avoid forwarding application secrets in environment variables.
            keys = ("SYSTEMROOT", "WINDIR", "PATH", "LANG", "LC_ALL")
            env = {key: os.environ[key] for key in keys if key in os.environ}
            env.update(TEMP=directory, TMP=directory, TMPDIR=directory)
            if uses_libraries:
                env.update(MPLCONFIGDIR=directory, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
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
