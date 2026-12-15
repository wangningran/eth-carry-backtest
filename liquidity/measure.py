"""Live execution-cost snapshot for the carry trade at a given capital size.

Measures, at the time of running:
  - Hyperliquid ETH perp: price impact of a market order of the short's size (full-resolution L2 book),
    open interest, 24h volume, margin tiers
  - stETH → ETH exit: Curve stETH/ETH pool (on-chain get_dy) and KyberSwap aggregated route
  - ETH → stETH entry: KyberSwap route vs Lido 1:1 mint, and Lido's current staking limit
  - Lido withdrawal queue: unfinalized stETH, buffered ETH, and Lido's own finalization estimate

Usage: python measure.py [capital_usd ...]   (default: 1M 10M 20M 50M)
Writes snapshot_<UTC timestamp>.json and prints a table.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone

import requests

HL = "https://api.hyperliquid.xyz/info"
RPC = "https://ethereum-rpc.publicnode.com"
KYBER = "https://aggregator-api.kyberswap.com/ethereum/api/v1/routes"
LIDO_WQ_API = "https://wq-api.lido.fi/v2/request-time/calculate"
STETH = "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
ETH = "0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE"
WQ = "0x889edC2eDab5f40e902b864aD4d7AdE8E412F9B1"
CURVE_STETH = "0xDC24316b9AE028F1497c275EB9192a3Ea0f67022"
UA = {"User-Agent": "carry-backtest/1.0", "x-client-id": "carry-backtest"}

NOTIONAL_FRAC = 0.5625  # stETH notional / capital at 3x with a 25% buffer (see config.py)


def eth_call(to, data):
    r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                 "params": [{"to": to, "data": data}, "latest"]}, timeout=30).json()
    return int(r["result"], 16)


def word(i):
    return hex(i & (2**256 - 1))[2:].rjust(64, "0")


def hl_snapshot():
    meta, ctx = requests.post(HL, json={"type": "metaAndAssetCtxs"}, timeout=30).json()
    i = [a["name"] for a in meta["universe"]].index("ETH")
    c = ctx[i]
    tiers = dict(meta["marginTables"])[meta["universe"][i]["marginTableId"]]["marginTiers"]
    books = {}
    for n in (None, 4):
        body = {"type": "l2Book", "coin": "ETH"} | ({"nSigFigs": n} if n else {})
        books[n] = requests.post(HL, json=body, timeout=30).json()["levels"]
    mid = float(c["midPx"])
    return {"mid": mid, "open_interest_usd": float(c["openInterest"]) * mid,
            "volume_24h_usd": float(c["dayNtlVlm"]), "funding_hourly": float(c["funding"]),
            "margin_tiers": tiers, "books": books}


def hl_impact(snap, usd, side):
    """Average-price impact in bps of a market order of `usd` (side 0 = sell into bids, 1 = buy asks)."""
    for n, label in ((None, "full book"), (4, "4-sig-fig buckets, upper bound")):
        left, cost, qty = usd, 0.0, 0.0
        for lvl in snap["books"][n][side]:
            px, sz = float(lvl["px"]), float(lvl["sz"])
            take = min(left, px * sz)
            cost, qty, left = cost + take, qty + take / px, left - take
            if left <= 0:
                return abs(cost / qty / snap["mid"] - 1) * 1e4, label
    return float("nan"), "book too thin"


def curve_exit(steth):
    out = eth_call(CURVE_STETH, "0x5e0d443f" + word(1) + word(0) + word(int(steth * 1e18))) / 1e18
    return (1 - out / steth) * 1e4


def kyber(tin, tout, amount):
    j = requests.get(KYBER, params=dict(tokenIn=tin, tokenOut=tout, amountIn=str(int(amount * 1e18))),
                     headers=UA, timeout=30).json()
    time.sleep(0.6)
    return int(j["data"]["routeSummary"]["amountOut"]) / 1e18


def lido_state():
    est = requests.get(LIDO_WQ_API, params={"amount": 1000}, headers=UA, timeout=30).json()["requestInfo"]
    return {
        "queue_unfinalized_steth": eth_call(WQ, "0xd0fb84e8") / 1e18,
        "buffered_eth": eth_call(STETH, "0x47b714e0") / 1e18,
        "stake_limit_eth": eth_call(STETH, "0x609c4c6c") / 1e18,
        "lido_estimate_finalization_at": est["finalizationAt"],
        "lido_estimate_days": est["finalizationIn"] / 86_400_000,
        "lido_estimate_type": est["type"],
    }


def main(capitals):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    hl = hl_snapshot()
    lido = lido_state()
    rows = []
    for cap in capitals:
        notional = cap * NOTIONAL_FRAC
        steth = notional / hl["mid"]
        rows.append({
            "capital_usd": cap, "steth_notional_usd": notional,
            "short_pct_of_hl_oi": notional / hl["open_interest_usd"],
            "short_pct_of_hl_24h_volume": notional / hl["volume_24h_usd"],
            "perp_open_bps": hl_impact(hl, notional, 0)[0], "perp_close_bps": hl_impact(hl, notional, 1)[0],
            "perp_book_note": hl_impact(hl, notional, 0)[1],
            "steth_buy_vs_mint_bps": (kyber(ETH, STETH, steth) / steth - 1) * 1e4,
            "steth_sell_aggregator_bps": (1 - kyber(STETH, ETH, steth) / steth) * 1e4,
            "steth_sell_curve_only_bps": curve_exit(steth),
        })
    small = (1 - kyber(STETH, ETH, 1.0)) * 1e4  # cost of a 1 stETH sale: fee + current discount
    snap = {"utc": now.isoformat(), "eth_mid": hl["mid"], "hl_open_interest_usd": hl["open_interest_usd"],
            "hl_volume_24h_usd": hl["volume_24h_usd"], "hl_margin_tiers": hl["margin_tiers"],
            "steth_sell_1_unit_bps": small, "lido": lido, "sizes": rows}
    path = f"snapshot_{now.strftime('%Y%m%dT%H%MZ')}.json"
    with open(path, "w") as f:
        json.dump(snap, f, indent=2)
    print(json.dumps({k: v for k, v in snap.items() if k != "sizes"}, indent=2))
    for r in rows:
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print("saved", path)


if __name__ == "__main__":
    caps = [float(x) for x in sys.argv[1:]] or [1e6, 10e6, 20e6, 50e6]
    main(caps)
