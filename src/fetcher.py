"""Seed and import Python exercises for Daily Code Dojo.

All entry points return the number of newly inserted slugs. Remote Python
source and assertions are treated as data and never executed here.
"""

from __future__ import annotations

import ast
import json
import keyword
import logging
import random
import re
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from dataclasses import dataclass
from threading import Lock
from textwrap import dedent, indent
from urllib.parse import urlsplit

import requests

if __package__:
    from .database import get_stats, init_db, upsert_problem
    from .runner import _case_args, _native, _plot_details
else:  # Also support "python src/fetcher.py".
    from database import get_stats, init_db, upsert_problem
    from runner import _case_args, _native, _plot_details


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


def _oop_problem(slug: str, title: str, difficulty: str, name: str,
                 description: str, starter: str, solution: str, assertions: list[str]) -> dict:
    return {
        "slug": f"oop-{slug}",
        "title": title,
        "difficulty": difficulty,
        "category": "Python - OOP",
        "description": description,
        "func_name": name,
        "starter_code": dedent(starter).strip() + "\n",
        "reference_solution": dedent(solution).strip() + "\n",
        "test_cases": [{"assert_expr": assertion} for assertion in assertions],
    }


_OOP_SEED_PROBLEMS = (
    _oop_problem(
        "student", "Student Profile & Greeting", "Basic", "Student",
        "Create a Student class. In __init__(self, name, major), store both values as "
        "instance attributes. Have introduce() return 'Hi, I am <name> studying <major>.'",
        '''
        class Student:
            """Store a student's name and major."""

            def __init__(self, name, major):
                """Save the name and major on this student."""
                pass

            def introduce(self):
                """Return this student's introduction."""
                pass
        ''',
        '''
        class Student:
            def __init__(self, name, major):
                self.name = name
                self.major = major

            def introduce(self):
                return f"Hi, I am {self.name} studying {self.major}."
        ''',
        [
            'assert Student("Ada", "Math").introduce() == "Hi, I am Ada studying Math."',
            'assert Student("Sam Lee", "Computer Science").introduce() == '
            '"Hi, I am Sam Lee studying Computer Science."',
            'assert (student := Student("Mina", "Art")).name == "Mina" and student.major == "Art"',
            'assert (\n'
            '    (first := Student("Ada", "Math")).name == "Ada"\n'
            '    and Student("Mina", "Art").name == "Mina"\n'
            '    and first.introduce() == "Hi, I am Ada studying Math."\n'
            ')',
        ],
    ),
    _oop_problem(
        "rectangle", "Rectangle Geometry", "Basic", "Rectangle",
        "Create a Rectangle with width and height instance attributes. Given positive dimensions, "
        "area() returns width times height, perimeter() returns twice the sum of both dimensions, "
        "and is_square() returns a Boolean indicating whether the dimensions are equal.",
        '''
        class Rectangle:
            """Represent a rectangle with a width and a height."""

            def __init__(self, width, height):
                """Save the rectangle's dimensions."""
                pass

            def area(self):
                """Return the area."""
                pass

            def perimeter(self):
                """Return the perimeter."""
                pass

            def is_square(self):
                """Check whether the dimensions are equal."""
                pass
        ''',
        '''
        class Rectangle:
            def __init__(self, width, height):
                self.width = width
                self.height = height

            def area(self):
                return self.width * self.height

            def perimeter(self):
                return 2 * (self.width + self.height)

            def is_square(self):
                return self.width == self.height
        ''',
        [
            "assert (shape := Rectangle(3, 5)).area() == 15 and shape.perimeter() == 16",
            "assert Rectangle(2, 7).is_square() is False",
            "assert (shape := Rectangle(4, 4)).is_square() is True and shape.area() == 16",
            "assert (shape := Rectangle(2.5, 4)).width == 2.5 and shape.height == 4 "
            "and shape.area() == 10 and shape.perimeter() == 13",
        ],
    ),
    _oop_problem(
        "counter", "Step Counter", "Basic", "Counter",
        "Create a Counter with an initial value of start (default 0). increment(step=1) adds step "
        "to the current value, decrement(step=1) subtracts it, reset() sets the value to zero, "
        "and get_value() returns the current value. The counter can go below zero.",
        '''
        class Counter:
            """Keep a running integer count."""

            def __init__(self, start=0):
                """Initialize the counter to start."""
                pass

            def increment(self, step=1):
                """Add step to the current value."""
                pass

            def decrement(self, step=1):
                """Subtract step from the current value."""
                pass

            def reset(self):
                """Set the current value to zero."""
                pass

            def get_value(self):
                """Return the current value."""
                pass
        ''',
        '''
        class Counter:
            def __init__(self, start=0):
                self._value = start

            def increment(self, step=1):
                self._value += step

            def decrement(self, step=1):
                self._value -= step

            def reset(self):
                self._value = 0

            def get_value(self):
                return self._value
        ''',
        [
            "assert Counter().get_value() == 0 and Counter(10).get_value() == 10",
            "assert (\n"
            "    (counter := Counter(5)).get_value() == 5\n"
            "    and (counter.increment(), counter.get_value())[-1] == 6\n"
            "    and (counter.increment(3), counter.get_value())[-1] == 9\n"
            ")",
            "assert (\n"
            "    (counter := Counter(1)).get_value() == 1\n"
            "    and (counter.decrement(), counter.get_value())[-1] == 0\n"
            "    and (counter.decrement(4), counter.get_value())[-1] == -4\n"
            ")",
            "assert (\n"
            "    (first := Counter(8)).get_value() == 8\n"
            "    and (second := Counter(3)).get_value() == 3\n"
            "    and (first.reset(), first.get_value())[-1] == 0\n"
            "    and second.get_value() == 3\n"
            ")",
        ],
    ),
    _oop_problem(
        "bank-account", "Bank Account with Validation", "Easy", "BankAccount",
        "Create a BankAccount that stores owner and starts with a nonnegative balance (default 0). "
        "deposit(amount) adds a positive amount and ignores zero or negative amounts. "
        "withdraw(amount) subtracts a positive amount up to the current balance and returns True. "
        "If the amount is invalid or would overdraw the account, return False and leave the balance unchanged. "
        "get_balance() returns the current balance.",
        '''
        class BankAccount:
            """Track an account owner's balance."""

            def __init__(self, owner, balance=0):
                """Save the owner and initial balance."""
                pass

            def deposit(self, amount):
                """Add a positive amount to the balance."""
                pass

            def withdraw(self, amount):
                """Return whether the requested withdrawal succeeded."""
                pass

            def get_balance(self):
                """Return the current balance."""
                pass
        ''',
        '''
        class BankAccount:
            def __init__(self, owner, balance=0):
                self.owner = owner
                self._balance = balance

            def deposit(self, amount):
                if amount > 0:
                    self._balance += amount

            def withdraw(self, amount):
                if not 0 < amount <= self._balance:
                    return False
                self._balance -= amount
                return True

            def get_balance(self):
                return self._balance
        ''',
        [
            'assert (account := BankAccount("Ada")).owner == "Ada" and account.get_balance() == 0',
            'assert (\n'
            '    (account := BankAccount("Ben", 20)).get_balance() == 20\n'
            '    and (account.deposit(7), account.get_balance())[-1] == 27\n'
            '    and (account.deposit(0), account.get_balance())[-1] == 27\n'
            '    and (account.deposit(-3), account.get_balance())[-1] == 27\n'
            ')',
            'assert (account := BankAccount("Casey", 30)).withdraw(12) is True and '
            'account.get_balance() == 18 and account.withdraw(18) is True and account.get_balance() == 0',
            'assert (account := BankAccount("Dee", 10)).withdraw(11) is False and '
            'account.withdraw(0) is False and account.withdraw(-2) is False and account.get_balance() == 10',
        ],
    ),
    _oop_problem(
        "shopping-cart", "Shopping Cart Manager", "Easy", "ShoppingCart",
        "Create a ShoppingCart that starts empty. add_item(name, price, qty=1) adds a quantity "
        "at the given unit price. When the name is already in the cart, increase its quantity "
        "and keep its original unit price. Assume positive quantities and nonnegative prices. "
        "remove_item(name) removes the entire entry and ignores missing names. "
        "total_items() returns the sum of quantities, and total_price() returns the sum of "
        "unit price times quantity for all entries.",
        '''
        class ShoppingCart:
            """Manage the items and quantities in a shopping cart."""

            def __init__(self):
                """Start with an empty cart."""
                pass

            def add_item(self, name, price, qty=1):
                """Add an item or increase the quantity of an existing one."""
                pass

            def remove_item(self, name):
                """Remove all units of the named item if present."""
                pass

            def total_items(self):
                """Return the sum of item quantities."""
                pass

            def total_price(self):
                """Return the combined price of all units."""
                pass
        ''',
        '''
        class ShoppingCart:
            def __init__(self):
                self._items = {}

            def add_item(self, name, price, qty=1):
                saved_price, saved_qty = self._items.get(name, (price, 0))
                self._items[name] = (saved_price, saved_qty + qty)

            def remove_item(self, name):
                self._items.pop(name, None)

            def total_items(self):
                return sum(qty for price, qty in self._items.values())

            def total_price(self):
                return sum(price * qty for price, qty in self._items.values())
        ''',
        [
            "assert (cart := ShoppingCart()).total_items() == 0 and cart.total_price() == 0",
            'assert (\n'
            '    (cart := ShoppingCart()).total_items() == 0\n'
            '    and (cart.add_item("Pen", 1.5), cart.total_items())[-1] == 1\n'
            '    and (cart.add_item("Notebook", 4, 2), cart.total_items())[-1] == 3\n'
            '    and cart.total_price() == 9.5\n'
            ')',
            'assert (\n'
            '    (cart := ShoppingCart()).total_items() == 0\n'
            '    and (cart.add_item("Pen", 2, 3), cart.total_price())[-1] == 6\n'
            '    and (cart.add_item("Pen", 9, 2), cart.total_price())[-1] == 10\n'
            '    and cart.total_items() == 5\n'
            ')',
            'assert (\n'
            '    (cart := ShoppingCart()).total_items() == 0\n'
            '    and (cart.add_item("Pen", 2, 3), cart.total_items())[-1] == 3\n'
            '    and (cart.add_item("Book", 8), cart.total_items())[-1] == 4\n'
            '    and (cart.remove_item("Pen"), cart.total_items())[-1] == 1\n'
            '    and (cart.remove_item("Missing"), cart.total_price())[-1] == 8\n'
            '    and ShoppingCart().total_items() == 0\n'
            ')',
        ],
    ),
    _oop_problem(
        "library-book", "Library Book & String Representation", "Easy", "Book",
        "Create a Book with title, author, and an is_borrowed attribute that starts at False. "
        "borrow() marks the book as borrowed, and return_book() marks it as available again. "
        "Implement __str__() so str(book) returns '<title> by <author> (Available)' or "
        "'<title> by <author> (Borrowed)' depending on its state.",
        '''
        class Book:
            """Represent a library book and its borrowing status."""

            def __init__(self, title, author):
                """Save the title and author and mark the book as available."""
                pass

            def borrow(self):
                """Mark the book as borrowed."""
                pass

            def return_book(self):
                """Mark the book as available."""
                pass

            def __str__(self):
                """Return the title, author, and current borrowing status."""
                pass
        ''',
        '''
        class Book:
            def __init__(self, title, author):
                self.title = title
                self.author = author
                self.is_borrowed = False

            def borrow(self):
                self.is_borrowed = True

            def return_book(self):
                self.is_borrowed = False

            def __str__(self):
                status = "Borrowed" if self.is_borrowed else "Available"
                return f"{self.title} by {self.author} ({status})"
        ''',
        [
            'assert (book := Book("Dune", "Frank Herbert")).title == "Dune" and '
            'book.author == "Frank Herbert" and book.is_borrowed is False',
            'assert str(Book("Kindred", "Octavia Butler")) == "Kindred by Octavia Butler (Available)"',
            'assert (\n'
            '    (book := Book("Dune", "Frank Herbert")).is_borrowed is False\n'
            '    and (book.borrow(), book.is_borrowed)[-1] is True\n'
            '    and str(book) == "Dune by Frank Herbert (Borrowed)"\n'
            ')',
            'assert (\n'
            '    (book := Book("Dune", "Frank Herbert")).is_borrowed is False\n'
            '    and (book.borrow(), book.is_borrowed)[-1] is True\n'
            '    and (book.return_book(), book.is_borrowed)[-1] is False\n'
            '    and str(book) == "Dune by Frank Herbert (Available)"\n'
            ')',
        ],
    ),
    _oop_problem(
        "vehicle-inheritance", "Vehicle & ElectricCar Inheritance", "Medium", "Vehicle",
        "Create Vehicle(brand, speed). Store brand and speed, and have describe() return "
        "'<brand> travels at <speed> km/h.'. Create ElectricCar(brand, speed, battery_kwh) "
        "as a Vehicle subclass. Use super().__init__() to initialize the inherited attributes "
        "and store battery_kwh too. Override describe() to append "
        "' Battery capacity: <battery_kwh> kWh.' to the base description.",
        '''
        class Vehicle:
            """Represent a vehicle with a brand and a speed."""

            def __init__(self, brand, speed):
                """Save the brand and speed."""
                pass

            def describe(self):
                """Return the brand and speed as a sentence."""
                pass


        class ElectricCar(Vehicle):
            """Extend Vehicle with a battery capacity."""

            def __init__(self, brand, speed, battery_kwh):
                """Initialize the vehicle and save its battery capacity."""
                pass

            def describe(self):
                """Return the vehicle description with its battery capacity."""
                pass
        ''',
        '''
        class Vehicle:
            def __init__(self, brand, speed):
                self.brand = brand
                self.speed = speed

            def describe(self):
                return f"{self.brand} travels at {self.speed} km/h."


        class ElectricCar(Vehicle):
            def __init__(self, brand, speed, battery_kwh):
                super().__init__(brand, speed)
                self.battery_kwh = battery_kwh

            def describe(self):
                return f"{super().describe()} Battery capacity: {self.battery_kwh} kWh."
        ''',
        [
            'assert (car := Vehicle("Orion", 90)).brand == "Orion" and car.speed == 90 and '
            'car.describe() == "Orion travels at 90 km/h."',
            'assert isinstance(car := ElectricCar("Nova", 120, 75), Vehicle) and '
            '(car.brand, car.speed, car.battery_kwh) == ("Nova", 120, 75)',
            'assert ElectricCar("Nova", 120, 75).describe() == '
            '"Nova travels at 120 km/h. Battery capacity: 75 kWh."',
            'assert ElectricCar("City EV", 0, 42.5).describe() == '
            '"City EV travels at 0 km/h. Battery capacity: 42.5 kWh."',
        ],
    ),
)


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
    *_OOP_SEED_PROBLEMS,
)


def _science_seed(library: str, title: str, difficulty: str, signature: str,
                  description: str, cases: list[tuple], solution: str, *, imports_override: str = "") -> dict:
    imports = {
        "NumPy": "import numpy as np",
        "Pandas": "import pandas as pd",
        "Matplotlib": "import numpy as np\nimport matplotlib.pyplot as plt",
        "Scikit-Learn": "import numpy as np\nfrom sklearn import linear_model, metrics, preprocessing",
    }
    problem = _seed(title, difficulty, f"Data Science - {library}", signature, description, cases, solution)
    for field in ("starter_code", "reference_solution"):
        problem[field] = (imports_override or imports[library]) + "\n\n\n" + problem[field]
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


def seed_oop_problems() -> int:
    """Add missing OOP exercises to an existing problem bank."""
    return sum(upsert_problem(problem) for problem in _OOP_SEED_PROBLEMS)


def seed_initial_problems() -> int:
    """Create the schema if necessary and insert the starter curriculum."""
    init_db()
    return sum(upsert_problem(problem) for problem in SEED_PROBLEMS) + seed_data_science_problems()


def _name_badge(rng: random.Random) -> dict:
    event = rng.choice(("Art Fair", "Book Club", "Game Night", "Science Camp"))
    separator = rng.choice((" / ", " - ", " | "))
    return _oop_problem(
        "name-badge", "Name Badge", "Basic", "NameBadge",
        f"Create NameBadge(name) and save name as an instance attribute. "
        f"Have label() return the event name {event!r}, then {separator!r}, then the attendee's name.",
        '''
        class NameBadge:
            """Represent an attendee's name badge."""

            def __init__(self, name):
                """Store the attendee's name."""
                pass

            def label(self):
                """Return the badge text."""
                pass
        ''',
        f'''
        class NameBadge:
            def __init__(self, name):
                self.name = name

            def label(self):
                return {event + separator!r} + self.name
        ''',
        [
            f"assert NameBadge({name!r}).label() == {event + separator + name!r}"
            for name in ("Avery", "Sam Lee", "Jordan")
        ] + ["assert NameBadge('Talia').name == 'Talia'"],
    )


def _reading_goal(rng: random.Random) -> dict:
    goal = rng.randint(15, 100)
    pages = rng.randint(2, goal - 1)
    extra = rng.randint(1, 20)
    return _oop_problem(
        "reading-goal", "Reading Goal", "Basic", "ReadingGoal",
        f"Create ReadingGoal() with zero pages read and a target of {goal} pages. "
        "read(pages) adds a positive number of pages to the running total. "
        "remaining() returns the number of pages still needed, with a minimum of zero.",
        '''
        class ReadingGoal:
            """Track progress toward a reading target."""

            def __init__(self):
                """Start with zero pages read."""
                pass

            def read(self, pages):
                """Record pages read in this session."""
                pass

            def remaining(self):
                """Return the pages still needed to reach the target."""
                pass
        ''',
        f'''
        class ReadingGoal:
            def __init__(self):
                self._pages_read = 0

            def read(self, pages):
                self._pages_read += pages

            def remaining(self):
                return max(0, {goal} - self._pages_read)
        ''',
        [
            f"assert ReadingGoal().remaining() == {goal}",
            f"assert (goal := ReadingGoal()) and (goal.read({pages}), goal.remaining())[-1] == {goal - pages}",
            f"assert (goal := ReadingGoal()) and "
            f"(goal.read({pages}), goal.read({goal - pages + extra}), goal.remaining())[-1] == 0",
        ],
    )


def _time_block(rng: random.Random) -> dict:
    block_minutes = rng.randint(5, 45)
    blocks = rng.randint(2, 10)
    duration = blocks * block_minutes
    return _oop_problem(
        "time-block", "Time Block Planner", "Basic", "TimeBlock",
        f"Create TimeBlock(blocks) and store the nonnegative block count as blocks. "
        f"Each block lasts {block_minutes} minutes. duration() returns the total number of minutes. "
        "fits_in(minutes) returns True if that duration fits within the given time, including an exact fit.",
        '''
        class TimeBlock:
            """Represent a plan made of equal time blocks."""

            def __init__(self, blocks):
                """Store the number of blocks."""
                pass

            def duration(self):
                """Return the total duration in minutes."""
                pass

            def fits_in(self, minutes):
                """Check whether there is enough time for the plan."""
                pass
        ''',
        f'''
        class TimeBlock:
            def __init__(self, blocks):
                self.blocks = blocks

            def duration(self):
                return self.blocks * {block_minutes}

            def fits_in(self, minutes):
                return self.duration() <= minutes
        ''',
        [
            f"assert (plan := TimeBlock({blocks})).blocks == {blocks} and plan.duration() == {duration}",
            f"assert (plan := TimeBlock({blocks})).fits_in({duration}) is True and "
            f"plan.fits_in({duration - 1}) is False",
            "assert (plan := TimeBlock(0)).duration() == 0 and plan.fits_in(0) is True",
        ],
    )


def _event_ticket(rng: random.Random) -> dict:
    event = rng.choice(("Film Night", "Winter Concert", "Museum Tour", "Spring Play"))
    price = rng.randint(5, 40)
    quantity = rng.randint(2, 8)
    return _oop_problem(
        "event-ticket", "Event Ticket Receipt", "Basic", "Ticket",
        f"Create Ticket(holder, quantity=1) and store both arguments as instance attributes. "
        f"Each ticket for {event} costs {price} US dollars. Have total_price() return the integer cost of "
        f"all tickets. Implement __str__() to return '{event} ticket for <holder> (USD <total>)'.",
        '''
        class Ticket:
            """Represent a customer's event tickets."""

            def __init__(self, holder, quantity=1):
                """Store the holder and ticket quantity."""
                pass

            def total_price(self):
                """Return the total cost in dollars."""
                pass

            def __str__(self):
                """Return the customer's ticket receipt text."""
                pass
        ''',
        f'''
        class Ticket:
            def __init__(self, holder, quantity=1):
                self.holder = holder
                self.quantity = quantity

            def total_price(self):
                return self.quantity * {price}

            def __str__(self):
                return f"{event} ticket for {{self.holder}} (USD {{self.total_price()}})"
        ''',
        [
            f"assert Ticket('Ada').total_price() == {price}",
            f"assert (ticket := Ticket('Luis', {quantity})).holder == 'Luis' and "
            f"ticket.quantity == {quantity} and ticket.total_price() == {price * quantity}",
            f"assert str(Ticket('Ada', {quantity})) == '{event} ticket for Ada (USD {price * quantity})'",
        ],
    )


_OOP_BLUEPRINTS = (_name_badge, _reading_goal, _time_block, _event_ticket)


def generate_oop_problems(count: int = 10) -> list[dict]:
    """Build fresh class exercises, cycling through all blueprints in each batch."""
    if type(count) is not int or count < 0:
        raise ValueError("Problem count must be a nonnegative integer.")
    rng = random.Random()
    problems = []
    for start in range(0, count, len(_OOP_BLUEPRINTS)):
        size = min(count - start, len(_OOP_BLUEPRINTS))
        for blueprint in rng.sample(_OOP_BLUEPRINTS, size):
            variant = f"{rng.getrandbits(64):016x}"
            problem = blueprint(rng)
            problem["slug"] += f"-{variant}"
            problem["title"] += f" · {variant.upper()}"
            problems.append(problem)
    return problems


@dataclass(frozen=True)
class _DSExercise:
    title: str
    difficulty: str
    signature: str
    description: str
    inputs: list[list]
    solution: str
    plot_fields: tuple[str, ...] = ()


def _case_sizes(rng: random.Random) -> tuple[int, int, int]:
    return rng.randint(6, 9), rng.randint(10, 13), rng.randint(14, 18)


def _matrix(rng: random.Random, rows: int, columns: int) -> list[list[int]]:
    return [[rng.randint(-9, 9) for _ in range(columns)] for _ in range(rows)]


def _masked_stride(rng: random.Random) -> _DSExercise:
    stride, threshold = rng.randint(2, 4), rng.randint(-5, 5)
    operation = rng.choice(("sum", "count"))
    inputs = [[[_matrix(rng, 3, size) for _ in range(blocks)]]
              for blocks, size in enumerate(_case_sizes(rng), 2)]
    reduction = "np.where(mask, values, 0).sum(axis=-1)" if operation == "sum" else "mask.sum(axis=-1)"
    return _DSExercise(
        f"Strided Masked {operation.title()} (step {stride}, threshold {threshold})", "Basic",
        "masked_stride(tensor)",
        f"Starting at index 0, take every {stride}th entry along the last axis of tensor. "
        f"For each row in each block, {operation} the selected values at least {threshold}. "
        "Return one result per row, with zero for an empty selection.", inputs,
        f"""
        values = tensor[..., ::{stride}]
        mask = values >= {threshold}
        return {reduction}
        """,
    )


def _axis_scaling(rng: random.Random) -> _DSExercise:
    axis, width = rng.randrange(2), rng.randint(3, 6)
    standardize = rng.choice((False, True))
    label = "Standardization" if standardize else "Min-Max Scaling"
    inputs = [[_matrix(rng, size, width)] for size in _case_sizes(rng)]
    if axis == 0:
        for row in inputs[0][0]:
            row[0] = 4
    else:
        inputs[0][0][0] = [4] * width
    offset = "mean" if standardize else "min"
    scale = f"matrix.std(axis={axis}, keepdims=True)" if standardize else f"np.ptp(matrix, axis={axis}, keepdims=True)"
    return _DSExercise(
        f"Axis {axis} {label} ({width} features)", "Easy", "scale_axis(matrix)",
        f"Apply {label.lower()} along axis {axis}, using population standard deviation for standardization. "
        "Return the input shape and use zeros where the scale is zero.", inputs,
        f"""
        centered = matrix - matrix.{offset}(axis={axis}, keepdims=True)
        scale = {scale}
        return np.divide(centered, scale, out=np.zeros_like(matrix, dtype=float), where=scale != 0)
        """,
    )


def _moving_windows(rng: random.Random) -> _DSExercise:
    window = rng.randint(2, 4)
    if rng.choice((False, True)):
        width = rng.randint(2, 4)
        shape, axes = (window, width), "(-2, -1)"
        inputs = [[_matrix(rng, size, width + 3)] for size in _case_sizes(rng)]
    else:
        shape, axes = window, "-1"
        inputs = [[_matrix(rng, 1, size)[0]] for size in _case_sizes(rng)]
    return _DSExercise(
        f"Moving Average (window {shape})", "Medium", "window_means(values)",
        f"Slide a window of shape {shape} over values with stride 1 and no padding. "
        "Return the mean of each complete window, preserving the order and dimensionality of window positions.", inputs,
        f"return np.lib.stride_tricks.sliding_window_view(values, {shape!r}).mean(axis={axes})",
    )


def _pairwise_distances(rng: random.Random) -> _DSExercise:
    width = rng.randint(2, 7)
    method = rng.choice(("Euclidean", "Cosine"))
    inputs = []
    for size in _case_sizes(rng):
        left, right = _matrix(rng, size, width - 1), _matrix(rng, size // 2, width - 1)
        inputs.append([[[1, *row] for row in left], [[-1, *row] for row in right]])
    solution = "return np.linalg.norm(left[:, None] - right[None, :], axis=2)"
    if method == "Cosine":
        solution = """
        norms = np.linalg.norm(left, axis=1)[:, None] * np.linalg.norm(right, axis=1)
        return 1 - (left @ right.T) / norms
        """
    return _DSExercise(
        f"Pairwise {method} Distance ({width} dimensions)", "Medium", "pairwise_distances(left, right)",
        f"Return the {method.lower()} distance between every row of left and every row of right. "
        "Rows are nonzero. For cosine distance use one minus cosine similarity.", inputs, solution,
    )


def _covariance_energy(rng: random.Random) -> _DSExercise:
    width = rng.randint(3, 6)
    components = rng.randint(1, width - 1)
    small, medium, large = _case_sizes(rng)
    constant = _matrix(rng, 1, width)[0]
    return _DSExercise(
        f"Covariance Energy (top {components} of {width})", "Hard", "retained_energy(observations)",
        f"Treat columns as features. Compute their sample covariance matrix and return the share of total "
        f"variance captured by its {components} largest eigenvalues. Return zero for a constant dataset.",
        [[_matrix(rng, small, width)], [_matrix(rng, medium, width)], [[constant] * large]],
        f"""
        eigenvalues = np.linalg.eigvalsh(np.cov(observations, rowvar=False))
        total = eigenvalues.sum()
        return eigenvalues[-{components}:].sum() / total if total > 0 else 0.0
        """,
    )


def _polynomial_fit(rng: random.Random) -> _DSExercise:
    degree = rng.randint(1, 3)
    inputs = []
    for size in _case_sizes(rng):
        x = rng.sample(range(-12, 13), size)
        coefficients = _matrix(rng, 1, degree + 1)[0]
        y = [sum(c * point**i for i, c in enumerate(coefficients)) + rng.randint(-3, 3) for point in x]
        inputs.append([x, y, rng.sample(range(-8, 9), 4)])
    return _DSExercise(
        f"Least-Squares Forecast (degree {degree})", "Hard", "polynomial_forecast(x, y, query)",
        f"Fit a degree-{degree} polynomial to x and y by ordinary least squares. "
        "Return its predicted values at query points, in query order.", inputs,
        f"""
        coefficients = np.polynomial.polynomial.polyfit(x, y, {degree})
        return np.polynomial.polynomial.polyval(query, coefficients)
        """,
    )


def _table_filter(rng: random.Random) -> _DSExercise:
    value, tag = rng.choice((("units", "region"), ("score", "tier"), ("volume", "channel")))
    minimum, factor = rng.randint(-4, 4), rng.randint(2, 6)
    groups = ("East", "West", "Central")
    keep, exclude = rng.sample(groups, 2)
    inputs = [[{value: [minimum, minimum - 1, minimum + 1, *_matrix(rng, 1, n - 3)[0]],
                tag: [keep, keep, exclude, *rng.choices(groups, k=n - 3)], "id": list(range(n))}]
              for n in _case_sizes(rng)]
    return _DSExercise(
        f"Filter {tag.title()} {keep} ({value} ≥ {minimum}, factor {factor})", "Basic", "filter_feature(frame)",
        f"Keep rows with {tag} equal to {keep} and {value} at least {minimum}. Preserve row order and "
        f"input columns. Add weighted_{value} equal to {value} multiplied by {factor}.", inputs,
        f"""
        selected = frame.loc[(frame[{tag!r}] == {keep!r}) & (frame[{value!r}] >= {minimum})]
        return selected.assign(weighted_{value}=selected[{value!r}] * {factor})
        """,
    )


def _table_groupby(rng: random.Random) -> _DSExercise:
    key, subkey, value = rng.choice((("region", "shift", "sales"), ("team", "tier", "points"),
                                      ("site", "line", "counted")))
    inputs = [[{key: rng.choices(("A", "B", "C"), k=n), subkey: rng.choices((1, 2), k=n),
                value: rng.choices([None, *range(-5, 10)], k=n)}] for n in _case_sizes(rng)]
    return _DSExercise(
        f"{key.title()} and {subkey.title()} Summary ({value})", "Easy", "group_metrics(frame)",
        f"Group by {key} and {subkey}. Return both keys and columns mean, sum, std, and count for {value}. "
        "Sort rows by both keys. Use sample standard deviation and count only non-missing values.", inputs,
        f"""
        return frame.groupby([{key!r}, {subkey!r}], as_index=False).agg(
            mean=({value!r}, 'mean'), sum=({value!r}, 'sum'),
            std=({value!r}, 'std'), count=({value!r}, 'count'))
        """,
    )


def _group_imputation(rng: random.Random) -> _DSExercise:
    group, value = rng.choice((("team", "score"), ("branch", "revenue"), ("sensor", "reading")))
    method = rng.choice(("mean", "median"))
    inputs = [[{group: ["A", "A", "B", "B", "C", *rng.choices(("A", "B"), k=n - 5)],
                value: [rng.randint(1, 5), None, rng.randint(-5, 1), None, None,
                        *rng.choices([None, *range(-6, 8)], k=n - 5)]}] for n in _case_sizes(rng)]
    return _DSExercise(
        f"{group.title()}-Wise {method.title()} Imputation ({value})", "Medium", "fill_group_missing(frame)",
        f"Return the input table with missing {value} values filled with the {method} of their own {group}. "
        "Preserve observed values, row order, and missing values in groups with no observations.", inputs,
        f"""
        typical = frame.groupby({group!r})[{value!r}].transform({method!r})
        return frame.assign({value}=frame[{value!r}].fillna(typical))
        """,
    )


def _rolling_table(rng: random.Random) -> _DSExercise:
    value, window = rng.choice(("traffic", "demand", "temperature")), rng.randint(2, 5)
    metric = rng.choice(("mean", "sum"))
    return _DSExercise(
        f"Rolling {metric.title()} of {value.title()} (window {window})", "Medium", "rolling_metric(frame)",
        f"Return the rolling {metric} of {value} in input row order, with a trailing window of {window} rows. "
        "Require a complete window of non-missing observations. Return a Series.",
        [[{value: rng.choices([None, *range(1, 13)], k=size)}] for size in _case_sizes(rng)],
        f"return frame[{value!r}].rolling(window={window}).{metric}()",
    )


def _pivot_summary(rng: random.Random) -> _DSExercise:
    row, column = rng.choice((("branch", "shift"), ("region", "channel"), ("cohort", "plan")))
    totals = rng.choice((False, True))
    inputs = [[{row: rng.choices(("North", "South", "West"), k=n), column: rng.choices(("A", "B", "C"), k=n),
                "units": rng.choices(range(1, 9), k=n)}] for n in _case_sizes(rng)]
    solution = (f"return frame.pivot_table(index={row!r}, columns={column!r}, values='units', "
                "aggfunc='sum', fill_value=0).reset_index()") if totals else (
        f"return pd.crosstab(frame[{row!r}], frame[{column!r}]).reset_index()")
    return _DSExercise(
        f"{row.title()} by {column.title()} {'Unit Totals' if totals else 'Counts'}", "Medium", "pivot_summary(frame)",
        f"Build a table with one row for each observed {row} and one column for each observed {column}. "
        f"Use {'the sum of units' if totals else 'row counts'} for each combination and zero when absent. "
        f"Sort row and column labels and return {row} as the first regular column.", inputs, solution,
    )


def _merge_ranking(rng: random.Random) -> _DSExercise:
    key, label = rng.choice((("sku", "name"), ("station", "zone"), ("member", "team")))
    k = rng.randint(2, 5)
    inputs = []
    for size in _case_sizes(rng):
        inputs.append([{key: rng.sample(range(size), size), label: rng.choices(("A", "B", "C"), k=size)},
                       {key: list(range(size - 1)), "units": rng.choices(range(1, 9), k=size - 1)},
                       {key: list(range(1, size + 1)), "rate": rng.choices(range(1, 8), k=size)}])
    return _DSExercise(
        f"Top {k} {key.title()} Rankings after Three Joins", "Hard", "merge_rank(items, counts, rates)",
        f"Inner-join all three tables on {key}. Compute total = units × rate, then return the top {k} "
        f"by descending total with ascending {key} for ties. Include only {key}, {label}, and total.", inputs,
        f"""
        joined = items.merge(counts, on={key!r}).merge(rates, on={key!r})
        joined['total'] = joined['units'] * joined['rate']
        return joined.sort_values(['total', {key!r}], ascending=[False, True]).head({k})[[{key!r}, {label!r}, 'total']]
        """,
    )


def _plot_series(rng: random.Random) -> _DSExercise:
    theme = rng.choice(("Weekly Traffic", "Pump Flow", "Energy Demand", "Hourly Revenue"))
    first, second = rng.choice((("Actual", "Forecast"), ("Baseline", "Trial"), ("North", "South")))
    step = rng.randint(1, 4)
    return _DSExercise(
        f"{theme} Comparison ({first} and {second}, step {step})", "Basic", "compare_series(x, first, second)",
        f"Plot first and second against x on one Axes. Use title {theme!r}, x label 'Time', and y label 'Value'. "
        f"Label the curves {first!r} and {second!r} in that order, display the legend, and return the Axes.",
        [[list(range(0, size * step, step)), *_matrix(rng, 2, size)] for size in _case_sizes(rng)],
        f"""
        ax = Figure().subplots()
        ax.plot(x, first, label={first!r})
        ax.plot(x, second, label={second!r})
        ax.set(title={theme!r}, xlabel='Time', ylabel='Value')
        ax.legend()
        return ax
        """, ("line_x", "legend_labels"),
    )


def _plot_threshold_bars(rng: random.Random) -> _DSExercise:
    threshold = rng.randint(8, 16)
    theme = rng.choice(("Station Output", "Store Totals", "Lab Readings"))
    return _DSExercise(
        f"{theme} Bars (highlight at {threshold})", "Easy", "threshold_bars(labels, values)",
        f"Draw vertical bars for labels and values in order. Color each bar 'tab:orange' if its value "
        f"is at least {threshold}, otherwise 'tab:blue'. Use title {theme!r} and y label 'Value'. Return the Axes.",
        [[[f"Site {i + 1}" for i in range(size)],
          [threshold - 1, threshold, *rng.choices(range(1, 21), k=size - 2)]] for size in _case_sizes(rng)],
        f"""
        ax = Figure().subplots()
        colors = np.where(values >= {threshold}, 'tab:orange', 'tab:blue')
        ax.bar(labels, values, color=colors)
        ax.set(title={theme!r}, ylabel='Value')
        return ax
        """, ("bar_colors", "tick_labels"),
    )


def _plot_scatter_fit(rng: random.Random) -> _DSExercise:
    theme = rng.choice(("Capacity Study", "Trial Results", "Production Fit"))
    slope, noise = rng.randint(1, 5), rng.randint(1, 5)
    inputs = []
    for size in _case_sizes(rng):
        x = rng.sample(range(-16, 17), size)
        y = [slope * value + rng.randint(-noise, noise) for value in x]
        inputs.append([x, y])
    return _DSExercise(
        f"{theme} Scatter and Trendline (noise ±{noise})", "Medium", "scatter_with_fit(x, y)",
        f"Draw the observed points with scatter and overlay a degree-1 least-squares trendline evaluated "
        f"at the sorted x values. Use title {theme!r}, x label 'Input', and y label 'Response'. Return the Axes.", inputs,
        f"""
        ax = Figure().subplots()
        ax.scatter(x, y)
        ordered = np.sort(x)
        ax.plot(ordered, np.polyval(np.polyfit(x, y, 1), ordered))
        ax.set(title={theme!r}, xlabel='Input', ylabel='Response')
        return ax
        """, ("line_x", "scatter_xy"),
    )


def _plot_dual_metrics(rng: random.Random) -> _DSExercise:
    primary, secondary = rng.choice((("Throughput", "Latency"), ("Revenue", "Active Users"), ("Speed", "Temperature")))
    divisor = rng.randint(2, 8)
    return _DSExercise(
        f"{primary} and {secondary} (second axis divided by {divisor})", "Hard", "dual_metrics(x, a, b)",
        f"Plot a against x on the primary Axes and b divided by {divisor} against x on a twin y-axis. "
        f"Use title {primary + ' and ' + secondary!r}, primary x label 'Time', primary y label {primary!r}, "
        f"and secondary y label {secondary!r}. Return the primary Axes.",
        [[list(range(size)), *_matrix(rng, 2, size)] for size in _case_sizes(rng)],
        f"""
        ax = Figure().subplots()
        other = ax.twinx()
        ax.plot(x, a)
        other.plot(x, b / {divisor})
        ax.set(title={primary + ' and ' + secondary!r}, xlabel='Time', ylabel={primary!r})
        other.set_ylabel({secondary!r})
        return ax
        """, ("line_x", "subplots"),
    )


def _plot_normalized_signal(rng: random.Random) -> _DSExercise:
    theme = rng.choice(("Pulse Monitor", "Pressure Signal", "Voltage Trace"))
    lower, upper = rng.choice(((-1, 1), (0, 1), (0, 100), (1, 5)))
    sizes = _case_sizes(rng)
    inputs = [[_matrix(rng, 1, size)[0]] for size in sizes[:2]] + [[[rng.randint(0, 8)] * sizes[2]]]
    return _DSExercise(
        f"{theme} Scaled to [{lower}, {upper}]", "Medium", "normalized_overlay(values)",
        f"Plot raw values and then their min-max rescaling into [{lower}, {upper}] against zero-based indices. "
        f"Scale a constant signal to {lower}. Use title {theme!r}, label the curves 'Raw' and 'Scaled', "
        "show the legend, and return the Axes.", inputs,
        f"""
        span = np.ptp(values)
        scaled = {lower} + (values - values.min()) * ({upper} - {lower}) / span if span else np.full(values.shape, {lower})
        ax = Figure().subplots()
        ax.plot(values, label='Raw')
        ax.plot(scaled, label='Scaled')
        ax.set_title({theme!r})
        ax.legend()
        return ax
        """, ("line_x", "legend_labels"),
    )


def _plot_histogram(rng: random.Random) -> _DSExercise:
    width, bins = rng.randint(2, 5), rng.randint(3, 6)
    start = rng.randint(-9, 0)
    edges = list(range(start, start + width * (bins + 1), width))
    theme = rng.choice(("Service Times", "Sample Mass", "Daily Readings"))
    return _DSExercise(
        f"{theme} Distribution ({bins} bins of width {width})", "Easy", "plot_distribution(values)",
        f"Draw a count histogram with bin edges {edges}. Set the title to {theme!r}, "
        "x label to 'Value', and y label to 'Count'. Return the Axes.",
        [[rng.choices(range(start, edges[-1] + 1), k=size)] for size in _case_sizes(rng)],
        f"""
        ax = Figure().subplots()
        ax.hist(values, bins={edges!r})
        ax.set(title={theme!r}, xlabel='Value', ylabel='Count')
        return ax
        """, ("bar_positions",),
    )


def _scaler_transform(rng: random.Random) -> _DSExercise:
    scale = rng.choice(("StandardScaler", "MinMaxScaler"))
    width, low = rng.randint(2, 6), rng.randint(-5, 0)
    high = rng.randint(1, 8)
    estimator = f"{scale}(feature_range=({low}, {high}))" if scale == "MinMaxScaler" else f"{scale}()"
    return _DSExercise(
        f"{estimator} on {width} Features", "Basic", "transform_holdout(train, test)",
        f"Fit preprocessing.{estimator} on train. Transform test with the fitted scaler and return the resulting array.",
        [[_matrix(rng, size, width), _matrix(rng, size // 2, width)] for size in _case_sizes(rng)],
        f"return preprocessing.{estimator}.fit(train).transform(test)",
    )


def _regression_inputs(rng: random.Random, width: int, *, missing: bool = False) -> list[list]:
    inputs = []
    for size in _case_sizes(rng):
        train, test = _matrix(rng, size, width), _matrix(rng, size // 2 + 1, width)
        coefficients = [rng.choice((-3, -2, -1, 1, 2, 3)) for _ in range(width)]
        def targets(rows):
            return [sum(a * b for a, b in zip(row, coefficients)) + rng.randint(-2, 2) for row in rows]
        y_train, y_test = targets(train), targets(test)
        if missing:
            train[rng.randrange(size)][rng.randrange(width)] = None
            test[rng.randrange(len(test))][rng.randrange(width)] = None
        inputs.append([train, y_train, test, y_test])
    return inputs


def _ridge_imputed(rng: random.Random) -> _DSExercise:
    strategy, alpha = rng.choice(("mean", "median")), rng.choice((0.25, 0.5, 1.0, 2.0, 4.0))
    width = rng.randint(2, 5)
    return _DSExercise(
        f"{strategy.title()} Imputation and Ridge RMSE (alpha={alpha}, {width} features)", "Medium",
        "imputed_ridge_rmse(train, y_train, test, y_test)",
        f"Train a SimpleImputer with strategy {strategy!r} followed by Ridge with alpha={alpha}. "
        "Fit both on training data only, then return the test RMSE. Missing feature entries are None.",
        _regression_inputs(rng, width, missing=True),
        f"""
        from sklearn.impute import SimpleImputer
        from sklearn.pipeline import make_pipeline

        model = make_pipeline(SimpleImputer(strategy={strategy!r}), linear_model.Ridge(alpha={alpha}))
        model.fit(np.asarray(train, dtype=float), y_train)
        prediction = model.predict(np.asarray(test, dtype=float))
        return np.sqrt(metrics.mean_squared_error(y_test, prediction))
        """,
    )


def _regression_r2(rng: random.Random) -> _DSExercise:
    width, alpha = rng.randint(2, 5), rng.choice((0.05, 0.1, 0.2, 0.5))
    model = rng.choice(("LinearRegression()", f"Lasso(alpha={alpha}, max_iter=5000)"))
    return _DSExercise(
        f"{model} Holdout R² ({width} features)", "Easy", "regression_r2(train, y_train, test, y_test)",
        f"Fit linear_model.{model} on the training set. Return the R² score between y_test and "
        "the test predictions as a scalar.", _regression_inputs(rng, width),
        f"""
        model = linear_model.{model}.fit(train, y_train)
        return metrics.r2_score(y_test, model.predict(test))
        """,
    )


def _logistic_metric(rng: random.Random) -> _DSExercise:
    metric = rng.choice(("accuracy", "F1"))
    regularization = rng.choice((0.25, 0.5, 1.0, 2.0, 4.0))
    width = rng.randint(2, 5)
    inputs = []
    for size in _case_sizes(rng):
        labels = [i % 2 for i in range(size)]
        train = [[(2 * label - 1) * rng.randint(2, 8), *features]
                 for label, features in zip(labels, _matrix(rng, size, width - 1))]
        test = _matrix(rng, size // 2 + 2, width)
        target = [int(row[0] > 0) for row in test]
        target[rng.randrange(len(target))] ^= 1
        inputs.append([train, labels, test, target])
    scoring = "metrics.accuracy_score(y_test, predicted)" if metric == "accuracy" else (
        "metrics.f1_score(y_test, predicted, pos_label=1, zero_division=0)")
    return _DSExercise(
        f"Logistic {metric} on {width} Features (C={regularization})", "Medium",
        "logistic_score(train, y_train, test, y_test)",
        f"Fit LogisticRegression(C={regularization}, max_iter=500) on the training data. "
        f"Return holdout {metric} from the predicted labels. For F1, use positive label 1 and zero on undefined scores.", inputs,
        f"""
        model = linear_model.LogisticRegression(C={regularization}, max_iter=500).fit(train, y_train)
        predicted = model.predict(test)
        return {scoring}
        """,
    )


def _cluster_inertia(rng: random.Random) -> _DSExercise:
    clusters, seed = rng.randint(2, 4), rng.randint(0, 1000)
    gap = rng.randint(15, 25)
    inputs = []
    for size in _case_sizes(rng):
        points = [[group * gap + rng.randint(-2, 2), rng.randint(-5, 5)]
                  for group in range(clusters) for _ in range(size // 2)]
        rng.shuffle(points)
        inputs.append([points])
    return _DSExercise(
        f"KMeans Inertia and Ordered Labels (k={clusters}, seed {seed})", "Hard", "cluster_summary(points)",
        f"Fit KMeans with n_clusters={clusters}, n_init=5, and random_state={seed}. Return a dictionary with "
        "inertia and labels. Number the fitted clusters in increasing order of their first center coordinate, "
        "starting at zero, and keep the labels in input point order.", inputs,
        f"""
        from sklearn.cluster import KMeans

        model = KMeans(n_clusters={clusters}, n_init=5, random_state={seed}).fit(points)
        labels = np.argsort(np.argsort(model.cluster_centers_[:, 0]))[model.labels_]
        return {{'inertia': model.inertia_, 'labels': labels}}
        """,
    )


def _pca_projection(rng: random.Random) -> _DSExercise:
    width = rng.randint(3, 5)
    components = rng.randint(1, width - 1)
    return _DSExercise(
        f"PCA Variance and Projection ({components} of {width} features)", "Hard", "project_with_pca(train, test)",
        f"Fit PCA with n_components={components} and svd_solver='full' on train. Return a dictionary with "
        "ratios (the explained variance ratios) and projected (the transformed test rows). For each component "
        "orient the projected values so that its largest absolute loading is nonnegative, using the first loading on ties.",
        [[_matrix(rng, size, width), _matrix(rng, size // 2, width)] for size in _case_sizes(rng)],
        f"""
        from sklearn.decomposition import PCA

        model = PCA(n_components={components}, svd_solver='full').fit(train)
        loadings = model.components_
        dominant = loadings[np.arange({components}), np.abs(loadings).argmax(axis=1)]
        signs = np.where(dominant < 0, -1, 1)
        return {{'ratios': model.explained_variance_ratio_, 'projected': model.transform(test) * signs}}
        """,
    )


_DS_BLUEPRINTS = {
    "NumPy": (_masked_stride, _axis_scaling, _moving_windows, _pairwise_distances, _covariance_energy, _polynomial_fit),
    "Pandas": (_table_filter, _table_groupby, _group_imputation, _rolling_table, _pivot_summary, _merge_ranking),
    "Matplotlib": (_plot_series, _plot_threshold_bars, _plot_scatter_fit, _plot_dual_metrics,
                   _plot_normalized_signal, _plot_histogram),
    "Scikit-Learn": (_scaler_transform, _ridge_imputed, _regression_r2, _logistic_metric, _cluster_inertia, _pca_projection),
}
_DS_GENERATION_LOCK = Lock()


def _build_ds_problem(library: str, exercise: _DSExercise, variant: str) -> dict:
    name, parameters = exercise.signature.split("(", 1)
    name = f"{name}_{variant}"
    problem = _science_seed(
        library, f"{exercise.title} · {variant.upper()}", exercise.difficulty, f"{name}({parameters}",
        f"{exercise.description}\n\nExercise ID {variant.upper()}.",
        [(args, None) for args in exercise.inputs], exercise.solution,
        imports_override="import numpy as np\nfrom matplotlib.figure import Figure" if library == "Matplotlib" else "",
    )
    # Only execute locally authored reference templates, never imported problem code.
    namespace: dict = {}
    exec(compile(problem["reference_solution"], "<data science reference>", "exec"), namespace)
    solve = namespace[name]
    if library == "Scikit-Learn":
        from threadpoolctl import threadpool_limits
        limits = threadpool_limits(limits=1)
    else:
        limits = nullcontext()
    with limits:
        for case in problem["test_cases"]:
            actual = solve(*_case_args(case))
            if library == "Matplotlib":
                case["expected"] = _plot_details(actual, exercise.plot_fields)
                actual.figure.clear()
            else:
                case["expected"] = _native(actual)
    return problem


def generate_ds_problems(count: int = 10, library: str = "All") -> list[dict]:
    """Build fresh library exercises with three reference-graded cases each."""
    if type(count) is not int or count < 0:
        raise ValueError("Problem count must be a nonnegative integer.")
    if library != "All" and library not in _DS_BLUEPRINTS:
        raise ValueError("Unknown data science library.")
    rng = random.Random()
    libraries = list(_DS_BLUEPRINTS) if library == "All" else [library]
    rng.shuffle(libraries)
    remaining = {name: [] for name in libraries}
    problems = []
    used = set()
    with _DS_GENERATION_LOCK:
        while len(problems) < count:
            name = libraries[len(problems) % len(libraries)]
            variant = f"{rng.getrandbits(64):016x}"
            if variant in used:
                continue
            used.add(variant)
            if not remaining[name]:
                remaining[name] = rng.sample(_DS_BLUEPRINTS[name], len(_DS_BLUEPRINTS[name]))
            blueprint = remaining[name].pop()
            problems.append(_build_ds_problem(name, blueprint(rng), variant))
    return problems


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


def _insert_rows(rows: list, normalize: Callable[[dict], dict], *,
                 limit: int | None = None, unique_title: bool = False) -> int:
    """Skip invalid records independently so one bad row cannot abort a batch."""
    inserted = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        try:
            problem = normalize(row)
            inserted += int(upsert_problem(problem, unique_title=unique_title))
            if inserted == limit:
                break
        except (ValueError, TypeError, SyntaxError, OverflowError, RecursionError) as exc:
            _LOG.warning("Skipping invalid problem at index %d: %s", index, exc)
    return inserted


def _mbpp_batches(offset: int, source_limit: int | None = None) -> Iterator[list]:
    params = {"dataset": "mbpp", "config": "full", "split": "test"}
    while source_limit is None or source_limit > 0:
        length = min(source_limit, 100) if source_limit is not None else 100
        params.update(offset=offset, length=length)
        payload = _get_json(_ROWS_URL, params)
        rows = payload.get("rows") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or not rows:
            break
        yield rows[:length]
        offset += min(length, len(rows))
        if source_limit is not None:
            source_limit -= length
        total = payload.get("num_rows_total")
        if len(rows) < length or (type(total) is int and offset >= total):
            break


def fetch_from_huggingface_mbpp(limit: int = 20, offset: int = 0) -> int:
    """Import up to limit source rows from the full MBPP test split."""
    if type(limit) is not int or type(offset) is not int or limit <= 0 or offset < 0:
        return 0
    init_db()
    return sum(_insert_rows(rows, _mbpp_problem) for rows in _mbpp_batches(offset, limit))


def fetch_more_problems(count: int = 10, topic: str = "All", *, offset: int = 0) -> int:
    """Add new titles to the bank, filling a mixed batch locally if MBPP runs short."""
    if type(count) is not int or count < 0:
        raise ValueError("Problem count must be a nonnegative integer.")
    if topic not in ("All", "Algorithms", "OOP", "Data Science") and topic not in _DS_BLUEPRINTS:
        raise ValueError("Unknown fetch topic.")
    if type(offset) is not int or offset < 0:
        raise ValueError("Source offset must be a nonnegative integer.")
    if not count:
        return 0
    init_db()

    algorithm_limit = count if topic == "Algorithms" else count // 2 if topic == "All" else 0
    added = 0
    if algorithm_limit:
        for rows in _mbpp_batches(offset):
            added += _insert_rows(rows, _mbpp_problem, limit=algorithm_limit - added, unique_title=True)
            if added == algorithm_limit:
                break
    if topic == "Algorithms":
        return added

    library = "All" if topic in ("All", "Data Science") else topic
    while added < count:
        batch_size = count - added
        batch = generate_oop_problems(batch_size) if topic == "OOP" else generate_ds_problems(batch_size, library)
        for problem in batch:
            added += int(upsert_problem(problem, unique_title=True))
    return added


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
