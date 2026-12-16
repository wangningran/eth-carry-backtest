"""Historical aggregated DEX cost of selling stETH for ETH, rebuilt from archive-node reads.

KyberSwap only quotes the present. Its route is made of on-chain pools, so this script reads those
pools at one block per day (the blocks of lido_queue_history.csv) and splits the sale across them
the way an aggregator would: greedily, in small slices, each slice to the venue that pays most for it.

Routes (those KyberSwap used for stETH -> ETH on 16 Dec 2026, plus Balancer, which held 3-9k wstETH
before its November 2025 exploit):
  stETH -> ETH directly        Curve stETH/ETH (main), Curve stETH-ng
  stETH -> wstETH (wrap) ->    Fluid wstETH/ETH, Uniswap v3 wstETH/WETH 0.01%, Balancer wstETH/WETH
  stETH -> eETH (ether.fi Liquifier, subject to its deposit cap) -> weETH ->
                               Fluid weETH/ETH, Uniswap v3 weETH/WETH 0.01% and 0.05%
Not covered: smaller pools and Uniswap v4 hooks (KyberSwap used them for <5% of a $10M sale), and
pools that existed earlier but are not listed above. Missing venues make the result an upper bound.

All quotes for a day go into one Multicall3 eth_call. Each venue is quoted on a grid of sizes and
interpolated linearly between grid points (AMM output is concave in size, so greedy splitting works).
Output: aggregator_history.csv; `--check` compares today's rebuild with KyberSwap's live quote.
"""
import sys
import time

import pandas as pd
import requests
from Crypto.Hash import keccak

RPC = "https://eth.drpc.org"
MULTICALL = "0xcA11bde05977b3631167028862bE2a173976CA11"
STETH = "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
WSTETH = "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0"
WEETH = "0xCd5fE23C85820F7B72D0926FC9b05b43E359b7ee"
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
LIQUIFIER = "0x9FFDF407cDe9a93c47611799DA23924Af3EF764F"
QUOTER = "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"
BAL_VAULT = "0xBA12222222228d8Ba445958a75a0704d566BF2C8"
BAL_POOL = "93d199263632a4ef4bb438f1feb99e57b4b5f0bd0000000000000000000005c2"
RECIPIENT = "0x00000000000000000000000000000000000c0ffe"  # recipient of simulated swaps (not 0xdead: that is estimate mode)
NOTIONAL = {"1M": 562_500, "10M": 5_625_000, "20M": 11_250_000}  # stETH leg at 3x, 25% buffer
SLICES_20M = 24  # the $20M sale is split into 24 slices (~$470k); $10M is 12 of them
SLICES_1M = 4

# venue: (input token kind, kind of quote, address, extra)
VENUES = {
    "curve_main": ("steth", "curve", "0xDC24316b9AE028F1497c275EB9192a3Ea0f67022", None),
    "curve_ng": ("steth", "curve", "0x21E27a5E5513D6e65C4f830167390997aA84843a", None),
    "fluid_wsteth": ("wsteth", "fluid", "0x0B1a513ee24972DAEf112bC777a5610d4325C9e7", None),
    "univ3_wsteth": ("wsteth", "univ3", WSTETH, 100),
    "balancer_wsteth": ("wsteth", "balancer", None, None),
    "fluid_weeth": ("weeth", "fluid", "0x86f874212335Af27C41cDb855C2255543d1499cE", None),
    "univ3_weeth_1bp": ("weeth", "univ3", WEETH, 100),
    "univ3_weeth_5bp": ("weeth", "univ3", WEETH, 500),
}


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.hexdigest()[:8]


def w(x):
    if isinstance(x, str):
        x = int(x, 16)
    return hex(int(x))[2:].rjust(64, "0")


def words(h):
    h = h[2:] if h.startswith("0x") else h
    return [int(h[i:i + 64], 16) for i in range(0, len(h), 64)]


def quote_data(kind, addr, extra, amount_wei):
    """(target, calldata hex without 0x) for one quote."""
    if kind == "curve":
        return addr, sel("get_dy(int128,int128,uint256)") + w(1) + w(0) + w(amount_wei)
    if kind == "fluid":
        # A real swap, sent from Multicall3 whose token balance and allowance are overridden in the eth_call.
        # Fluid's estimate mode (to = 0xdead) skips the liquidity layer's withdrawal limits and overstates depth.
        return addr, sel("swapIn(bool,uint256,uint256,address)") + w(1) + w(amount_wei) + w(0) + w(RECIPIENT)
    if kind == "univ3":
        return QUOTER, (sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
                        + w(addr) + w(WETH) + w(amount_wei) + w(extra) + w(0))
    if kind == "balancer":
        funds = w(MULTICALL) + w(0) + w(MULTICALL) + w(0)
        swaps = (w(1) + w(0x20) + w(int(BAL_POOL, 16)) + w(0) + w(1) + w(amount_wei) + w(0xA0) + w(0))
        assets = w(2) + w(WSTETH) + w(WETH)
        head = w(0) + w(0xE0) + w(0xE0 + len(swaps) // 2) + funds
        return BAL_VAULT, sel("queryBatchSwap(uint8,(bytes32,uint256,uint256,uint256,bytes)[],address[],"
                              "(address,bool,address,bool))") + head + swaps + assets
    raise ValueError(kind)


def decode_out(kind, ok, ret):
    if not ok or len(ret) < 64:
        return None
    if kind == "balancer":
        v = words(ret)[3]  # int256[] deltas: [offset, len, wstETH in, WETH out (negative)]
        return (1 << 256) - v if v >> 255 else None
    return words(ret)[0]


BALANCE_SLOT = {WSTETH: 0, WEETH: 101}  # ERC20 balances mapping slot; allowances are the next slot
FLUID = [v[2] for v in VENUES.values() if v[1] == "fluid"]


def _k(h):
    x = keccak.new(digest_bits=256)
    x.update(bytes.fromhex(h))
    return x.hexdigest()


def fluid_override():
    """Give Multicall3 a large wstETH and weETH balance and allowance to the Fluid pools (eth_call only)."""
    big = "0x" + w(10**30)
    out = {}
    for token, slot in BALANCE_SLOT.items():
        diff = {"0x" + _k(w(MULTICALL) + w(slot)): big}
        for dex in FLUID:
            diff["0x" + _k(w(dex) + _k(w(MULTICALL) + w(slot + 1)))] = big
        out[token] = {"stateDiff": diff}
    return out


def multicall(calls, block):
    """Like _multicall, split into smaller batches when the RPC's 50M gas cap per eth_call is exceeded."""
    if not calls:
        return []
    try:
        return _multicall(calls, block)
    except RuntimeError as e:
        if "gas" not in str(e) or len(calls) == 1:
            if len(calls) == 1:
                return [(False, "")]
            raise
        mid = len(calls) // 2
        return multicall(calls[:mid], block) + multicall(calls[mid:], block)


def _multicall(calls, block):
    """calls: list of (target, data hex). Returns list of (ok, returndata hex)."""
    n = len(calls)
    elems, offs, pos = [], [], n * 32
    for t, d in calls:
        b = bytes.fromhex(d)
        pad = b + b"\0" * (-len(b) % 32)
        e = w(t) + w(1) + w(0x60) + w(len(b)) + pad.hex()
        offs.append(pos)
        elems.append(e)
        pos += len(e) // 2
    data = "0x" + sel("aggregate3((address,bool,bytes)[])") + w(0x20) + w(n) + "".join(w(o) for o in offs) + "".join(elems)
    for i in range(6):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                         "params": [{"to": MULTICALL, "data": data, "gas": hex(50_000_000)}, hex(block),
                                                    fluid_override()]},
                              timeout=120).json()
            if "result" in r:
                break
            err = r.get("error")
            if "gas" in str(err):
                raise RuntimeError(err)
        except requests.RequestException as e:
            err = e
        time.sleep(2 * (i + 1))
    else:
        raise RuntimeError(err)
    h = r["result"][2:]
    base = int(h[64:128], 16)  # array length at 0x20
    out = []
    for i in range(base):
        off = int(h[128 + i * 64:192 + i * 64], 16) * 2 + 128
        ok = int(h[off:off + 64], 16) == 1
        boff = int(h[off + 64:off + 128], 16) * 2 + off
        ln = int(h[boff:boff + 64], 16)
        out.append((ok, h[boff + 64:boff + 64 + ln * 2]))
    return out


def grid_for(eth_usd):
    """Exact quote sizes (stETH-equivalent): multiples of the $20M slice, and of a quarter of the $1M leg."""
    s20 = NOTIONAL["20M"] / eth_usd / SLICES_20M
    s1 = NOTIONAL["1M"] / eth_usd / SLICES_1M
    return sorted({round(k * s20, 6) for k in range(1, SLICES_20M + 1)} | {round(k * s1, 6) for k in range(1, SLICES_1M + 1)}), s20, s1


def day_curves(block, GRID):
    """Rates and, per venue, ETH out (in ETH) at each GRID size (stETH-equivalent)."""
    calls = [(WSTETH, sel("stEthPerToken()")), (WEETH, sel("getRate()")),
             (LIQUIFIER, sel("quoteByMarketValue(address,uint256)") + w(STETH) + w(10**18))]
    calls += [(LIQUIFIER, sel("isDepositCapReached(address,uint256)") + w(STETH) + w(g * 10**18)) for g in GRID]
    res = multicall(calls, block)
    st_per_wst = words(res[0][1])[0] / 1e18 if res[0][0] else None
    eeth_per_weeth = words(res[1][1])[0] / 1e18 if res[1][0] else None
    eeth_per_steth = words(res[2][1])[0] / 1e18 if res[2][0] and res[2][1] else None
    capped = [(not ok) or (len(r) < 64) or words(r)[0] == 1 for ok, r in res[3:3 + len(GRID)]]
    etherfi_max = max([0] + [g for g, c in zip(GRID, capped) if not c]) if eeth_per_steth else 0

    qcalls, index = [], []
    for name, (tok, kind, addr, extra) in VENUES.items():
        if tok == "wsteth" and not st_per_wst or tok == "weeth" and not (eeth_per_weeth and eeth_per_steth):
            continue
        for g in GRID:
            units = g if tok == "steth" else g / st_per_wst if tok == "wsteth" else g * eeth_per_steth / eeth_per_weeth
            qcalls.append(quote_data(kind, addr, extra, int(units * 1e18)))
            index.append((name, g, kind))
    curves = {n: [] for n in VENUES}
    for (name, g, kind), (ok, ret) in zip(index, multicall(qcalls, block)):
        o = decode_out(kind, ok, ret)
        curves[name].append((g, None if o is None else o / 1e18))
    return {"st_per_wst": st_per_wst, "eeth_per_weeth": eeth_per_weeth, "eeth_per_steth": eeth_per_steth,
            "etherfi_max": etherfi_max}, curves


def _interp(pts):
    """ETH-out function from exact quotes. Evaluated only at quoted sizes by split_sale, so the linear
    interpolation never matters; a failed quote (pool cannot take that size) ends the venue's capacity."""
    xs, ys = [0.0], [0.0]
    for g, o in pts:
        if o is None or o < ys[-1]:
            break
        xs.append(g)
        ys.append(o)

    def f(a):
        if a >= xs[-1]:
            return ys[-1]  # beyond the deepest valid quote: no more output
        for i in range(1, len(xs)):
            if a <= xs[i]:
                return ys[i - 1] + (ys[i] - ys[i - 1]) * (a - xs[i - 1]) / (xs[i] - xs[i - 1])
    return f


def split_sale(curves, rates, amount, slice_):
    """Greedy split of `amount` stETH across venues in slices of `slice_` (sizes at which every venue
    was quoted exactly). Returns (ETH out, {venue: stETH routed}, stETH placed)."""
    fs = {n: _interp(p) for n, p in curves.items() if p}
    weeth = [n for n in fs if VENUES[n][0] == "weeth"]
    alloc = {n: 0.0 for n in fs}
    left = amount
    while left > 1e-9:
        s = min(slice_, left)
        best, gain = None, 0.0
        for n, f in fs.items():
            if n in weeth and sum(alloc[m] for m in weeth) + s > rates["etherfi_max"] + 1e-6:
                continue
            gn = f(alloc[n] + s) - f(alloc[n])
            if gn > gain:
                best, gain = n, gn
        if best is None:
            break  # nothing left can take it
        alloc[best] += s
        left -= s
    out = sum(fs[n](a) for n, a in alloc.items())
    return out, alloc, amount - left


def row_for(block, eth_usd):
    grid, s20, s1 = grid_for(eth_usd)
    rates, curves = day_curves(block, grid)
    row = {k: v for k, v in rates.items()}
    for k, usd in NOTIONAL.items():
        amt = usd / eth_usd
        out, alloc, done = split_sale(curves, rates, amt, s1 if k == "1M" else s20)
        row[f"agg_{k}_bps"] = (1 - out / amt) * 1e4 if done >= amt * 0.999 else float("nan")  # NaN: venues cannot absorb it
        if k == "10M":
            for n, a in alloc.items():
                row[f"share10M_{n}"] = a / amt
    out1, _, _ = split_sale(curves, rates, s1, s1)  # first quarter of the $1M leg: close to the discount alone
    row["agg_small_bps"] = (1 - out1 / s1) * 1e4
    return row


def check():
    """Rebuild at the latest block vs KyberSwap's live quote, same sizes."""
    from measure import KYBER, UA, ETH
    head = int(requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}).json()["result"], 16)
    eth = float(sys.argv[sys.argv.index("--check") + 1]) if len(sys.argv) > sys.argv.index("--check") + 1 else 1400.0
    grid, s20, s1 = grid_for(eth)
    rates, curves = day_curves(head, grid)
    print(rates)
    for k, usd in NOTIONAL.items():
        amt = usd / eth
        out, alloc, done = split_sale(curves, rates, amt, s1 if k == "1M" else s20)
        j = requests.get(KYBER, params=dict(tokenIn=STETH, tokenOut=ETH, amountIn=str(int(amt * 1e18))), headers=UA, timeout=30).json()
        ky = int(j["data"]["routeSummary"]["amountOut"]) / 1e18
        print(f"{k:4s} {amt:6.0f} stETH  rebuild {(1 - out / amt) * 1e4:7.1f}bps  KyberSwap {(1 - ky / amt) * 1e4:7.1f}bps  "
              + " ".join(f"{n}:{a / amt:.0%}" for n, a in alloc.items() if a))
        time.sleep(1)


def main(workers=4):
    from concurrent.futures import ThreadPoolExecutor
    blocks = pd.read_csv("lido_queue_history.csv")[["block", "time"]]
    px = pd.read_csv("../data/daily_730d.csv", parse_dates=["date"]).set_index("date")["eth_close"]

    def one(b):
        eth = px.asof(pd.Timestamp(b["time"]).normalize())
        eth = px.iloc[0] if pd.isna(eth) else eth
        row = {"block": b["block"], "time": b["time"], "eth_usd": eth}
        row.update(row_for(int(b["block"]), eth))
        return row

    rows = []
    with ThreadPoolExecutor(workers) as ex:
        for i, row in enumerate(ex.map(one, [b for _, b in blocks.iterrows()]), 1):
            rows.append(row)
            if i % 50 == 0:
                print(i, row["time"], file=sys.stderr, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv("aggregator_history.csv", index=False)
    print(df.describe().round(1).to_string())


def summary():
    """Normal vs stress days: all DEX routes vs Curve alone, bps against par. Writes dex_stress.md."""
    a = pd.read_csv("aggregator_history.csv", parse_dates=["time"])
    c = pd.read_csv("curve_history.csv", parse_dates=["time"])
    q = pd.read_csv("lido_queue_history.csv")
    d = pd.DataFrame({"time": a["time"], "wait": q["wait_days"].values, "small": a["agg_small_bps"],
                      "a10": a["agg_10M_bps"], "c10": c["main_10M_bps"], "a20": a["agg_20M_bps"], "c20": c["main_20M_bps"],
                      "disc": c["main_1unit_bps"]})
    rows = {"Median day, two years": d.median(numeric_only=True),
            "Days the Lido queue took over 10 days (median)": d[d["wait"] > 10].median(numeric_only=True),
            "Widest 10% of discount days (median)": d[d["disc"] >= d["disc"].quantile(0.9)].median(numeric_only=True)}
    for label, day in [("15 Dec 2026 (live measurement day)", "2026-12-15"), ("6 Dec 2026", "2026-12-06"),
                       ("21 Apr 2026 (worst day)", "2026-04-21")]:
        rows[label] = d[d["time"].dt.strftime("%Y-%m-%d") == day].iloc[0]
    t = pd.DataFrame(rows).T
    fmt = lambda v: "drained" if v > 1000 else f"{v:.0f}"
    out = pd.DataFrame({"Small sale (≈ discount)": t["small"].map(fmt),
                        "$10M: all DEX routes": t["a10"].map(fmt), "$10M: Curve only": t["c10"].map(fmt),
                        "$20M: all DEX routes": t["a20"].map(fmt), "$20M: Curve only": t["c20"].map(fmt)})
    out.index.name = "Day"
    md = out.to_markdown()
    open("dex_stress.md", "w").write(md + "\n")
    print(md)


if __name__ == "__main__":
    check() if "--check" in sys.argv else summary() if "--summary" in sys.argv else (main(), summary())
