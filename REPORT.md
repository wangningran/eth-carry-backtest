# ETH Delta-Neutral Carry: Backtest Report

**History:** 2024-11-25 → 2026-11-30 (24 months, daily) · **Live data to:** 2026-12-14 (signals); execution costs and the Lido queue measured on 2026-12-15 · **PDF:** [`REPORT.pdf`](REPORT.pdf) · **Code and full tables:** this repository (`python run.py`, [`out/summary.md`](out/summary.md))

## 1. Summary

**Today (2026-12-14) the rules say: hold the open position, but put no new money in.** Net carry is 3.54% a year against 3.24% on Aave, a margin of about 0.3 points; the position re-entered on 2026-12-02. The Lido withdrawal queue was 308,000 stETH on 14 December (319,000 on 15 December), above the 300,000 limit added to rule 3 in this version, so new entries and additions are paused. Holding and adding are separate decisions: a long queue means a depeg exit would wait about 10 days, which the 25% buffer covers for the position we have, but it is no time to grow it.

**Over two years, the strategy matched sUSDe and beat Aave by about 1.5 points.** Long stETH / short ETH perp on Hyperliquid, at 3x leverage with a 25% buffer, returned 5.80% a year after fees. Aave v3 USDC returned 4.30% and sUSDe, held at its real price, 5.83%.

**The edge comes from the venue, and it is concentrated.** Hyperliquid funding averaged 8.5% a year against 4.2% on Binance. Splitting the short 50/50 would have returned 4.47%, so keeping it all on Hyperliquid earned about 1.3 points a year more in exchange for single-venue counterparty risk. We chose Hyperliquid and treat that risk as the main one.

**It held up out of sample, with lower returns.** Parameters fixed on the first 12 months returned 4.53% a year over the next 12, against 3.49% for Aave and 4.40% for sUSDe. The exit rules added 0.7 points a year over always holding in that period.

**The backtest understates risk.** The −0.35% drawdown comes from a sample with no exchange failure and no stETH depeg: the largest stETH discount was 0.63%. A Hyperliquid failure would cost about 19% of capital (section 8).

**At $10M it still works; the stETH exit, not open interest, limits size, and the cap is about $20M.** At $10M of capital (a $5.6M stETH leg), selling the stETH across all DEX routes cost 4bps on a median day, 23bps on a typical stress day (mostly the discount), and 104bps on the worst day, 21 April 2026. The 5.80% above assumes a flat 10bps per leg; re-run instead with measured costs, each exit paying its own day's rebuilt DEX cost, $10M returns 6.20% and $20M 5.75%, against 6.48% at $1M on the same costs. So size costs about 0.3 points a year at $10M and 0.7 at $20M, because the 11 exits all fell on ordinary days. Had every exit paid the worst day's cost, $10M would return 3.28% with a −1.31% maximum drawdown, below Aave's 4.30%. The Lido queue, the fallback for depegs, is slowest exactly when the discount is widest (11 days vs 2), so the 25% buffer must carry the short through it (section 10).

**Why run it ourselves instead of buying sUSDe:** the return is about the same. Running it ourselves gives explicit exit rules, no dependence on a single issuer, no 7-day unstaking cooldown, and full visibility of positions. The costs are operations and fees: at 20bps per leg instead of 10bps, the return falls to 3.56%, below Aave.

## 2. Today's signal

| Date | Funding 3d avg | Net carry 7d avg | Aave 7d avg | stETH discount | State |
| --- | --- | --- | --- | --- | --- |
| 2026-12-10 | 3.43% | 4.63% | 3.21% | 0.06% | in |
| 2026-12-11 | 2.47% | 4.29% | 3.22% | −0.02% | in |
| 2026-12-12 | 4.77% | 3.66% | 3.27% | 0.10% | in |
| 2026-12-13 | 6.09% | 3.46% | 3.25% | 0.15% | in |
| 2026-12-14 | 5.60% | 3.54% | 3.24% | 0.03% | in |

- **No exit rule is close to firing.** Funding is well above the −5% stop, and stETH is at par.
- **But net carry is falling toward Aave.** If it stays below Aave for 7 days, rule 1 closes the trade. A fresh entry today would not qualify: it needs 4.24% for 3 days.
- **The Lido queue pauses new money.** 308,000 stETH were queued on 14 December (319,000 on 15 December) (Lido estimates about 10.6 days), above the 300,000 limit in rule 3. The open position is held; no new entries or additions until the queue falls below the limit.
- **What I would run today:** keep the position at its current size, check rule 1 and the queue daily, and expect an exit if Hyperliquid funding weakens further. At today's stETH yield (2.26%) and Aave rate (3.24%), net carry drops below Aave when the 7-day average of funding falls below about 4.3% (the 7-day average is 4.85% now, against 5.60% for the 3-day average in the table; each point of funding moves net carry by 0.56 points, because the stETH leg is 56% of capital). If it stays there for 7 days, rule 1 closes the trade. Rule 2, the funding stop, only fires below −5%.

## 3. Strategy

| Component | Setting |
| --- | --- |
| Yield leg | Long stETH (Lido staking yield, ~2.2–3.1% over the period) |
| Hedge leg | Short ETH perpetual on **Hyperliquid**, sized 1:1 to the stETH quantity |
| Leverage | **3x** on the short: margin = 1/3 of notional (liquidation at about +33% ETH intraday) |
| Buffer | **25%** of capital in stablecoins, to top up margin without selling stETH. Earns nothing in the backtest |
| Capital split | stETH 56.25% · perp margin 18.75% · buffer 25% |
| Rebalancing | When ETH moves **±15%** from the last rebalance: re-hedge to the stETH quantity and reset margin to 1/3 of notional, using the buffer |
| Costs | 10bps per leg per side (fees + slippage), so 40bps for a full round trip |

**Exit and re-entry rules.** Both legs are always closed together; closing only the short would leave a naked long ETH position.

| # | Rule | Trigger |
| --- | --- | --- |
| 1 | Underperforming the benchmark | 7-day average net carry (capital-adjusted, after fees) below Aave USDC for 7 days in a row |
| 2 | Funding stop | 3-day average funding below −5% annualized → exit immediately |
| 3 | stETH depeg and Lido queue | Discount > 0.5%, or Lido withdrawal queue > 300,000 stETH: no new entries or additions (the queue limit was added after the $10M review, section 10). Discount > 1%: exit through the Lido withdrawal queue instead of selling at a discount; the short stays on as a hedge until the ETH arrives |
| 4 | Re-entry | Net carry above Aave + 1% for 3 days in a row |

**Not in the backtest:**

- **PT (Pendle principal tokens):** switch from floating stETH yield to PT only when the PT implied rate beats the floating rate by more than 30bps. Today the spread is about 20bps, so we keep the floating yield.
- **Capital efficiency:** large players such as Ethena post spot collateral directly as margin through off-exchange custody, which gets capital efficiency close to 1x. Retail traders and small funds usually cannot, so this backtest uses the conservative structure: separate margin plus a buffer.

## 4. Data and method

| Data | Source |
| --- | --- |
| ETH price (daily close and high) | Hyperliquid ETH perp candles |
| Hyperliquid funding (hourly) | Hyperliquid API |
| Binance funding (8-hourly, venue comparison only) | data.binance.vision archives (ends 2026-11-30) |
| stETH APY, Aave v3 USDC APY | DefiLlama yields |
| stETH/ETH ratio, sUSDe price | DefiLlama coin prices |

- Funding is summed per day and multiplied by 365 to annualize, so both venues are on the same basis.
- **No look-ahead:** each day, the positions held overnight are settled first using that day's data; only then are signals computed and trades placed, at that day's close.
- Liquidation is checked against each day's ETH high.
- **Idle capital:** while the strategy is flat, capital sits in Aave USDC. While it is in position, neither the buffer nor the perp margin earns interest (Hyperliquid pays none on margin).
- **Data cleaning:** one bad sUSDe quote on 2026-02-02 (−2.1%, reversed the next day) was removed and interpolated.
- Results are for $1M starting capital; all figures are after costs.

## 5. Results (history window)

![Equity curves](out/equity.png)

| Scenario | Ann. return | Max drawdown | Sharpe vs Aave | Time in market |
| --- | --- | --- | --- | --- |
| **Hyperliquid, with exit rules (chosen)** | **5.80%** | −0.35% | 1.48 | 72% |
| Hyperliquid, always hold | 5.40% | −0.30% | 1.38 | 100% |
| 50/50 split, with exit rules | 4.47% | −0.36% | 0.20 | 51% |
| Binance, with exit rules | 3.23% | −0.35% | −1.55 | 27% |
| Binance, always hold | 3.23% | −0.26% | −1.41 | 100% |
| *Aave v3 USDC* | *4.30%* | | | |
| *sUSDe (real price)* | *5.83%* | *−0.53%* | | |

The two Binance rows match by coincidence: the version with rules was in the market for 202 days and the always-hold version for 736, and they ended $108 apart.

**Where the chosen strategy's return came from** (share of starting capital, over two years):

| Funding | Staking | Aave while flat | Fees | Price & basis | **Total** |
| --- | --- | --- | --- | --- | --- |
| +9.55% | +2.34% | +2.35% | −2.42% | +0.20% | **+12.03%** |

Price and basis net to almost zero, which confirms that the hedge worked. Fees cost about 1.2 points a year.

## 6. Out-of-sample test

Several choices in this report (venue, rebalance threshold) were made after seeing the full sample. To check how much that flatters the result, I re-ran the choice on the first 12 months only and tested it unchanged on the next 12.

- **Grid:** 54 configurations (3 venues × leverage 2/3/5x × rebalance ±10/15/20% × rules on/off), with the buffer fixed at 25%. The buffer was set by risk preference, not by return.
- **Selection rule, fixed in advance:** highest in-sample annual return with no in-sample liquidation.

| Configuration | In-sample (2024-11 → 2025-11) | Out-of-sample (2025-11 → 2026-11) | OOS rank (of 54) | OOS liquidations |
| --- | --- | --- | --- | --- |
| Hyperliquid, 5x, ±15%, rules (mechanical pick) | 8.41% | 6.82% | 1 | 2 |
| **Hyperliquid, 3x, ±15%, rules (chosen)** | 7.41% | **4.53%** | 7 | 0 |
| Hyperliquid, 3x, ±15%, always hold | 7.77% | 3.80% | 16 | 0 |
| 50/50 split, 3x, ±15%, rules | 4.97% | 3.92% | 11 | 0 |
| *Aave v3 USDC* | | *3.49%* | | |
| *sUSDe (real price)* | | *4.40%* | | |

- **The chosen strategy kept its lead, at a lower level.** Returns fell from 7.4% to 4.5% as funding fell, but it still beat both benchmarks out of sample.
- **The exit rules held up.** They added 0.7 points a year out of sample, versus 0.4 over the full period.
- **Hyperliquid beat the 50/50 split out of sample too**, by 0.6 points.
- **The mechanical pick is 5x, and I don't use it.** It had the best out-of-sample return but was liquidated twice. A liquidation leaves the position as a naked long ETH. ETH rallied afterwards in this sample, so it paid off here, but that is directional luck, not carry.

## 7. Findings

**1. Venue choice drives returns.** Hyperliquid funding was higher on average (8.47% vs 4.19%) and had fewer negative days (15% vs 18%). Daily funding on the two venues is only 0.67 correlated.

**2. The exit rules add a little, mainly through the funding stop.** Of the 11 exits, 6 came from rule 1 and 5 from rule 2; the largest stop was on 2026-04-16, at −12.1% 3-day funding. The median holding period was 34 days, but 3 of the 11 round trips lasted under 15 days, at about $2,200 in fees each. On Binance, where carry sat close to the Aave hurdle, the rules flipped in and out too often (5 of 10 round trips under 15 days) and earned nothing net of fees.

**3. The depeg rule's no-entry line was crossed; its exit line never was.** The discount went above the 0.5% no-entry line on 19–21 April 2026, peaking at 0.63%, but this did not affect any trade: the position had already exited on 16 April, and carry was below the re-entry hurdle anyway. The 1% exit line was never reached.

**4. 3x is the right leverage.** 3x had no liquidations. 5x showed higher returns but was liquidated 2–3 times over the full period, and the 5x configuration picked in-sample was liquidated twice out of sample.

**5. The 25% buffer trades a little return for fewer forced stETH sales.** ETH rose about 70% in both 2025Q3 and 2026Q3. With a 15% buffer, the strategy would have sold $586k of stETH to fund margin; with 25%, $347k. The cost is about 0.6 points a year.

**6. The rebalance threshold barely matters.** ±10%, ±15% and ±20% returned 5.72%, 5.80% and 5.76%. Treat the differences as noise. ±15% had the fewest forced stETH sales, which is why it was kept.

## 8. Risks and stress scenarios

The backtest's −0.35% drawdown and 1.48 Sharpe come from a sample without a tail event. These shocks did not happen in the sample. Figures are for the chosen structure, as a share of capital:

| Scenario | Immediate P&L | What happens next |
| --- | --- | --- |
| stETH at a 5% discount (June 2022 reached ~5–7%) | −2.8% | Rule 3 sends stETH to the Lido queue at par; the loss is not realized if Lido honours withdrawals |
| stETH at a 10% discount | −5.6% | Same; realized only if forced to sell before the queue clears |
| Hyperliquid fails or freezes withdrawals | −18.8% | Margin is lost and the 56% stETH long is unhedged until re-shorted elsewhere |
| ETH +33% intraday, before the buffer can top up margin | about 0% | The short is liquidated; stETH gains offset the lost margin, but the position becomes a naked long |
| Funding at −50% annualized for 3 days before rule 2 fires | −0.2% | Rule 2 closes both legs |

- **Venue concentration** is the main risk. Ethena spreads its shorts across several venues for this reason; the 50/50 split costs about 1.3 points a year and halves this exposure.
- **Funding regime:** returns depend on funding staying positive. Hyperliquid funding averaged only 3.6–4.2% a year in 2026Q1–Q2, close to Aave.
- **stETH liquidity:** the depeg rule relies on the Lido withdrawal queue. It took 2 days at the median over two years, but 11 days on high-discount days and 10.6 days on 15 December 2026 (section 10). The buffer is sized for that wait.
- **Smart contract risk:** Lido and, while flat, Aave.

## 9. Costs and yield assumptions

| Assumption | Ann. return | Change |
| --- | --- | --- |
| As modeled: 10bps per leg, buffer earns nothing | 5.80% | |
| Fees 5bps per leg | 6.61% | +0.81 |
| Fees 20bps per leg | 3.56% | −2.24 |
| Buffer kept in Aave while in position | 6.97% | +1.17 |

- **Fees are the biggest controllable cost.** The strategy only beats Aave if execution costs stay near 10bps per leg.
- **Not modeled:** gas, withdrawal fees, and transfers between Hyperliquid and Ethereum. These lower the real return further.
- **Possible upside:** keeping the buffer in Aave would add about 1.2 points a year, at the cost of a withdrawal step before each margin top-up.

## 10. Scaling to $10M

The backtest above assumes $1M and a flat 10bps per leg. This section measures what each leg actually costs at $1M, $10M, $20M and $50M of capital, what stops the trade growing, and whether the depeg rule still works when the Lido queue is slow. Scripts and raw measurements are in [`liquidity/`](liquidity/).

**Cost per leg, measured live** (one side, bps of the leg's notional; median of 5 snapshots, 15 December 2026, 22:34–23:16 UTC). At 3x with a 25% buffer, $10M of capital is a $5.6M stETH long and a $5.6M ETH short.

| Capital   |   stETH notional ($M) |   Short as % of HL open interest |   Perp open: impact + 4.5 fee |   Perp close: impact + 4.5 fee |   stETH in: DEX buy vs 1:1 mint |   stETH out: DEX sell (aggregator) |   stETH out: Curve pool only |
|:-------------------------------------------------------|----------------------:|---------------------------------:|------------------------------:|-------------------------------:|--------------------------------:|-----------------------------------:|-----------------------------:|
| $1M capital                                            |                   0.6 |                             0.05 |                           6.5 |                            5.2 |                           -11.2 |                               13.7 |                         14.1 |
| $10M capital                                           |                   5.6 |                             0.52 |                           9.9 |                            7.9 |                            -9.5 |                               16.5 |                         22.4 |
| $20M capital                                           |                  11.2 |                             1.03 |                          16.8 |                           10.5 |                            -8.8 |                               19   |                         52.3 |
| $50M capital                                           |                  28.1 |                             2.58 |                          28.4 |                           24.3 |                            -7.6 |                               88.7 | 4446 (pool drained) |

Where each number comes from:

- **Perp, open and close:** a market order walked through Hyperliquid's live ETH order book (`l2Book`), plus the 4.5bps base taker fee. Open interest and 24h volume from `metaAndAssetCtxs`.
- **stETH in:** KyberSwap's aggregated ETH → stETH quote compared with Lido's 1:1 mint. Negative means the DEX gives more stETH than minting, because stETH trades below par.
- **stETH out:** KyberSwap's aggregated stETH → ETH quote, and the main Curve stETH/ETH pool alone (`get_dy` read on-chain), both against par. A 1-stETH sale already costs about 13bps, which is the market discount plus fees; everything above that is size.
- **Lido queue:** queue size and buffered ETH read from the WithdrawalQueue and stETH contracts; the expected wait from Lido's own withdrawal-time API; two years of daily queue history rebuilt from archive-node reads of the queue's last requested and last finalized request ids (`liquidity/lido_queue_history.py`).

**What stops it growing is the stETH exit, not open interest.** At $10M the short is 0.5% of Hyperliquid's $1.09B ETH open interest and costs 8–10bps a side. Hyperliquid's margin tier only drops from 25x to 15x above $100M of notional, far beyond this size. The stETH sale is the constraint. The main Curve pool holds about 11,200 ETH against 25,900 stETH, so it is already skewed towards sellers: buying stETH is cheaper than minting it, and selling it costs a discount before size is even counted. Aggregated DEX liquidity takes a $5.6M sale for about 16bps, $11M for 19bps, and $28M for 89bps; on Curve alone $28M would drain the pool. The practical limit is about $20M of capital: above it, a sale on the worst stress day costs well over 1% even across all routes (138bps at $20M on 21 April 2026), and on Curve alone it can drain the pool.

**Normal days vs stress days.** KyberSwap and order books only quote the present, but every pool on KyberSwap's stETH route is on-chain, so its past state can be read from an archive node. At one block a day for two years (same blocks as the queue history), I quoted each pool and split the sale across them the way an aggregator does, in $470k slices, each to the pool paying most for it (`liquidity/aggregator_history.py`). The pools: Curve stETH/ETH and stETH-ng; wstETH on Fluid, Uniswap v3 and Balancer (which held 3,000–9,000 wstETH until its November 2025 exploit); and stETH → weETH through ether.fi's deposit contract, within its cap, then weETH on Fluid and Uniswap v3. Fluid is quoted with a simulated real swap, because its estimate mode ignores the pool's withdrawal limit. Checked against KyberSwap, the rebuild was within 0.3bps at $1M and 2–6bps higher at $10–20M (on 15 December: 18 vs 16.5bps at $10M, 25 vs 19bps at $20M), so it slightly overstates costs. Costs are in bps against par. Sizes are capital: the stETH sold is 56% of it ($5.6M at $10M, $11.25M at $20M). "Small sale" is the first $140k, which is close to the market discount alone.

| Day                                            |   Small sale (≈ discount) |   $10M: all DEX routes |   $10M: Curve only |   $20M: all DEX routes | $20M: Curve only   |
|:-----------------------------------------------|--------------------------:|-----------------------:|-------------------:|-----------------------:|:-------------------|
| Median day, two years                          |                         4 |                      4 |                  5 |                      5 | 7                  |
| Days the Lido queue took over 10 days (median) |                        22 |                     23 |                 25 |                     24 | 29                 |
| Widest 10% of discount days (median)           |                        22 |                     24 |                 26 |                     25 | 31                 |
| 15 Dec 2026 (live measurement day)             |                        14 |                     18 |                 23 |                     25 | 54                 |
| 6 Dec 2026                                     |                        40 |                     52 |                 92 |                     83 | drained            |
| 21 Apr 2026 (worst day)                        |                        70 |                    104 |                116 |                    138 | 325                |

- **15 December was not a calm day.** Selling $10M cost more than on about 90% of days in the last two years, so the live costs above are closer to a bad day than a typical one. On a median day, $10M sells for about 4bps across all routes.
- **On stress days the cost is mostly the discount, not size.** When the queue took over 10 days, selling $10M across all routes cost 23bps, of which 22 was the discount. Size matters only when liquidity drains: on 21 April 2026 the Curve pool's ETH side fell to 5,900 ETH and selling $10M cost 104bps, $20M 138bps.
- **Routing helps with size, not with the discount.** On 21 April, splitting across all routes cut the cost of $20M from 325bps on Curve alone to 138bps; on 6 December it turned a sale that would drain the Curve pool into one costing 83bps. The discount itself, 22bps on a typical stress day and 70bps on the worst, is paid on every route.
- **3–7 December 2026 was a small version of this.** Over those days the Curve pool's ETH fell from 17,900 to 6,900, the discount reached 0.44%, just under the 0.5% no-entry line, and selling $20M would have cost 83bps across all routes. The position entered on 2 December was held through it; no rule fired.
- **The exits fail together.** The Curve pool's stETH share is 0.77 correlated with the Lido queue wait. When selling on DEXs is most expensive, the queue is slowest. That is why rule 3 exits through the queue, and why the buffer has to carry the short through the wait.

**Re-running the backtest with measured costs.** Each exit now pays the stETH sale cost rebuilt for that exact day; the perp and the stETH purchase use the live 15 December costs, as they have no history. Two corrections against the previous version of this section, both of which raise the measured-cost returns: the DEX cost is measured against par and already contains the market discount, which the backtest also takes by marking stETH at the discount, so earlier runs counted the discount twice on every exit; and the stETH purchase is now charged against the market price instead of zero: about 3bps at $10M. (The cost table's −9.5bps is against 1:1 par; stETH traded about 12bps below par that evening, so buying on a DEX was 9.5bps better than minting but about 3bps worse than the market price.)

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

**Did the exits land on stress days? No.** At $10M, with each exit paying that day's rebuilt cost:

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

The 11 exits cost 2.7–9.6bps against par, against 4.4bps on a median day; none fell in the costliest 20% of days. Rules 1 and 2 react to funding and carry, and in this sample those did not turn at the same time as a stETH stress. The closest call was April 2026: rule 2 exited on 16 April at 2.7bps; three days later the same sale cost 66bps, and on 21 April 104bps. So the honest answer at $10M has two parts:

- **On the sample as it happened: 6.20% a year**, the same as with the 15 December costs, because the exits were on ordinary days.
- **If the exits had coincided with stress:** 5.71% if every exit paid the typical stress-day cost (23bps), and 3.28% if every exit paid the worst day's cost (104bps). A funding-driven exit that lands on a depeg day costs about 1% of the stETH leg; rule 3, which waits for the queue instead of selling, is what keeps a depeg exit from paying it.

**Why $1M shows 6.54% instead of 5.80%.** Sections 5–9 assume a flat 10bps per leg on every trade. Measured at $1M, the perp costs 5–7bps a side and stETH costs about 1bp to buy or sell beyond the market discount, so 10bps per leg overstates costs at that size. 5.80% stays the conservative, comparable number in the rest of the report.

At $10M the return is about the same as at $1M with flat costs. It falls at $20M (5.75%), and at $50M selling stETH on DEXs halves it (2.87%). Exiting everything through the Lido queue does not help at $10–20M: the wait and the ETH sale cost more than a DEX sale on an ordinary day. It only helps at $50M (4.00%), where DEX sales are expensive every day.

**Does a $5.6M short push funding down?** Not measurably. Hyperliquid's funding comes from the gap between the perp's impact price, measured on a small fixed order size, and the spot oracle. A resting short changes that gap only by adding to the shorts already arbitraging it; the market impact of opening it, 5–6bps, lasts minutes. As a rough upper bound, if funding fell in proportion to our share of open interest (0.5%), the cost would be about 0.04 points a year on 8.5% funding. That is an estimate, not a measurement. At $50M (2.6% of open interest) it is still small, and the stETH exit binds long before it.

**The Lido queue in December 2026, and whether rule 3 still holds.** Rule 3 sends stETH to the Lido queue when the discount passes 1%, and keeps the short open until the ETH arrives. The report assumed about 5 days.

- **On 15 December 2026:** 319,000 stETH were waiting to be withdrawn and Lido holds 734 ETH in its buffer. Lido's API estimates finalization on 26 December, **about 10.6 days**, and quotes the same wait whether the request is 100 or 50,000 stETH. The queue is larger than on 98% of days in the last two years.
- **Over two years:** the median wait was 2 days. It was longer than 5 days on 22% of days and longer than 10 days on 8%. The longest was 16 days, in August–September 2025; April 2026 reached 15 days with 614,000 stETH queued.
- **The wait is longest when the rule needs it.** Across days, the stETH discount and the queue wait are 0.57 correlated. On the 10% of days with the widest discount, the median wait was 11 days, against 2 days on other days. A depeg and a slow queue have the same cause: many holders leaving at once.

So the 5-day assumption is wrong in exactly the case rule 3 is for. **The rule still holds at $10M, but only because of the 25% buffer.** While stETH sits in the queue it cannot be sold to fund margin, so the buffer and the margin already posted are the only cash for the short. The largest ETH rise over any 16-day window in the sample was 53%. On a $5.6M short that is a loss of about $3.0M, against $4.4M of margin plus buffer at 25% (about $3.4M at 15%, too close given maintenance margin and intraday spikes). Replaying rule 3 on the six slowest-queue and widest-discount entry days in the sample (`liquidity/depeg_replay.csv`), the short was covered every time, with the worst loss during the wait at $575k. Funding during those waits was about zero or positive, but the stETH in the queue earns no staking yield.

**Changes this leads to:**

1. **Size against the stETH exit, not against open interest.** Cap capital at about $20M.
2. **Size the buffer against the queue, not the price move.** The buffer must cover the largest ETH rise over the longest plausible queue wait (16 days in this sample), because during that wait stETH cannot be sold.
3. **Route exits by situation** (an operating guideline, not a backtest rule; the rule-1 comparison is tested as a scenario in the re-run table above). Enter through DEXs, which are cheaper than minting. In a depeg (rule 3), exit through the Lido queue and do not sell into the discount. In an ordinary exit (rules 1 and 2), sell on DEXs when the cost is near a normal day's; when it is not and the exit is not urgent (rule 1), compare the DEX cost with the queue wait plus selling the ETH, and take the cheaper. Rule 2 exits sell at once, because negative funding makes waiting expensive.
4. **Treat the queue as a signal (now part of rule 3).** A queue above 300,000 stETH, as on 9–15 December 2026, means a depeg exit would wait about 10 days, so new entries and additions pause until it falls. In the backtest the limit never blocked an entry: in April–May 2026, when the queue was long, carry was already below the re-entry hurdle. It is a guard for the next stress, not a source of return.

**How I came to know this.** I started from the same view the AI tools give: the risk at size is open interest, so stay small against it. The backtest could not test that, because it assumed a cost per leg and a 5-day queue. So I measured the inputs instead of assuming them, and two things came out that the open-interest view misses. First, the perp leg is the easy one; the stETH exit is the limit, because the Curve pool is already 70% stETH and the cost of selling grows fast with size. Second, the Lido queue, the fallback when DEX liquidity is gone, gets longest exactly when the discount widens, because both have the same cause. Neither shows up in prices or funding data. A third finding came from re-running the backtest on the rebuilt daily costs. I expected the funding-driven exits to land on the days when stETH liquidity was worst. They did not: in this sample the two kinds of stress came on different days, and every exit was cheap. But if they coincide, $10M returns 3.28%, below Aave, so that coincidence is the risk to watch. They came from the live Hyperliquid order book, on-chain DEX quotes, Lido's contracts and withdrawal-time API, and two years of daily archive-node reads of the queue and of every pool on the stETH exit route.

Caveats: the perp costs are 5 snapshots on one evening (15 December 2026, 22:34–23:16 UTC). Hyperliquid's order-book history is only in a paid AWS archive, so stress-day perp costs are not measured; the perp is not the binding leg. The DEX history is one block a day and misses intraday spikes; pools outside the list above (smaller Curve pools, Uniswap v4) are left out, which makes the DEX costs slightly too high. The queue wait is reconstructed from one block a day, so it is accurate to about a day.

## 11. Limitations

- The sample is 24 months, a single market cycle. The out-of-sample half is only 12 months.
- The venue comparison stops on 2026-11-30, when the Binance funding archive ends. The chosen strategy and today's signal use data to 2026-12-14.
- Fees in sections 5–9 are a flat 10bps per leg. Section 10 re-runs the backtest with costs measured live on one evening; the stETH exit also has a two-year daily history rebuilt from on-chain pools, the perp does not.
- Liquidations are modeled as losing the full margin, at the day's high; exchange penalty and auto-deleveraging rules are not modeled.

## 12. Final parameters

Short on Hyperliquid · 3x leverage · 25% buffer · rebalance at ±15% · exit rules 1–3 (rule 3 includes the 300,000 stETH queue limit) and re-entry rule 4 · 10bps per leg in sections 5–9, measured costs in section 10 · capital capped at about $20M. These are the defaults in [`config.py`](config.py).
