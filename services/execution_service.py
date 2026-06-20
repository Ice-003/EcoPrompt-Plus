"""
Secure Code Execution Service for EcoPrompt+.

Provides a safe execution pipeline that:
1. Scans user code for dangerous patterns via the AST security scanner.
2. Writes the code to a temporary file.
3. Runs it in an isolated subprocess with a configurable timeout.
4. Measures runtime and memory usage.
5. Cleans up temporary resources in all cases.
"""

import os
import sys
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from typing import Optional

import psutil

from utils.security import scan_code


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ExecutionResult:
    """Container for the outcome of a code-execution run."""

    success: bool
    status: str
    stdout: str = ""
    stderr: str = ""
    runtime: float = 0.0
    memory_used: float = 0.0  # megabytes
    error_type: Optional[str] = None
    error_message: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_error(stderr: str) -> tuple[Optional[str], Optional[str]]:
    """Extract the error type and message from a Python traceback.

    Looks for the last line that matches the pattern ``ErrorType: message``.
    Returns ``(None, None)`` when no recognisable error is found.

    Args:
        stderr: The raw stderr output from the subprocess.

    Returns:
        A tuple ``(error_type, error_message)``.
    """
    if not stderr.strip():
        return None, None

    # Walk lines in reverse — the last "Type: msg" line is the actual error.
    for line in reversed(stderr.strip().splitlines()):
        line = line.strip()
        if ":" in line and not line.startswith("File "):
            parts = line.split(":", maxsplit=1)
            error_type = parts[0].strip()
            error_message = parts[1].strip() if len(parts) > 1 else ""
            return error_type, error_message

    # Fallback: return raw stderr as the message.
    return "UnknownError", stderr.strip()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def execute_code(code: str, timeout: int = 30) -> ExecutionResult:
    """Execute user-submitted Python code securely.

    The function enforces the following safety pipeline:

    1. **Security scan** — the code is analysed for dangerous patterns
       (e.g. ``os.system``, ``eval``, infinite loops).  If violations
       are found the code is *never* executed.
    2. **Subprocess execution** — the code runs in a separate process
       so it cannot affect the host application.
    3. **Timeout** — a hard wall-clock limit prevents runaway scripts.
    4. **Memory measurement** — before/after RSS is recorded.

    Args:
        code: Python source code to execute.
        timeout: Maximum wall-clock seconds before the process is killed.

    Returns:
        An :class:`ExecutionResult` with execution details.
    """

    # ----- Step 1: Security scan -------------------------------------------
    is_safe, violations = scan_code(code)
    if not is_safe:
        return ExecutionResult(
            success=False,
            status="blocked",
            stderr="\n".join(violations),
            error_type="SecurityViolation",
            error_message=(
                f"Code blocked: {len(violations)} security "
                f"violation(s) detected."
            ),
        )

    # ----- Step 2: Write to temp file --------------------------------------
    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            delete=False,
            encoding="utf-8",
        ) as tmp:
            tmp.write(code)
            tmp_path = tmp.name

        # ----- Step 3: Measure memory before execution ---------------------
        process = psutil.Process()
        mem_before: int = process.memory_info().rss  # bytes

        # ----- Step 4: Execute in subprocess --------------------------------
        start_time: float = time.perf_counter()

        result = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        end_time: float = time.perf_counter()

        # ----- Step 5: Measure memory after execution ----------------------
        mem_after: int = process.memory_info().rss
        memory_used_mb: float = round(
            abs(mem_after - mem_before) / (1024 * 1024), 4
        )

        # ----- Step 6: Calculate runtime -----------------------------------
        runtime: float = round(end_time - start_time, 4)

        # ----- Step 7: Build result ----------------------------------------
        if result.returncode == 0:
            return ExecutionResult(
                success=True,
                status="completed",
                stdout=result.stdout,
                stderr=result.stderr,
                runtime=runtime,
                memory_used=memory_used_mb,
            )

        # Non-zero exit → parse traceback for error details.
        error_type, error_message = _parse_error(result.stderr)
        return ExecutionResult(
            success=False,
            status="error",
            stdout=result.stdout,
            stderr=result.stderr,
            runtime=runtime,
            memory_used=memory_used_mb,
            error_type=error_type,
            error_message=error_message,
        )

    except subprocess.TimeoutExpired:
        return ExecutionResult(
            success=False,
            status="timeout",
            stderr=f"Execution timed out after {timeout} seconds.",
            error_type="TimeoutError",
            error_message=f"Code execution exceeded the {timeout}s limit.",
        )

    except Exception as exc:
        return ExecutionResult(
            success=False,
            status="error",
            stderr=str(exc),
            error_type=type(exc).__name__,
            error_message=str(exc),
        )

    finally:
        # ----- Step 8: Clean up temp file ----------------------------------
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass  # Best-effort cleanup
