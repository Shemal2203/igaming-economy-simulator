# iGaming Economy & Retention Simulator

[![CI](https://github.com/Shemal2203/igaming-economy-simulator/actions/workflows/ci.yml/badge.svg)](https://github.com/Shemal2203/igaming-economy-simulator/actions/workflows/ci.yml)
[![Live Web Simulator](https://img.shields.io/badge/Live%20Web%20Simulator-Launch%20Interactive%20App-38D39F?style=flat-square)](https://shemal2203.github.io/igaming-economy-simulator/)
![Python 3.12](https://img.shields.io/badge/Python-3.12%20Stdlib-306998?style=flat-square&logo=python&logoColor=white)
![Monte Carlo](https://img.shields.io/badge/Simulation-Monte%20Carlo%20%2B%20CLT-176A73?style=flat-square)
![License MIT](https://img.shields.io/badge/License-MIT-E5B45B?style=flat-square)

> **[Launch the Live Interactive Simulator →](https://shemal2203.github.io/igaming-economy-simulator/)** — Adjust math profiles, promo reinvestment (`0%–36%`), spin horizon, and cohort mix directly in your browser.

> **Economic Principle:** *Higher theoretical hold does not maximize Cash NGR. Excessive volatility causes early player bust-outs, while unchecked promotional free play inflates Gross GGR even as it erodes Cash Net Gaming Revenue.*

Pure-Python 3.12 **Monte Carlo slot & iGaming economy simulator** implementing analytical paytable decomposition (**RTP, Hold %, Hit Frequency, Variance, Volatility Index**), $1/\sqrt{N}$ CLT hold convergence funnels out to `100,000` spins, player wallet survival / Time-on-Device curves, and **30-day cohort promotional reinvestment optimization**.

<p align="center">
  <img src="./assets/economy_tuning_simulation.svg" alt="iGaming Economy Hold Convergence and 30-Day Cohort NGR Optimization" width="100%" />
</p>

## Architecture & Simulation Loop

```mermaid
flowchart LR
    PT["Paytable Math (RTP · Hold · HF · VI95)"] --> CONV["100k-Spin Hold Convergence Funnel (±1.96σ/√N)"]
    PT --> S1["Session 1 Wallet Survival & Time-on-Device (650 Players × Archetypes)"]
    S1 --> RET["30-Day Behavioral Return Propensity (ToD + Non-Bust + Saturating Promo)"]
    RET --> REV["Cash NGR = Cash In − Cash Out | Gross GGR = Cash NGR + Promo Cost"]
    REV --> OPT["Profile × Promo Grid Optimizer (0% → 32% Reinvestment)"]
```

## Paytable Math Profiles

- $\text{RTP} = \sum_i p_i m_i$, $\text{Hold} = 1 - \text{RTP}$, $\sigma = \sqrt{\sum_i p_i m_i^2 - \text{RTP}^2}$, $\text{VI}_{95} = 1.96\sigma$
- **CLT Hold Band ($N$ spins):** $\text{Hold} \pm 1.96 \frac{\sigma}{\sqrt{N}}$

| Profile ID | Label | Theo RTP | Theo Hold | Hit Freq | $\sigma$ / Spin | Volatility Index ($\text{VI}_{95}$) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `extreme_jackpot` | High-Vol Progressive Link | 90.20% | 9.80% | 16.50% | 8.799 | 17.25 |
| `classic_stepper` | Classic 3-Reel Stepper | 91.20% | 8.80% | 25.00% | 7.000 | 13.72 |
| `balanced_video` | Core Video Cabinet | 91.80% | 8.20% | 29.50% | 4.526 | 8.87 |
| **`tuned_cascade`** | **Tuned Economy Hybrid** | **92.40%** | **7.60%** | **33.20%** | **3.544** | **6.95** |

## Benchmark Results (Seed `2203`, 650-Player 30-Day Cohorts)

Generated directly from [`scripts/generate_assets.py`](scripts/generate_assets.py):

- **100k-Spin Hold Convergence (`tuned_cascade`):** Empirical 24-path mean hold **`7.49%`** vs. theoretical **`7.60%`** (well inside 95% CLT bounds **`5.40% – 9.80%`**).
- **Optimal Economy & Promo Configuration:** **`tuned_cascade` (`7.60%` Hold, `33.2%` Hit Freq) at `12.0%` theoretical-loss reinvestment** yields **`$106,877.32` 30-day Cash NGR**:
  - **+21.6%** Cash NGR vs. untuned Core Video (`balanced_video` @ `0%`: `$87,890.15`)
  - **+110.8%** Cash NGR vs. untuned High-Vol Jackpot (`extreme_jackpot` @ `0%`: `$50,710.00`)
  - **+225.4%** Median Time-on-Device (`480.0` vs. `147.5` spins) and **-10.0 percentage points** early bust-out rate.

### Concavity Check: Tuned Hybrid (`7.60%` Hold) Across Promo Reinvestment

| Reinvestment (% Theo) | Median Session Spins | Early Bust (<55 Spins) | 30-Day Repeat Rate | Gross GGR | Promo Cost | 30-Day Cash NGR |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.0% | 406.0 | 0.62% | 53.08% | $91,419.40 | $0.00 | $91,419.40 |
| 6.0% | 384.5 | 0.31% | 70.77% | $105,043.80 | $6,466.88 | $98,576.92 |
| **12.0% (Optimal)** | **480.0** | **0.15%** | **78.46%** | $122,054.30 | $15,176.98 | **$106,877.32** |
| 18.0% | 456.5 | 0.15% | 82.15% | $123,804.20 | $23,025.77 | $100,778.43 |
| 25.0% | 465.5 | 0.00% | 84.00% | $125,970.60 | $31,926.32 | $94,044.28 |
| 32.0% | 480.0 | 0.00% | 85.38% | $137,964.70 | $43,904.84 | $94,059.86 |

> Notice how at `32.0%` reinvestment, reported **Gross GGR** rises to `$137.9k`, masking the fact that **$43.9k of promo cost** erodes **Cash NGR** back down by `-$12.8k` relative to the `12.0%` optimum.

## Quick Start

```bash
git clone https://github.com/Shemal2203/igaming-economy-simulator.git
cd igaming-economy-simulator

# 1. Run all 18 analytical, CLT, wallet survival & concavity tests
PYTHONPATH=src python3 -m unittest discover -s tests -v

# 2. Run the 24-point profile x reinvestment grid optimizer
PYTHONPATH=src python3 -m economy_sim.optimizer --players 650

# 3. Regenerate the SVG convergence & NGR chart
PYTHONPATH=src python3 scripts/generate_assets.py
```

---
Built by **Dr. Shemal Dave, PhD, PMP** · [Dr.D Intelligence](https://dr-danalytics.com/intelligence)
