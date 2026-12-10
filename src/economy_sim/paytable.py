"""Analytical paytable decomposition: RTP, Hold %, Hit Frequency, Variance, Volatility Index, and CLT bands."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class PaytableTier:
    name: str
    multiplier: float
    probability: float


@dataclass(frozen=True)
class GameMathProfile:
    game_id: str
    name: str
    base_bet: float
    tiers: tuple[PaytableTier, ...]
    pacing_bonus: float = 1.0

    def __post_init__(self) -> None:
        if self.base_bet <= 0:
            raise ValueError("base_bet must be strictly positive.")
        if not self.tiers:
            raise ValueError("Paytable must define at least one winning tier.")
        total_p = 0.0
        for t in self.tiers:
            if t.probability < 0 or t.multiplier <= 0:
                raise ValueError(f"Invalid tier {t.name}: multiplier must be > 0 and probability >= 0.")
            total_p += t.probability
        if total_p >= 1.0:
            raise ValueError(f"Sum of winning probabilities ({total_p:.6f}) must be strictly < 1.0.")

    @property
    def hit_frequency(self) -> float:
        return sum(t.probability for t in self.tiers)

    @property
    def loss_probability(self) -> float:
        return 1.0 - self.hit_frequency

    @property
    def theoretical_rtp(self) -> float:
        return sum(t.probability * t.multiplier for t in self.tiers)

    @property
    def theoretical_hold(self) -> float:
        return 1.0 - self.theoretical_rtp

    @property
    def variance_per_spin(self) -> float:
        rtp = self.theoretical_rtp
        second_moment = sum(t.probability * (t.multiplier ** 2) for t in self.tiers)
        return max(0.0, second_moment - (rtp ** 2))

    @property
    def std_per_spin(self) -> float:
        return math.sqrt(self.variance_per_spin)

    @property
    def volatility_index_95(self) -> float:
        """Standard 95% single-spin volatility index (1.96 * sigma)."""
        return 1.96 * self.std_per_spin

    def hold_confidence_band(self, n_spins: int, *, z: float = 1.96) -> tuple[float, float, float]:
        """Return (lower_hold, expected_hold, upper_hold) at spin volume n_spins."""
        if n_spins < 1:
            raise ValueError("n_spins must be >= 1.")
        margin = z * self.std_per_spin / math.sqrt(n_spins)
        h = self.theoretical_hold
        return (h - margin, h, h + margin)

    def summary_dict(self) -> dict:
        return {
            "game_id": self.game_id,
            "name": self.name,
            "base_bet": self.base_bet,
            "theoretical_rtp_pct": round(self.theoretical_rtp * 100.0, 2),
            "theoretical_hold_pct": round(self.theoretical_hold * 100.0, 2),
            "hit_frequency_pct": round(self.hit_frequency * 100.0, 2),
            "std_per_spin": round(self.std_per_spin, 3),
            "volatility_index_95": round(self.volatility_index_95, 2),
        }


# Four calibrated game economy profiles spanning extreme jackpot volatility to tuned cascade retention
PROFILES: dict[str, GameMathProfile] = {
    "extreme_jackpot": GameMathProfile(
        game_id="extreme_jackpot",
        name="High-Vol Progressive Link",
        base_bet=2.0,
        pacing_bonus=0.98,
        tiers=(
            PaytableTier("Micro Return", 0.5, 0.064),
            PaytableTier("Small Line", 1.5, 0.058),
            PaytableTier("Feature Hit", 4.5, 0.029),
            PaytableTier("Bonus Round", 20.0, 0.010),
            PaytableTier("Major Bonus", 70.0, 0.003),
            PaytableTier("Grand Link", 242.5, 0.001),
        ),
    ),
    "classic_stepper": GameMathProfile(
        game_id="classic_stepper",
        name="Classic 3-Reel Stepper",
        base_bet=2.0,
        pacing_bonus=1.00,
        tiers=(
            PaytableTier("Single Bar", 0.75, 0.110),
            PaytableTier("Cherry Pair", 1.55, 0.092),
            PaytableTier("Triple Sevens", 4.50, 0.035),
            PaytableTier("Mini Bonus", 18.0, 0.009),
            PaytableTier("Major Sevens", 60.0, 0.003),
            PaytableTier("Top Line", 187.4, 0.001),
        ),
    ),
    "balanced_video": GameMathProfile(
        game_id="balanced_video",
        name="Core Video Cabinet",
        base_bet=2.0,
        pacing_bonus=1.02,
        tiers=(
            PaytableTier("Low Cascade", 0.85, 0.1295),
            PaytableTier("Core Line", 1.65, 0.110),
            PaytableTier("Wild Respin", 5.00, 0.041),
            PaytableTier("Free Spins", 19.5, 0.0115),
            PaytableTier("Super Bonus", 45.0, 0.002),
            PaytableTier("Jackpot Tier", 107.175, 0.001),
        ),
    ),
    "tuned_cascade": GameMathProfile(
        game_id="tuned_cascade",
        name="Tuned Economy Hybrid",
        base_bet=2.0,
        pacing_bonus=1.05,
        tiers=(
            PaytableTier("Frequent Hit", 0.95, 0.145),
            PaytableTier("Cascade Win", 1.80, 0.125),
            PaytableTier("Multiplier Chain", 4.40, 0.045),
            PaytableTier("Hold & Spin", 14.5, 0.013),
            PaytableTier("Mega Feature", 32.0, 0.003),
            PaytableTier("Apex Prize", 78.75, 0.001),
        ),
    ),
}
