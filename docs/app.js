(() => {
  "use strict";

  const CHECKPOINTS = [250, 1000, 2500, 5000, 10000, 25000, 50000, 100000];
  const REINVEST_GRID = [0, 4, 8, 12, 16, 20, 24, 28, 32, 36];

  const ARCHETYPES = [
    { name: "Casual", weight: 0.55, bankrollBets: 45, maxSpins: 480, stopWinMult: 3.2 },
    { name: "Core", weight: 0.33, bankrollBets: 110, maxSpins: 720, stopWinMult: 3.4 },
    { name: "VIP", weight: 0.12, bankrollBets: 240, maxSpins: 1050, stopWinMult: 3.6 },
  ];

  const PROFILES = {
    tuned_cascade: {
      id: "tuned_cascade",
      name: "Tuned Economy Hybrid",
      shortLabel: "Tuned 7.6%",
      color: "#38d39f",
      pacingBonus: 1.05,
      tiers: [
        { name: "Frequent Hit", mult: 0.95, prob: 0.145 },
        { name: "Cascade Win", mult: 1.80, prob: 0.125 },
        { name: "Multiplier Chain", mult: 4.40, prob: 0.045 },
        { name: "Hold & Spin", mult: 14.5, prob: 0.013 },
        { name: "Mega Feature", mult: 32.0, prob: 0.003 },
        { name: "Apex Prize", mult: 78.75, prob: 0.001 },
      ],
    },
    balanced_video: {
      id: "balanced_video",
      name: "Core Video Cabinet",
      shortLabel: "Video 8.2%",
      color: "#22c1c3",
      pacingBonus: 1.02,
      tiers: [
        { name: "Low Cascade", mult: 0.85, prob: 0.1295 },
        { name: "Core Line", mult: 1.65, prob: 0.110 },
        { name: "Wild Respin", mult: 5.00, prob: 0.041 },
        { name: "Free Spins", mult: 19.5, prob: 0.0115 },
        { name: "Super Bonus", mult: 45.0, prob: 0.002 },
        { name: "Jackpot Tier", mult: 107.175, prob: 0.001 },
      ],
    },
    classic_stepper: {
      id: "classic_stepper",
      name: "Classic 3-Reel Stepper",
      shortLabel: "Stepper 8.8%",
      color: "#e5b45b",
      pacingBonus: 1.00,
      tiers: [
        { name: "Single Bar", mult: 0.75, prob: 0.110 },
        { name: "Cherry Pair", mult: 1.55, prob: 0.092 },
        { name: "Triple Sevens", mult: 4.50, prob: 0.035 },
        { name: "Mini Bonus", mult: 18.0, prob: 0.009 },
        { name: "Major Sevens", mult: 60.0, prob: 0.003 },
        { name: "Top Line", mult: 187.4, prob: 0.001 },
      ],
    },
    extreme_jackpot: {
      id: "extreme_jackpot",
      name: "High-Vol Progressive Link",
      shortLabel: "Jackpot 9.8%",
      color: "#f25f5c",
      pacingBonus: 0.98,
      tiers: [
        { name: "Micro Return", mult: 0.50, prob: 0.064 },
        { name: "Small Line", mult: 1.50, prob: 0.058 },
        { name: "Feature Hit", mult: 4.50, prob: 0.029 },
        { name: "Bonus Round", mult: 20.0, prob: 0.010 },
        { name: "Major Bonus", mult: 70.0, prob: 0.003 },
        { name: "Grand Link", mult: 242.5, prob: 0.001 },
      ],
    },
  };

  function mulberry32(seed) {
    let t = seed >>> 0;
    return function () {
      t += 0x6d2b79f5;
      let r = Math.imul(t ^ (t >>> 15), 1 | t);
      r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }

  function analyzeProfile(profile) {
    let hitFreq = 0;
    let rtp = 0;
    let secondMoment = 0;
    const cum = [];
    const mults = [];
    for (const tier of profile.tiers) {
      hitFreq += tier.prob;
      rtp += tier.prob * tier.mult;
      secondMoment += tier.prob * tier.mult * tier.mult;
      cum.push(hitFreq);
      mults.push(tier.mult);
    }
    const hold = 1 - rtp;
    const variance = Math.max(0, secondMoment - rtp * rtp);
    const std = Math.sqrt(variance);
    const vi95 = 1.96 * std;
    return {
      ...profile,
      hitFreq,
      lossProb: 1 - hitFreq,
      rtp,
      hold,
      variance,
      std,
      vi95,
      cum,
      mults,
    };
  }

  const ANALYZED = Object.fromEntries(
    Object.entries(PROFILES).map(([k, v]) => [k, analyzeProfile(v)])
  );

  const state = {
    profileId: "tuned_cascade",
    reinvestmentPct: 12,
    horizonIndex: 8,
    cohortSize: 650,
    baseBet: 2,
    seed: 2203,
  };

  const gridCache = new Map();
  const singleCache = new Map();
  const convCache = new Map();

  function drawMultiplier(rng, cum, mults, maxHitP) {
    const u = rng();
    if (u >= maxHitP) return 0;
    for (let i = 0; i < cum.length; i++) {
      if (u < cum[i]) return mults[i];
    }
    return 0;
  }

  function simulateHoldConvergence(prof, maxSpins, seed) {
    const key = `${prof.id}:${maxSpins}:${seed}`;
    if (convCache.has(key)) return convCache.get(key);

    const activeCkpts = CHECKPOINTS.filter((c) => c <= maxSpins);
    const nPaths = 16;
    const rng = mulberry32(seed + 11);
    const { cum, mults, hitFreq, hold, std } = prof;

    const pathBuckets = Object.fromEntries(activeCkpts.map((c) => [c, []]));
    const samplePaths = [];

    for (let p = 0; p < nPaths; p++) {
      let returned = 0;
      const traj = [];
      let nextIdx = 0;
      for (let spin = 1; spin <= maxSpins; spin++) {
        returned += drawMultiplier(rng, cum, mults, hitFreq);
        if (spin === activeCkpts[nextIdx]) {
          const hPct = (1 - returned / spin) * 100;
          pathBuckets[spin].push(hPct);
          if (p < 8) traj.push(hPct);
          nextIdx++;
        }
      }
      if (p < 8) samplePaths.push(traj);
    }

    const checkpoints = activeCkpts.map((spins) => {
      const margin = (1.96 * std * 100) / Math.sqrt(spins);
      const vals = pathBuckets[spins];
      const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
      return {
        spins,
        lower95: hold * 100 - margin,
        theoHold: hold * 100,
        upper95: hold * 100 + margin,
        empMean: mean,
        empMin: Math.min(...vals),
        empMax: Math.max(...vals),
      };
    });

    const out = { checkpoints, samplePaths };
    convCache.set(key, out);
    return out;
  }

  function playSession(rng, cum, mults, maxHitP, baseBet, cashBankroll, promoCredit, maxSpins, stopWinMult) {
    let balance = cashBankroll + promoCredit;
    const stopCap = cashBankroll * stopWinMult + promoCredit;
    let spins = 0;
    let handle = 0;

    while (balance >= baseBet && spins < maxSpins && balance < stopCap) {
      balance -= baseBet;
      handle += baseBet;
      spins++;
      const mult = drawMultiplier(rng, cum, mults, maxHitP);
      if (mult > 0) balance += baseBet * mult;
    }

    const promoUsed = Math.min(promoCredit, handle);
    const unspentPromo = Math.max(0, promoCredit - promoUsed);
    const cashOut = Math.max(0, balance - unspentPromo);
    return { spins, handle, cashOut, promoUsed };
  }

  function simulateCohort(prof, reinvestPct, nPlayers, baseBet, seed) {
    const key = `${prof.id}:${reinvestPct}:${nPlayers}:${baseBet}:${seed}`;
    if (singleCache.has(key)) return singleCache.get(key);

    const rng = mulberry32(seed + 101);
    const { cum, mults, hitFreq, hold, pacingBonus } = prof;
    const reinvFrac = reinvestPct / 100;

    const archCdf = [];
    let acc = 0;
    for (const a of ARCHETYPES) {
      acc += a.weight;
      archCdf.push(acc);
    }

    const s1Spins = new Array(nPlayers);
    let earlyBusts = 0;
    let repeatPlayers = 0;
    let totalSessions = 0;
    let totalHandle = 0;
    let totalCashIn = 0;
    let totalCashOut = 0;
    let totalPromo = 0;

    for (let i = 0; i < nPlayers; i++) {
      const u = rng();
      const arch = u < archCdf[0] ? ARCHETYPES[0] : u < archCdf[1] ? ARCHETYPES[1] : ARCHETYPES[2];
      const cashBankroll = arch.bankrollBets * baseBet;
      const expectedTheo = cashBankroll * 5.5 * hold;
      const promoCredit = Math.round(expectedTheo * reinvFrac * 100) / 100;

      const s1 = playSession(
        rng, cum, mults, hitFreq, baseBet, cashBankroll, promoCredit, arch.maxSpins, arch.stopWinMult
      );
      s1Spins[i] = s1.spins;
      if (s1.spins < 55) earlyBusts++;

      totalSessions++;
      totalHandle += s1.handle;
      totalCashIn += cashBankroll;
      totalCashOut += s1.cashOut;
      totalPromo += s1.promoUsed;

      const todScore = Math.min(1.3, s1.spins / (arch.bankrollBets * 4.5));
      const bustPenalty = s1.spins < 55 ? -0.14 : 0.04;
      const promoLift = 0.28 * (1 - Math.exp(-reinvFrac / 0.075));
      const returnProb = Math.max(
        0.12,
        Math.min(0.86, (0.34 + 0.14 * todScore + bustPenalty + promoLift) * pacingBonus)
      );

      if (rng() < returnProb) {
        repeatPlayers++;
        const extra = 1 + (rng() < returnProb * 0.72 ? 1 : 0) + (rng() < returnProb * 0.45 ? 1 : 0);
        for (let v = 0; v < extra; v++) {
          const rs = playSession(
            rng, cum, mults, hitFreq, baseBet, cashBankroll, promoCredit, arch.maxSpins, arch.stopWinMult
          );
          totalSessions++;
          totalHandle += rs.handle;
          totalCashIn += cashBankroll;
          totalCashOut += rs.cashOut;
          totalPromo += rs.promoUsed;
        }
      }
    }

    s1Spins.sort((a, b) => a - b);
    const mid = Math.floor(s1Spins.length / 2);
    const medianSpins = s1Spins.length % 2 ? s1Spins[mid] : (s1Spins[mid - 1] + s1Spins[mid]) / 2;
    const meanSpins = s1Spins.reduce((a, b) => a + b, 0) / s1Spins.length;
    const cashNgr = totalCashIn - totalCashOut;
    const grossGgr = cashNgr + totalPromo;

    const out = {
      profileId: prof.id,
      profileName: prof.name,
      reinvestPct,
      medianSpins,
      meanSpins,
      earlyBustRate: (100 * earlyBusts) / nPlayers,
      repeatRate: (100 * repeatPlayers) / nPlayers,
      totalSessions,
      totalHandle,
      grossGgr,
      promoCost: totalPromo,
      cashNgr,
      ngrPerPlayer: cashNgr / nPlayers,
    };
    singleCache.set(key, out);
    return out;
  }

  function simulateGrid(nPlayers, baseBet, seed) {
    const key = `${nPlayers}:${baseBet}:${seed}`;
    if (gridCache.has(key)) return gridCache.get(key);
    const rows = [];
    for (const prof of Object.values(ANALYZED)) {
      for (const rPct of REINVEST_GRID) {
        rows.push(simulateCohort(prof, rPct, nPlayers, baseBet, seed));
      }
    }
    gridCache.set(key, rows);
    return rows;
  }

  function fmtMoney(v) {
    const abs = Math.abs(v);
    const sign = v < 0 ? "-" : "";
    if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(2)}M`;
    if (abs >= 1e4) return `${sign}$${Math.round(abs).toLocaleString("en-US")}`;
    return `${sign}$${abs.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
  }

  function renderConvergenceChart(prof, conv) {
    const wrap = document.getElementById("convergence-svg-wrap");
    const readout = document.getElementById("convergence-readout");
    const ckpts = conv.checkpoints;
    const W = 580;
    const H = 264;
    const px = 48;
    const py = 18;
    const pw = 510;
    const ph = 204;

    const logMin = Math.log10(ckpts[0].spins);
    const logMax = Math.log10(ckpts[ckpts.length - 1].spins);
    const allY = ckpts.flatMap((c) => [c.lower95, c.upper95]).concat(conv.samplePaths.flat());
    const yMin = Math.max(-45, Math.floor(Math.min(...allY) / 10) * 10);
    const yMax = Math.min(60, Math.ceil(Math.max(...allY) / 10) * 10);

    const sx = (sp) => px + ((Math.log10(sp) - logMin) / Math.max(0.01, logMax - logMin)) * pw;
    const sy = (val) => py + ph - ((Math.max(yMin, Math.min(yMax, val)) - yMin) / (yMax - yMin)) * ph;

    const upperPts = ckpts.map((c) => `${sx(c.spins).toFixed(1)},${sy(c.upper95).toFixed(1)}`);
    const lowerPts = [...ckpts].reverse().map((c) => `${sx(c.spins).toFixed(1)},${sy(c.lower95).toFixed(1)}`);
    const theoY = sy(prof.hold * 100);

    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Hold convergence funnel">`;
    for (let yv = yMin; yv <= yMax; yv += 20) {
      const gy = sy(yv);
      svg += `<line x1="${px}" y1="${gy.toFixed(1)}" x2="${px + pw}" y2="${gy.toFixed(1)}" stroke="#1b304d" stroke-width="1"/>`;
      svg += `<text x="${px - 7}" y="${(gy + 3.5).toFixed(1)}" text-anchor="end" fill="#7188a8" font-family="JetBrains Mono, monospace" font-size="10">${yv}%</text>`;
    }

    for (const c of ckpts) {
      const tx = sx(c.spins);
      const lbl = c.spins >= 1000 ? `${c.spins / 1000}k` : `${c.spins}`;
      svg += `<text x="${tx.toFixed(1)}" y="${py + ph + 18}" text-anchor="middle" fill="#7188a8" font-family="JetBrains Mono, monospace" font-size="10">${lbl}</text>`;
    }

    svg += `<polygon points="${upperPts.concat(lowerPts).join(" ")}" fill="#22c1c3" opacity="0.16"/>`;
    for (const path of conv.samplePaths) {
      const pts = path.map((val, idx) => `${sx(ckpts[idx].spins).toFixed(1)},${sy(val).toFixed(1)}`).join(" ");
      svg += `<polyline fill="none" stroke="#22c1c3" stroke-width="1.3" opacity="0.7" points="${pts}"/>`;
    }

    svg += `<line x1="${px}" y1="${theoY.toFixed(1)}" x2="${px + pw}" y2="${theoY.toFixed(1)}" stroke="#e5b45b" stroke-width="1.8" stroke-dasharray="5,3"/>`;
    svg += `<text x="${px + pw - 2}" y="${(theoY - 6).toFixed(1)}" text-anchor="end" fill="#e5b45b" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="700">Theo ${(prof.hold * 100).toFixed(2)}%</text>`;

    // Hover columns
    for (let idx = 0; idx < ckpts.length; idx++) {
      const c = ckpts[idx];
      const cx = sx(c.spins);
      svg += `<circle cx="${cx.toFixed(1)}" cy="${sy(c.empMean).toFixed(1)}" r="3.4" fill="#f4f7fb" stroke="#0a1424" stroke-width="1"/>`;
      svg += `<rect x="${(cx - 18).toFixed(1)}" y="${py}" width="36" height="${ph}" fill="transparent" data-ckpt-idx="${idx}" style="cursor: crosshair"/>`;
    }
    svg += "</svg>";
    wrap.innerHTML = svg;

    const last = ckpts[ckpts.length - 1];
    const setReadout = (c) => {
      readout.innerHTML = `<span>N = ${c.spins.toLocaleString("en-US")} spins · Empirical Mean: <strong>${c.empMean.toFixed(2)}%</strong></span><span>95% CLT Band: ${c.lower95.toFixed(2)}% – ${c.upper95.toFixed(2)}%</span>`;
    };
    setReadout(last);

    wrap.querySelectorAll("[data-ckpt-idx]").forEach((el) => {
      el.addEventListener("mouseenter", () => {
        const c = ckpts[Number(el.getAttribute("data-ckpt-idx"))];
        if (c) setReadout(c);
      });
    });
  }

  function renderNgrChart(gridRows, activeCohort) {
    const wrap = document.getElementById("ngr-svg-wrap");
    const readout = document.getElementById("ngr-readout");
    const W = 580;
    const H = 264;
    const px = 56;
    const py = 20;
    const pw = 502;
    const ph = 202;

    const allPoints = [...gridRows, activeCohort];
    const minNgr = Math.min(...allPoints.map((r) => r.cashNgr));
    const maxNgr = Math.max(...allPoints.map((r) => r.cashNgr));
    const yMin = Math.floor((minNgr * 0.85) / 5000) * 5000;
    const yMax = Math.ceil((maxNgr * 1.12) / 5000) * 5000;

    const sx = (pct) => px + (pct / 36) * pw;
    const sy = (val) => py + ph - ((val - yMin) / Math.max(1, yMax - yMin)) * ph;

    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="30-Day Cohort Cash NGR across promo reinvestment">`;
    for (let i = 0; i <= 4; i++) {
      const val = yMin + (i / 4) * (yMax - yMin);
      const gy = sy(val);
      svg += `<line x1="${px}" y1="${gy.toFixed(1)}" x2="${px + pw}" y2="${gy.toFixed(1)}" stroke="#1b304d" stroke-width="1"/>`;
      svg += `<text x="${px - 7}" y="${(gy + 3.5).toFixed(1)}" text-anchor="end" fill="#7188a8" font-family="JetBrains Mono, monospace" font-size="10">${fmtMoney(val)}</text>`;
    }

    for (const rv of REINVEST_GRID) {
      const tx = sx(rv);
      svg += `<text x="${tx.toFixed(1)}" y="${py + ph + 18}" text-anchor="middle" fill="#7188a8" font-family="JetBrains Mono, monospace" font-size="10">${rv}%</text>`;
    }

    // Active reinvestment vertical guide
    const ax = sx(state.reinvestmentPct);
    svg += `<line x1="${ax.toFixed(1)}" y1="${py}" x2="${ax.toFixed(1)}" y2="${py + ph}" stroke="#e5b45b" stroke-width="1" stroke-dasharray="4,3" opacity="0.65"/>`;

    for (const prof of Object.values(ANALYZED)) {
      const series = gridRows
        .filter((r) => r.profileId === prof.id)
        .sort((a, b) => a.reinvestPct - b.reinvestPct);
      const isSelected = prof.id === state.profileId;
      const strokeW = isSelected ? 2.6 : 1.5;
      const opacity = isSelected ? 1 : 0.65;
      const pts = series.map((r) => `${sx(r.reinvestPct).toFixed(1)},${sy(r.cashNgr).toFixed(1)}`).join(" ");
      svg += `<polyline fill="none" stroke="${prof.color}" stroke-width="${strokeW}" opacity="${opacity}" points="${pts}"/>`;

      for (const r of series) {
        const cx = sx(r.reinvestPct);
        const cy = sy(r.cashNgr);
        svg += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${isSelected ? 3.5 : 2.5}" fill="${prof.color}" opacity="${opacity}" data-grid-key="${prof.id}:${r.reinvestPct}" style="cursor: pointer"/>`;
      }
    }

    // Active slider marker
    const curX = sx(activeCohort.reinvestPct);
    const curY = sy(activeCohort.cashNgr);
    svg += `<circle cx="${curX.toFixed(1)}" cy="${curY.toFixed(1)}" r="5.5" fill="#e5b45b" stroke="#0a1424" stroke-width="1.5"/>`;

    svg += "</svg>";
    wrap.innerHTML = svg;

    const showReadout = (row) => {
      const pName = ANALYZED[row.profileId].shortLabel;
      readout.innerHTML = `<span>${pName} @ ${row.reinvestPct}% Promo → Cash NGR: <strong>${fmtMoney(row.cashNgr)}</strong></span><span>Gross GGR: ${fmtMoney(row.grossGgr)} · Promo: ${fmtMoney(row.promoCost)}</span>`;
    };
    showReadout(activeCohort);

    wrap.querySelectorAll("[data-grid-key]").forEach((el) => {
      el.addEventListener("mouseenter", () => {
        const [pid, pctStr] = el.getAttribute("data-grid-key").split(":");
        const found = gridRows.find((r) => r.profileId === pid && r.reinvestPct === Number(pctStr));
        if (found) showReadout(found);
      });
    });
  }

  function renderPaytable(prof) {
    const tbody = document.getElementById("paytable-tbody");
    const sub = document.getElementById("paytable-subtitle");
    sub.textContent = `${prof.name} · Base wager $${state.baseBet} · Analytical RTP ${(prof.rtp * 100).toFixed(2)}%`;

    let html = "";
    for (const t of prof.tiers) {
      const rtpShare = (t.prob * t.mult) / prof.rtp;
      const varTerm = t.prob * Math.pow(t.mult - prof.rtp, 2);
      const varShare = prof.variance > 0 ? varTerm / prof.variance : 0;
      const odds = Math.round(1 / t.prob);
      html += `<tr>
        <td class="tier-name">${t.name}</td>
        <td class="num">${t.mult.toFixed(2)}×</td>
        <td class="num">${(t.prob * 100).toFixed(2)}%</td>
        <td class="num">${odds.toLocaleString("en-US")}</td>
        <td class="num">${(rtpShare * 100).toFixed(1)}%</td>
        <td class="num">${(varShare * 100).toFixed(1)}%</td>
      </tr>`;
    }
    const lossVarShare = prof.variance > 0 ? (prof.lossProb * prof.rtp * prof.rtp) / prof.variance : 0;
    html += `<tr>
      <td>Non-Winning Spin (0×)</td>
      <td class="num">0.00×</td>
      <td class="num">${(prof.lossProb * 100).toFixed(2)}%</td>
      <td class="num">${(1 / prof.lossProb).toFixed(2)}</td>
      <td class="num">0.0%</td>
      <td class="num">${(lossVarShare * 100).toFixed(1)}%</td>
    </tr>`;
    tbody.innerHTML = html;
  }

  function renderDiagnosis(prof, active, gridRows) {
    const baseline = gridRows.find((r) => r.profileId === "extreme_jackpot" && r.reinvestPct === 0);
    const globalBest = gridRows.reduce((best, r) => (r.cashNgr > best.cashNgr ? r : best), gridRows[0]);
    const profBest = gridRows
      .filter((r) => r.profileId === prof.id)
      .reduce((best, r) => (r.cashNgr > best.cashNgr ? r : best), active);

    const ngrVsBase = ((active.cashNgr - baseline.cashNgr) / baseline.cashNgr) * 100;
    const ngrVsGlobal = ((active.cashNgr - globalBest.cashNgr) / globalBest.cashNgr) * 100;
    const promoRatioGgr = active.grossGgr > 0 ? (active.promoCost / active.grossGgr) * 100 : 0;

    let headline = "";
    let body = "";
    if (prof.id === "tuned_cascade" && state.reinvestmentPct >= 8 && state.reinvestmentPct <= 16) {
      headline = "Sweet Spot: High Wallet Longevity + Disciplined Promo Reinvestment";
      body = `At ${(prof.hold * 100).toFixed(1)}% hold and ${(prof.hitFreq * 100).toFixed(1)}% hit frequency, player wallets survive ${active.medianSpins.toFixed(0)} median spins in Session 1 (just ${active.earlyBustRate.toFixed(1)}% early bust-out). Pairing this cadence with ${state.reinvestmentPct}% theo reinvestment captures ${active.repeatRate.toFixed(1)}% 30-day repeat attendance — lifting 30-day Cash NGR ${ngrVsBase >= 0 ? "+" : ""}${ngrVsBase.toFixed(1)}% above the untuned High-Vol Jackpot baseline.`;
    } else if (state.reinvestmentPct > 20) {
      headline = "Warning: Promotional Over-Subsidization Eroding Cash NGR";
      body = `Free-play credits now consume ${promoRatioGgr.toFixed(1)}% of reported Gross GGR (${fmtMoney(active.promoCost)}). While Gross GGR appears elevated at ${fmtMoney(active.grossGgr)}, repeat-visit lift has saturated — leaving 30-day Cash NGR ${fmtMoney(active.cashNgr)} trailing this profile's ${profBest.reinvestPct}% peak (${fmtMoney(profBest.cashNgr)}).`;
    } else if (prof.id === "extreme_jackpot") {
      headline = "High Hold Paradox: Volatility Truncates Player Survival";
      body = `Although ${prof.name} carries the highest theoretical hold (${(prof.hold * 100).toFixed(1)}%), its 16.5% hit frequency and ${prof.vi95.toFixed(2)} Volatility Index trigger ${active.earlyBustRate.toFixed(1)}% early bust-outs and only ${active.medianSpins.toFixed(0)} median spins. Lower 30-day repeat visits keep Cash NGR at ${fmtMoney(active.cashNgr)} (${ngrVsGlobal.toFixed(1)}% below global optimum).`;
    } else {
      headline = `${prof.name} Operating at ${state.reinvestmentPct}% Promo Reinvestment`;
      body = `This configuration yields ${fmtMoney(active.cashNgr)} 30-day Cash NGR across ${active.totalSessions.toLocaleString("en-US")} simulated sessions (${ngrVsBase >= 0 ? "+" : ""}${ngrVsBase.toFixed(1)}% vs. untuned high-vol baseline). On this paytable, Cash NGR peaks around ${profBest.reinvestPct}% reinvestment (${fmtMoney(profBest.cashNgr)}); moving to Tuned Hybrid at ${globalBest.reinvestPct}% reaches ${fmtMoney(globalBest.cashNgr)}.`;
    }

    document.getElementById("diagnosis-title").textContent = headline;
    document.getElementById("diagnosis-body").textContent = body;
    document.getElementById("diagnosis-metrics").innerHTML = `
      <div class="fact-item">
        <div class="fact-label">Cash NGR vs. High-Vol Base</div>
        <div class="fact-val" style="color:${ngrVsBase >= 0 ? "var(--emerald)" : "var(--coral)"}">${ngrVsBase >= 0 ? "+" : ""}${ngrVsBase.toFixed(1)}%</div>
      </div>
      <div class="fact-item">
        <div class="fact-label">Global Cohort Optimum</div>
        <div class="fact-val" style="color:var(--gold)">${ANALYZED[globalBest.profileId].shortLabel} @ ${globalBest.reinvestPct}%</div>
      </div>
      <div class="fact-item">
        <div class="fact-label">Promo Share of Gross GGR</div>
        <div class="fact-val">${promoRatioGgr.toFixed(1)}%</div>
      </div>
      <div class="fact-item">
        <div class="fact-label">Total 30d Handle</div>
        <div class="fact-val">${fmtMoney(active.totalHandle)}</div>
      </div>
    `;
  }

  function renderAll() {
    const prof = ANALYZED[state.profileId];
    const maxSpins = CHECKPOINTS[state.horizonIndex - 1];
    const conv = simulateHoldConvergence(prof, maxSpins, state.seed);
    const gridRows = simulateGrid(state.cohortSize, state.baseBet, state.seed);
    const activeCohort = simulateCohort(prof, state.reinvestmentPct, state.cohortSize, state.baseBet, state.seed);

    // Update control labels
    document.getElementById("seed-label").textContent = String(state.seed);
    document.getElementById("reinvestment-value").textContent = `${state.reinvestmentPct}%`;
    document.getElementById("spin-horizon-value").textContent = `${maxSpins.toLocaleString("en-US")} spins`;
    document.getElementById("cohort-size-value").textContent = `${state.cohortSize.toLocaleString("en-US")} players`;
    document.getElementById("base-bet-value").textContent = `$${state.baseBet}`;

    const regimeEl = document.getElementById("regime-status");
    if (state.reinvestmentPct === 0) regimeEl.textContent = "Zero promo (retention left on table)";
    else if (state.reinvestmentPct <= 16) regimeEl.textContent = "Disciplined reinvestment zone";
    else regimeEl.textContent = "Over-subsidized (Cash NGR dilution)";

    // Update KPI strip
    document.getElementById("kpi-hold").textContent = `${(prof.hold * 100).toFixed(2)}%`;
    document.getElementById("kpi-hold-sub").textContent = `RTP ${(prof.rtp * 100).toFixed(2)}% · VI95 ${prof.vi95.toFixed(2)} · HF ${(prof.hitFreq * 100).toFixed(1)}%`;

    document.getElementById("kpi-cash-ngr").textContent = fmtMoney(activeCohort.cashNgr);
    document.getElementById("kpi-cash-ngr-sub").textContent = `$${activeCohort.ngrPerPlayer.toFixed(2)} net / player (30d)`;

    document.getElementById("kpi-ggr-promo").textContent = fmtMoney(activeCohort.grossGgr);
    document.getElementById("kpi-ggr-promo-sub").textContent = `Promo cost: ${fmtMoney(activeCohort.promoCost)}`;

    document.getElementById("kpi-tod").textContent = `${activeCohort.medianSpins.toFixed(0)} spins`;
    document.getElementById("kpi-tod-sub").textContent = `Mean ${activeCohort.meanSpins.toFixed(0)} · Early bust ${activeCohort.earlyBustRate.toFixed(1)}%`;

    document.getElementById("kpi-repeat").textContent = `${activeCohort.repeatRate.toFixed(1)}%`;
    document.getElementById("kpi-repeat-sub").textContent = `${activeCohort.totalSessions.toLocaleString("en-US")} total 30d sessions`;

    renderConvergenceChart(prof, conv);
    renderNgrChart(gridRows, activeCohort);
    renderPaytable(prof);
    renderDiagnosis(prof, activeCohort, gridRows);
  }

  function exportCsv() {
    const rows = simulateGrid(state.cohortSize, state.baseBet, state.seed);
    const headers = [
      "profile_id", "profile_name", "reinvestment_pct", "median_spins",
      "early_bust_rate_pct", "repeat_rate_pct", "total_sessions_30d",
      "total_handle_30d", "gross_ggr_30d", "promo_cost_30d", "cash_ngr_30d",
    ];
    const lines = [headers.join(",")];
    for (const r of rows) {
      lines.push([
        r.profileId, `"${r.profileName}"`, r.reinvestPct, r.medianSpins.toFixed(1),
        r.earlyBustRate.toFixed(2), r.repeatRate.toFixed(2), r.totalSessions,
        r.totalHandle.toFixed(2), r.grossGgr.toFixed(2), r.promoCost.toFixed(2), r.cashNgr.toFixed(2),
      ].join(","));
    }
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `igaming_economy_grid_seed_${state.seed}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function bindEvents() {
    document.querySelectorAll(".profile-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".profile-btn").forEach((b) => {
          b.classList.remove("is-active");
          b.setAttribute("aria-selected", "false");
        });
        btn.classList.add("is-active");
        btn.setAttribute("aria-selected", "true");
        state.profileId = btn.getAttribute("data-profile");
        renderAll();
      });
    });

    document.getElementById("reinvestment-slider").addEventListener("input", (e) => {
      state.reinvestmentPct = Number(e.target.value);
      renderAll();
    });
    document.getElementById("spin-horizon-slider").addEventListener("input", (e) => {
      state.horizonIndex = Number(e.target.value);
      renderAll();
    });
    document.getElementById("cohort-size-slider").addEventListener("input", (e) => {
      state.cohortSize = Number(e.target.value);
      renderAll();
    });
    document.getElementById("base-bet-slider").addEventListener("input", (e) => {
      state.baseBet = Number(e.target.value);
      renderAll();
    });
    document.getElementById("reseed-btn").addEventListener("click", () => {
      state.seed = ((state.seed * 1664525 + 1013904223) >>> 0) % 90000 + 1000;
      renderAll();
    });
    document.getElementById("export-csv-btn").addEventListener("click", exportCsv);
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    renderAll();
  });
})();
