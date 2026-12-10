"""Monte Carlo iGaming & slot economy simulator for RTP, volatility, survival, and NGR tuning."""

from __future__ import annotations

__all__ = [
    "CohortSummary",
    "ConvergenceReport",
    "GameMathProfile",
    "OptimizationReport",
    "PROFILES",
    "PaytableTier",
    "PlayerArchetype",
    "optimize_economy",
    "simulate_cohort_month",
    "simulate_hold_convergence",
]


def __getattr__(name: str):
    if name in ("GameMathProfile", "PROFILES", "PaytableTier"):
        from . import paytable

        return getattr(paytable, name)
    if name in (
        "CohortSummary",
        "ConvergenceReport",
        "PlayerArchetype",
        "simulate_cohort_month",
        "simulate_hold_convergence",
    ):
        from . import monte_carlo

        return getattr(monte_carlo, name)
    if name in ("OptimizationReport", "optimize_economy"):
        from . import optimizer

        return getattr(optimizer, name)
    raise AttributeError(f"module 'economy_sim' has no attribute {name!r}")
