# Liquidity and Lido queue measurements

Scripts that measure what the backtest assumes, for the $10M sizing question.

| Script | What it measures | Source |
| --- | --- | --- |
| `measure.py` | Live cost per leg at a given capital size: Hyperliquid ETH perp market-order impact (full L2 book), open interest, 24h volume, margin tiers; stETH → ETH exit on KyberSwap's aggregated route and on the main Curve stETH/ETH pool; ETH → stETH entry vs Lido's 1:1 mint; Lido staking limit; Lido withdrawal queue and Lido's own finalization estimate | Hyperliquid info API, Ethereum RPC (`get_dy`, WithdrawalQueue, stETH contract), KyberSwap API, Lido withdrawal-queue API |
| `lido_queue_history.py` | Daily Lido withdrawal wait over two years, from on-chain state: at one block per day, the last request id and last finalized request id; a request's wait is the time until the finalized id reaches it | Archive Ethereum RPC (eth_call at historical blocks) |
| `curve_history.py` | Two years of daily stETH sell cost on the main Curve pool: balances and `get_dy` for 1 stETH and the stETH leg at $1M–$50M of capital; `--summary` writes the normal-day vs stress-day table | Archive Ethereum RPC, same blocks as the queue history |
| `aggregator_history.py` | Two years of daily aggregated DEX cost of selling stETH: quotes every pool on KyberSwap's stETH → ETH route (Curve, Fluid, Uniswap v3, Balancer, ether.fi → weETH) at each block and splits the sale greedily in $470k slices; Fluid via a simulated real swap (state override), since its estimate mode ignores withdrawal limits. `--check` compares with KyberSwap live; `--summary` writes `dex_stress.md` | Archive Ethereum RPC (Multicall3 eth_call with state override) |
| `depeg_replay.py` | Rule 3 replayed on the slowest-queue and widest-discount days: wait, ETH's largest rise during the wait, whether margin + buffer covers the short, funding and staking during the wait | `lido_queue_history.csv` + backtest data |

Outputs: `snapshot_<UTC>.json` (one per `measure.py` run), `lido_queue_history.csv`, `curve_history.csv`, `curve_stress.md`, `aggregator_history.csv`, `dex_stress.md`, `depeg_replay.csv`.

```bash
python measure.py 1e6 10e6 20e6 50e6   # capital sizes in USD
python lido_queue_history.py           # ~20 minutes; needs an archive RPC (free eth.drpc.org works)
python curve_history.py              # ~70 minutes, same archive RPC; run after lido_queue_history.py
python aggregator_history.py         # ~20 minutes with 4 workers; needs pycryptodome
python depeg_replay.py
```

Notes:

- `measure.py` reports cost against par (1 stETH = 1 ETH). The stETH sale cost includes the market discount at the time; a 1-stETH sale is recorded separately (`steth_sell_1_unit_bps`) so the size effect can be separated.
- Hyperliquid's taker fee (4.5bps, base tier) is added in `run.py`, not here.
- Each snapshot is one moment; `run.py` uses the median across all snapshots in this folder.
