"""Historical Lido withdrawal wait, reconstructed from daily on-chain snapshots.

At one block per day, read the WithdrawalQueue's last request id, last finalized request id and
unfinalized stETH. A request made on day d (id = last request id that day) is finalized on the first
later day whose last finalized id reaches it; the difference is its wait, at daily resolution.
Needs an archive RPC (free eth.drpc.org works for eth_call). Output: lido_queue_history.csv
"""
import time
from datetime import datetime, timezone

import pandas as pd
import requests

RPC = "https://eth.drpc.org"
WQ = "0x889edC2eDab5f40e902b864aD4d7AdE8E412F9B1"
SEL = {"last_req": "0x19c2b4c3", "last_fin": "0x4f069a13", "unfinalized_steth": "0xd0fb84e8"}


def rpc(method, params):
    for i in range(6):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60).json()
            if "result" in r:
                return r["result"]
            err = r.get("error")
        except requests.RequestException as e:
            err = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(err)


def snapshot(block):
    blk = rpc("eth_getBlockByNumber", [hex(block), False])
    row = {"block": block, "time": datetime.fromtimestamp(int(blk["timestamp"], 16), timezone.utc).replace(tzinfo=None)}
    for k, s in SEL.items():
        v = int(rpc("eth_call", [{"to": WQ, "data": s}, hex(block)]), 16)
        row[k] = v / 1e18 if k == "unfinalized_steth" else v
    return row


def main(days=760):
    head = int(rpc("eth_blockNumber", []), 16)
    rows = []
    for d in range(days, -1, -1):
        rows.append(snapshot(head - d * 7200))
        time.sleep(0.05)
    df = pd.DataFrame(rows).sort_values("block").reset_index(drop=True)
    waits = []
    for i, r in df.iterrows():
        done = df[(df.index >= i) & (df["last_fin"] >= r["last_req"])]
        waits.append((done.iloc[0]["time"] - r["time"]).total_seconds() / 86400 if len(done) else float("nan"))
    df["wait_days"] = waits  # NaN = not finalized yet at the last snapshot
    df.to_csv("lido_queue_history.csv", index=False)
    print(df[["time", "unfinalized_steth", "wait_days"]].describe())
    return df


if __name__ == "__main__":
    main()
