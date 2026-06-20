"""
Shared utilities for the EcoPrompt+ application.

Provides formatting helpers, score grading, status badges,
and sample code snippets for the code playground.
"""


def get_status_badge(
    value: float, thresholds: tuple[float, float], reverse: bool = False
) -> tuple[str, str]:
    """Return a status badge (text, color) based on value and thresholds.

    Args:
        value: The metric value to evaluate.
        thresholds: A (low, high) tuple defining the boundary between
            healthy / moderate / needs-improvement zones.
        reverse: When True the scale is inverted (higher is better),
            e.g. for quality scores where 90 is great and 30 is poor.

    Returns:
        A tuple of (badge_text, color) where badge_text includes an
        emoji indicator and color is a CSS-friendly color name.
    """
    low, high = thresholds

    if reverse:
        # Higher is better (e.g. quality score)
        if value >= high:
            return ("🟢 Healthy", "green")
        if value >= low:
            return ("🟡 Moderate", "orange")
        return ("🔴 Needs Improvement", "red")

    # Lower is better (e.g. emissions, runtime)
    if value <= low:
        return ("🟢 Healthy", "green")
    if value <= high:
        return ("🟡 Moderate", "orange")
    return ("🔴 Needs Improvement", "red")


def score_to_grade(score: float) -> str:
    """Convert a numeric score (0-100) to a letter grade.

    Args:
        score: Numeric score between 0 and 100.

    Returns:
        A letter grade string from A+ down to F.
    """
    if score >= 90:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def format_time(seconds: float) -> str:
    """Format a duration in seconds into a human-readable string.

    Automatically picks the most appropriate unit (µs, ms, or s)
    and always shows two decimal places.

    Args:
        seconds: Duration in seconds.

    Returns:
        Formatted string such as ``'1.23 ms'`` or ``'0.45 s'``.
    """
    if seconds < 0.001:
        return f"{seconds * 1_000_000:.2f} µs"
    if seconds < 1:
        return f"{seconds * 1_000:.2f} ms"
    return f"{seconds:.2f} s"


def format_bytes(bytes_val: float) -> str:
    """Format a byte count into a human-readable string.

    Chooses KB, MB, or GB depending on magnitude and always
    shows two decimal places.

    Args:
        bytes_val: Size in bytes.

    Returns:
        Formatted string such as ``'2.50 MB'`` or ``'128.00 KB'``.
    """
    if bytes_val < 1024:
        return f"{bytes_val:.2f} B"
    if bytes_val < 1024 ** 2:
        return f"{bytes_val / 1024:.2f} KB"
    if bytes_val < 1024 ** 3:
        return f"{bytes_val / (1024 ** 2):.2f} MB"
    return f"{bytes_val / (1024 ** 3):.2f} GB"


# ---------------------------------------------------------------------------
# Sample code snippets for the playground
# ---------------------------------------------------------------------------

SAMPLE_CODES: dict[str, str] = {
    "Fibonacci Calculator": """\
# Recursive Fibonacci — works but very inefficient for large n
import sys

def fibonacci(n):
    if n <= 0:
        return 0
    if n == 1:
        return 1
    return fibonacci(n - 1) + fibonacci(n - 2)

def main():
    numbers = [5, 10, 15, 20, 25, 30]
    for num in numbers:
        result = fibonacci(num)
        print(f"fibonacci({num}) = {result}")

if __name__ == "__main__":
    main()
""",
    "Data Processor": """\
# Data processing with manual loops — could use list comprehensions
def process_records(records):
    filtered = []
    for record in records:
        if record["age"] >= 18:
            filtered.append(record)

    names = []
    for record in filtered:
        names.append(record["name"].upper())

    total_age = 0
    for record in filtered:
        total_age = total_age + record["age"]
    average_age = total_age / len(filtered) if filtered else 0

    result = {"names": names, "average_age": average_age, "count": len(filtered)}
    return result

data = [
    {"name": "alice", "age": 25},
    {"name": "bob", "age": 17},
    {"name": "carol", "age": 30},
    {"name": "dave", "age": 15},
    {"name": "eve", "age": 22},
]
print(process_records(data))
""",
    "Matrix Operations": """\
# Matrix multiplication using nested loops — could use numpy
def create_matrix(rows, cols, fill=1):
    matrix = []
    for i in range(rows):
        row = []
        for j in range(cols):
            row.append(fill * (i + j))
        matrix.append(row)
    return matrix

def multiply_matrices(a, b):
    rows_a = len(a)
    cols_b = len(b[0])
    cols_a = len(a[0])
    result = [[0 for _ in range(cols_b)] for _ in range(rows_a)]
    for i in range(rows_a):
        for j in range(cols_b):
            for k in range(cols_a):
                result[i][j] += a[i][k] * b[k][j]
    return result

m1 = create_matrix(3, 3)
m2 = create_matrix(3, 3, fill=2)
product = multiply_matrices(m1, m2)
for row in product:
    print(row)
""",
    "File Handler": """\
# File handling with several issues:
# - unused imports, bare except, no context manager
import os
import sys
import json
import random

def read_data(filepath):
    try:
        f = open(filepath, "r")
        data = f.read()
        f.close()
        return data
    except:
        print("Something went wrong")
        return None

def write_report(filepath, content):
    f = open(filepath, "w")
    f.write(str(content))
    f.close()

def process_file(input_path, output_path):
    raw = read_data(input_path)
    if raw == None:
        return False
    lines = raw.split("\\n")
    processed = []
    for i in range(len(lines)):
        line = lines[i].strip()
        if line != "":
            processed.append(line)
    write_report(output_path, "\\n".join(processed))
    return True
""",
}
