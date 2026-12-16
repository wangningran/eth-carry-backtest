"""ETH delta-neutral carry backtest: long stETH + short ETH perp on Hyperliquid (3x, 25% buffer).

Usage:
    python run.py                 # fetch the last 24 months of data (cached to data/ on first run)
    python run.py --refresh       # re-fetch data
    python run.py --synthetic     # run on synthetic data to check the code (results are meaningless)

Output in out/: summary.md (all tables), summary.csv, walk_forward.csv, today.csv, trades_*.csv,
daily_*.csv, equity.png

Windows:
    history   from the first signal date to the last day Binance funding is available, so every
              venue is compared on the same days
    live      the chosen strategy run on to the latest data, for today's signal
    walk-forward  parameters chosen on the first 12 months, then tested unchanged on the rest
"""
from __future__ import annotations

import argparse
import glob
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

import data
import engine
import report
from config import Config

HERE = Path(__file__).parent

VENUES = {"Hyperliquid only": 0.0, "50/50 split": 0.5, "Binance only": 1.0}
TAG = {0.0: "hl", 0.5: "split", 1.0: "bin"}
SENS_COLS = ["Scenario", "Ann. return", "Max drawdown", "Rebalances (count)", "Liquidations (count)",
             "Forced stETH sales ($)", "Min margin ratio"]


def run_window(df, cfg, start, end, lead=10):
    """Run a strategy that starts flat on `start` (with `lead` days of data before it to warm up signals)."""
    i0 = max(df.index.get_loc(start) - lead, 0)
    d = df.loc[df.index[i0]:end]
    daily, trades = engine.run(d, cfg, warmup=df.index.get_loc(start) - i0)
    return daily, trades


HL_TAKER_FEE_BPS = 4.5  # Hyperliquid base-tier taker fee


def scale_tables(dh, base, warm, start):
    """Median measured cost per leg at each capital size, and the backtest re-run with those costs."""
    files = sorted(glob.glob(str(HERE / "liquidity" / "snapshot_*.json")))
    if not files:
        return None, None, None
    snaps = [json.load(open(f)) for f in files]
    rows = pd.DataFrame([dict(s, utc=snap["utc"]) for snap in snaps for s in snap["sizes"]])
    med = rows.groupby("capital_usd").median(numeric_only=True)
    costs = pd.DataFrame({
        "stETH notional ($M)": (med["steth_notional_usd"] / 1e6).round(1),
        "Short as % of HL open interest": (med["short_pct_of_hl_oi"] * 100).round(2),
        "Perp open: impact + 4.5 fee": (med["perp_open_bps"] + HL_TAKER_FEE_BPS).round(1),
        "Perp close: impact + 4.5 fee": (med["perp_close_bps"] + HL_TAKER_FEE_BPS).round(1),
        "stETH in: DEX buy vs 1:1 mint": (-med["steth_buy_vs_mint_bps"]).round(1),
        "stETH out: DEX sell (aggregator)": med["steth_sell_aggregator_bps"].round(1),
        "stETH out: Curve pool only": med["steth_sell_curve_only_bps"].round(1),
    })
    costs.index = [f"${c / 1e6:.0f}M capital" for c in costs.index]
    costs.index.name = f"{len(snaps)} snapshots, {snaps[0]['utc'][:16]} → {snaps[-1]['utc'][:16]} UTC"
    # Cost relative to the marked price. The engine marks stETH at the day's discount, so the measured
    # cost vs par must have the discount taken out, or it is counted twice. Discount = 1-stETH sale less ~1bp fee.
    disc = (pd.Series([s["steth_sell_1_unit_bps"] for s in snaps]).median() - 1.0) / 1e4
    res, exits = [], None
    daily, _ = engine.run(dh, base, warmup=warm)
    res.append(report.metrics("$1M as modeled (10bps flat per leg)", daily, dh, base, start))
    for cap, m in med.iterrows():
        k = f"{cap / 1e6:.0f}M"
        perp = (max(m["perp_open_bps"], m["perp_close_bps"]) + HL_TAKER_FEE_BPS) / 1e4
        f_in = max(disc - m["steth_buy_vs_mint_bps"] / 1e4, 0.0)       # DEX buy vs the marked (discounted) price
        f_out = max(m["steth_sell_aggregator_bps"] / 1e4 - disc, 0.0)  # DEX sell vs the marked price
        live = base.with_(initial_capital=cap, perp_fee=perp, steth_entry_fee=f_in, steth_exit_fee=f_out)
        runs = [(f"${k}: live costs (15 Dec), DEX exits", dh, live)]
        col = f"sell_vs_par_{k}"
        if col in dh:
            dd = dh.assign(steth_sell_vs_par=dh[col])
            runs += [(f"${k}: daily rebuilt costs, DEX exits", dd, live),
                     (f"${k}: daily rebuilt costs, rule-1 exits via cheaper route", dd, live.with_(exit_cheaper=True)),
                     (f"${k}: daily rebuilt costs, all exits via Lido queue", dd, live.with_(exit_via_queue=True)),]
            if k == "10M":  # stress tests: every DEX exit pays a stress-day cost from the rebuild
                typical = dh.loc[dh["queue_wait_days"] > 10, col].median()  # days the Lido queue took over 10 days
                for lab, v in (("typical stress-day cost", typical), ("worst-day cost", dh[col].max())):
                    runs.append((f"${k}: every DEX exit at the {lab} ({v * 1e4:.0f}bps vs par)",
                                 dh.assign(steth_sell_vs_par=v), live))
        else:
            runs += [(f"${k}: live costs, all exits via Lido queue", dh, live.with_(exit_via_queue=True))]
        for label, d, cfg in runs:
            daily, trades = engine.run(d, cfg, warmup=warm)
            res.append(report.metrics(label, daily, d, cfg, start))
            if k == "10M" and label.endswith("daily rebuilt costs, DEX exits"):
                exits = exit_cost_table(trades, d)
    res = pd.DataFrame(res).set_index("Scenario")[["Ann. return", "Max drawdown", "Time in market",
                                                   "Exits (count)", "Fees / capital", "Funding / capital"]]
    return costs, res, exits


def exit_cost_table(trades, d):
    """Each DEX exit at $10M: the rebuilt cost that day vs par, and how it ranks among all days."""
    t = trades[trades["action"] == "EXIT"].copy()
    t["date"] = pd.to_datetime(t["date"])
    sv = d["steth_sell_vs_par"] * 1e4
    rows = []
    for _, r in t.iterrows():
        c = sv.get(r["date"].normalize())
        rows.append({"Exit date": r["date"].date(), "Rule": r["reason"].split(":")[0],
                     "DEX cost vs par (bps)": round(c, 1) if pd.notna(c) else None,
                     "Costlier than % of days": f"{(sv < c).mean():.0%}" if pd.notna(c) else ""})
    out = pd.DataFrame(rows).set_index("Exit date")
    out.attrs["median_all_days"] = sv.median()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=730)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args()

    df = data.synthetic(a.days + 30) if a.synthetic else data.load_all(a.days, HERE / "data", a.refresh)
    if not a.synthetic:
        df = data.attach_queue_history(df, HERE / "liquidity" / "lido_queue_history.csv")
        df = data.attach_exit_costs(df, HERE / "liquidity" / "aggregator_history.csv")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    base = Config()
    venue = next(k for k, v in VENUES.items() if v == base.w_binance)
    warm = base.carry_window + base.reentry_persist_days
    start = df.index[warm]
    hist_end = df["fund_bin"].last_valid_index()
    dh = df.loc[:hist_end]

    # ---------- 1. History: venues × with rules / always hold ----------
    rows, curves, chosen_daily, chosen_trades = [], {}, None, None
    for vname, w in VENUES.items():
        for rules in (True, False):
            cfg = base.with_(w_binance=w, apply_rules=rules)
            name = f"{vname} | {'with exit rules' if rules else 'always hold'}"
            daily, trades = engine.run(dh, cfg, warmup=warm)
            rows.append(report.metrics(name, daily, dh, cfg, start))
            curves[name] = daily["equity"].loc[start:]
            tag = f"{TAG[w]}_{'rules' if rules else 'hold'}"
            daily.to_csv(out / f"daily_{tag}.csv")
            trades.to_csv(out / f"trades_{tag}.csv", index=False)
            if w == base.w_binance and rules:
                chosen_daily, chosen_trades = daily, trades
    rows.append(report.benchmark_row("Benchmark: Aave v3 USDC", dh["aave_apy"], start))
    rows.append(report.price_benchmark_row("Benchmark: sUSDe (real price)", dh["susde_price"], start))
    summary = pd.DataFrame(rows).set_index("Scenario")
    summary.to_csv(out / "summary.csv")

    # ---------- 2. Sensitivities (chosen venue, with rules) ----------
    def sens_table(variants, extra=None):
        t = []
        for label, cfg in variants:
            daily, _ = engine.run(dh, cfg, warmup=warm)
            m = report.metrics(label, daily, dh, cfg, start)
            row = {k: m[k] for k in SENS_COLS}
            for k in extra or []:
                row[k] = m[k] if k in m else getattr(cfg, k)
            t.append(row)
        return pd.DataFrame(t).set_index("Scenario")

    lev_buf = sens_table([(f"{l:.0f}x / {b:.0%} buffer", base.with_(leverage=l, buffer_pct=b))
                          for l in (2.0, 3.0, 5.0) for b in (0.15, 0.25)])
    thr = sens_table([(f"rebalance at ±{m:.0%}", base.with_(rebalance_move=m)) for m in (0.10, 0.15, 0.20)],
                     extra=["Fees / capital"])
    other = sens_table([
        ("as chosen (buffer earns nothing)", base),
        ("buffer kept in Aave while in position", base.with_(buffer_earns_benchmark=True)),
        ("fees 5bps per leg", base.with_(fee_per_leg=0.0005)),
        ("fees 20bps per leg", base.with_(fee_per_leg=0.0020)),
    ], extra=["Fees / capital"])
    other.insert(0, "Ann. return Δ vs chosen", other["Ann. return"] - other["Ann. return"].iloc[0])

    # ---------- 3. Walk-forward: choose on months 1–12, test on months 13+ ----------
    is_end = start + pd.Timedelta(days=365)
    oos_start = df.index[df.index.searchsorted(is_end)]
    grid = list(itertools.product(VENUES.items(), (2.0, 3.0, 5.0), (0.10, 0.15, 0.20), (True, False)))
    wf = []
    for (vname, w), lev, move, rules in grid:
        cfg = base.with_(w_binance=w, leverage=lev, rebalance_move=move, apply_rules=rules)
        label = f"{vname}, {lev:.0f}x, ±{move:.0%}, {'rules' if rules else 'hold'}"
        d_is, _ = engine.run(dh.loc[:is_end], cfg, warmup=warm)
        m_is = report.metrics(label, d_is, dh, cfg, start)
        d_oos, _ = run_window(dh, cfg, oos_start, hist_end)
        m_oos = report.metrics(label, d_oos, dh, cfg, oos_start)
        wf.append({"Config": label, "IS ann. return": m_is["Ann. return"],
                   "IS liquidations": m_is["Liquidations (count)"],
                   "OOS ann. return": m_oos["Ann. return"], "OOS max drawdown": m_oos["Max drawdown"],
                   "OOS liquidations": m_oos["Liquidations (count)"]})
    wf = pd.DataFrame(wf)
    # pre-stated rule: best in-sample annual return with no in-sample liquidation
    eligible = wf[wf["IS liquidations"] == 0].sort_values("IS ann. return", ascending=False)
    pick = eligible.iloc[0]["Config"]
    wf["IS rank"] = wf["IS ann. return"].rank(ascending=False).astype(int)
    wf["OOS rank"] = wf["OOS ann. return"].rank(ascending=False).astype(int)
    wf = wf.sort_values("IS ann. return", ascending=False)
    wf.to_csv(out / "walk_forward.csv", index=False)
    chosen_label = f"{venue}, {base.leverage:.0f}x, ±{base.rebalance_move:.0%}, rules"
    hold_label = f"{venue}, {base.leverage:.0f}x, ±{base.rebalance_move:.0%}, hold"
    show = [pick] + [c for c in (chosen_label, hold_label,
                                 f"50/50 split, {base.leverage:.0f}x, ±{base.rebalance_move:.0%}, rules")
                     if c != pick]
    wf_show = wf.set_index("Config").loc[show, ["IS ann. return", "IS rank", "OOS ann. return", "OOS rank",
                                                "OOS max drawdown", "OOS liquidations"]]
    wf_show.index = [f"{c} ← picked in-sample" if c == pick else c for c in wf_show.index]
    oos_bench = pd.DataFrame([
        report.benchmark_row("Aave v3 USDC", dh["aave_apy"], oos_start),
        report.price_benchmark_row("sUSDe (real price)", dh["susde_price"], oos_start),
    ]).set_index("Scenario")[["Ann. return", "Max drawdown"]]
    for c in wf_show.columns:
        if wf_show[c].dtype.kind == "f" and "rank" not in c:
            wf_show[c] = wf_show[c].map(lambda v: f"{v:.2%}")
    wf_show = wf_show.astype(str)

    # ---------- 4. Round trips (chosen strategy, history window) ----------
    rt = report.round_trips(chosen_trades, hist_end)

    # ---------- 5. Stress scenarios not seen in the sample (per $1 of capital, chosen structure) ----------
    stress = report.stress_table(base)

    # ---------- 5b. Scale: re-run with execution costs measured live (liquidity/measure.py) ----------
    scale_costs, scale_res, scale_exits = scale_tables(dh, base, warm, start)

    # ---------- 6. Today: chosen strategy run to the latest data ----------
    live, live_trades = engine.run(df, base, warmup=warm)
    live_trades.to_csv(out / "trades_live.csv", index=False)
    today = report.today_signal(live, base)
    tail = live[["state", "funding_ma", "carry_ma", "bench_ma", "days_above", "days_below", "discount"]].tail(10).copy()
    tail.to_csv(out / "today.csv")
    for c in ("funding_ma", "carry_ma", "bench_ma", "discount"):
        tail[c] = tail[c].map(lambda v: f"{v:.2%}")
    tail.columns = ["State", "Funding 3d avg", "Net carry 7d avg", "Aave 7d avg", "Days above Aave+1%",
                    "Days below Aave", "stETH discount"]
    tail.index = [d.date() for d in tail.index]

    fstats = report.funding_stats(dh, start)
    qtab = report.quarterly(df, start)
    trades_md = report.to_md(chosen_trades[chosen_trades.action != "REBALANCE"], index=False)

    md = [
        f"# ETH delta-neutral carry backtest ({'SYNTHETIC data, code check only' if a.synthetic else 'real data'})",
        f"History window: {start.date()} → {hist_end.date()} (all venues compared on the same days). "
        f"Live data to {df.index[-1].date()}. ETH price: Hyperliquid perp. "
        f"Chosen structure: {venue}, {base.leverage:.0f}x short, {base.buffer_pct:.0%} buffer, "
        f"±{base.rebalance_move:.0%} rebalance, {base.fee_per_leg * 1e4:.0f}bps per leg per side.",
        "\n## 0. Today\n", today["text"], "\n", report.to_md(tail),
        "\n## 1. Main results (history window)\n", report.to_md(report.fmt(summary)),
        f"\n## 2. Walk-forward (choose on {start.date()} → {is_end.date()}, test on {oos_start.date()} → {hist_end.date()})\n",
        f"Grid: {len(grid)} configs (3 venues × leverage 2/3/5x × rebalance ±10/15/20% × rules on/off), "
        f"buffer fixed at {base.buffer_pct:.0%}. Selection rule, fixed in advance: highest in-sample annual "
        f"return with no in-sample liquidation.\n",
        report.to_md(wf_show), "\nBenchmarks over the test window:\n", report.to_md(report.fmt(oos_bench)),
        "\n## 3. Round trips (chosen strategy)\n", report.to_md(report.fmt(rt)),
        "\n## 4. Stress scenarios not in the sample (chosen structure, % of capital)\n", report.to_md(stress, index=False),
        "\n## 5. Cost and yield assumptions (chosen strategy)\n", report.to_md(report.fmt(other)),
        "\n## 5b. Scale: execution costs measured live (bps per side, median of snapshots)\n",
        report.to_md(scale_costs) if scale_costs is not None else "(no liquidity snapshots)",
        "\nBacktest re-run with measured costs (history window). Live = the 15 Dec snapshots for every day; "
        "daily rebuilt = the stETH exit cost on each day from liquidity/aggregator_history.py (perp and entry stay live):\n",
        report.to_md(report.fmt(scale_res)) if scale_res is not None else "",
        "\nDEX exits at $10M with daily rebuilt costs "
        + (f"(median day: {scale_exits.attrs['median_all_days']:.1f}bps vs par):\n" if scale_exits is not None else ":\n"),
        report.to_md(scale_exits) if scale_exits is not None else "",
        "\n## 6. Funding: Binance vs Hyperliquid (annualized)\n", report.to_md(report.fmt(fstats)),
        "\n## 7. Quarterly market regimes\n", report.to_md(report.fmt(qtab)),
        f"\n## 8. Leverage / buffer sensitivity ({venue}, with rules)\n", report.to_md(report.fmt(lev_buf)),
        f"\n## 9. Rebalance threshold sensitivity ({venue}, with rules)\n", report.to_md(report.fmt(thr)),
        f"\n## 10. Trade log ({venue}, with rules, history window)\n", trades_md,
    ]
    (out / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(11, 5.2))
        style = {f"{venue} | with exit rules": dict(color="#1f77b4", lw=2.0),
                 f"{venue} | always hold": dict(color="#1f77b4", lw=1.0, ls="--"),
                 "50/50 split | with exit rules": dict(color="#9467bd", lw=1.2),
                 "Binance only | with exit rules": dict(color="#2ca02c", lw=1.2)}
        for n, kw in style.items():
            c = curves[n]
            ax.plot(c.index, c / c.iloc[0], label=n, **kw)
        aave = (1 + dh["aave_apy"].loc[start:] / 365).cumprod()
        ax.plot(aave.index, aave / aave.iloc[0], label="Aave v3 USDC", color="grey", lw=1.2)
        sp = dh["susde_price"].loc[start:]
        ax.plot(sp.index, sp / sp.iloc[0], label="sUSDe (real price)", color="black", lw=1.2)
        ax.axvline(oos_start, color="#999", lw=0.8, ls=":")
        ax.text(oos_start, ax.get_ylim()[1], "  walk-forward test →", va="top", fontsize=8, color="#666")
        ax.set_ylabel("Equity (start = 1)")
        ax.legend(fontsize=8, ncol=2, loc="lower right")
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out / "equity.png", dpi=150)
        print(f"\nChart: {out / 'equity.png'}")
    except ImportError:
        print("\n(matplotlib not installed, skipping chart)")
    print(f"Tables: {out / 'summary.md'}")


if __name__ == "__main__":
    main()
