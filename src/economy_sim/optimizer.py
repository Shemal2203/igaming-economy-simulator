"""Grid optimizer evaluating math profiles x promo reinvestment rates for 30-day Cash NGR."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json

from .monte_carlo import CohortSummary, simulate_cohort_month
from .paytable import PROFILES

DEFAULT_REINVEST_GRID: tuple[float, ...] = (0.0, 0.06, 0.12, 0.18, 0.25, 0.32)


@dataclass(frozen=True)
class OptimizationReport:
    seed: int
    n_players: int
    baseline_profile: str
    baseline_reinvestment_pct: float
    baseline_cash_ngr_30d: float
    optimal_profile: str
    optimal_profile_name: str
    optimal_reinvestment_pct: float
    optimal_cash_ngr_30d: float
    ngr_lift_pct: float
    median_tod_lift_pct: float
    bust_rate_reduction_pct_pts: float
    grid_results: list[CohortSummary]

    def to_dict(self) -> dict:
        return asdict(self)


def optimize_economy(
    *,
    n_players: int = 650,
    seed: int = 2203,
    reinvestment_grid: tuple[float, ...] = DEFAULT_REINVEST_GRID,
) -> OptimizationReport:
    """Evaluate all 4 profiles across promotional reinvestment levels and rank by 30-day Cash NGR."""
    results: list[CohortSummary] = []
    for profile in PROFILES.values():
        for reinv in reinvestment_grid:
            summary = simulate_cohort_month(
                profile,
                reinvestment_pct=reinv,
                n_players=n_players,
                seed=seed,
            )
            results.append(summary)

    baseline = next(
        r for r in results if r.game_id == "extreme_jackpot" and abs(r.reinvestment_pct - 0.0) < 1e-6
    )
    optimal = max(results, key=lambda r: r.cash_ngr_30d)

    ngr_lift = 100.0 * (optimal.cash_ngr_30d - baseline.cash_ngr_30d) / baseline.cash_ngr_30d
    tod_lift = (
        100.0 * (optimal.session1_median_spins - baseline.session1_median_spins) / baseline.session1_median_spins
    )
    bust_drop = baseline.early_bust_rate_pct - optimal.early_bust_rate_pct

    return OptimizationReport(
        seed=seed,
        n_players=n_players,
        baseline_profile=baseline.game_id,
        baseline_reinvestment_pct=baseline.reinvestment_pct,
        baseline_cash_ngr_30d=baseline.cash_ngr_30d,
        optimal_profile=optimal.game_id,
        optimal_profile_name=optimal.name,
        optimal_reinvestment_pct=optimal.reinvestment_pct,
        optimal_cash_ngr_30d=optimal.cash_ngr_30d,
        ngr_lift_pct=round(ngr_lift, 1),
        median_tod_lift_pct=round(tod_lift, 1),
        bust_rate_reduction_pct_pts=round(bust_drop, 1),
        grid_results=results,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run iGaming Economy & Promo Reinvestment Optimizer.")
    parser.add_argument("--players", type=int, default=650)
    parser.add_argument("--seed", type=int, default=2203)
    args = parser.parse_args()

    report = optimize_economy(n_players=args.players, seed=args.seed)
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
