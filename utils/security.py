"""
Code Security Scanner for EcoPrompt+.

Uses Python's ast module to statically analyse user-submitted code and
detect dangerous patterns *before* execution.  The scanner walks the
full AST tree once and collects every violation it finds so the user
gets a complete report rather than failing on the first issue.
"""

import ast
from typing import List, Tuple


# ---------------------------------------------------------------------------
# Blocked names / patterns
# ---------------------------------------------------------------------------

DANGEROUS_IMPORTS: set[str] = {
    "os", "shutil", "subprocess", "socket", "ctypes",
}

# "sys" is only dangerous when used for specific operations;
# we flag the import and then also catch sys.exit / sys.modules below.
RESTRICTED_IMPORTS: set[str] = {"sys"}

DANGEROUS_CALLS: set[str] = {
    "exec", "eval", "compile", "__import__", "globals", "locals",
}

DANGEROUS_OS_ATTRS: set[str] = {
    "system", "popen", "remove", "unlink", "rmdir",
}

DANGEROUS_SYS_ATTRS: set[str] = {
    "exit", "modules", "path",
}

FILE_WRITE_MODES: set[str] = {
    "w", "wb", "a", "ab", "r+", "rb+", "w+", "wb+", "a+", "ab+", "x", "xb",
}


# ---------------------------------------------------------------------------
# AST visitor
# ---------------------------------------------------------------------------

class _SecurityVisitor(ast.NodeVisitor):
    """Walk the AST and record every security violation."""

    def __init__(self) -> None:
        self.violations: List[str] = []

    # -- import / import-from -----------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            top_level = alias.name.split(".")[0]
            if top_level in DANGEROUS_IMPORTS:
                self.violations.append(
                    f"Line {node.lineno}: Importing '{alias.name}' is not "
                    f"allowed (dangerous module)."
                )
            if top_level in RESTRICTED_IMPORTS:
                self.violations.append(
                    f"Line {node.lineno}: Importing '{alias.name}' is "
                    f"restricted (potential dangerous operations)."
                )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            top_level = node.module.split(".")[0]
            if top_level in DANGEROUS_IMPORTS:
                self.violations.append(
                    f"Line {node.lineno}: Importing from '{node.module}' is "
                    f"not allowed (dangerous module)."
                )
            if top_level in RESTRICTED_IMPORTS:
                self.violations.append(
                    f"Line {node.lineno}: Importing from '{node.module}' is "
                    f"restricted (potential dangerous operations)."
                )
        self.generic_visit(node)

    # -- function calls -----------------------------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        # Plain calls like eval(...), exec(...)
        if isinstance(node.func, ast.Name):
            name: str = node.func.id
            if name in DANGEROUS_CALLS:
                self.violations.append(
                    f"Line {node.lineno}: Calling '{name}()' is not allowed "
                    f"(dangerous built-in)."
                )
            # open() with a write mode
            if name == "open":
                self._check_open_write(node)

        # Attribute calls like os.system(...), socket.connect(...)
        if isinstance(node.func, ast.Attribute):
            attr_name: str = node.func.attr
            # os.system / os.popen / os.remove …
            if isinstance(node.func.value, ast.Name):
                obj_name: str = node.func.value.id
                if obj_name == "os" and attr_name in DANGEROUS_OS_ATTRS:
                    self.violations.append(
                        f"Line {node.lineno}: Calling 'os.{attr_name}()' is "
                        f"not allowed (OS command)."
                    )
                if obj_name == "sys" and attr_name in DANGEROUS_SYS_ATTRS:
                    self.violations.append(
                        f"Line {node.lineno}: Calling 'sys.{attr_name}()' is "
                        f"not allowed (dangerous sys operation)."
                    )
                # socket.connect / socket.bind / …
                if obj_name == "socket" and attr_name in {
                    "connect", "bind", "listen", "send", "sendall", "recv",
                }:
                    self.violations.append(
                        f"Line {node.lineno}: Network operation "
                        f"'socket.{attr_name}()' is not allowed."
                    )

        self.generic_visit(node)

    # -- infinite loop detection --------------------------------------------

    def visit_While(self, node: ast.While) -> None:
        """Flag ``while True`` loops that contain no ``break`` statement."""
        if self._is_constant_true(node.test) and not self._has_break(node):
            self.violations.append(
                f"Line {node.lineno}: Potential infinite loop detected "
                f"('while True' without a 'break')."
            )
        self.generic_visit(node)

    # -- helpers ------------------------------------------------------------

    def _check_open_write(self, node: ast.Call) -> None:
        """Check if ``open()`` is called with a write-capable mode."""
        mode_value: str | None = None

        # Positional: open(filename, mode)
        if len(node.args) >= 2:
            mode_arg = node.args[1]
            if isinstance(mode_arg, ast.Constant) and isinstance(mode_arg.value, str):
                mode_value = mode_arg.value

        # Keyword: open(filename, mode="w")
        for kw in node.keywords:
            if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                if isinstance(kw.value.value, str):
                    mode_value = kw.value.value

        if mode_value is not None and mode_value in FILE_WRITE_MODES:
            self.violations.append(
                f"Line {node.lineno}: File write operation detected — "
                f"open() with mode '{mode_value}' is not allowed."
            )

    @staticmethod
    def _is_constant_true(node: ast.expr) -> bool:
        """Return True when the node is the literal ``True`` or ``1``."""
        if isinstance(node, ast.Constant):
            return node.value is True or node.value == 1
        return False

    @staticmethod
    def _has_break(node: ast.While) -> bool:
        """Return True if the while-body contains at least one ``break``."""
        for child in ast.walk(node):
            if isinstance(child, ast.Break):
                return True
        return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scan_code(code: str) -> Tuple[bool, List[str]]:
    """Statically analyse *code* for security violations.

    Args:
        code: A string of Python source code to scan.

    Returns:
        A tuple ``(is_safe, violations)`` where *is_safe* is ``True``
        when no violations were found and *violations* is a list of
        human-readable warning strings.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, [f"Syntax error in submitted code: {exc}"]

    visitor = _SecurityVisitor()
    visitor.visit(tree)

    is_safe: bool = len(visitor.violations) == 0
    return is_safe, visitor.violations
