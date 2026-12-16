# ETH delta-neutral carry backtest (real data)
History window: 2024-11-25 → 2026-11-30 (all venues compared on the same days). Live data to 2026-12-14. ETH price: Hyperliquid perp. Chosen structure: Hyperliquid only, 3x short, 25% buffer, ±15% rebalance, 10bps per leg per side.

## 0. Today

**As of 2026-12-14, the rules say: IN the trade.**
- Last change: ENTER on 2026-12-02.
- Hyperliquid funding, 3-day average: 5.60% (stop below -5%).
- Net carry, 7-day average: 3.54% vs Aave 3.24% (re-entry needs > 4.24% for 3 days, currently 0; rule-1 exit needs < Aave for 7 days, currently 0).
- stETH discount: 0.03% (no entry above 0.5%).
- Lido withdrawal queue: 307,963 stETH (no new entries above 300,000): **new entries and additions are paused; an open position is held.**


|            | State   | Funding 3d avg   | Net carry 7d avg   | Aave 7d avg   |   Days above Aave+1% |   Days below Aave | stETH discount   |
|:-----------|:--------|:-----------------|:-------------------|:--------------|---------------------:|------------------:|:-----------------|
| 2026-12-05 | IN      | 10.52%           | 6.27%              | 3.30%         |                    6 |                 0 | 0.44%            |
| 2026-12-06 | IN      | 9.24%            | 6.27%              | 3.36%         |                    7 |                 0 | 0.35%            |
| 2026-12-07 | IN      | 7.11%            | 5.74%              | 3.39%         |                    8 |                 0 | 0.42%            |
| 2026-12-08 | IN      | 6.70%            | 5.86%              | 3.30%         |                    9 |                 0 | 0.13%            |
| 2026-12-09 | IN      | 4.30%            | 5.49%              | 3.25%         |                   10 |                 0 | 0.16%            |
| 2026-12-10 | IN      | 3.43%            | 4.63%              | 3.21%         |                   11 |                 0 | 0.06%            |
| 2026-12-11 | IN      | 2.47%            | 4.29%              | 3.22%         |                   12 |                 0 | -0.02%           |
| 2026-12-12 | IN      | 4.77%            | 3.66%              | 3.27%         |                    0 |                 0 | 0.10%            |
| 2026-12-13 | IN      | 6.09%            | 3.46%              | 3.25%         |                    0 |                 0 | 0.15%            |
| 2026-12-14 | IN      | 5.60%            | 3.54%              | 3.24%         |                    0 |                 0 | 0.03%            |

## 1. Main results (history window)

| Scenario                           | Ann. return   | Total return   | Ann. vol   |   Sharpe (excess vs Aave) | Max drawdown   | Time in market   |   Entries (count) |   Exits (count) |   Rebalances (count) |   Liquidations (count) |   Forced stETH sales ($) | Funding / capital   | Staking / capital   | Idle yield / capital   | Fees / capital   | Price & basis / capital   | Min margin ratio   |
|:-----------------------------------|:--------------|:---------------|:-----------|--------------------------:|:---------------|:-----------------|------------------:|----------------:|---------------------:|-----------------------:|-------------------------:|:--------------------|:--------------------|:-----------------------|:-----------------|:--------------------------|:-------------------|
| Hyperliquid only | with exit rules | 5.80%         | 12.03%         | 0.99%      |                      1.48 | -0.35%         | 71.88%           |                11 |              11 |                   19 |                      0 |                  346,911 | 9.55%               | 2.34%               | 2.35%                  | -2.42%           | 0.20%                     | 16.17%             |
| Hyperliquid only | always hold     | 5.40%         | 11.17%         | 0.78%      |                      1.38 | -0.30%         | 100.00%          |                 1 |               0 |                   25 |                      0 |                    7,875 | 8.86%               | 2.43%               | 0.00%                  | -0.00%           | -0.12%                    | 16.51%             |
| 50/50 split | with exit rules      | 4.47%         | 9.21%          | 0.84%      |                      0.2  | -0.36%         | 50.82%           |                10 |              10 |                   12 |                      0 |                  234,340 | 5.97%               | 1.70%               | 4.00%                  | -2.26%           | -0.21%                    | 16.61%             |
| 50/50 split | always hold          | 4.31%         | 8.87%          | 0.75%      |                      0.02 | -0.28%         | 100.00%          |                 1 |               0 |                   25 |                      0 |                   16,076 | 6.58%               | 2.41%               | 0.00%                  | -0.01%           | -0.12%                    | 16.19%             |
| Binance only | with exit rules     | 3.23%         | 6.61%          | 0.68%      |                     -1.55 | -0.35%         | 27.45%           |                10 |              10 |                    4 |                      0 |                  150,541 | 2.15%               | 0.90%               | 6.24%                  | -2.30%           | -0.38%                    | 16.58%             |
| Binance only | always hold         | 3.23%         | 6.60%          | 0.74%      |                     -1.41 | -0.26%         | 100.00%          |                 1 |               0 |                   25 |                      0 |                   24,277 | 4.33%               | 2.40%               | 0.00%                  | -0.01%           | -0.12%                    | 15.86%             |
| Benchmark: Aave v3 USDC            | 4.30%         | 8.84%          |            |                           |                |                  |                   |                 |                      |                        |                          |                     |                     |                        |                  |                           |                    |
| Benchmark: sUSDe (real price)      | 5.83%         | 12.08%         | 1.50%      |                           | -0.53%         |                  |                   |                 |                      |                        |                          |                     |                     |                        |                  |                           |                    |

## 2. Walk-forward (choose on 2024-11-25 → 2025-11-25, test on 2025-11-25 → 2026-11-30)

Grid: 54 configs (3 venues × leverage 2/3/5x × rebalance ±10/15/20% × rules on/off), buffer fixed at 25%. Selection rule, fixed in advance: highest in-sample annual return with no in-sample liquidation.

|                                                      | IS ann. return   |   IS rank | OOS ann. return   |   OOS rank | OOS max drawdown   |   OOS liquidations |
|:-----------------------------------------------------|:-----------------|----------:|:------------------|-----------:|:-------------------|-------------------:|
| Hyperliquid only, 5x, ±15%, rules ← picked in-sample | 8.41%            |         8 | 6.82%             |          1 | -1.18%             |                  2 |
| Hyperliquid only, 3x, ±15%, rules                    | 7.41%            |        13 | 4.53%             |          7 | -0.35%             |                  0 |
| Hyperliquid only, 3x, ±15%, hold                     | 7.77%            |         9 | 3.80%             |         16 | -0.37%             |                  0 |
| 50/50 split, 3x, ±15%, rules                         | 4.97%            |        37 | 3.92%             |         11 | -0.36%             |                  0 |

Benchmarks over the test window:

| Scenario           | Ann. return   | Max drawdown   |
|:-------------------|:--------------|:---------------|
| Aave v3 USDC       | 3.49%         |                |
| sUSDe (real price) | 4.40%         | -0.47%         |

## 3. Round trips (chosen strategy)

|                 |   Round trips (count) |   Median holding (days) |   Round trips under 15 days (count) |   Entry + exit fees ($) |   Fees per round trip ($) |
|:----------------|----------------------:|------------------------:|------------------------------------:|------------------------:|--------------------------:|
| chosen strategy |                    11 |                      34 |                                   3 |                  24,634 |                     2,239 |

## 4. Stress scenarios not in the sample (chosen structure, % of capital)

| Scenario                                                  | Immediate P&L   | What happens next                                                                                  |
|:----------------------------------------------------------|:----------------|:---------------------------------------------------------------------------------------------------|
| stETH trades at a 5% discount (June 2022 reached ~5–7%)   | -2.8%           | Rule 3 sends stETH to the Lido queue at par; the loss is not realized if Lido honours withdrawals  |
| stETH trades at a 10% discount                            | -5.6%           | Same; realized only if forced to sell before the queue clears                                      |
| Hyperliquid fails or freezes withdrawals                  | -18.8%          | Margin (18.8% of capital) is lost and the 56% stETH long is unhedged until re-shorted elsewhere    |
| ETH +33% intraday, before the buffer can top up margin    | about 0%        | The short is liquidated; stETH gains offset the lost margin, but the position becomes a naked long |
| Funding at −50% annualized for 3 days before rule 2 fires | -0.2%           | Rule 2 closes both legs; small loss                                                                |

## 5. Cost and yield assumptions (chosen strategy)

| Scenario                              | Ann. return Δ vs chosen   | Ann. return   | Max drawdown   |   Rebalances (count) |   Liquidations (count) |   Forced stETH sales ($) | Min margin ratio   | Fees / capital   |
|:--------------------------------------|:--------------------------|:--------------|:---------------|---------------------:|-----------------------:|-------------------------:|:-------------------|:-----------------|
| as chosen (buffer earns nothing)      | 0.00%                     | 5.80%         | -0.35%         |                   19 |                      0 |                  346,911 | 16.17%             | -2.42%           |
| buffer kept in Aave while in position | 1.15%                     | 6.95%         | -0.35%         |                   23 |                      0 |                  423,719 | 16.58%             | -2.02%           |
| fees 5bps per leg                     | 0.81%                     | 6.61%         | -0.35%         |                   21 |                      0 |                  349,070 | 16.17%             | -1.22%           |
| fees 20bps per leg                    | -2.24%                    | 3.56%         | -0.74%         |                   16 |                      0 |                  351,494 | 16.64%             | -6.72%           |

## 5b. Scale: execution costs measured live (bps per side, median of snapshots)

| 5 snapshots, 2026-12-15T22:34 → 2026-12-15T23:16 UTC   |   stETH notional ($M) |   Short as % of HL open interest |   Perp open: impact + 4.5 fee |   Perp close: impact + 4.5 fee |   stETH in: DEX buy vs 1:1 mint |   stETH out: DEX sell (aggregator) |   stETH out: Curve pool only |
|:-------------------------------------------------------|----------------------:|---------------------------------:|------------------------------:|-------------------------------:|--------------------------------:|-----------------------------------:|-----------------------------:|
| $1M capital                                            |                   0.6 |                             0.05 |                           6.5 |                            5.2 |                           -11.2 |                               13.7 |                         14.1 |
| $10M capital                                           |                   5.6 |                             0.52 |                           9.9 |                            7.9 |                            -9.5 |                               16.5 |                         22.4 |
| $20M capital                                           |                  11.2 |                             1.03 |                          16.8 |                           10.5 |                            -8.8 |                               19   |                         52.3 |
| $50M capital                                           |                  28.1 |                             2.58 |                          28.4 |                           24.3 |                            -7.6 |                               88.7 |                       4445.6 |

Backtest re-run with measured costs (history window). Live = the 15 Dec snapshots for every day; daily rebuilt = the stETH exit cost on each day from liquidity/aggregator_history.py (perp and entry stay live):

| Scenario                                                           | Ann. return   | Max drawdown   | Time in market   |   Exits (count) | Fees / capital   | Funding / capital   |
|:-------------------------------------------------------------------|:--------------|:---------------|:-----------------|----------------:|:-----------------|:--------------------|
| $1M as modeled (10bps flat per leg)                                | 5.80%         | -0.35%         | 71.88%           |              11 | -2.42%           | 9.55%               |
| $1M: live costs (15 Dec), DEX exits                                | 6.54%         | -0.35%         | 71.88%           |              11 | -0.94%           | 9.62%               |
| $1M: daily rebuilt costs, DEX exits                                | 6.48%         | -0.35%         | 71.88%           |              11 | -1.05%           | 9.61%               |
| $1M: daily rebuilt costs, rule-1 exits via cheaper route           | 6.47%         | -0.35%         | 72.42%           |              11 | -1.02%           | 9.61%               |
| $1M: daily rebuilt costs, all exits via Lido queue                 | 6.17%         | -0.35%         | 77.72%           |              11 | -1.23%           | 9.59%               |
| $10M: live costs (15 Dec), DEX exits                               | 6.20%         | -0.35%         | 71.88%           |              11 | -1.63%           | 9.59%               |
| $10M: daily rebuilt costs, DEX exits                               | 6.20%         | -0.35%         | 71.88%           |              11 | -1.61%           | 9.59%               |
| $10M: daily rebuilt costs, rule-1 exits via cheaper route          | 6.18%         | -0.35%         | 72.42%           |              11 | -1.59%           | 9.59%               |
| $10M: daily rebuilt costs, all exits via Lido queue                | 5.81%         | -0.35%         | 77.72%           |              11 | -1.95%           | 9.56%               |
| $10M: every DEX exit at the typical stress-day cost (23bps vs par) | 5.71%         | -0.35%         | 71.88%           |              11 | -2.60%           | 9.55%               |
| $10M: every DEX exit at the worst-day cost (104bps vs par)         | 3.28%         | -1.31%         | 71.88%           |              11 | -7.38%           | 9.33%               |
| $20M: live costs (15 Dec), DEX exits                               | 5.68%         | -0.35%         | 71.88%           |              11 | -2.65%           | 9.54%               |
| $20M: daily rebuilt costs, DEX exits                               | 5.75%         | -0.35%         | 71.88%           |              11 | -2.52%           | 9.55%               |
| $20M: daily rebuilt costs, rule-1 exits via cheaper route          | 5.75%         | -0.35%         | 71.88%           |              11 | -2.52%           | 9.55%               |
| $20M: daily rebuilt costs, all exits via Lido queue                | 5.18%         | -0.45%         | 77.72%           |              11 | -3.21%           | 9.51%               |
| $50M: live costs (15 Dec), DEX exits                               | 2.87%         | -1.43%         | 71.88%           |              11 | -8.19%           | 9.30%               |
| $50M: live costs, all exits via Lido queue                         | 4.00%         | -0.85%         | 77.72%           |              11 | -5.56%           | 9.41%               |

DEX exits at $10M with daily rebuilt costs (median day: 4.4bps vs par):

| Exit date   | Rule   |   DEX cost vs par (bps) | Costlier than % of days   |
|:------------|:-------|------------------------:|:--------------------------|
| 2024-12-29  | rule 1 |                     5.3 | 56%                       |
| 2025-02-02  | rule 1 |                     8.7 | 72%                       |
| 2025-03-04  | rule 1 |                     9.6 | 77%                       |
| 2025-04-05  | rule 2 |                     9.5 | 76%                       |
| 2025-06-26  | rule 1 |                     4.2 | 49%                       |
| 2025-10-11  | rule 2 |                     5.5 | 57%                       |
| 2026-01-31  | rule 1 |                     7.4 | 66%                       |
| 2026-03-08  | rule 2 |                     3.3 | 40%                       |
| 2026-04-16  | rule 2 |                     2.7 | 29%                       |
| 2026-06-26  | rule 2 |                     3.1 | 36%                       |
| 2026-11-19  | rule 1 |                     4.6 | 52%                       |

## 6. Funding: Binance vs Hyperliquid (annualized)

|              | Mean (ann.)   | Median   | Share of negative days   | Min 3d avg   | Max 3d avg   |   Daily correlation (Bin vs HL) |
|:-------------|:--------------|:---------|:-------------------------|:-------------|:-------------|--------------------------------:|
| Binance      | 4.19%         | 4.34%    | 18.21%                   | -9.14%       | 30.23%       |                            0.67 |
| Hyperliquid  | 8.47%         | 8.98%    | 15.22%                   | -18.80%      | 80.45%       |                            0.67 |
| HL − Binance | 4.28%         | 3.75%    | 21.88%                   | -14.07%      | 53.08%       |                            0.67 |

## 7. Quarterly market regimes

|        |   ETH quarter-end price ($) | ETH quarterly change   | Binance funding (ann.)   | HL funding (ann.)   | stETH APY   | Aave USDC   | sUSDe   | Max stETH discount   |
|:-------|----------------------------:|:-----------------------|:-------------------------|:--------------------|:------------|:------------|:--------|:---------------------|
| 2024Q4 |                       3,337 | -2.37%                 | 14.97%                   | 32.17%              | 2.92%       | 12.15%      | 21.25%  | 0.37%                |
| 2025Q1 |                       1,821 | -45.85%                | 5.09%                    | 6.62%               | 3.06%       | 5.17%       | 9.34%   | 0.41%                |
| 2025Q2 |                       2,485 | 30.50%                 | 4.31%                    | 5.59%               | 2.87%       | 3.43%       | 5.18%   | 0.32%                |
| 2025Q3 |                       4,144 | 72.39%                 | 6.03%                    | 13.78%              | 2.69%       | 4.19%       | 7.02%   | 0.39%                |
| 2025Q4 |                       2,972 | -31.62%                | 4.28%                    | 8.07%               | 2.65%       | 3.72%       | 4.60%   | 0.18%                |
| 2026Q1 |                       2,104 | -29.93%                | 0.04%                    | 4.21%               | 2.47%       | 2.70%       | 4.01%   | 0.15%                |
| 2026Q2 |                       1,571 | -26.52%                | 0.81%                    | 3.55%               | 2.46%       | 3.89%       | 3.95%   | 0.63%                |
| 2026Q3 |                       2,687 | 67.01%                 | 4.89%                    | 9.48%               | 2.22%       | 3.41%       | 4.37%   | 0.49%                |
| 2026Q4 |                       1,384 | -48.88%                | 3.33%                    | 5.87%               | 2.58%       | 3.84%       | 5.09%   | 0.48%                |

## 8. Leverage / buffer sensitivity (Hyperliquid only, with rules)

| Scenario        | Ann. return   | Max drawdown   |   Rebalances (count) |   Liquidations (count) |   Forced stETH sales ($) | Min margin ratio   |
|:----------------|:--------------|:---------------|---------------------:|-----------------------:|-------------------------:|:-------------------|
| 2x / 15% buffer | 5.57%         | -0.33%         |                   19 |                      0 |                  502,232 | 30.67%             |
| 2x / 25% buffer | 4.58%         | -0.31%         |                   15 |                      0 |                  205,980 | 31.20%             |
| 3x / 15% buffer | 6.39%         | -0.37%         |                   20 |                      0 |                  586,129 | 16.58%             |
| 3x / 25% buffer | 5.80%         | -0.35%         |                   19 |                      0 |                  346,911 | 16.17%             |
| 5x / 15% buffer | 8.40%         | -1.34%         |                   20 |                      3 |                  459,133 | 4.93%              |
| 5x / 25% buffer | 7.46%         | -1.18%         |                   18 |                      2 |                  316,562 | 4.93%              |

## 9. Rebalance threshold sensitivity (Hyperliquid only, with rules)

| Scenario          | Ann. return   | Max drawdown   |   Rebalances (count) |   Liquidations (count) |   Forced stETH sales ($) | Min margin ratio   | Fees / capital   |
|:------------------|:--------------|:---------------|---------------------:|-----------------------:|-------------------------:|:-------------------|:-----------------|
| rebalance at ±10% | 5.72%         | -0.33%         |                   35 |                      0 |                  404,572 | 22.19%             | -2.42%           |
| rebalance at ±15% | 5.80%         | -0.35%         |                   19 |                      0 |                  346,911 | 16.17%             | -2.42%           |
| rebalance at ±20% | 5.76%         | -0.35%         |                    8 |                      0 |                  406,490 | 11.75%             | -2.42%           |

## 10. Trade log (Hyperliquid only, with rules, history window)

| date                | action   | reason                                                |   eth_price |   steth_peg |   notional_usd |   cost_usd |
|:--------------------|:---------|:------------------------------------------------------|------------:|------------:|---------------:|-----------:|
| 2024-11-25 00:00:00 | ENTER    | initial entry                                         |      3417.9 |    0.999077 |         563783 |   1127.57  |
| 2024-12-29 00:00:00 | EXIT     | rule 1: net carry 7.59% < benchmark 10.02% for 7 days |      3356.7 |    0.999726 |         555558 |   1110.93  |
| 2025-01-22 00:00:00 | ENTER    | rule 4: net carry 12.04% > benchmark + 1% for 3 days  |      3240.7 |    0.997051 |         577494 |   1154.99  |
| 2025-02-02 00:00:00 | EXIT     | rule 1: net carry 4.61% < benchmark 6.30% for 7 days  |      2870.2 |    0.999795 |         513337 |   1026.32  |
| 2025-02-07 00:00:00 | ENTER    | rule 4: net carry 6.54% > benchmark + 1% for 3 days   |      2621.6 |    0.999037 |         578557 |   1157.11  |
| 2025-03-04 00:00:00 | EXIT     | rule 1: net carry 1.73% < benchmark 3.78% for 7 days  |      2170.4 |    1.0005   |         480665 |    960.962 |
| 2025-03-26 00:00:00 | ENTER    | rule 4: net carry 5.30% > benchmark + 1% for 3 days   |      2008.4 |    1.00008  |         580511 |   1161.02  |
| 2025-04-05 00:00:00 | EXIT     | rule 2: 3d avg funding -7.6% < -5%                    |      1805.2 |    0.998782 |         521503 |   1043.24  |
| 2025-05-10 00:00:00 | ENTER    | rule 4: net carry 8.84% > benchmark + 1% for 3 days   |      2585.7 |    0.997443 |         580581 |   1161.16  |
| 2025-06-26 00:00:00 | EXIT     | rule 1: net carry 0.25% < benchmark 3.71% for 7 days  |      2414.3 |    0.999417 |         545134 |   1088.62  |
| 2025-07-06 00:00:00 | ENTER    | rule 4: net carry 5.55% > benchmark + 1% for 3 days   |      2570.3 |    0.999722 |         585866 |   1171.73  |
| 2025-10-11 00:00:00 | EXIT     | rule 2: 3d avg funding -6.5% < -5%                    |      3744.5 |    0.999678 |         627797 |   1255.31  |
| 2025-10-26 00:00:00 | ENTER    | rule 4: net carry 5.74% > benchmark + 1% for 3 days   |      4160.4 |    0.999698 |         603280 |   1206.56  |
| 2026-01-31 00:00:00 | EXIT     | rule 1: net carry 3.42% < benchmark 4.10% for 7 days  |      2449.5 |    0.99974  |         357622 |    715.314 |
| 2026-02-16 00:00:00 | ENTER    | rule 4: net carry 3.87% > benchmark + 1% for 3 days   |      1997.5 |    0.999731 |         610188 |   1220.38  |
| 2026-03-08 00:00:00 | EXIT     | rule 2: 3d avg funding -5.2% < -5%                    |      1935.9 |    0.999805 |         592179 |   1183.71  |
| 2026-04-11 00:00:00 | ENTER    | rule 4: net carry 4.84% > benchmark + 1% for 3 days   |      2284   |    1.0003   |         611387 |   1222.77  |
| 2026-04-16 00:00:00 | EXIT     | rule 2: 3d avg funding -12.1% < -5%                   |      2347.4 |    1.00004  |         628401 |   1256.57  |
| 2026-05-09 00:00:00 | ENTER    | rule 4: net carry 5.17% > benchmark + 1% for 3 days   |      2326   |    0.999612 |         612127 |   1224.25  |
| 2026-06-26 00:00:00 | EXIT     | rule 2: 3d avg funding -6.5% < -5%                    |      1577.6 |    0.999954 |         416642 |    832.757 |
| 2026-07-07 00:00:00 | ENTER    | rule 4: net carry 6.72% > benchmark + 1% for 3 days   |      1772   |    1.00012  |         614818 |   1229.64  |
| 2026-11-19 00:00:00 | EXIT     | rule 1: net carry 1.85% < benchmark 4.58% for 7 days  |      1756.6 |    1.0005   |         561599 |   1122.73  |