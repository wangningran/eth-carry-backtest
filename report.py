"""Turn backtest results into tables."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import Config


def metrics(name: str, daily: pd.DataFrame, df: pd.DataFrame, cfg: Config, start) -> dict:
    d = daily.loc[start:]
    eq = d["equity"]
    days = (eq.index[-1] - eq.index[0]).days or 1
    r = eq.pct_change().dropna()
    rf = (df["aave_apy"].loc[r.index] / 365)
    ex = r - rf
    tr = eq.iloc[-1] / eq.iloc[0] - 1
    dd = eq / eq.cummax() - 1
    c0 = d.iloc[0]
    pnl = eq.iloc[-1] - eq.iloc[0]
    funding = d["cum_funding"].iloc[-1] - c0["cum_funding"]
    staking = d["cum_staking"].iloc[-1] - c0["cum_staking"]
    fees = d["cum_fees"].iloc[-1] - c0["cum_fees"]
    idle = d["cum_idle"].iloc[-1] - c0["cum_idle"]
    acts = d["action"]
    cap0 = eq.iloc[0]
    return {
        "Scenario": name,
        "Ann. return": (1 + tr) ** (365 / days) - 1,
        "Total return": tr,
        "Ann. vol": r.std() * np.sqrt(365),
        "Sharpe (excess vs Aave)": ex.mean() / ex.std() * np.sqrt(365) if ex.std() > 0 else np.nan,
        "Max drawdown": dd.min(),
        "Time in market": (d["state"] != "OUT").mean(),
        "Entries (count)": int((acts == "ENTER").sum()),
        # an exit starts when the position leaves IN (a queue exit logs QUEUE, then EXIT when the ETH arrives)
        "Exits (count)": int((acts.isin(["EXIT", "QUEUE", "LIQUIDATED"]) & (d["state"].shift() == "IN")).sum()),
        "Rebalances (count)": int((acts == "REBALANCE").sum()),
        "Liquidations (count)": int((acts == "LIQUIDATED").sum()),
        "Forced stETH sales ($)": daily.attrs.get("forced_sales_usd", 0.0),
        "Funding / capital": funding / cap0,
        "Staking / capital": staking / cap0,
        "Idle yield / capital": idle / cap0,
        "Fees / capital": -fees / cap0,
        "Price & basis / capital": (pnl - funding - staking - idle + fees) / cap0,
        "Min margin ratio": d["margin_ratio"].min(),
    }


def benchmark_row(name: str, apy: pd.Series, start) -> dict:
    a = apy.loc[start:]
    idx = (1 + a / 365).cumprod()
    days = (a.index[-1] - a.index[0]).days or 1
    tr = idx.iloc[-1] / idx.iloc[0] - 1
    return {"Scenario": name, "Ann. return": (1 + tr) ** (365 / days) - 1, "Total return": tr}


def price_benchmark_row(name: str, price: pd.Series, start) -> dict:
    """Benchmark from an actual token price (what a holder really earned), not a published APY."""
    p = price.loc[start:]
    days = (p.index[-1] - p.index[0]).days or 1
    tr = p.iloc[-1] / p.iloc[0] - 1
    r = p.pct_change().dropna()
    return {"Scenario": name, "Ann. return": (1 + tr) ** (365 / days) - 1, "Total return": tr,
            "Ann. vol": r.std() * np.sqrt(365), "Max drawdown": (p / p.cummax() - 1).min()}


def funding_stats(df: pd.DataFrame, start) -> pd.DataFrame:
    d = df.loc[start:]
    out = {}
    for col, name in [("fund_bin", "Binance"), ("fund_hl", "Hyperliquid")]:
        ann = d[col] * 365
        out[name] = {
            "Mean (ann.)": ann.mean(), "Median": ann.median(),
            "Share of negative days": (ann < 0).mean(),
            "Min 3d avg": ann.rolling(3).mean().min(), "Max 3d avg": ann.rolling(3).mean().max(),
        }
    sp = (d["fund_hl"] - d["fund_bin"]) * 365
    out["HL − Binance"] = {"Mean (ann.)": sp.mean(), "Median": sp.median(),
                           "Share of negative days": (sp < 0).mean(),
                           "Min 3d avg": sp.rolling(3).mean().min(), "Max 3d avg": sp.rolling(3).mean().max()}
    t = pd.DataFrame(out).T
    t["Daily correlation (Bin vs HL)"] = [d["fund_bin"].corr(d["fund_hl"])] * len(t)
    return t


def quarterly(df: pd.DataFrame, start) -> pd.DataFrame:
    d = df.loc[start:].copy()
    q = pd.DataFrame({
        "ETH quarter-end price ($)": d["eth_close"].resample("QE").last(),
        "ETH quarterly change": d["eth_close"].resample("QE").last() / d["eth_close"].resample("QE").first() - 1,
        "Binance funding (ann.)": (d["fund_bin"] * 365).resample("QE").mean(),
        "HL funding (ann.)": (d["fund_hl"] * 365).resample("QE").mean(),
        "stETH APY": d["steth_apy"].resample("QE").mean(),
        "Aave USDC": d["aave_apy"].resample("QE").mean(),
        "sUSDe": d["susde_apy"].resample("QE").mean(),
        "Max stETH discount": (1 - d["steth_peg"]).resample("QE").max(),
    })
    q.index = [f"{i.year}Q{i.quarter}" for i in q.index]
    return q


def fmt(t: pd.DataFrame) -> pd.DataFrame:
    """Format columns for display: counts, dollars, ratios, percentages."""
    t = t.copy()
    for c in t.columns:
        if t[c].dtype.kind not in "fi":
            continue
        if c.endswith("(count)") or c.endswith("(days)"):
            t[c] = t[c].map(lambda v: "" if pd.isna(v) else f"{v:.0f}")
        elif "($)" in c:
            t[c] = t[c].map(lambda v: "" if pd.isna(v) else f"{v:,.0f}")
        elif "Sharpe" in c or "correlation" in c:
            t[c] = t[c].map(lambda v: "" if pd.isna(v) else f"{v:.2f}")
        else:
            t[c] = t[c].map(lambda v: "" if pd.isna(v) else f"{v:.2%}")
    return t


def to_md(t: pd.DataFrame, index=True) -> str:
    try:
        return t.to_markdown(index=index)
    except ImportError:
        return t.to_string(index=index)


def round_trips(trades: pd.DataFrame, end) -> pd.DataFrame:
    """Holding period and cost of each entry → exit cycle."""
    t = trades[trades.action.isin(["ENTER", "EXIT"])].copy()
    t["date"] = pd.to_datetime(t["date"])
    ent = t[t.action == "ENTER"]["date"].tolist()
    ext = t[t.action == "EXIT"]["date"].tolist()
    held = [(x - e).days for e, x in zip(ent, ext)]
    cost = trades[trades.action.isin(["ENTER", "EXIT"])]["cost_usd"].sum()
    n = len(ext)
    return pd.DataFrame([{
        "Round trips (count)": n,
        "Median holding (days)": float(np.median(held)) if held else np.nan,
        "Round trips under 15 days (count)": sum(h < 15 for h in held),
        "Entry + exit fees ($)": cost,
        "Fees per round trip ($)": cost / n if n else np.nan,
    }], index=["chosen strategy"])


def stress_table(cfg: Config) -> pd.DataFrame:
    """Analytic shocks to the target structure, per $1 of capital."""
    N = cfg.notional_frac
    M = N / cfg.leverage
    liq_move = (1 / cfg.leverage - cfg.maintenance_margin) / (1 + cfg.maintenance_margin)
    pct = lambda v: f"{v:+.1%}"
    return pd.DataFrame([
        {"Scenario": "stETH trades at a 5% discount (June 2022 reached ~5–7%)",
         "Immediate P&L": pct(-N * 0.05),
         "What happens next": "Rule 3 sends stETH to the Lido queue at par; the loss is not realized if Lido honours withdrawals"},
        {"Scenario": "stETH trades at a 10% discount",
         "Immediate P&L": pct(-N * 0.10),
         "What happens next": "Same; realized only if forced to sell before the queue clears"},
        {"Scenario": "Hyperliquid fails or freezes withdrawals",
         "Immediate P&L": pct(-M),
         "What happens next": f"Margin ({M:.1%} of capital) is lost and the {N:.0%} stETH long is unhedged until re-shorted elsewhere"},
        {"Scenario": f"ETH +{liq_move:.0%} intraday, before the buffer can top up margin",
         "Immediate P&L": "about 0%",
         "What happens next": "The short is liquidated; stETH gains offset the lost margin, but the position becomes a naked long"},
        {"Scenario": "Funding at −50% annualized for 3 days before rule 2 fires",
         "Immediate P&L": pct(-N * 0.50 * 3 / 365),
         "What happens next": "Rule 2 closes both legs; small loss"},
    ])


def today_signal(live: pd.DataFrame, cfg: Config) -> dict:
    """Plain-language read of the rules on the latest day."""
    last = live.iloc[-1]
    d = live.index[-1].date()
    hurdle = last["bench_ma"] + cfg.reentry_spread
    verdict = {"IN": "IN the trade", "EXITING": "EXITING (stETH in the Lido queue)"}.get(last["state"], "OUT of the trade")
    entered = live[live["action"] == "ENTER"].index
    exited = live[live["action"].isin(["EXIT", "QUEUE", "LIQUIDATED"])].index
    last_change = max([*entered, *exited]) if len(entered) or len(exited) else None
    lines = [
        f"**As of {d}, the rules say: {verdict}.**",
        f"- Last change: {live.loc[last_change, 'action']} on {last_change.date()}." if last_change is not None else "",
        f"- Hyperliquid funding, 3-day average: {last['funding_ma']:.2%} (stop below {cfg.funding_stop_ann:.0%}).",
        f"- Net carry, 7-day average: {last['carry_ma']:.2%} vs Aave {last['bench_ma']:.2%} "
        f"(re-entry needs > {hurdle:.2%} for {cfg.reentry_persist_days} days, currently {int(last['days_above'])}; "
        f"rule-1 exit needs < Aave for {cfg.exit_persist_days} days, currently {int(last['days_below'])}).",
        f"- stETH discount: {last['discount']:.2%} (no entry above {cfg.depeg_no_add:.1%}).",
        (f"- Lido withdrawal queue: {last['queue_unfinalized_steth']:,.0f} stETH "
         f"(no new entries above {cfg.queue_no_add_steth:,.0f}): "
         + ("**new entries and additions are paused; an open position is held.**" if last["queue_long"] else "entries allowed."))
        if cfg.queue_no_add_steth is not None and "queue_unfinalized_steth" in live and pd.notna(last.get("queue_unfinalized_steth")) else "",
    ]
    return {"verdict": verdict, "text": "\n".join(l for l in lines if l)}
