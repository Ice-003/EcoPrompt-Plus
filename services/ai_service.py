"""
AI Service — Groq API client for AI-powered code analysis.

Provides error explanation, code review, code optimization, and
connection health checks via the Llama 3.3 70B model on Groq.
"""

import json
import re
from typing import Any, Dict, List

from groq import Groq


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MODEL: str = "llama-3.3-70b-versatile"
TEMPERATURE: float = 0.3


class AIService:
    """Thin wrapper around the Groq chat API for code-analysis tasks."""

    def __init__(self, api_key: str) -> None:
        """Initialise the service with a Groq API key.

        Args:
            api_key: Valid Groq API key string.
        """
        self.client: Groq = Groq(api_key=api_key)

    # ------------------------------------------------------------------
    # Public methods
    # ------------------------------------------------------------------

    def explain_error(self, error_msg: str, code: str) -> Dict[str, str]:
        """Ask the AI to explain a Python error in beginner-friendly language.

        Args:
            error_msg: The error message / traceback text.
            code: The source code that produced the error.

        Returns:
            Dict with keys: explanation, root_cause, fix, corrected_code.
        """
        prompt = (
            "You are a friendly Python tutor helping a beginner.\n\n"
            "The student ran the following code:\n"
            f"```python\n{code}\n```\n\n"
            f"And got this error:\n```\n{error_msg}\n```\n\n"
            "Please respond with ONLY valid JSON (no markdown, no extra text) "
            "containing these keys:\n"
            '  "explanation" — a simple, beginner-friendly explanation of the error\n'
            '  "root_cause"  — what specifically caused it\n'
            '  "fix"         — step-by-step instructions to fix it\n'
            '  "corrected_code" — the corrected Python code snippet\n'
        )

        try:
            response = self._chat(prompt)
            parsed = self._parse_json(response)

            # Guarantee all expected keys exist
            return {
                "explanation": parsed.get("explanation", response),
                "root_cause": parsed.get("root_cause", "See explanation above."),
                "fix": parsed.get("fix", "See explanation above."),
                "corrected_code": parsed.get("corrected_code", ""),
            }
        except Exception:
            return self._fallback_error_explanation(error_msg)

    def review_code(self, code: str) -> Dict[str, Any]:
        """Ask the AI to review code quality, maintainability & sustainability.

        Args:
            code: Python source code to review.

        Returns:
            Dict with keys: quality_score, maintainability_score,
            sustainability_score, security_score, summary, issues,
            recommendations.
        """
        prompt = (
            "You are an expert Python code reviewer.\n\n"
            "Analyse the following Python code and return ONLY valid JSON "
            "(no markdown formatting, no ```json blocks, no extra text).\n\n"
            "The JSON must have exactly these keys:\n"
            '  "quality_score"         — integer 0-100\n'
            '  "maintainability_score" — integer 0-100\n'
            '  "sustainability_score"  — integer 0-100\n'
            '  "security_score"        — integer 0-100\n'
            '  "summary"               — one-paragraph summary string\n'
            '  "issues"                — list of issue strings\n'
            '  "recommendations"       — list of recommendation strings\n\n'
            f"Code:\n```python\n{code}\n```"
        )

        try:
            response = self._chat(prompt)
            parsed = self._parse_json(response)
            return {
                "quality_score": int(parsed.get("quality_score", 0)),
                "maintainability_score": int(parsed.get("maintainability_score", 0)),
                "sustainability_score": int(parsed.get("sustainability_score", 0)),
                "security_score": int(parsed.get("security_score", 0)),
                "summary": parsed.get("summary", ""),
                "issues": list(parsed.get("issues", [])),
                "recommendations": list(parsed.get("recommendations", [])),
            }
        except Exception:
            return {
                "quality_score": 0,
                "maintainability_score": 0,
                "sustainability_score": 0,
                "security_score": 0,
                "summary": "AI review is currently unavailable.",
                "issues": [],
                "recommendations": [],
            }

    def optimize_code(
        self, code: str, analysis_context: str = ""
    ) -> Dict[str, Any]:
        """Ask the AI to optimise code for efficiency and sustainability.

        Args:
            code: Original Python source code.
            analysis_context: Optional static-analysis output to guide the AI.

        Returns:
            Dict with keys: optimized_code, explanation, improvements.
        """
        context_section = ""
        if analysis_context:
            context_section = (
                "\nHere is static-analysis feedback for the code:\n"
                f"```\n{analysis_context}\n```\n"
            )

        prompt = (
            "You are an expert Python developer focused on writing efficient, "
            "readable, and sustainable code.\n\n"
            f"Optimise the following Python code:{context_section}\n"
            f"```python\n{code}\n```\n\n"
            "Return ONLY valid JSON (no markdown, no extra text) with:\n"
            '  "optimized_code" — the full optimised Python code as a string\n'
            '  "explanation"    — explain what you changed and why\n'
            '  "improvements"   — a list of specific improvement strings\n'
        )

        try:
            response = self._chat(prompt)
            parsed = self._parse_json(response)
            return {
                "optimized_code": parsed.get("optimized_code", code),
                "explanation": parsed.get("explanation", "No explanation available."),
                "improvements": list(parsed.get("improvements", [])),
            }
        except Exception:
            return {
                "optimized_code": code,
                "explanation": "AI optimization is currently unavailable. Returning original code.",
                "improvements": [],
            }

    def check_connection(self) -> bool:
        """Verify that the Groq API key is valid with a minimal request.

        Returns:
            True if the API responds successfully, False otherwise.
        """
        try:
            self.client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=5,
                temperature=0,
            )
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _chat(self, prompt: str) -> str:
        """Send a single-turn chat message and return the assistant reply."""
        response = self.client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=TEMPERATURE,
        )
        return response.choices[0].message.content.strip()

    @staticmethod
    def _parse_json(text: str) -> Dict[str, Any]:
        """Parse JSON from the model response, stripping markdown fences."""
        # Remove ```json ... ``` wrappers if present
        cleaned = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
        cleaned = re.sub(r"```\s*$", "", cleaned, flags=re.MULTILINE)
        return json.loads(cleaned.strip())

    @staticmethod
    def _fallback_error_explanation(error_msg: str) -> Dict[str, str]:
        """Pattern-match common Python errors when the AI is unavailable.

        Args:
            error_msg: The error text (e.g. "NameError: name 'x' …").

        Returns:
            Dict with keys: explanation, root_cause, fix, corrected_code.
        """
        patterns: Dict[str, Dict[str, str]] = {
            "NameError": {
                "explanation": "You used a variable or function name that hasn't been defined yet.",
                "root_cause": "A name is referenced before assignment or is misspelled.",
                "fix": "Check for typos and make sure the variable is defined before you use it.",
            },
            "TypeError": {
                "explanation": "An operation was applied to a value of the wrong type.",
                "root_cause": "Incompatible types in an expression (e.g. adding a string and an int).",
                "fix": "Convert values to compatible types before the operation.",
            },
            "IndexError": {
                "explanation": "You tried to access a list element using an index that doesn't exist.",
                "root_cause": "The index is out of the valid range for the list.",
                "fix": "Make sure the index is between 0 and len(list) - 1.",
            },
            "SyntaxError": {
                "explanation": "Python couldn't understand your code because of a syntax mistake.",
                "root_cause": "Missing colon, bracket, quote, or other syntax element.",
                "fix": "Check the line mentioned in the error for missing punctuation.",
            },
            "ZeroDivisionError": {
                "explanation": "You tried to divide a number by zero.",
                "root_cause": "The divisor in a division or modulo operation is zero.",
                "fix": "Add a check to make sure the divisor is not zero before dividing.",
            },
            "AttributeError": {
                "explanation": "You tried to access an attribute or method that the object doesn't have.",
                "root_cause": "The object type doesn't support that attribute or it was misspelled.",
                "fix": "Verify the object type and check the correct attribute/method name.",
            },
            "ImportError": {
                "explanation": "Python couldn't import the module or name you requested.",
                "root_cause": "The module is not installed or the name doesn't exist in the module.",
                "fix": "Install the module with pip or check the import name for typos.",
            },
            "KeyError": {
                "explanation": "You tried to access a dictionary key that doesn't exist.",
                "root_cause": "The key is missing from the dictionary.",
                "fix": "Use dict.get(key, default) or check if the key exists first.",
            },
            "ValueError": {
                "explanation": "A function received an argument with the right type but an invalid value.",
                "root_cause": "The value is outside the expected range or format.",
                "fix": "Validate the value before passing it to the function.",
            },
            "FileNotFoundError": {
                "explanation": "Python couldn't find the file you tried to open.",
                "root_cause": "The file path is incorrect or the file doesn't exist.",
                "fix": "Double-check the file path and make sure the file exists.",
            },
        }

        for error_type, info in patterns.items():
            if error_type in error_msg:
                return {
                    "explanation": info["explanation"],
                    "root_cause": info["root_cause"],
                    "fix": info["fix"],
                    "corrected_code": "",
                }

        return {
            "explanation": f"An error occurred: {error_msg}",
            "root_cause": "Unable to determine the root cause automatically.",
            "fix": "Review the error message and traceback for clues.",
            "corrected_code": "",
        }
