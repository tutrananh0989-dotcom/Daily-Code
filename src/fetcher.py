"""Seed and import Python exercises for Daily Code Dojo.

All entry points return the number of newly inserted slugs. Remote Python
source and assertions are treated as data and never executed here.
"""

from __future__ import annotations

import ast
import json
import keyword
import logging
import re
from collections.abc import Callable
from textwrap import dedent, indent
from urllib.parse import urlsplit

import requests

if __package__:
    from .database import get_stats, init_db, upsert_problem
else:  # Also support "python src/fetcher.py".
    from database import get_stats, init_db, upsert_problem


_LOG = logging.getLogger(__name__)
_ROWS_URL = "https://datasets-server.huggingface.co/rows"
_MBPP_ID = "google-research-datasets/mbpp"
_TIMEOUT = (10, 15)  # Connection and read timeouts in seconds.
_LEVELS = ("Basic", "Easy", "Medium", "Hard")
_HEADER = re.compile(
    r"^def[ \t]+([A-Za-z_]\w*)\s*\((.*?)\)\s*(?:->\s*[^:\n]+)?\s*:",
    re.MULTILINE | re.DOTALL,
)


def _seed(title: str, difficulty: str, category: str, signature: str,
          description: str, cases: list[tuple], solution_body: str) -> dict:
    name = signature.split("(", 1)[0]
    body = indent(dedent(solution_body).strip(), "    ")
    return {
        "slug": name.replace("_", "-"),
        "title": title,
        "difficulty": difficulty,
        "category": category,
        "description": description,
        "func_name": name,
        "starter_code": f"def {signature}:\n    pass\n",
        "reference_solution": f"def {signature}:\n{body}\n",
        "test_cases": [{"args": args, "expected": result} for args, result in cases],
    }


SEED_PROBLEMS = (
    _seed(
        "Sum of Digits", "Basic", "Math", "sum_digits(n)",
        "Return the sum of the decimal digits of the integer n. Ignore its sign. "
        "For example, -204 gives 2 + 0 + 4 = 6.",
        [([0], 0), ([-204], 6), ([9876], 30), ([10001], 2)],
        "return sum(int(digit) for digit in str(abs(n)))",
    ),
    _seed(
        "Count Vowels", "Basic", "Strings", "count_vowels(text)",
        "Count the letters a, e, i, o and u in text, including uppercase forms. "
        "Ignore all other characters, including y.",
        [([""], 0), (["Python"], 1), (["A quick fox!"], 4), (["AEIOUaeiou"], 10)],
        'return sum(char in "aeiouAEIOU" for char in text)',
    ),
    _seed(
        "First Unique Character", "Easy", "Hash Tables", "first_unique_index(text)",
        "Return the zero-based index of the first character that occurs exactly "
        "once in text. Treat uppercase and lowercase as distinct. Return -1 if "
        "there is no such character.",
        [(["swiss"], 1), (["aabb"], -1), (["Aa"], 0), ([""], -1)],
        """
        from collections import Counter

        counts = Counter(text)
        for index, char in enumerate(text):
            if counts[char] == 1:
                return index
        return -1
        """,
    ),
    _seed(
        "Move Zeros to the End", "Easy", "Arrays", "move_zeros(numbers)",
        "Return a list with all zeros moved to the end of the integer list "
        "numbers. Preserve the relative order of the nonzero values and keep "
        "the original number of zeros.",
        [([[0, 3, 0, -2, 3]], [3, -2, 3, 0, 0]), ([[]], []),
         ([[0, 0]], [0, 0]), ([[1, 2]], [1, 2])],
        """
        nonzero = [number for number in numbers if number != 0]
        return nonzero + [0] * (len(numbers) - len(nonzero))
        """,
    ),
    _seed(
        "Merge Overlapping Intervals", "Medium", "Sorting", "merge_intervals(intervals)",
        "Each pair [start, end] describes a closed interval with start <= end. "
        "Merge all overlapping intervals, including those sharing an endpoint. "
        "Return the resulting pairs in increasing order of start. The input "
        "may be unsorted. Aim for O(n log n) time.",
        [([[[8, 9], [1, 4], [3, 6]]], [[1, 6], [8, 9]]),
         ([[[1, 3], [3, 5], [2, 4]]], [[1, 5]]),
         ([[[-3, 7], [0, 1]]], [[-3, 7]]), ([[]], [])],
        """
        merged = []
        for start, end in sorted(intervals):
            if not merged or start > merged[-1][1]:
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)
        return merged
        """,
    ),
    _seed(
        "Longest Substring Without Repeats", "Medium", "Sliding Window",
        "longest_unique_length(text)",
        "Return the length of the longest contiguous substring of text with "
        "no repeated characters. Matching is case-sensitive. Aim for O(n) time.",
        [(["abcabcbb"], 3), (["abba"], 2), ([""], 0), (["pwwkew"], 3)],
        """
        last_seen = {}
        left = best = 0
        for right, char in enumerate(text):
            if char in last_seen:
                left = max(left, last_seen[char] + 1)
            last_seen[char] = right
            best = max(best, right - left + 1)
        return best
        """,
    ),
    _seed(
        "Minimum Covering Substring", "Hard", "Sliding Window",
        "minimum_window(text, target)",
        "Return the shortest contiguous substring of text containing every "
        "character of target with its required multiplicity. Matching is "
        "case-sensitive. Break ties by choosing the earliest start. Return "
        "an empty string if target is empty or coverage is impossible. "
        "Aim for O(len(text) + len(target)) time.",
        [(["ADOBECODEBANC", "ABC"], "BANC"), (["ABAAC", "AA"], "AA"),
         (["abxba", "ab"], "ab"), (["a", "aa"], ""), (["abc", ""], "")],
        """
        from collections import Counter

        if not target:
            return ""

        needed = Counter(target)
        missing = len(target)
        left = best_start = 0
        best_length = len(text) + 1

        for right, char in enumerate(text):
            if needed[char] > 0:
                missing -= 1
            needed[char] -= 1

            # Shrink a complete window until it loses a required character.
            while missing == 0:
                length = right - left + 1
                if length < best_length:
                    best_start, best_length = left, length
                outgoing = text[left]
                needed[outgoing] += 1
                if needed[outgoing] > 0:
                    missing += 1
                left += 1

        if best_length > len(text):
            return ""
        return text[best_start:best_start + best_length]
        """,
    ),
    _seed(
        "Largest Rectangle in a Histogram", "Hard", "Monotonic Stack",
        "largest_rectangle(heights)",
        "The nonnegative integers in heights give the heights of adjacent "
        "unit-width bars. Return the largest rectangular area that fits under "
        "a contiguous run of bars. The rectangle rests on the baseline. "
        "Return 0 for an empty histogram. Aim for O(n) time.",
        [([[2, 1, 5, 6, 2, 3]], 10), ([[4, 4, 4]], 12),
         ([[1, 2, 3, 4]], 6), ([[2, 0, 2]], 2), ([[]], 0)],
        """
        stack = []
        best = 0
        # A final zero closes every rectangle still on the stack.
        for index, height in enumerate(heights + [0]):
            start = index
            while stack and stack[-1][1] > height:
                start, previous = stack.pop()
                best = max(best, previous * (index - start))
            if not stack or stack[-1][1] < height:
                stack.append((start, height))
        return best
        """,
    ),
)


def _science_seed(library: str, title: str, difficulty: str, signature: str,
                  description: str, cases: list[tuple], solution: str) -> dict:
    imports = {
        "NumPy": "import numpy as np",
        "Pandas": "import pandas as pd",
        "Matplotlib": "import numpy as np\nimport matplotlib.pyplot as plt",
        "Scikit-Learn": "import numpy as np\nfrom sklearn import linear_model, metrics, preprocessing",
    }
    problem = _seed(title, difficulty, f"Data Science - {library}", signature, description, cases, solution)
    for field in ("starter_code", "reference_solution"):
        problem[field] = imports[library] + "\n\n\n" + problem[field]
    for case in problem["test_cases"]:
        case["pandas_args" if library == "Pandas" else "numpy_args"] = True
        case["compare"] = "plot" if library == "Matplotlib" else "allclose"
    return problem


DATA_SCIENCE_PROBLEMS = (
    _science_seed(
        "NumPy", "Column Sums", "Basic", "column_sums(matrix)",
        "Return a one-dimensional array with the sum of each column in the two-dimensional input.",
        [([[[1, 2], [3, 4]]], [4, 6]), ([[[0, -2, 5]]], [0, -2, 5]),
         ([[[-1], [1], [2]]], [2])],
        "return matrix.sum(axis=0)",
    ),
    _science_seed(
        "NumPy", "Reshape a Vector", "Basic", "reshape_vector(values, rows)",
        "Reshape the one-dimensional array into the requested number of rows in row-major order. "
        "The input length is divisible by the positive row count.",
        [([[1, 2, 3, 4, 5, 6], 2], [[1, 2, 3], [4, 5, 6]]),
         ([[-3, 8, 0], 3], [[-3], [8], [0]]), ([[4, 2], 1], [[4, 2]])],
        "return values.reshape(rows, -1)",
    ),
    _science_seed(
        "NumPy", "Center Each Row", "Easy", "center_rows(matrix)",
        "Subtract each row's mean from every value in that row. Return an array of the same shape.",
        [([[[1, 3], [2, 6]]], [[-1, 1], [-2, 2]]), ([[[1, 1, 1]]], [[0, 0, 0]]),
         ([[[-4, 0, 1], [2, 3, 4]]], [[-3, 1, 2], [-1, 0, 1]])],
        "return matrix - matrix.mean(axis=1, keepdims=True)",
    ),
    _science_seed(
        "NumPy", "Scale Columns by a Vector", "Easy", "scale_columns(matrix, weights)",
        "Multiply each column of the matrix by its corresponding weight. Return the scaled matrix.",
        [([[[1, 2], [3, 4]], [10, 0.5]], [[10, 1], [30, 2]]),
         ([[[2, 4, 8]], [-1, 0, 2]], [[-2, 0, 16]]), ([[[-1], [2]], [3]], [[-3], [6]])],
        "return matrix * weights",
    ),
    _science_seed(
        "NumPy", "Clip Sensor Readings", "Easy", "clip_readings(values, low, high)",
        "Replace values below low with low and values above high with high. Preserve the array shape.",
        [([[-3, 0, 4, 9], 0, 5], [0, 0, 4, 5]), ([[[-2, 2], [8, 1]], -1, 2], [[-1, 2], [2, 1]]),
         ([[2, 3], 2, 2], [2, 2])],
        "return np.clip(values, low, high)",
    ),
    _science_seed(
        "NumPy", "Pairwise Squared Distances", "Medium", "pairwise_squared_distances(a, b)",
        "Rows in a and b represent points in the same number of dimensions. Return a matrix where "
        "entry (i, j) is the squared Euclidean distance between row i of a and row j of b.",
        [([[[0, 0], [1, 2]], [[1, 0], [1, 2]]], [[1, 5], [4, 0]]),
         ([[[2]], [[0], [5], [2]]], [[4, 9, 0]]), ([[[1, 1], [-1, -1]], [[0, 0]]], [[2], [2]])],
        "return ((a[:, None, :] - b[None, :, :]) ** 2).sum(axis=2)",
    ),
    _science_seed(
        "NumPy", "Matrix Multiplication", "Medium", "multiply_matrices(left, right)",
        "Return the matrix product left @ right. The columns of left match the rows of right.",
        [([[[1, 2], [3, 4]], [[2, 0], [1, 2]]], [[4, 4], [10, 8]]),
         ([[[1, 2, 3]], [[2], [1], [-1]]], [[1]]),
         ([[[1], [-2]], [[4, 0]]], [[4, 0], [-8, 0]])],
        "return left @ right",
    ),
    _science_seed(
        "NumPy", "Boolean Aggregation", "Medium", "count_in_range(matrix, low, high)",
        "Count the entries in each row that belong to the inclusive interval from low to high.",
        [([[[1, 3, 5], [0, 2, 9]], 1, 3], [2, 1]),
         ([[[-2, 0], [0, 0]], 0, 0], [1, 2]), ([[[7, 8, 9]], 0, 1], [0])],
        "return ((matrix >= low) & (matrix <= high)).sum(axis=1)",
    ),
    _science_seed(
        "Pandas", "Filter & Derived Column", "Basic", "filter_and_double(frame, threshold)",
        "Keep rows where value is at least threshold. Preserve their order and all input columns, "
        "and add a doubled column equal to twice value. Return the resulting DataFrame.",
        [([{"item": ["a", "b", "c"], "value": [2, 5, 3]}, 3],
          {"item": ["b", "c"], "value": [5, 3], "doubled": [10, 6]}),
         ([{"item": ["x"], "value": [1]}, 2], {"item": [], "value": [], "doubled": []}),
         ([{"item": ["a", "b"], "value": [-2, 1]}, -2],
          {"item": ["a", "b"], "value": [-2, 1], "doubled": [-4, 2]})],
        """
        filtered = frame.loc[frame["value"] >= threshold]
        return filtered.assign(doubled=filtered["value"] * 2)
        """,
    ),
    _science_seed(
        "Pandas", "GroupBy & Multi-Metric Summary", "Easy", "summarize_groups(frame)",
        "Group by category and return a DataFrame with columns category, mean, and count, sorted by category. "
        "Compute the mean and non-missing count of value in each group.",
        [([{"category": ["b", "a", "b"], "value": [2, 9, 4]}],
          {"category": ["a", "b"], "mean": [9, 3], "count": [1, 2]}),
         ([{"category": ["x", "x", "x"], "value": [1, None, 2]}],
          {"category": ["x"], "mean": [1.5], "count": [2]}),
         ([{"category": ["c", "a", "c"], "value": [None, -2, None]}],
          {"category": ["a", "c"], "mean": [-2, None], "count": [1, 0]})],
        'return frame.groupby("category", as_index=False)["value"].agg(mean="mean", count="count")',
    ),
    _science_seed(
        "Pandas", "Missing Value Imputation", "Medium", "impute_medians(frame)",
        "Fill missing values in each numeric column with that column's median. Preserve non-missing values, "
        "row order, and all non-numeric columns. Leave missing values in place when no median exists.",
        [([{"a": [1, None, 5], "label": ["x", None, "z"]}],
          {"a": [1, 3, 5], "label": ["x", None, "z"]}),
         ([{"a": [None, 2, 3], "b": [5, None, 9]}], {"a": [2.5, 2, 3], "b": [5, 7, 9]}),
         ([{"label": ["x", None], "a": [None, None], "b": [3, 4]}],
          {"label": ["x", None], "a": [None, None], "b": [3, 4]})],
        """
        medians = frame.select_dtypes(include="number").median()
        return frame.fillna(medians)
        """,
    ),
    _science_seed(
        "Pandas", "DataFrame Merge & Top-N Ranking", "Medium", "rank_matches(items, scores, k)",
        "Inner-join items (id, name) and scores (id, score) on id. Return the first k rows, ordered by "
        "descending score and ascending id for ties, with columns id, name, and score.",
        [([{"id": [1, 2, 3], "name": ["a", "b", "c"]}, {"id": [2, 3, 4], "score": [7, 9, 20]}, 1],
          {"id": [3], "name": ["c"], "score": [9]}),
         ([{"id": [2, 1], "name": ["b", "a"]}, {"id": [2, 1], "score": [4, 4]}, 3],
          {"id": [1, 2], "name": ["a", "b"], "score": [4, 4]}),
         ([{"id": [1], "name": ["a"]}, {"id": [9], "score": [12]}, 2], {"id": [], "name": [], "score": []})],
        """
        joined = pd.merge(items, scores, on="id", how="inner")
        return joined.sort_values(["score", "id"], ascending=[False, True]).head(k)
        """,
    ),
    _science_seed(
        "Matplotlib", "Multi-Line Trend Plot", "Basic", "trend_plot(x, series_a, series_b)",
        "Create one Axes with plt.subplots(). Plot the two series against x in input order, label them A and B, "
        "set the title to Trends, x label to Time, and y label to Value. Show the legend and return the Axes.",
        [([[0, 1, 2], [1, 2, 3], [3, 2, 1]],
          {"title": "Trends", "xlabel": "Time", "ylabel": "Value", "num_lines": 2,
           "line_y": [[1, 2, 3], [3, 2, 1]], "has_legend": True}),
         ([[1], [4], [-1]], {"title": "Trends", "xlabel": "Time", "ylabel": "Value", "num_lines": 2,
                             "line_y": [[4], [-1]], "has_legend": True}),
         ([[2, 5], [0, 0.5], [-2, 5]], {"title": "Trends", "xlabel": "Time", "ylabel": "Value", "num_lines": 2,
                                        "line_y": [[0, 0.5], [-2, 5]], "has_legend": True})],
        """
        fig, ax = plt.subplots()
        ax.plot(x, series_a, label="A")
        ax.plot(x, series_b, label="B")
        ax.set(title="Trends", xlabel="Time", ylabel="Value")
        ax.legend()
        return ax
        """,
    ),
    _science_seed(
        "Matplotlib", "Category Bar Chart", "Easy", "category_bars(categories, values)",
        "Plot a vertical bar for each category and value in input order. Set the title to Category Totals "
        "and the y-axis label to Total. Return the Axes.",
        [([["A", "B"], [2, 5]], {"title": "Category Totals", "ylabel": "Total", "bar_heights": [2, 5]}),
         ([["One"], [-3]], {"title": "Category Totals", "ylabel": "Total", "bar_heights": [-3]}),
         ([["X", "Y", "Z"], [0, 1.5, 4]], {"title": "Category Totals", "ylabel": "Total", "bar_heights": [0, 1.5, 4]})],
        """
        fig, ax = plt.subplots()
        ax.bar(categories, values)
        ax.set(title="Category Totals", ylabel="Total")
        return ax
        """,
    ),
    _science_seed(
        "Matplotlib", "Normalized Signal Overlay", "Medium", "signal_overlay(values)",
        "Plot the raw signal and then its min-max normalization against zero-based sample indices. "
        "Use zeros for a constant signal. Set the title to Signal Overlay, label the curves Raw and Normalized, "
        "show the legend, and return the Axes. The signal is non-empty.",
        [([[2, 4, 6]], {"title": "Signal Overlay", "num_lines": 2, "line_y": [[2, 4, 6], [0, 0.5, 1]], "has_legend": True}),
         ([[5, 5]], {"title": "Signal Overlay", "num_lines": 2, "line_y": [[5, 5], [0, 0]], "has_legend": True}),
         ([[-2, 2, -1]], {"title": "Signal Overlay", "num_lines": 2, "line_y": [[-2, 2, -1], [0, 1, 0.25]], "has_legend": True})],
        """
        span = np.ptp(values.astype(float))
        normalized = (values - values.min()) / span if span else np.zeros_like(values)
        fig, ax = plt.subplots()
        ax.plot(values, label="Raw")
        ax.plot(normalized, label="Normalized")
        ax.set_title("Signal Overlay")
        ax.legend()
        return ax
        """,
    ),
    _science_seed(
        "Scikit-Learn", "StandardScaler Feature Scaling", "Basic", "scale_test_features(X_train, X_test)",
        "Fit preprocessing.StandardScaler on X_train only. Return the transformed X_test as a two-dimensional array.",
        [([[[0, 10], [2, 14]], [[1, 12], [3, 16]]], [[0, 0], [2, 2]]),
         ([[[4], [4]], [[3], [8]]], [[-1], [4]]),
         ([[[-1, 0], [1, 2]], [[-1, 3]]], [[-1, 2]])],
        "return preprocessing.StandardScaler().fit(X_train).transform(X_test)",
    ),
    _science_seed(
        "Scikit-Learn", "Ridge Regression Prediction & RMSE", "Medium", "ridge_rmse(X_train, y_train, X_test, y_test)",
        "Fit linear_model.Ridge(alpha=1.0) on the training features and targets. Predict X_test and return "
        "the root mean squared error against y_test as a scalar.",
        [([[[0], [1], [2]], [0, 2, 4], [[0], [3]], [0, 6]], 10**0.5 / 3),
         ([[[0], [4], [6]], [5, 5, 5], [[1], [2]], [4, 6]], 1.0),
         ([[[-1, 0], [1, 0], [0, -1], [0, 1]], [-2, 2, -3, 3], [[3, 1], [0, 2]], [6, 0]], 8**0.5)],
        """
        model = linear_model.Ridge(alpha=1.0).fit(X_train, y_train)
        return np.sqrt(metrics.mean_squared_error(y_test, model.predict(X_test)))
        """,
    ),
    _science_seed(
        "Scikit-Learn", "Logistic Classification Accuracy", "Medium",
        "logistic_accuracy(X_train, y_train, X_test, y_test)",
        "Fit linear_model.LogisticRegression(max_iter=500) on the training set, then return the fraction of "
        "correct predictions on X_test against y_test.",
        [([[[-3], [-1], [1], [3]], [0, 0, 1, 1], [[-2], [2]], [0, 1]], 1.0),
         ([[[-3], [-1], [1], [3]], ["low", "low", "high", "high"],
           [[-4], [-2], [2], [4]], ["low", "high", "high", "high"]], 0.75),
         ([[[-2, 0], [-1, 1], [1, 1], [2, 0]], [1, 1, 0, 0], [[-3, 1], [3, 0], [1, 0]], [0, 0, 1]], 1 / 3)],
        """
        model = linear_model.LogisticRegression(max_iter=500).fit(X_train, y_train)
        return metrics.accuracy_score(y_test, model.predict(X_test))
        """,
    ),
)


def seed_data_science_problems() -> int:
    """Add missing library exercises while preserving existing problems and progress."""
    return sum(upsert_problem(problem) for problem in DATA_SCIENCE_PROBLEMS)


def seed_initial_problems() -> int:
    """Create the schema if necessary and insert the starter curriculum."""
    init_db()
    return sum(upsert_problem(problem) for problem in SEED_PROBLEMS) + seed_data_science_problems()


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _get_json(url: str, params: dict | None = None) -> object:
    """Retry a renamed MBPP dataset once, keeping its new ID for later pages."""
    try:
        response = requests.get(
            url, params=dict(params or {}), timeout=_TIMEOUT, allow_redirects=False
        )
        if response.status_code == 404 and params and params.get("dataset") == "mbpp":
            params["dataset"] = _MBPP_ID
            response = requests.get(
                url, params=params.copy(), timeout=_TIMEOUT, allow_redirects=False
            )
        response.raise_for_status()
        if response.is_redirect is True:
            _LOG.warning("Unexpected redirect while importing problems.")
            return None
        return response.json()
    except (requests.RequestException, ValueError, RecursionError) as exc:
        _LOG.warning("Could not download problems: %s", exc)
        return None


def _assertion(value: object) -> tuple[dict, set[str]]:
    """Keep a single assert statement and identify functions used by its test."""
    source = _text(value)
    statements = ast.parse(source).body
    if len(statements) != 1 or not isinstance(statements[0], ast.Assert):
        raise ValueError("Expected one Python assert statement")
    calls = {
        node.func.id for node in ast.walk(statements[0].test)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    return {"assert_expr": source}, calls


def _signature(code: str, names: set[str]) -> tuple[str, str]:
    """Choose a tested top-level function, skipping unrelated helpers."""
    for match in _HEADER.finditer(dedent(code)):
        name, parameters = match.groups()
        if names and name not in names:
            continue
        starter = f"def {name}({parameters.strip()}):\n    pass\n"
        tree = ast.parse(starter)
        if len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef):
            return name, starter
    raise ValueError("Missing or mismatched function signature")


def _mbpp_difficulty(code: str) -> str:
    """Estimate difficulty from solution length and control flow, not task ID."""
    lines = sum(bool(line.strip()) for line in code.splitlines())
    branches = len(re.findall(r"\b(?:if|elif|for|while|except)\b", code))
    score = lines + 2 * branches
    if score <= 2:
        return "Basic"
    if score <= 10:
        return "Easy"
    if score <= 25:
        return "Medium"
    return "Hard"


def _clean_reference(source: str) -> str:
    """Keep definitions, imports and constants without running examples or tests."""
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    tree = ast.parse(dedent(source).strip())
    tree.body = [
        node for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))
    ]
    if not any(isinstance(node, ast.FunctionDef) for node in tree.body):
        raise ValueError("Missing MBPP function definition")
    return ast.unparse(tree).strip() + "\n"


def _mbpp_problem(item: dict) -> dict:
    row = item.get("row")
    if not isinstance(row, dict) or item.get("truncated_cells"):
        raise ValueError("Missing or truncated MBPP row")
    task_id = row.get("task_id")
    description = _text(row.get("text"))
    code = row.get("code")
    tests = row.get("test_list")
    if not re.fullmatch(r"[0-9]+", str(task_id)) or not description or not _text(code):
        raise ValueError("Invalid MBPP task")
    if not isinstance(tests, list) or not tests:
        raise ValueError("Missing MBPP tests")
    parsed = [_assertion(test) for test in tests]
    common = set.intersection(*(calls for _, calls in parsed))
    if not common:
        raise ValueError("No function shared by the assertions")
    reference = _clean_reference(code)
    name, starter = _signature(reference, common)
    return {
        "slug": f"mbpp-{task_id}",
        "title": f"MBPP {task_id} - {name.replace('_', ' ').title()}",
        "difficulty": _mbpp_difficulty(code),
        "category": "Python (MBPP)",
        "description": description,
        "func_name": name,
        "starter_code": starter,
        "reference_solution": reference,
        "test_cases": [case for case, _ in parsed],
    }


def _insert_rows(rows: list, normalize: Callable[[dict], dict]) -> int:
    """Skip invalid records independently so one bad row cannot abort a batch."""
    inserted = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        try:
            problem = normalize(row)
            inserted += int(upsert_problem(problem))
        except (ValueError, TypeError, SyntaxError, OverflowError, RecursionError) as exc:
            _LOG.warning("Skipping invalid problem at index %d: %s", index, exc)
    return inserted


def fetch_from_huggingface_mbpp(limit: int = 20, offset: int = 0) -> int:
    """Import up to limit source rows from the full MBPP test split."""
    if type(limit) is not int or type(offset) is not int or limit <= 0 or offset < 0:
        return 0
    init_db()
    params = {"dataset": "mbpp", "config": "full", "split": "test"}
    inserted = 0
    while limit > 0:
        length = min(100, limit)
        params.update(offset=offset, length=length)
        payload = _get_json(_ROWS_URL, params)
        rows = payload.get("rows") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or not rows:
            break
        inserted += _insert_rows(rows[:length], _mbpp_problem)
        offset += length
        limit -= length
        if len(rows) < length or offset == payload.get("num_rows_total"):
            break
    return inserted


def _github_tests(raw: object) -> list[dict]:
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, list) or not raw:
        raise ValueError("Expected a nonempty list of test cases")
    cases = []
    for test in raw:
        if isinstance(test, str):
            test = {"assert_expr": test}
        if not isinstance(test, dict):
            raise ValueError("Invalid test case")
        if "assert_expr" in test:
            case, _ = _assertion(test["assert_expr"])
        else:
            args = test.get("args", test.get("input"))
            if not isinstance(args, list) or not ("expected" in test or "output" in test):
                raise ValueError("Expected an argument list and an expected result")
            case = {"args": args, "expected": test.get("expected", test.get("output"))}
        cases.append(case)
    return cases


def _github_problem(row: dict) -> dict:
    title = _text(row.get("title")) or _text(row.get("name"))
    description = _text(row.get("description")) or _text(row.get("prompt"))
    slug = _text(row.get("slug")) or title
    slug = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-")
    level = _text(row.get("difficulty", "Easy")).capitalize()
    if not title or not description or not slug or level not in _LEVELS:
        raise ValueError("Invalid title, description, slug or difficulty")

    name = _text(row.get("func_name")) or _text(row.get("function_name"))
    starter = _text(row.get("starter_code")) or _text(row.get("starter"))
    if starter:
        name, _ = _signature(starter, {name} if name else set())
        ast.parse(starter)
    elif name.isidentifier() and not keyword.iskeyword(name):
        starter = f"def {name}(*args):\n    pass"
    else:
        raise ValueError("Missing a valid function name or starter")
    tests = row.get("test_cases", row.get("tests", row.get("test_list")))
    return {
        "slug": slug,
        "title": title,
        "difficulty": level,
        "category": _text(row.get("category")) or "Python",
        "description": description,
        "func_name": name,
        "starter_code": starter + "\n",
        "test_cases": _github_tests(tests),
    }


def fetch_from_github_json(raw_url: str) -> int:
    """Import a JSON list or {"problems": [...]} from a raw GitHub HTTPS URL.

    Each row needs a title, description, function name or starter, and tests.
    Missing difficulty and category default to Easy and Python. For input/output
    tests, input is the list of positional arguments, just like args.
    """
    try:
        url = urlsplit(_text(raw_url))
    except ValueError:
        return 0
    if url.scheme != "https":
        return 0
    host = url.netloc.lower()
    if host == "github.com":
        match = re.fullmatch(r"/([^/]+/[^/]+)/(?:raw|blob)/(.+)", url.path)
        if not match:
            return 0
        raw_url = f"https://raw.githubusercontent.com/{match[1]}/{match[2]}"
    elif host not in {"raw.githubusercontent.com", "gist.githubusercontent.com"}:
        _LOG.warning("Expected a raw GitHub or GitHub Gist HTTPS URL.")
        return 0
    payload = _get_json(raw_url.strip())
    rows = payload.get("problems") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return 0
    init_db()
    return _insert_rows(rows, _github_problem)


if __name__ == "__main__":
    for problem in SEED_PROBLEMS:
        ast.parse(problem["reference_solution"])
    print(f"New seed problems: {seed_initial_problems()}")
    print(f"New MBPP problems: {fetch_from_huggingface_mbpp(limit=5)}")
    print(f"Total problems in SQLite: {get_stats()['total']}")
