"""Generate data-driven SVG chart for iGaming Hold Convergence and 30-Day NGR Optimization."""

from __future__ import annotations

import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

from economy_sim.monte_carlo import simulate_hold_convergence
from economy_sim.optimizer import optimize_economy
from economy_sim.paytable import PROFILES


PROFILE_STYLES = {
    "tuned_cascade": ("Tuned Hybrid (7.6% Hold)", "#38D39F", 2.5),
    "balanced_video": ("Core Video (8.2% Hold)", "#22C1C3", 1.8),
    "classic_stepper": ("Classic Stepper (8.8% Hold)", "#E5B45B", 1.6),
    "extreme_jackpot": ("Extreme Jackpot (9.8% Hold)", "#F25F5C", 1.6),
}


def generate_economy_svg(output_path: Path) -> dict:
    conv = simulate_hold_convergence(PROFILES["tuned_cascade"], n_paths=24, seed=2203)
    opt = optimize_economy(n_players=650, seed=2203)

    # Left panel: Hold convergence trumpet (250 -> 100,000 spins on log10 x-axis)
    ckpts = conv.checkpoints
    log_xs = [math.log10(c.spins) for c in ckpts]
    lx_min, lx_max = min(log_xs), max(log_xs)

    all_hold_y = (
        [c.analytical_lower_95_pct for c in ckpts]
        + [c.analytical_upper_95_pct for c in ckpts]
        + [v for path in conv.sample_paths_hold_pct for v in path]
    )
    # Clamp chart Y bounds neatly around +/- 35% to keep funnel shape readable even at N=250
    hy_min = max(-40.0, math.floor(min(all_hold_y) / 10.0) * 10.0)
    hy_max = min(56.0, math.ceil(max(all_hold_y) / 10.0) * 10.0)

    lpx, lpy, lpw, lph = 60, 130, 396, 198

    def lsx(spins: int) -> float:
        lx = math.log10(spins)
        return lpx + ((lx - lx_min) / (lx_max - lx_min)) * lpw

    def lsy(hold_pct: float) -> float:
        clamped = max(hy_min, min(hy_max, hold_pct))
        return lpy + lph - ((clamped - hy_min) / (hy_max - hy_min)) * lph

    upper_pts = [(lsx(c.spins), lsy(c.analytical_upper_95_pct)) for c in ckpts]
    lower_pts = [(lsx(c.spins), lsy(c.analytical_lower_95_pct)) for c in ckpts]
    funnel_poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in (upper_pts + list(reversed(lower_pts))))
    theo_y = lsy(conv.theoretical_hold_pct)

    lines: list[str] = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 420" width="920" height="420" role="img" aria-label="iGaming Economy Hold Convergence and 30-Day Cohort NGR Optimization">',
        "  <defs>",
        '    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">',
        '      <stop offset="0%" stop-color="#0B1628"/>',
        '      <stop offset="100%" stop-color="#0D1D35"/>',
        "    </linearGradient>",
        "  </defs>",
        '  <rect x="0" y="0" width="920" height="420" rx="12" fill="url(#bgGrad)" stroke="#1E3454" stroke-width="1.5"/>',
        # Header
        '  <rect x="24" y="20" width="4" height="36" rx="2" fill="#E5B45B"/>',
        '  <text x="38" y="36" fill="#F4F7FB" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="17" font-weight="700">iGaming Economy Simulator: Hold Volatility &amp; NGR Tuning</text>',
        '  <text x="38" y="54" fill="#8FA6C6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="11.5">Monte Carlo spin engine · 4 paytable profiles · 30-day cohort retention &amp; promo concavity</text>',
        '  <rect x="646" y="22" width="250" height="28" rx="14" fill="#10203A" stroke="#38D39F" stroke-width="1"/>',
        f'  <text x="771" y="40" text-anchor="middle" fill="#38D39F" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="11" font-weight="700">Optimal 30d NGR: +{opt.ngr_lift_pct:.1f}% vs. High-Vol Base</text>',
        # Left Panel
        '  <rect x="24" y="72" width="448" height="310" rx="8" fill="#10203A" stroke="#1D3251" stroke-width="1"/>',
        '  <text x="40" y="95" fill="#F4F7FB" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="700">Hold % Convergence Funnel (250 → 100k Spins)</text>',
        f'  <text x="40" y="112" fill="#8FA6C6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="10.5">Tuned Hybrid (7.60% Theo Hold · VI {conv.volatility_index_95:.2f}) · ±1.96σ/√N CLT Band</text>',
    ]

    # Gridlines for left panel
    for val in (-30, -10, 10, 30, 50):
        if val < hy_min or val > hy_max:
            continue
        gy = lsy(val)
        lines.extend([
            f'  <line x1="{lpx}" y1="{gy:.1f}" x2="{lpx + lpw}" y2="{gy:.1f}" stroke="#1D3251" stroke-width="1"/>',
            f'  <text x="{lpx - 6}" y="{gy + 3:.1f}" text-anchor="end" fill="#6F86A6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5">{val}%</text>',
        ])

    # X axis ticks for left panel
    for sp, lbl in ((250, "250"), (1000, "1k"), (5000, "5k"), (25000, "25k"), (100000, "100k")):
        tx = lsx(sp)
        lines.append(
            f'  <text x="{tx:.1f}" y="{lpy + lph + 15}" text-anchor="middle" fill="#6F86A6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5">{lbl}</text>'
        )

    # Funnel & sample trajectories
    lines.append(f'  <polygon points="{funnel_poly}" fill="#22C1C3" opacity="0.16"/>')
    for path in conv.sample_paths_hold_pct[:6]:
        p_str = " ".join(f"{lsx(ck.spins):.1f},{lsy(val):.1f}" for ck, val in zip(ckpts, path))
        lines.append(f'  <polyline fill="none" stroke="#22C1C3" stroke-width="1.2" opacity="0.72" points="{p_str}"/>')

    # Theoretical hold dashed line
    lines.extend([
        f'  <line x1="{lpx}" y1="{theo_y:.1f}" x2="{lpx + lpw}" y2="{theo_y:.1f}" stroke="#E5B45B" stroke-width="1.8" stroke-dasharray="5,3"/>',
        f'  <text x="{lpx + lpw - 4}" y="{theo_y - 6:.1f}" text-anchor="end" fill="#E5B45B" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5" font-weight="700">Theo Hold {conv.theoretical_hold_pct:.2f}%</text>',
        f'  <text x="40" y="368" fill="#A9BCD6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="10">100k-spin empirical mean: {ckpts[-1].empirical_mean_hold_pct:.2f}% (CLT 95%: {ckpts[-1].analytical_lower_95_pct:.2f}%–{ckpts[-1].analytical_upper_95_pct:.2f}%)</text>',
    ])

    # Right Panel: 30-Day Cohort Cash NGR across Promo Reinvestment (0% -> 32%)
    lines.extend([
        '  <rect x="488" y="72" width="408" height="310" rx="8" fill="#10203A" stroke="#1D3251" stroke-width="1"/>',
        '  <text x="504" y="95" fill="#F4F7FB" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="700">30-Day Cohort Cash NGR vs. Promo Reinvestment</text>',
        '  <text x="504" y="112" fill="#8FA6C6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="10.5">650-player cohorts · Free-play lifts repeat visits until subsidy erodes NGR</text>',
    ])

    rpx, rpy, rpw, rph = 538, 130, 334, 178
    reinv_vals = sorted({r.reinvestment_pct for r in opt.grid_results})
    rx_min, rx_max = min(reinv_vals), max(reinv_vals)
    all_ngr = [r.cash_ngr_30d for r in opt.grid_results]
    ry_min = min(all_ngr) * 0.88
    ry_max = max(all_ngr) * 1.15

    def rsx(rpct: float) -> float:
        return rpx + ((rpct - rx_min) / (rx_max - rx_min)) * rpw

    def rsy(ngr: float) -> float:
        return rpy + rph - ((ngr - ry_min) / (ry_max - ry_min)) * rph

    for frac in (0.0, 0.33, 0.67, 1.0):
        gy = rpy + rph - frac * rph
        gval = ry_min + frac * (ry_max - ry_min)
        lines.extend([
            f'  <line x1="{rpx}" y1="{gy:.1f}" x2="{rpx + rpw}" y2="{gy:.1f}" stroke="#1D3251" stroke-width="1"/>',
            f'  <text x="{rpx - 6}" y="{gy + 3:.1f}" text-anchor="end" fill="#6F86A6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5">${gval / 1000:.0f}k</text>',
        ])

    for rv in reinv_vals:
        tx = rsx(rv)
        lines.append(
            f'  <text x="{tx:.1f}" y="{rpy + rph + 15}" text-anchor="middle" fill="#6F86A6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5">{rv:.0f}%</text>'
        )

    # Plot each profile curve
    for pid, (plabel, pcol, pw_stroke) in PROFILE_STYLES.items():
        pts = sorted(
            [r for r in opt.grid_results if r.game_id == pid],
            key=lambda r: r.reinvestment_pct,
        )
        p_str = " ".join(f"{rsx(r.reinvestment_pct):.1f},{rsy(r.cash_ngr_30d):.1f}" for r in pts)
        lines.append(f'  <polyline fill="none" stroke="{pcol}" stroke-width="{pw_stroke}" points="{p_str}"/>')
        for r in pts:
            is_best = r.game_id == opt.optimal_profile and abs(r.reinvestment_pct - opt.optimal_reinvestment_pct) < 1e-6
            rad = 5.0 if is_best else 2.8
            fill_c = "#E5B45B" if is_best else pcol
            lines.append(f'  <circle cx="{rsx(r.reinvestment_pct):.1f}" cy="{rsy(r.cash_ngr_30d):.1f}" r="{rad}" fill="{fill_c}" stroke="#0B1628" stroke-width="1"/>')

    # Peak annotation badge cleanly above the gold optimum point
    peak_x = rsx(opt.optimal_reinvestment_pct)
    peak_y = rsy(opt.optimal_cash_ngr_30d)
    lines.extend([
        f'  <rect x="{peak_x - 64:.1f}" y="{peak_y - 26:.1f}" width="128" height="17" rx="4" fill="#0B1628" stroke="#E5B45B" stroke-width="0.9"/>',
        f'  <text x="{peak_x:.1f}" y="{peak_y - 14.5:.1f}" text-anchor="middle" fill="#E5B45B" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5" font-weight="700">Peak @ {opt.optimal_reinvestment_pct:.0f}%: ${opt.optimal_cash_ngr_30d / 1000:.1f}k</text>',
    ])

    # Compact legend inside bottom of right panel
    leg_items = [
        ("Tuned 7.6%", "#38D39F"),
        ("Video 8.2%", "#22C1C3"),
        ("Stepper 8.8%", "#E5B45B"),
        ("Jackpot 9.8%", "#F25F5C"),
    ]
    for i, (lbl, col) in enumerate(leg_items):
        lx = 504 + i * 96
        lines.extend([
            f'  <circle cx="{lx}" cy="340" r="3.5" fill="{col}"/>',
            f'  <text x="{lx + 7}" y="343" fill="#A9BCD6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="9.5">{escape(lbl)}</text>',
        ])

    lines.extend([
        f'  <text x="504" y="368" fill="#38D39F" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="10.5" font-weight="600">Median Time-on-Device +{opt.median_tod_lift_pct:.0f}% · Early Bust -{opt.bust_rate_reduction_pct_pts:.1f} pts</text>',
        # Footer
        '  <text x="24" y="403" fill="#6F86A6" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="10">Pure Python 3.12 Monte Carlo Slot &amp; iGaming Economy Engine · Seed 2203 · Shemal Dave, PhD, PMP</text>',
        '  <text x="896" y="403" text-anchor="end" fill="#E5B45B" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="10" font-weight="600">dr-danalytics.com/intelligence</text>',
        "</svg>",
    ])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "profiles": {k: v.summary_dict() for k, v in PROFILES.items()},
        "convergence_100k": conv.checkpoints[-1].__dict__,
        "optimization": {
            "baseline_profile": opt.baseline_profile,
            "baseline_cash_ngr_30d": opt.baseline_cash_ngr_30d,
            "optimal_profile": opt.optimal_profile,
            "optimal_reinvestment_pct": opt.optimal_reinvestment_pct,
            "optimal_cash_ngr_30d": opt.optimal_cash_ngr_30d,
            "ngr_lift_pct": opt.ngr_lift_pct,
            "median_tod_lift_pct": opt.median_tod_lift_pct,
            "bust_rate_reduction_pct_pts": opt.bust_rate_reduction_pct_pts,
        },
    }


if __name__ == "__main__":
    out_file = Path(__file__).resolve().parents[1] / "assets" / "economy_tuning_simulation.svg"
    summary = generate_economy_svg(out_file)
    print(json.dumps(summary, indent=2))
