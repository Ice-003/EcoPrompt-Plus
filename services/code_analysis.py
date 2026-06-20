"""
services/code_analysis.py
─────────────────────────
Comprehensive static analysis that combines Python's built-in AST module,
Pylint, and Radon to produce a unified quality report for user-submitted code.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Optional

from radon.complexity import cc_visit, cc_rank
from radon.metrics import mi_visit
from radon.raw import analyze as radon_raw_analyze


# ──────────────────────────────────────────────
# Dataclasses
# ──────────────────────────────────────────────

@dataclass
class AnalysisFinding:
    """A single issue discovered during static analysis.

    Attributes:
        category:  Short label such as 'unused-import' or 'deep-nesting'.
        severity:  One of 'error', 'warning', or 'info'.
        message:   Human-readable description of the issue.
        line:      Source line number where the issue occurs (None if unknown).
    """

    category: str
    severity: str          # 'error' | 'warning' | 'info'
    message: str
    line: Optional[int] = None


@dataclass
class AnalysisResult:
    """Aggregated output of all analysis passes.

    Attributes:
        findings:              Every issue found across AST, Pylint, and Radon.
        complexity_scores:     Per-function cyclomatic complexity from Radon.
        maintainability_index: Radon maintainability index (0-100, higher = better).
        loc_metrics:           Lines-of-code breakdown from Radon.
        pylint_score:          Pylint's 0-10 quality score.
    """

    findings: List[AnalysisFinding] = field(default_factory=list)
    complexity_scores: Dict[str, dict] = field(default_factory=dict)
    maintainability_index: float = 0.0
    loc_metrics: Dict[str, int] = field(default_factory=dict)
    pylint_score: float = 0.0


# ──────────────────────────────────────────────
# Severity ordering helper
# ──────────────────────────────────────────────

_SEVERITY_ORDER: Dict[str, int] = {"error": 0, "warning": 1, "info": 2}


def _severity_key(finding: AnalysisFinding) -> int:
    """Return a sort key so that errors come first, then warnings, then info."""
    return _SEVERITY_ORDER.get(finding.severity, 3)


# ──────────────────────────────────────────────
# AST Analysis
# ──────────────────────────────────────────────

# Variable names that are acceptable as single-letter in loop contexts.
_LOOP_VARS_ALLOWED: set[str] = {"i", "j", "k", "x", "y", "z"}


class _NestingVisitor(ast.NodeVisitor):
    """Walk the AST and record findings for deep nesting (> 3 levels)."""

    _NESTING_NODES = (ast.If, ast.For, ast.While, ast.With, ast.Try)

    def __init__(self) -> None:
        self.findings: List[AnalysisFinding] = []

    # ------------------------------------------------------------------
    def _walk_nesting(self, node: ast.AST, depth: int) -> None:
        """Recursively descend into nesting constructs, tracking depth."""
        for child in ast.iter_child_nodes(node):
            if isinstance(child, self._NESTING_NODES):
                new_depth = depth + 1
                if new_depth > 3:
                    self.findings.append(
                        AnalysisFinding(
                            category="deep-nesting",
                            severity="warning",
                            message=(
                                f"Code is nested {new_depth} levels deep "
                                f"(limit is 3)."
                            ),
                            line=getattr(child, "lineno", None),
                        )
                    )
                self._walk_nesting(child, new_depth)
            else:
                self._walk_nesting(child, depth)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self._walk_nesting(node, 0)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef  # reuse for async defs


def _analyze_ast(code: str) -> List[AnalysisFinding]:
    """Run lightweight AST-based checks on *code* and return findings.

    Checks performed:
    * Unused imports
    * Star imports (``from x import *``)
    * Deep nesting (> 3 levels)
    * Long functions (> 50 lines)
    * Bad naming (single-letter vars outside loops, non-snake_case functions)
    * Bare ``except`` clauses
    * Mutable default arguments (``def f(x=[])``, ``def f(x={})``)
    """

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [
            AnalysisFinding(
                category="syntax-error",
                severity="error",
                message=f"Could not parse code: {exc}",
                line=getattr(exc, "lineno", None),
            )
        ]

    findings: List[AnalysisFinding] = []

    # ── Collect import names ────────────────────────────────────────
    imported_names: Dict[str, int] = {}  # name -> lineno

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname if alias.asname else alias.name
                imported_names[name] = node.lineno

        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    findings.append(
                        AnalysisFinding(
                            category="star-import",
                            severity="warning",
                            message=(
                                f"Star import from '{node.module}' makes it "
                                "hard to track where names come from."
                            ),
                            line=node.lineno,
                        )
                    )
                else:
                    name = alias.asname if alias.asname else alias.name
                    imported_names[name] = node.lineno

    # ── Check which imports are actually used ───────────────────────
    used_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used_names.add(node.id)
        # Handle attribute access like `os.path` — the top-level `os` is a Name
        # node, which is already captured above.

    for name, lineno in imported_names.items():
        # For dotted imports like `import os.path`, check the top-level name
        top_level = name.split(".")[0]
        if top_level not in used_names:
            findings.append(
                AnalysisFinding(
                    category="unused-import",
                    severity="warning",
                    message=f"'{name}' is imported but never used.",
                    line=lineno,
                )
            )

    # ── Deep nesting ────────────────────────────────────────────────
    nesting_visitor = _NestingVisitor()
    nesting_visitor.visit(tree)
    findings.extend(nesting_visitor.findings)

    # ── Long functions & mutable defaults & bare excepts & naming ──
    _SNAKE_CASE_RE = re.compile(r"^_?[a-z][a-z0-9_]*$")

    for node in ast.walk(tree):
        # Long functions (> 50 lines)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.end_lineno and node.lineno:
                length = node.end_lineno - node.lineno + 1
                if length > 50:
                    findings.append(
                        AnalysisFinding(
                            category="long-function",
                            severity="warning",
                            message=(
                                f"Function '{node.name}' is {length} lines "
                                f"long (limit is 50)."
                            ),
                            line=node.lineno,
                        )
                    )

            # Non-snake_case function names (skip dunder methods)
            if not node.name.startswith("__") and not _SNAKE_CASE_RE.match(
                node.name
            ):
                findings.append(
                    AnalysisFinding(
                        category="bad-naming",
                        severity="info",
                        message=(
                            f"Function '{node.name}' does not follow "
                            "snake_case naming convention."
                        ),
                        line=node.lineno,
                    )
                )

            # Mutable default arguments
            for default in node.args.defaults + node.args.kw_defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        AnalysisFinding(
                            category="mutable-default",
                            severity="error",
                            message=(
                                f"Function '{node.name}' uses a mutable "
                                "default argument. Use None and assign "
                                "inside the function body instead."
                            ),
                            line=node.lineno,
                        )
                    )

        # Bare except clauses
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                AnalysisFinding(
                    category="bare-except",
                    severity="warning",
                    message=(
                        "Bare 'except' catches all exceptions including "
                        "KeyboardInterrupt and SystemExit. Catch a "
                        "specific exception instead."
                    ),
                    line=node.lineno,
                )
            )

    # ── Single-letter variable names (outside loop targets) ────────
    # Gather names used as loop targets so we can allow i, j, k, …
    loop_target_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            loop_target_names.add(node.target.id)

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and len(node.id) == 1:
            # Allow conventional loop vars & underscore
            if node.id == "_":
                continue
            if node.id in _LOOP_VARS_ALLOWED and node.id in loop_target_names:
                continue
            # Only flag assignments (stores) to avoid noise from reads
            if isinstance(node.ctx, ast.Store):
                findings.append(
                    AnalysisFinding(
                        category="bad-naming",
                        severity="info",
                        message=(
                            f"Single-letter variable name '{node.id}' "
                            "reduces readability."
                        ),
                        line=node.lineno,
                    )
                )

    return findings


# ──────────────────────────────────────────────
# Pylint Analysis
# ──────────────────────────────────────────────

# Map pylint message types to our severity levels.
_PYLINT_SEVERITY: Dict[str, str] = {
    "fatal": "error",
    "error": "error",
    "warning": "warning",
    "convention": "info",
    "refactor": "info",
    "information": "info",
}


def _analyze_pylint(code: str) -> Tuple[List[AnalysisFinding], float]:
    """Run Pylint on *code* and return (findings, score).

    The code is written to a temporary file so Pylint can process it.
    If Pylint is not installed or crashes, this returns ``([], 0.0)``
    gracefully.
    """

    tmp_path: Optional[str] = None
    try:
        # Write code to a temp .py file
        fd, tmp_path = tempfile.mkstemp(suffix=".py", prefix="ecoprompt_lint_")
        os.close(fd)
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(code)

        findings: List[AnalysisFinding] = []
        score: float = 0.0

        # ── JSON run for individual messages ────────────────────────
        try:
            json_result = subprocess.run(
                [
                    "pylint",
                    tmp_path,
                    "--output-format=json",
                    "--disable=C0114,C0115,C0116",  # skip missing docstrings
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if json_result.stdout.strip():
                messages = json.loads(json_result.stdout)
                for msg in messages:
                    findings.append(
                        AnalysisFinding(
                            category=msg.get("symbol", msg.get("message-id", "pylint")),
                            severity=_PYLINT_SEVERITY.get(
                                msg.get("type", ""), "info"
                            ),
                            message=msg.get("message", ""),
                            line=msg.get("line"),
                        )
                    )
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            pass
        except FileNotFoundError:
            # Pylint is not installed
            return [], 0.0

        # ── Text run to extract the score line ──────────────────────
        try:
            text_result = subprocess.run(
                [
                    "pylint",
                    tmp_path,
                    "--disable=C0114,C0115,C0116",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            # Score line looks like:
            # "Your code has been rated at 7.50/10 (previous run: …)"
            score_match = re.search(
                r"rated at\s+(-?[\d.]+)/10", text_result.stdout
            )
            if score_match:
                score = float(score_match.group(1))
        except (subprocess.TimeoutExpired, FileNotFoundError, ValueError):
            pass

        return findings, score

    except Exception:
        return [], 0.0

    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


# ──────────────────────────────────────────────
# Radon Analysis
# ──────────────────────────────────────────────

def _analyze_radon(code: str) -> Tuple[Dict[str, dict], float, Dict[str, int]]:
    """Compute cyclomatic complexity, maintainability index, and LOC metrics.

    Returns:
        A 3-tuple of ``(complexity_scores, maintainability_index, loc_metrics)``.

        * **complexity_scores** maps each function/method name to
          ``{"complexity": int, "rank": str}`` where rank is A–F.
        * **maintainability_index** is a float 0–100 (higher is better).
        * **loc_metrics** contains ``loc``, ``sloc``, ``comments``, ``blank``.
    """

    complexity_scores: Dict[str, dict] = {}
    maintainability_index: float = 0.0
    loc_metrics: Dict[str, int] = {}

    # ── Cyclomatic complexity ───────────────────────────────────────
    try:
        blocks = cc_visit(code)
        for block in blocks:
            complexity_scores[block.name] = {
                "complexity": block.complexity,
                "rank": cc_rank(block.complexity),
            }
    except Exception:
        pass

    # ── Maintainability index ───────────────────────────────────────
    try:
        mi_score = mi_visit(code, multi=False)
        maintainability_index = round(mi_score, 2)
    except Exception:
        pass

    # ── LOC metrics ─────────────────────────────────────────────────
    try:
        raw = radon_raw_analyze(code)
        loc_metrics = {
            "loc": raw.loc,
            "sloc": raw.sloc,
            "comments": raw.comments,
            "blank": raw.blank,
        }
    except Exception:
        pass

    return complexity_scores, maintainability_index, loc_metrics


# ──────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────

def analyze_code(code: str) -> AnalysisResult:
    """Run all static-analysis passes on *code* and return a unified result.

    The analysis combines:
    1. **AST checks** — unused imports, deep nesting, long functions, bad
       naming, star imports, bare excepts, and mutable default arguments.
    2. **Pylint** — full lint pass with JSON output and a 0-10 score.
    3. **Radon** — cyclomatic complexity, maintainability index, and LOC
       metrics.

    Findings are sorted by severity (error → warning → info) before being
    returned.
    """

    # 1. AST analysis (always works as long as code is parseable)
    ast_findings = _analyze_ast(code)

    # 2. Pylint analysis (gracefully degrades if pylint is unavailable)
    pylint_findings, pylint_score = _analyze_pylint(code)

    # 3. Radon analysis (gracefully degrades on errors)
    complexity_scores, maintainability_index, loc_metrics = _analyze_radon(code)

    # Merge & sort findings
    all_findings = ast_findings + pylint_findings
    all_findings.sort(key=_severity_key)

    return AnalysisResult(
        findings=all_findings,
        complexity_scores=complexity_scores,
        maintainability_index=maintainability_index,
        loc_metrics=loc_metrics,
        pylint_score=pylint_score,
    )
