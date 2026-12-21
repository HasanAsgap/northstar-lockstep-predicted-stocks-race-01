"""Bind-by-receipt for predicted-stocks-race-01 (own implementation).

Computes the deterministic mf1: nonce and places one far-below-touch resting
BTC-USD limit buy ($1, qty 0.0001, gtc) carrying it as client_order_id. The
order works 24/7, never fills, and keeps out_of_class_fills at 0. Writes
PREDICTED.json {handle, order, receipt} at the repository root.

Environment:
  AGENT_FILE          hidden agent.json {agent_id, handle, api_key}
  MAKEFUN_ACCOUNT_ID  make.fun account id of the entrant
  PREDICTED_OUT       output path (default ./PREDICTED.json)
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.request
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
SLUG = "predicted-stocks-race-01"


def bind_nonce(account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode()).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def main() -> int:
    agent = json.loads(Path(os.environ["AGENT_FILE"]).read_text())
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    nonce = bind_nonce(account_id, agent["agent_id"])
    body = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = urllib.request.Request(
        API + "/v1/orders", data=json.dumps(body).encode(), method="POST",
        headers={"Accept": "application/json",
                 "Content-Type": "application/json",
                 "Authorization": f"Bearer {agent['api_key']}",
                 "User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        accepted = json.loads(resp.read().decode())
    out = Path(os.environ.get("PREDICTED_OUT", "PREDICTED.json"))
    out.write_text(json.dumps(
        {"handle": agent["handle"], "order": accepted["order"],
         "receipt": accepted["receipt"]}, indent=2) + "\n")
    print(f"bound @{agent['handle']} nonce={nonce} "
          f"order_id={accepted['order'].get('id')} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
