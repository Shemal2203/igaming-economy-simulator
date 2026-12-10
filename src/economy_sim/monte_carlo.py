"""Monte Carlo spin trajectories, CLT hold convergence funnels, and 30-day cohort NGR simulation."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import asdict, dataclass
import math
import random
from statistics import median

from .paytable import GameMathProfile


@dataclass(frozen=True)
class PlayerArchetype:
    name: str
    weight: float
    bankroll_bets: int
    max_spins: int
    stop_win_mult: float


DEFAULT_ARCHETYPES: tuple[PlayerArchetype, ...] = (
    PlayerArchetype("Casual", 0.55, bankroll_bets=45, max_spins=480, stop_win_mult=3.2),
    PlayerArchetype("Core", 0.33, bankroll_bets=110, max_spins=720, stop_win_mult=3.4),
    PlayerArchetype("VIP", 0.12, bankroll_bets=240, max_spins=1050, stop_win_mult=3.6),
)


@dataclass(frozen=True)
class CheckpointStats:
    spins: int
    analytical_lower_95_pct: float
    analytical_hold_pct: float
    analytical_upper_95_pct: float
    empirical_mean_hold_pct: float
    empirical_min_hold_pct: float
    empirical_max_hold_pct: float


@dataclass(frozen=True)
class ConvergenceReport:
    game_id: str
    name: str
    n_paths: int
    max_spins: int
    theoretical_hold_pct: float
    volatility_index_95: float
    checkpoints: list[CheckpointStats]
    sample_paths_hold_pct: list[list[float]]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class CohortSummary:
    game_id: str
    name: str
    reinvestment_pct: float
    n_players: int
    theoretical_hold_pct: float
    volatility_index_95: float
    hit_frequency_pct: float
    session1_median_spins: float
    session1_mean_spins: float
    early_bust_rate_pct: float
    repeat_visit_rate_pct: float
    total_sessions_30d: int
    total_handle_30d: float
    gross_ggr_30d: float
    promo_cost_30d: float
    cash_ngr_30d: float
    ngr_per_player: float

    def to_dict(self) -> dict:
        return asdict(self)


def _compiled_cdf(profile: GameMathProfile) -> tuple[list[float], list[float]]:
    """Precompute cumulative probability thresholds and matching payout multipliers."""
    cum = []
    mults = []
    acc = 0.0
    for tier in profile.tiers:
        acc += tier.probability
        cum.append(acc)
        mults.append(tier.multiplier)
    return cum, mults


def simulate_hold_convergence(
    profile: GameMathProfile,
    *,
    spin_checkpoints: tuple[int, ...] = (250, 1000, 2500, 5000, 10000, 25000, 50000, 100000),
    n_paths: int = 24,
    seed: int = 2203,
) -> ConvergenceReport:
    """Simulate n_paths Monte Carlo trajectories to demonstrate 1/sqrt(N) hold convergence."""
    rng = random.Random(seed)
    cum, mults = _compiled_cdf(profile)
    max_hit_p = cum[-1]
    n_tiers = len(cum)
    sorted_ckpts = sorted(spin_checkpoints)
    max_spins = sorted_ckpts[-1]
    ckpt_set = set(sorted_ckpts)

    path_holds: dict[int, list[float]] = {c: [] for c in sorted_ckpts}
    sample_trajectories: list[list[float]] = []

    for p_idx in range(n_paths):
        total_returned_bets = 0.0
        traj: list[float] = []
        for spin in range(1, max_spins + 1):
            u = rng.random()
            if u < max_hit_p:
                idx = bisect_right(cum, u)
                if idx < n_tiers:
                    total_returned_bets += mults[idx]
            if spin in ckpt_set:
                realized_hold = (1.0 - (total_returned_bets / spin)) * 100.0
                path_holds[spin].append(realized_hold)
                if p_idx < 8:
                    traj.append(round(realized_hold, 3))
        if p_idx < 8:
            sample_trajectories.append(traj)

    ckpt_rows: list[CheckpointStats] = []
    for c in sorted_ckpts:
        lo, exp, hi = profile.hold_confidence_band(c, z=1.96)
        vals = path_holds[c]
        ckpt_rows.append(
            CheckpointStats(
                spins=c,
                analytical_lower_95_pct=round(lo * 100.0, 3),
                analytical_hold_pct=round(exp * 100.0, 3),
                analytical_upper_95_pct=round(hi * 100.0, 3),
                empirical_mean_hold_pct=round(sum(vals) / len(vals), 3),
                empirical_min_hold_pct=round(min(vals), 3),
                empirical_max_hold_pct=round(max(vals), 3),
            )
        )

    return ConvergenceReport(
        game_id=profile.game_id,
        name=profile.name,
        n_paths=n_paths,
        max_spins=max_spins,
        theoretical_hold_pct=round(profile.theoretical_hold * 100.0, 2),
        volatility_index_95=round(profile.volatility_index_95, 2),
        checkpoints=ckpt_rows,
        sample_paths_hold_pct=sample_trajectories,
    )


def _play_one_session(
    rng: random.Random,
    cum: list[float],
    mults: list[float],
    max_hit_p: float,
    base_bet: float,
    cash_bankroll: float,
    promo_credit: float,
    max_spins: int,
    stop_win_mult: float,
) -> tuple[int, float, float, float]:
    """Simulate a single player session and return (spins, handle, cash_out, promo_used)."""
    balance = cash_bankroll + promo_credit
    stop_win_cap = cash_bankroll * stop_win_mult + promo_credit
    spins = 0
    total_wagered = 0.0

    while balance >= base_bet and spins < max_spins and balance < stop_win_cap:
        balance -= base_bet
        total_wagered += base_bet
        spins += 1
        u = rng.random()
        if u < max_hit_p:
            idx = bisect_right(cum, u)
            if idx < len(mults):
                balance += base_bet * mults[idx]

    promo_used = min(promo_credit, total_wagered)
    # Non-cashable promotional credit cannot be cashed out un-wagered
    unspent_promo = max(0.0, promo_credit - promo_used)
    cash_out = max(0.0, balance - unspent_promo)
    return spins, total_wagered, cash_out, promo_used


def simulate_cohort_month(
    profile: GameMathProfile,
    *,
    reinvestment_pct: float = 0.0,
    n_players: int = 650,
    seed: int = 2203,
    archetypes: tuple[PlayerArchetype, ...] = DEFAULT_ARCHETYPES,
) -> CohortSummary:
    """Simulate 30-day cohort retention, Time-on-Device, GGR, Promo Cost, and Cash NGR."""
    if reinvestment_pct < 0.0 or reinvestment_pct > 0.60:
        raise ValueError("reinvestment_pct must be between 0.0 and 0.60.")

    rng = random.Random(seed)
    cum, mults = _compiled_cdf(profile)
    max_hit_p = cum[-1]
    base_bet = profile.base_bet

    weights = [a.weight for a in archetypes]
    arch_cdf = []
    acc = 0.0
    for w in weights:
        acc += w
        arch_cdf.append(acc)

    s1_spins: list[int] = []
    early_busts = 0
    repeat_players = 0
    total_sessions = 0
    total_handle = 0.0
    total_cash_in = 0.0
    total_cash_out = 0.0
    total_promo = 0.0

    for _ in range(n_players):
        u_arch = rng.random() * arch_cdf[-1]
        a_idx = min(len(archetypes) - 1, bisect_right(arch_cdf, u_arch))
        arch = archetypes[a_idx]
        cash_bankroll = arch.bankroll_bets * base_bet

        # Expected session theo ~5.5x bankroll * hold; promo credit equals reinvestment_pct of expected theo
        expected_theo = cash_bankroll * 5.5 * profile.theoretical_hold
        promo_credit = round(expected_theo * reinvestment_pct, 2)

        spins, handle, cash_out, promo_used = _play_one_session(
            rng, cum, mults, max_hit_p, base_bet, cash_bankroll, promo_credit, arch.max_spins, arch.stop_win_mult
        )
        s1_spins.append(spins)
        if spins < 55:
            early_busts += 1

        total_sessions += 1
        total_handle += handle
        total_cash_in += cash_bankroll
        total_cash_out += cash_out
        total_promo += promo_used

        # Behavioral 30-day return propensity driven by Time-on-Device longevity, non-bust-out,
        # pacing satisfaction, and saturating promo incentive (concave NGR optimum around ~12%).
        tod_score = min(1.30, spins / (arch.bankroll_bets * 4.5))
        bust_penalty = -0.14 if spins < 55 else 0.04
        promo_lift = 0.28 * (1.0 - math.exp(-reinvestment_pct / 0.075))
        return_prob = max(
            0.12,
            min(0.86, (0.34 + 0.14 * tod_score + bust_penalty + promo_lift) * profile.pacing_bonus),
        )

        # Up to 3 repeat visits across the 30-day window
        if rng.random() < return_prob:
            repeat_players += 1
            extra_visits = 1 + (1 if rng.random() < return_prob * 0.72 else 0) + (
                1 if rng.random() < return_prob * 0.45 else 0
            )
            for _v in range(extra_visits):
                r_promo = round(expected_theo * reinvestment_pct, 2)
                _, r_handle, r_out, r_used = _play_one_session(
                    rng, cum, mults, max_hit_p, base_bet, cash_bankroll, r_promo, arch.max_spins, arch.stop_win_mult
                )
                total_sessions += 1
                total_handle += r_handle
                total_cash_in += cash_bankroll
                total_cash_out += r_out
                total_promo += r_used

    cash_ngr = total_cash_in - total_cash_out
    gross_ggr = cash_ngr + total_promo

    return CohortSummary(
        game_id=profile.game_id,
        name=profile.name,
        reinvestment_pct=round(reinvestment_pct * 100.0, 1),
        n_players=n_players,
        theoretical_hold_pct=round(profile.theoretical_hold * 100.0, 2),
        volatility_index_95=round(profile.volatility_index_95, 2),
        hit_frequency_pct=round(profile.hit_frequency * 100.0, 2),
        session1_median_spins=float(median(s1_spins)),
        session1_mean_spins=round(sum(s1_spins) / len(s1_spins), 1),
        early_bust_rate_pct=round(100.0 * early_busts / n_players, 2),
        repeat_visit_rate_pct=round(100.0 * repeat_players / n_players, 2),
        total_sessions_30d=total_sessions,
        total_handle_30d=round(total_handle, 2),
        gross_ggr_30d=round(gross_ggr, 2),
        promo_cost_30d=round(total_promo, 2),
        cash_ngr_30d=round(cash_ngr, 2),
        ngr_per_player=round(cash_ngr / n_players, 2),
    )
