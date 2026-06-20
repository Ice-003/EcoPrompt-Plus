"""
Optimization Service — orchestrates the full code-optimization pipeline.

Measures the original code, asks the AI to optimise it, measures the
optimised version, and returns a side-by-side comparison with savings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from services.execution_service import execute_code
from services.carbon_service import CarbonMetrics, estimate_carbon_savings, measure_carbon


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------
@dataclass
class OptimizationResult:
    """Holds everything produced by the optimisation pipeline."""

    original_code: str
    optimized_code: str
    explanation: str
    improvements: List[str]
    original_metrics: Dict[str, Any]
    optimized_metrics: Dict[str, Any]
    savings: Dict[str, float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_optimization(
    code: str,
    ai_service: Any,
    analysis_context: str = "",
) -> OptimizationResult:
    """Run the full optimisation pipeline for *code*.

    Steps:
        1. Execute the original code and collect runtime metrics.
        2. Ask the AI to produce an optimised version.
        3. Execute the optimised code and collect its metrics.
        4. Compute runtime / memory / carbon savings.

    Args:
        code: Original Python source code.
        ai_service: An ``AIService`` instance (or any object with an
            ``optimize_code(code, context)`` method).
        analysis_context: Optional static-analysis output to feed the AI.

    Returns:
        An ``OptimizationResult`` with both metrics and the savings breakdown.
    """
    # --- 1. Original execution metrics -----------------------------------
    try:
        original_exec = execute_code(code)
        original_metrics: Dict[str, Any] = {
            "status": original_exec.get("status", "unknown"),
            "runtime_seconds": original_exec.get("runtime_seconds", 0.0),
            "memory_mb": original_exec.get("memory_mb", 0.0),
        }
    except Exception:
        original_metrics = {
            "status": "error",
            "runtime_seconds": 0.0,
            "memory_mb": 0.0,
        }

    # --- 2. AI-powered optimisation --------------------------------------
    try:
        ai_result = ai_service.optimize_code(code, analysis_context)
        optimized_code: str = ai_result.get("optimized_code", code)
        explanation: str = ai_result.get("explanation", "")
        improvements: List[str] = list(ai_result.get("improvements", []))
    except Exception:
        return OptimizationResult(
            original_code=code,
            optimized_code=code,
            explanation="AI optimization failed. Returning the original code.",
            improvements=[],
            original_metrics=original_metrics,
            optimized_metrics=original_metrics,
            savings={},
        )

    # --- 3. Optimised execution metrics ----------------------------------
    try:
        optimized_exec = execute_code(optimized_code)
        optimized_metrics: Dict[str, Any] = {
            "status": optimized_exec.get("status", "unknown"),
            "runtime_seconds": optimized_exec.get("runtime_seconds", 0.0),
            "memory_mb": optimized_exec.get("memory_mb", 0.0),
        }
    except Exception:
        optimized_metrics = {
            "status": "error",
            "runtime_seconds": 0.0,
            "memory_mb": 0.0,
        }

    # --- 4. Calculate savings --------------------------------------------
    savings = _compute_savings(original_metrics, optimized_metrics)

    # --- 5. Optional: carbon savings -------------------------------------
    try:
        original_carbon: CarbonMetrics = measure_carbon(code)
        optimized_carbon: CarbonMetrics = measure_carbon(optimized_code)
        carbon_savings = estimate_carbon_savings(original_carbon, optimized_carbon)

        original_metrics["carbon_emissions_grams"] = original_carbon.emissions_grams
        optimized_metrics["carbon_emissions_grams"] = optimized_carbon.emissions_grams
        savings.update(carbon_savings)
    except Exception:
        # Carbon measurement is optional — proceed without it
        pass

    return OptimizationResult(
        original_code=code,
        optimized_code=optimized_code,
        explanation=explanation,
        improvements=improvements,
        original_metrics=original_metrics,
        optimized_metrics=optimized_metrics,
        savings=savings,
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _compute_savings(
    original: Dict[str, Any],
    optimized: Dict[str, Any],
) -> Dict[str, float]:
    """Return runtime and memory percentage savings.

    Args:
        original: Metrics dict from the original run.
        optimized: Metrics dict from the optimised run.

    Returns:
        Dict with ``runtime_savings_pct`` and ``memory_savings_pct``.
    """
    def _pct(old: float, new: float) -> float:
        if old == 0:
            return 0.0
        return round((old - new) / old * 100.0, 2)

    orig_rt = float(original.get("runtime_seconds", 0.0))
    opt_rt = float(optimized.get("runtime_seconds", 0.0))
    orig_mem = float(original.get("memory_mb", 0.0))
    opt_mem = float(optimized.get("memory_mb", 0.0))

    return {
        "runtime_savings_pct": _pct(orig_rt, opt_rt),
        "memory_savings_pct": _pct(orig_mem, opt_mem),
    }
