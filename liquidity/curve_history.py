"""Historical stETH exit cost on Curve, rebuilt from archive-node reads.

Order-book and aggregator history is not available, but the Curve pools are on-chain: at one block
per day (the same blocks as lido_queue_history.csv), read the main stETH/ETH pool's balances and
get_dy for selling 1 stETH and the stETH leg at $1M, $10M, $20M and $50M of capital, sized at that
day's ETH price. Cost is against par (1 stETH = 1 ETH), so it includes the market discount; the
1-stETH quote separates the discount from size. Also reads the newer stETH-ng pool.
Output: curve_history.csv
"""
import time
import sys

import pandas as pd
import requests

RPC = "https://eth.drpc.org"
POOLS = {"main": "0xDC24316b9AE028F1497c275EB9192a3Ea0f67022", "ng": "0x21E27a5E5513D6e65C4f830167390997aA84843a"}
NOTIONAL = {"1M": 562_500, "10M": 5_625_000, "20M": 11_250_000, "50M": 28_125_000}  # stETH leg at 3x, 25% buffer


def word(i):
    return hex(i)[2:].rjust(64, "0")


def call(to, data, block):
    for i in range(6):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                         "params": [{"to": to, "data": data}, hex(block)]}, timeout=60).json()
            if "result" in r:
                return int(r["result"], 16) if r["result"] not in ("0x", "") else None
            if "revert" in str(r.get("error", "")).lower() or "execution" in str(r.get("error", "")).lower():
                return None  # pool not deployed yet / amount too large
        except requests.RequestException:
            pass
        time.sleep(1.5 * (i + 1))
    return None


def cost_bps(pool, steth, block):
    out = call(pool, "0x5e0d443f" + word(1) + word(0) + word(int(steth * 1e18)), block)
    return None if out is None else (1 - out / 1e18 / steth) * 1e4


def main():
    blocks = pd.read_csv("lido_queue_history.csv")[["block", "time"]]
    px = pd.read_csv("../data/daily_730d.csv", parse_dates=["date"]).set_index("date")["eth_close"]
    rows = []
    for _, b in blocks.iterrows():
        day = pd.Timestamp(b["time"]).normalize()
        eth = px.asof(day)
        if pd.isna(eth):
            eth = px.iloc[0]  # queue history starts two weeks before the price data
        row = {"block": b["block"], "time": b["time"], "eth_usd": eth}
        for name, pool in POOLS.items():
            bal0 = call(pool, "0x4903b0d1" + word(0), b["block"])
            bal1 = call(pool, "0x4903b0d1" + word(1), b["block"])
            row[f"{name}_eth"] = None if bal0 is None else bal0 / 1e18
            row[f"{name}_steth"] = None if bal1 is None else bal1 / 1e18
            if bal0 is None:
                continue
            row[f"{name}_1unit_bps"] = cost_bps(pool, 1, b["block"])
            if name == "main":
                for k, usd in NOTIONAL.items():
                    row[f"main_{k}_bps"] = cost_bps(pool, usd / eth, b["block"])
        rows.append(row)
        if len(rows) % 50 == 0:
            print(len(rows), row["time"], file=sys.stderr)
    df = pd.DataFrame(rows)
    df.to_csv("curve_history.csv", index=False)
    print(df.describe().round(1).to_string())


def summary():
    """Normal days vs stress days, Curve main pool only, sell cost vs par (bps). Writes curve_stress.md."""
    c = pd.read_csv("curve_history.csv", parse_dates=["time"])
    q = pd.read_csv("lido_queue_history.csv", parse_dates=["time"])
    c["wait"] = q["wait_days"].values
    c["share"] = c["main_steth"] / (c["main_steth"] + c["main_eth"])
    cols = ["main_eth", "share", "main_1unit_bps", "main_1M_bps", "main_10M_bps", "main_20M_bps", "main_50M_bps"]
    groups = {
        "Median day, two years": c,
        "Days the Lido queue took over 10 days (median)": c[c["wait"] > 10],
        "Widest 10% of discount days (median)": c[c["main_1unit_bps"] >= c["main_1unit_bps"].quantile(0.9)],
    }
    rows = {k: v[cols].median() for k, v in groups.items()}
    for label, day in [("15 Dec 2026 (live measurement day)", "2026-12-15"), ("6 Dec 2026", "2026-12-06"),
                       ("21 Apr 2026 (worst day)", "2026-04-21")]:
        rows[label] = c[c["time"].dt.strftime("%Y-%m-%d") == day][cols].iloc[0]
    t = pd.DataFrame(rows).T
    t.columns = ["Pool ETH", "stETH share of pool", "1 stETH (discount)", "$1M", "$10M", "$20M", "$50M"]
    fmt = lambda v: "drained" if v > 1000 else f"{v:.0f}"
    out = pd.DataFrame({"Pool ETH": t["Pool ETH"].map("{:,.0f}".format),
                        "stETH share of pool": t["stETH share of pool"].map("{:.0%}".format),
                        **{k: t[k].map(fmt) for k in ["1 stETH (discount)", "$1M", "$10M", "$20M", "$50M"]}})
    out.index.name = "Day"
    md = out.to_markdown()
    open("curve_stress.md", "w").write(md + "\n")
    print(md)


if __name__ == "__main__":
    summary() if "--summary" in sys.argv else (main(), summary())
