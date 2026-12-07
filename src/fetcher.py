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


def seed_initial_problems() -> int:
    """Create the schema if necessary and insert two exercises per level."""
    init_db()
    return sum(upsert_problem(problem) for problem in SEED_PROBLEMS)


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
