"""Unit tests for paytable math decomposition, CLT convergence, wallet survival, and NGR optimization."""

from __future__ import annotations

import math
import unittest

from economy_sim.monte_carlo import simulate_cohort_month, simulate_hold_convergence
from economy_sim.optimizer import optimize_economy
from economy_sim.paytable import PROFILES, GameMathProfile, PaytableTier


class EconomySimulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.conv = simulate_hold_convergence(PROFILES["tuned_cascade"], n_paths=24, seed=2203)
        cls.opt = optimize_economy(n_players=650, seed=2203)

    def test_paytable_validation_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            GameMathProfile("bad", "Bad", base_bet=0.0, tiers=(PaytableTier("A", 2.0, 0.2),))
        with self.assertRaises(ValueError):
            GameMathProfile("bad", "Bad", base_bet=1.0, tiers=())
        with self.assertRaises(ValueError):
            GameMathProfile("bad", "Bad", base_bet=1.0, tiers=(PaytableTier("A", -1.0, 0.2),))
        with self.assertRaises(ValueError):
            GameMathProfile(
                "bad",
                "Bad",
                base_bet=1.0,
                tiers=(PaytableTier("A", 1.5, 0.6), PaytableTier("B", 2.0, 0.5)),
            )

    def test_analytical_rtp_hold_and_hit_frequency_exact(self) -> None:
        prof = GameMathProfile(
            "unit",
            "Unit Two-Tier",
            base_bet=1.0,
            tiers=(PaytableTier("Small", 1.0, 0.20), PaytableTier("Big", 7.0, 0.10)),
        )
        # RTP = 0.20*1 + 0.10*7 = 0.90; Hold = 0.10; HF = 0.30
        self.assertAlmostEqual(prof.theoretical_rtp, 0.90, places=9)
        self.assertAlmostEqual(prof.theoretical_hold, 0.10, places=9)
        self.assertAlmostEqual(prof.hit_frequency, 0.30, places=9)
        self.assertAlmostEqual(prof.loss_probability, 0.70, places=9)
        # E[X^2] = 0.20*1 + 0.10*49 = 5.10; Var = 5.10 - 0.81 = 4.29
        self.assertAlmostEqual(prof.variance_per_spin, 4.29, places=9)
        self.assertAlmostEqual(prof.std_per_spin, math.sqrt(4.29), places=9)
        self.assertAlmostEqual(prof.volatility_index_95, 1.96 * math.sqrt(4.29), places=9)

    def test_all_four_profiles_have_exact_target_rtps(self) -> None:
        self.assertAlmostEqual(PROFILES["extreme_jackpot"].theoretical_rtp, 0.902, places=4)
        self.assertAlmostEqual(PROFILES["classic_stepper"].theoretical_rtp, 0.912, places=4)
        self.assertAlmostEqual(PROFILES["balanced_video"].theoretical_rtp, 0.918, places=4)
        self.assertAlmostEqual(PROFILES["tuned_cascade"].theoretical_rtp, 0.924, places=4)

    def test_volatility_index_decreases_from_extreme_to_tuned(self) -> None:
        vis = [
            PROFILES["extreme_jackpot"].volatility_index_95,
            PROFILES["classic_stepper"].volatility_index_95,
            PROFILES["balanced_video"].volatility_index_95,
            PROFILES["tuned_cascade"].volatility_index_95,
        ]
        self.assertEqual(vis, sorted(vis, reverse=True))

    def test_clt_confidence_band_shrinks_as_inv_sqrt_n(self) -> None:
        lo1, exp1, hi1 = PROFILES["tuned_cascade"].hold_confidence_band(1000)
        lo2, exp2, hi2 = PROFILES["tuned_cascade"].hold_confidence_band(100000)
        self.assertAlmostEqual(exp1, exp2, places=9)
        w1 = hi1 - lo1
        w2 = hi2 - lo2
        self.assertAlmostEqual(w1 / w2, 10.0, places=5)

    def test_monte_carlo_100k_mean_hold_converges_inside_clt_band(self) -> None:
        last = self.conv.checkpoints[-1]
        self.assertEqual(last.spins, 100000)
        self.assertGreaterEqual(last.empirical_mean_hold_pct, last.analytical_lower_95_pct)
        self.assertLessEqual(last.empirical_mean_hold_pct, last.analytical_upper_95_pct)
        self.assertLess(abs(last.empirical_mean_hold_pct - self.conv.theoretical_hold_pct), 0.75)

    def test_empirical_dispersion_narrows_with_spin_volume(self) -> None:
        c_250 = self.conv.checkpoints[0]
        c_100k = self.conv.checkpoints[-1]
        span_250 = c_250.empirical_max_hold_pct - c_250.empirical_min_hold_pct
        span_100k = c_100k.empirical_max_hold_pct - c_100k.empirical_min_hold_pct
        self.assertGreater(span_250, span_100k * 4.0)

    def test_tuned_profile_delivers_longer_tod_and_lower_early_bust(self) -> None:
        ext = simulate_cohort_month(PROFILES["extreme_jackpot"], reinvestment_pct=0.0, n_players=650, seed=2203)
        tuned = simulate_cohort_month(PROFILES["tuned_cascade"], reinvestment_pct=0.0, n_players=650, seed=2203)
        self.assertGreater(tuned.session1_median_spins, ext.session1_median_spins * 1.5)
        self.assertLess(tuned.early_bust_rate_pct, ext.early_bust_rate_pct)
        self.assertGreater(tuned.repeat_visit_rate_pct, ext.repeat_visit_rate_pct)

    def test_gross_ggr_equals_cash_ngr_plus_promo_cost(self) -> None:
        for r in self.opt.grid_results:
            self.assertAlmostEqual(r.gross_ggr_30d, r.cash_ngr_30d + r.promo_cost_30d, places=1)

    def test_tuned_cascade_ngr_curve_is_concave_with_interior_peak(self) -> None:
        curve = {
            r.reinvestment_pct: r.cash_ngr_30d
            for r in self.opt.grid_results
            if r.game_id == "tuned_cascade"
        }
        # Interior optimum strictly outperforms both 0% under-investment and 32% over-subsidization
        self.assertGreater(curve[12.0], curve[0.0])
        self.assertGreater(curve[12.0], curve[6.0])
        self.assertGreater(curve[12.0], curve[18.0])
        self.assertGreater(curve[12.0], curve[25.0])
        self.assertGreater(curve[12.0], curve[32.0])

    def test_over_reinvestment_inflates_ggr_while_eroding_cash_ngr(self) -> None:
        curve = {
            r.reinvestment_pct: r
            for r in self.opt.grid_results
            if r.game_id == "tuned_cascade"
        }
        self.assertGreater(curve[32.0].gross_ggr_30d, curve[12.0].gross_ggr_30d)
        self.assertLess(curve[32.0].cash_ngr_30d, curve[12.0].cash_ngr_30d)

    def test_optimization_finds_tuned_cascade_with_strong_ngr_lift(self) -> None:
        self.assertEqual(self.opt.optimal_profile, "tuned_cascade")
        self.assertEqual(self.opt.optimal_reinvestment_pct, 12.0)
        self.assertGreater(self.opt.ngr_lift_pct, 50.0)
        self.assertGreater(self.opt.median_tod_lift_pct, 100.0)
        self.assertGreater(self.opt.bust_rate_reduction_pct_pts, 5.0)

    def test_balanced_video_vs_tuned_optimal_shows_realistic_lift(self) -> None:
        bal_zero = next(
            r for r in self.opt.grid_results if r.game_id == "balanced_video" and r.reinvestment_pct == 0.0
        )
        lift = 100.0 * (self.opt.optimal_cash_ngr_30d - bal_zero.cash_ngr_30d) / bal_zero.cash_ngr_30d
        self.assertGreater(lift, 15.0)

    def test_seed_determinism_produces_identical_summaries(self) -> None:
        a = simulate_cohort_month(PROFILES["balanced_video"], reinvestment_pct=0.12, n_players=300, seed=99)
        b = simulate_cohort_month(PROFILES["balanced_video"], reinvestment_pct=0.12, n_players=300, seed=99)
        self.assertEqual(a, b)

    def test_invalid_reinvestment_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            simulate_cohort_month(PROFILES["tuned_cascade"], reinvestment_pct=-0.05)
        with self.assertRaises(ValueError):
            simulate_cohort_month(PROFILES["tuned_cascade"], reinvestment_pct=0.80)

    def test_hold_confidence_band_invalid_spins_raises(self) -> None:
        with self.assertRaises(ValueError):
            PROFILES["tuned_cascade"].hold_confidence_band(0)

    def test_zero_reinvestment_incurs_zero_promo_cost(self) -> None:
        s = simulate_cohort_month(PROFILES["classic_stepper"], reinvestment_pct=0.0, n_players=300, seed=7)
        self.assertEqual(s.promo_cost_30d, 0.0)
        self.assertAlmostEqual(s.gross_ggr_30d, s.cash_ngr_30d, places=2)

    def test_grid_results_cover_all_24_combinations(self) -> None:
        self.assertEqual(len(self.opt.grid_results), 4 * 6)


if __name__ == "__main__":
    unittest.main()
