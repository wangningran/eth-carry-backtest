"""Daily replay: long stETH + short ETH perp, 3x leverage + stablecoin buffer, with exit / re-entry rules.

Timing (no look-ahead):
    At the close of day i, first settle the positions held overnight using day i's price / funding / yield,
    then compute signals from data up to and including day i, decide, and trade at day i's close.

Accounts:
    steth    stETH quantity (in ETH; grows daily via Lido rebase)
    short    short size (ETH)
    margin   exchange margin (USD, includes realized short PnL and funding)
    buffer   stablecoin buffer (USD)
    cash     capital while flat (USD, optionally parked in Aave)
    queue    ETH in the Lido withdrawal queue (redeemed 1:1, no longer accruing)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config import Config


def signals(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Signals depend only on market data, so they are vectorized up front."""
    s = pd.DataFrame(index=df.index)
    s["funding_ann"] = venue_funding(df, cfg.w_binance) * 365
    nf = cfg.notional_frac
    fee_drag = cfg.round_trip_cost * 365 / cfg.expected_hold_days
    # Capital-adjusted: both legs earn on the stETH notional, which is only nf of capital; fee amortization is on notional too
    s["net_carry"] = nf * (df["steth_apy"] + s["funding_ann"] - fee_drag)
    if cfg.buffer_earns_benchmark:
        s["net_carry"] += cfg.buffer_pct * df["aave_apy"]
    s["carry_ma"] = s["net_carry"].rolling(cfg.carry_window).mean()
    s["bench_ma"] = df["aave_apy"].rolling(cfg.carry_window).mean()
    s["funding_ma"] = s["funding_ann"].rolling(cfg.funding_stop_window).mean()
    s["discount"] = 1 - df["steth_peg"]

    below = (s["carry_ma"] < s["bench_ma"]).astype(int)
    above = (s["carry_ma"] > s["bench_ma"] + cfg.reentry_spread).astype(int)
    s["days_below"] = _run_length(below)
    s["days_above"] = _run_length(above)

    s["exit_r1"] = s["days_below"] >= cfg.exit_persist_days
    s["exit_r2"] = s["funding_ma"] < cfg.funding_stop_ann
    s["exit_r3"] = s["discount"] > cfg.depeg_exit
    s["no_add"] = s["discount"] > cfg.depeg_no_add
    s["queue_long"] = False
    if cfg.queue_no_add_steth is not None and "queue_unfinalized_steth" in df:
        s["queue_unfinalized_steth"] = df["queue_unfinalized_steth"].reindex(s.index)
        s["queue_long"] = s["queue_unfinalized_steth"] > cfg.queue_no_add_steth
        s["no_add"] = s["no_add"] | s["queue_long"]
    s["entry_ok"] = ((s["days_above"] >= cfg.reentry_persist_days) & ~s["no_add"]
                     & ~s["exit_r2"] & s["carry_ma"].notna())
    return s


def venue_funding(df: pd.DataFrame, w_binance: float) -> pd.Series:
    """Daily funding for the chosen venue split. A venue with zero weight is ignored, so its
    missing days (e.g. Binance after its archive ends) do not leak into a single-venue run."""
    f = 0.0
    if w_binance > 0:
        f = f + w_binance * df["fund_bin"]
    if w_binance < 1:
        f = f + (1 - w_binance) * df["fund_hl"]
    return f


def _run_length(flag: pd.Series) -> pd.Series:
    """Length of the current run of 1s."""
    grp = (flag != flag.shift()).cumsum()
    return flag.groupby(grp).cumsum() * flag


@dataclass
class Book:
    state: str = "OUT"   # OUT / IN / EXITING
    steth: float = 0.0
    short: float = 0.0
    margin: float = 0.0
    buffer: float = 0.0
    cash: float = 0.0
    queue: float = 0.0
    release_i: int = -1
    p_ref: float = 0.0
    events: list = field(default_factory=list)


def run(df: pd.DataFrame, cfg: Config, warmup: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    sig = signals(df, cfg)
    warmup = warmup if warmup is not None else max(cfg.carry_window, cfg.funding_stop_window) + cfg.reentry_persist_days
    P = df["eth_close"].to_numpy()
    H = df["eth_high"].to_numpy()
    peg = df["steth_peg"].to_numpy()
    f_day = venue_funding(df, cfg.w_binance).to_numpy()
    st_apy = df["steth_apy"].to_numpy()
    aave = df["aave_apy"].to_numpy()
    fee, L, nf = cfg.fee_per_leg, cfg.leverage, cfg.notional_frac
    f_perp = fee if cfg.perp_fee is None else cfg.perp_fee
    f_in = fee if cfg.steth_entry_fee is None else cfg.steth_entry_fee
    f_out = fee if cfg.steth_exit_fee is None else cfg.steth_exit_fee
    # stETH sale cost per day, relative to the marked price P*peg: from the on-chain rebuild (cost vs par minus
    # the day's discount, which the mark already contains) if the data has it, else the fixed fee
    if "steth_sell_vs_par" in df.columns:
        sv = df["steth_sell_vs_par"].to_numpy()
        f_out_day = np.where(np.isnan(sv), f_out, np.maximum(sv - (1 - peg), 0.0))
    else:
        f_out_day = np.full(len(df), f_out)
    # Lido queue wait per day: measured history if the data has it, else the fixed assumption
    qwait = (np.ceil(df["queue_wait_days"].fillna(cfg.withdraw_queue_days)).astype(int).to_numpy()
             if "queue_wait_days" in df.columns else np.full(len(df), cfg.withdraw_queue_days))

    b = Book(cash=cfg.initial_capital)
    rows, trades = [], []

    def log(i, kind, reason, notional, cost):
        trades.append(dict(date=df.index[i], action=kind, reason=reason, eth_price=P[i],
                           steth_peg=peg[i], notional_usd=notional, cost_usd=cost))

    def enter(i, reason):
        E = b.cash
        N = E * nf
        cost = (f_in + f_perp) * N
        b.steth = N / (P[i] * peg[i])
        b.short = b.steth                      # stETH redeems 1:1 for ETH, so hedge by quantity
        b.margin = N / L
        b.buffer = E - N - b.margin - cost
        b.cash, b.p_ref, b.state = 0.0, P[i], "IN"
        log(i, "ENTER", reason, N, cost)
        return cost

    def close_all(i, reason, steth_px, sell_fee=None):
        proceeds = b.steth * steth_px
        cost = (f_out_day[i] if sell_fee is None else sell_fee) * proceeds + f_perp * b.short * P[i]
        b.cash = proceeds + b.margin + b.buffer - cost
        log(i, "EXIT", reason, proceeds, cost)
        b.steth = b.short = b.margin = b.buffer = b.queue = 0.0
        b.state = "OUT"
        return cost

    def rebalance(i):
        cost, forced = 0.0, 0.0
        px = P[i] * peg[i]
        if cfg.resize_on_rebalance:
            E = b.steth * px + b.margin + b.buffer
            q = E * nf / px
            cost = (f_in if q > b.steth else f_out_day[i]) * abs(q - b.steth) * px + f_perp * abs(q - b.short) * P[i]
            b.steth = b.short = q
            b.margin = q * P[i] / L
            b.buffer = E - q * px - b.margin - cost
        else:
            dq = b.steth - b.short                 # re-hedge the stETH added by rebases
            cost = f_perp * abs(dq) * P[i]
            b.short = b.steth
            b.margin -= cost
            need = b.short * P[i] / L - b.margin
            if need <= b.buffer:                   # ETH up: top up from buffer; ETH down (need<0): excess goes back to buffer
                b.buffer -= need
                b.margin += need
            else:                                  # buffer short: forced to sell some stETH and cut the short by the same amount
                fo = f_out_day[i]
                x = (b.short * P[i] / L - b.margin - b.buffer) / (px * (1 - fo) + P[i] / L - f_perp * P[i])
                x = min(max(x, 0.0), b.steth)
                c2 = fo * x * px + f_perp * x * P[i]
                pool = b.margin + b.buffer + x * px - c2   # margin + buffer + stETH sale proceeds
                b.steth -= x
                b.short -= x
                b.margin = b.short * P[i] / L
                b.buffer = pool - b.margin                 # x is solved so this ≈ 0
                forced = x * px
                cost += c2
            log(i, "REBALANCE", f"ETH {P[i] / b.p_ref - 1:+.1%} vs last rebalance", b.short * P[i], cost)
        b.p_ref = P[i]
        return cost, forced

    def start_queue(i, reason):
        b.queue, b.steth = b.steth, 0.0       # stETH enters the Lido queue (1:1 to ETH); the short stays open
        b.release_i = i + int(qwait[i])
        b.state = "EXITING"
        log(i, "QUEUE", f"{reason}; Lido queue {int(qwait[i])} days", b.queue * P[i], 0.0)

    cum = dict(funding=0.0, staking=0.0, fees=0.0, idle=0.0)
    n_liq, forced_total = 0, 0.0
    for i in range(len(df)):
        fund_usd = stake_usd = idle_usd = fee_usd = 0.0
        liq = False
        # ---------- 1. Settle overnight positions ----------
        if i > 0 and b.state in ("IN", "EXITING"):
            p0 = P[i - 1]
            # liquidation check at the daily high (funding assumed credited at day end, conservative)
            worst = b.margin - b.short * (H[i] - p0)
            if b.short > 0 and worst < cfg.maintenance_margin * b.short * H[i]:
                liq = True
            fund_usd = b.short * 0.5 * (p0 + P[i]) * f_day[i]
            b.margin += -b.short * (P[i] - p0) + fund_usd
            if b.state == "IN":
                grow = b.steth * st_apy[i] / 365
                b.steth += grow
                stake_usd = grow * P[i] * peg[i]
            if cfg.buffer_earns_benchmark:
                idle_usd = b.buffer * aave[i] / 365
                b.buffer += idle_usd
        elif i > 0 and b.state == "OUT" and cfg.idle_earns_benchmark:
            idle_usd = b.cash * aave[i] / 365
            b.cash += idle_usd

        # ---------- 2. Decide ----------
        action = ""
        if liq:
            # short liquidated at the high: remaining margin is lost (penalty assumed to take all of it), stETH sold at market
            b.margin = 0.0
            b.short = 0.0
            px = P[i] * peg[i]
            if b.state == "EXITING":               # ETH in the queue is valued at par
                b.steth, b.queue, px = b.queue, 0.0, P[i]
            fee_usd += close_all(i, "short liquidated", px)
            n_liq += 1
            action = "LIQUIDATED"
        elif b.state == "IN":
            r2 = f"rule 2: 3d avg funding {sig['funding_ma'].iat[i]:.1%} < {cfg.funding_stop_ann:.0%}"
            r1 = (f"rule 1: net carry {sig['carry_ma'].iat[i]:.2%} < benchmark {sig['bench_ma'].iat[i]:.2%} "
                  f"for {cfg.exit_persist_days} days")
            if cfg.apply_rules and sig["exit_r3"].iat[i]:
                start_queue(i, f"rule 3: stETH discount {sig['discount'].iat[i]:.2%} > {cfg.depeg_exit:.0%}")
                action = "QUEUE"
            elif cfg.apply_rules and (sig["exit_r2"].iat[i] or sig["exit_r1"].iat[i]):
                reason = r2 if sig["exit_r2"].iat[i] else r1
                # queue cost: staking forgone during the wait plus selling the ETH when it arrives (the short stays
                # on meanwhile; its funding is ignored). DEX cost: today's stETH sale.
                queue_cost = qwait[i] / 365 * st_apy[i] + f_perp
                cheaper_queue = cfg.exit_cheaper and not sig["exit_r2"].iat[i] and queue_cost < f_out_day[i]
                if cfg.exit_via_queue or cheaper_queue:
                    start_queue(i, reason)
                    action = "QUEUE"
                else:
                    fee_usd += close_all(i, reason, P[i] * peg[i])
                    action = "EXIT"
            elif abs(P[i] / b.p_ref - 1) >= cfg.rebalance_move:
                c, forced = rebalance(i)
                fee_usd += c
                forced_total += forced
                action = "REBALANCE"
        elif b.state == "EXITING" and i < b.release_i and abs(P[i] / b.p_ref - 1) >= cfg.rebalance_move:
            # waiting on the Lido queue: stETH is locked, so margin can only move to/from the buffer
            need = b.short * P[i] / L - b.margin
            move = min(need, b.buffer)
            b.buffer -= move
            b.margin += move
            b.p_ref = P[i]
            log(i, "REBALANCE", f"in queue: ETH moved, margin {'topped up' if move > 0 else 'returned'} via buffer",
                b.short * P[i], 0.0)
            action = "REBALANCE"
        elif b.state == "EXITING" and i >= b.release_i:
            b.steth, b.queue = b.queue, 0.0
            # proceeds are ETH, sold spot at the ETH price (cost as the perp leg)
            fee_usd += close_all(i, "Lido withdrawal settled: sell ETH + close short", P[i], sell_fee=f_perp)
            action = "EXIT"
        elif b.state == "OUT" and i >= warmup:
            if (not cfg.apply_rules) or sig["entry_ok"].iat[i]:
                reason = "initial entry" if not trades else f"rule 4: net carry {sig['carry_ma'].iat[i]:.2%} > benchmark + 1% for {cfg.reentry_persist_days} days"
                if not cfg.apply_rules:
                    reason = "always hold (control)"
                fee_usd += enter(i, reason)
                action = "ENTER"

        # ---------- 3. Book-keeping ----------
        steth_val = b.steth * P[i] * peg[i] + b.queue * P[i]
        equity = steth_val + b.margin + b.buffer + b.cash
        cum["funding"] += fund_usd
        cum["staking"] += stake_usd
        cum["fees"] += fee_usd
        cum["idle"] += idle_usd
        short_notional = b.short * P[i]
        rows.append(dict(
            date=df.index[i], state=b.state, action=action, equity=equity,
            steth_value=steth_val, margin=b.margin, buffer=b.buffer, cash=b.cash,
            short_notional=short_notional,
            margin_ratio=b.margin / short_notional if short_notional else np.nan,
            net_delta_usd=(b.steth + b.queue) * P[i] - short_notional,
            funding_usd=fund_usd, staking_usd=stake_usd, idle_usd=idle_usd, fees_usd=fee_usd,
            cum_funding=cum["funding"], cum_staking=cum["staking"], cum_fees=cum["fees"], cum_idle=cum["idle"],
        ))

    out = pd.DataFrame(rows).set_index("date").join(sig)
    out.attrs.update(liquidations=n_liq, forced_sales_usd=forced_total)
    return out, pd.DataFrame(trades)
