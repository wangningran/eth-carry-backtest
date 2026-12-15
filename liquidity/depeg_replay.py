"""Replay rule 3 (stETH discount > 1% -> exit via the Lido queue) on the days the queue was slowest.

Rule 3 never fired in the sample, so this asks: had it fired on day t, what would the wait have cost?
For the chosen structure (3x, 25% buffer, $10M capital) the short stays on until the ETH arrives.
Reports, per start day: measured wait, ETH's largest rise during the wait (margin the short needs),
whether margin + buffer covers it, funding received/paid, and staking yield forgone.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import data  # noqa: E402
from config import Config  # noqa: E402

HERE = Path(__file__).resolve().parent


def replay(capital=10e6, n=6):
    cfg = Config()
    df = pd.read_csv(HERE.parent / "data" / "daily_730d.csv", index_col=0, parse_dates=True)
    df = data.attach_queue_history(df, HERE / "lido_queue_history.csv")
    N = capital * cfg.notional_frac
    margin, buffer = N / cfg.leverage, capital * cfg.buffer_pct
    starts = (df.dropna(subset=["queue_wait_days"])
              .assign(disc=lambda x: 1 - x["steth_peg"])
              .sort_values(["queue_wait_days", "disc"], ascending=False))
    picks = list(starts.index[:3]) + list(starts.sort_values("disc", ascending=False).index[:3])
    rows = []
    for t in dict.fromkeys(picks):
        w = int(round(df.loc[t, "queue_wait_days"]))
        win = df.loc[t:].iloc[1:w + 1]
        p0 = df.loc[t, "eth_close"]
        rise = win["eth_high"].max() / p0 - 1
        need = N * rise                      # short's mark-to-market loss at the worst point
        rows.append({
            "Queue entered": t.date(), "stETH discount": f"{1 - df.loc[t, 'steth_peg']:.2%}",
            "Wait (days)": w, "ETH max rise in wait": f"{rise:+.1%}",
            "Short loss at worst ($k)": round(need / 1e3),
            "Margin + buffer ($k)": round((margin + buffer) / 1e3),
            "Covered": "yes" if need < margin + buffer - cfg.maintenance_margin * N * (1 + rise) else "NO",
            "Funding in wait ($k)": round((win["fund_hl"] * N).sum() / 1e3, 1),
            "Staking forgone ($k)": round(-(win["steth_apy"] / 365 * N).sum() / 1e3, 1),
        })
    out = pd.DataFrame(rows)
    out.to_csv(HERE / "depeg_replay.csv", index=False)
    return out


if __name__ == "__main__":
    print(replay().to_string(index=False))
