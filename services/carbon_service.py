"""
Carbon Service — measure and estimate carbon emissions from code execution.

Uses CodeCarbon's OfflineEmissionsTracker when available, otherwise falls
back to a formula-based estimation using India's grid carbon intensity.
"""

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from typing import Dict


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
INDIA_CARBON_INTENSITY: float = 0.82   # kg CO₂ per kWh (India grid average)
DEFAULT_POWER_WATTS: float = 50.0      # Typical laptop CPU TDP


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------
@dataclass
class CarbonMetrics:
    """Holds emission and energy measurements for a single code run."""

    emissions_kg: float
    energy_kwh: float
    duration_seconds: float
    cpu_power_watts: float
    carbon_intensity: float
    emissions_grams: float = field(init=False)

    def __post_init__(self) -> None:
        self.emissions_grams = self.emissions_kg * 1000.0


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def measure_carbon(code: str, timeout: int = 30) -> CarbonMetrics:
    """Execute *code* in a subprocess and measure its carbon footprint.

    Tries CodeCarbon first; falls back to formula-based estimation.

    Args:
        code: Python source code to execute.
        timeout: Maximum execution time in seconds.

    Returns:
        A ``CarbonMetrics`` instance with the measurement results.
    """
    try:
        return _measure_with_codecarbon(code, timeout)
    except Exception:
        # CodeCarbon unavailable or failed — use formula estimation
        return _measure_with_formula(code, timeout)


def estimate_carbon_savings(
    original: CarbonMetrics, optimized: CarbonMetrics
) -> Dict[str, float]:
    """Compare two ``CarbonMetrics`` and return percentage & absolute savings.

    Args:
        original: Metrics from the original code execution.
        optimized: Metrics from the optimised code execution.

    Returns:
        Dict with runtime, energy, and carbon savings (both percentage and
        absolute values).
    """
    def _pct(old: float, new: float) -> float:
        """Return percentage reduction; 0.0 when *old* is zero."""
        if old == 0:
            return 0.0
        return round((old - new) / old * 100.0, 2)

    return {
        "runtime_savings_pct": _pct(original.duration_seconds, optimized.duration_seconds),
        "runtime_savings_seconds": round(original.duration_seconds - optimized.duration_seconds, 6),
        "energy_savings_pct": _pct(original.energy_kwh, optimized.energy_kwh),
        "energy_savings_kwh": round(original.energy_kwh - optimized.energy_kwh, 10),
        "carbon_savings_pct": _pct(original.emissions_kg, optimized.emissions_kg),
        "carbon_savings_grams": round(
            (original.emissions_kg - optimized.emissions_kg) * 1000.0, 6
        ),
    }


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _run_code_subprocess(code: str, timeout: int) -> float:
    """Write *code* to a temp file, run it, and return wall-clock duration.

    Raises:
        subprocess.TimeoutExpired: if the code takes longer than *timeout*.
        RuntimeError: if the subprocess exits with a non-zero code.
    """
    tmp_path: str = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(code)
            tmp_path = tmp.name

        start = time.perf_counter()
        result = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        duration = time.perf_counter() - start

        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "Code exited with an error.")

        return duration
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _measure_with_codecarbon(code: str, timeout: int) -> CarbonMetrics:
    """Use CodeCarbon's OfflineEmissionsTracker to measure emissions."""
    from codecarbon import OfflineEmissionsTracker  # type: ignore[import-untyped]

    tracker = OfflineEmissionsTracker(
        country_iso_code="IND",
        save_to_file=False,
        log_level="error",
    )

    tracker.start()
    try:
        duration = _run_code_subprocess(code, timeout)
    finally:
        emissions_kg: float = tracker.stop()  # returns kg CO₂

    energy_kwh = tracker._total_energy.kWh if hasattr(tracker, "_total_energy") else 0.0

    return CarbonMetrics(
        emissions_kg=emissions_kg,
        energy_kwh=energy_kwh,
        duration_seconds=duration,
        cpu_power_watts=DEFAULT_POWER_WATTS,
        carbon_intensity=INDIA_CARBON_INTENSITY,
    )


def _measure_with_formula(code: str, timeout: int) -> CarbonMetrics:
    """Estimate emissions with a simple formula when CodeCarbon is unavailable.

    Formula:
        energy_kwh = power_watts × duration_seconds / 3_600 / 1_000
        emissions_kg = energy_kwh × carbon_intensity
    """
    try:
        duration = _run_code_subprocess(code, timeout)
    except Exception:
        # If execution itself fails, report zero-duration metrics
        duration = 0.0

    energy_kwh = DEFAULT_POWER_WATTS * duration / 3600.0 / 1000.0
    emissions_kg = energy_kwh * INDIA_CARBON_INTENSITY

    return CarbonMetrics(
        emissions_kg=emissions_kg,
        energy_kwh=energy_kwh,
        duration_seconds=duration,
        cpu_power_watts=DEFAULT_POWER_WATTS,
        carbon_intensity=INDIA_CARBON_INTENSITY,
    )
