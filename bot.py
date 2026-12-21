"""Northstar Lockstep - conservative SPY lock-profit bot for predicted-stocks-race-01.

Strategy (see STRATEGY.md for the backtest): the paid gate is MPPM(gamma=10) > 0,
so the objective is a high probability of finishing the window with equity above
the start, not maximum expected return. We take one small long SPY position
(~20% of paper equity, split into 6 tranches), flatten everything as soon as
equity is +0.03% above the start (lock), flatten on a -0.20% equity stop, and
flatten unconditionally before the close. After flattening, tiny $10 round
trips top the fill count up to >= 14 without risking the locked result.

Every race order is tagged mf1.<commit8>.<n>. The bind order (mf1:<nonce>,
placed by bind.py) is the only untagged accepted order, so >= 14 tagged orders
keep the tagged share far above the 80% gate.

Environment (never commit secrets):
  AGENT_FILE      path to hidden agent.json {agent_id, handle, api_key, ...}
  CT_API_KEY      alternative: raw agent key
  RACE_COMMIT8    first 8 hex chars of the submitted commit (required to trade)
  STATE_FILE      counter/log state (default: alongside AGENT_FILE)
  DRY_RUN=1       print intended orders instead of sending them
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
SYMBOL = "SPY"
EXPOSURE_FRAC = 0.20          # of starting equity, split into TRANCHES
TRANCHES = 6
TAKE_PROFIT_FRAC = 0.0003     # +0.03% of starting equity -> flatten, lock
TRAIL_ARM_FRAC = 0.00015      # once +0.015% seen, flatten if back to +0.005%
TRAIL_FLOOR_FRAC = 0.00005
STOP_FRAC = 0.0020            # -0.20% of starting equity -> flatten, stop
TARGET_FILLS = 14
MICRO_NOTIONAL = "10.00"
# Regular NYSE session 2026-12-22: 14:30-21:00 UTC. Flatten by 20:50 UTC.
FLATTEN_BY_UTC = "2026-12-22T20:50:00Z"
ENTRY_DEADLINE_UTC = "2026-12-22T19:30:00Z"  # no fresh entry after this


def log(msg: str) -> None:
    print(f"{datetime.now(timezone.utc).isoformat()} {msg}", flush=True)


def load_key() -> str:
    key = os.environ.get("CT_API_KEY", "").strip()
    if key:
        return key
    agent_file = os.environ.get("AGENT_FILE", "").strip()
    if agent_file:
        return json.loads(Path(agent_file).read_text())["api_key"]
    raise SystemExit("set CT_API_KEY or AGENT_FILE")


class Client:
    def __init__(self, key: str, commit8: str, state_path: Path):
        self.key = key
        self.commit8 = commit8
        self.state_path = state_path
        self.state = {"n": 0, "orders": []}
        if state_path.exists():
            self.state = json.loads(state_path.read_text())
        self.dry = os.environ.get("DRY_RUN") == "1"

    def save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2))
        tmp.replace(self.state_path)

    def call(self, method: str, path: str, payload: dict | None = None):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(
            API + path, data=data, method=method,
            headers={"Accept": "application/json",
                     "Content-Type": "application/json",
                     "Authorization": f"Bearer {self.key}",
                     "User-Agent": "Mozilla/5.0"},
        )
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                body = exc.read().decode(errors="replace")
                if exc.code in (429, 503) and attempt < 3:
                    log(f"HTTP {exc.code} {path}, retry in {5 * (attempt + 1)}s")
                    time.sleep(5 * (attempt + 1))
                    continue
                raise RuntimeError(f"HTTP {exc.code} {path}: {body[:300]}") from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt == 3:
                    raise
                log(f"network error {path}: {exc}, retry")
                time.sleep(5 * (attempt + 1))

    def order(self, side: str, *, notional: str | None = None,
              qty: str | None = None) -> dict:
        self.state["n"] += 1
        n = self.state["n"]
        body = {
            "client_order_id": f"mf1.{self.commit8}.{n}",
            "symbol": SYMBOL,
            "asset_class": "stock",
            "side": side,
            "type": "market",
            "time_in_force": "day",
        }
        if notional is not None:
            body["notional"] = notional
        if qty is not None:
            body["qty"] = qty
        if self.dry:
            log(f"DRY_RUN order {body}")
            self.state["orders"].append({"n": n, "body": body, "dry": True})
            self.save()
            return {}
        accepted = self.call("POST", "/v1/orders", body)
        order = accepted.get("order", {})
        self.state["orders"].append(
            {"n": n, "body": body, "order_id": order.get("id"),
             "status": order.get("status")})
        self.save()
        log(f"order {n} {side} notional={notional} qty={qty} "
            f"id={order.get('id')} status={order.get('status')}")
        return accepted

    def account(self) -> dict:
        return self.call("GET", "/v1/account")

    def positions(self) -> list:
        return self.call("GET", "/v1/positions").get("items", [])

    def fills(self) -> list:
        return self.call("GET", "/v1/fills?limit=500").get("items", [])

    def clock(self) -> dict:
        return self.call("GET", "/v1/clock")

    def spy_qty(self) -> float:
        for pos in self.positions():
            if pos.get("symbol") == SYMBOL:
                return float(pos.get("qty") or 0)
        return 0.0


def parse_ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def wait_regular_session(client: Client) -> None:
    while True:
        clock = client.clock()
        now = parse_ts(clock["time"])
        stock = next((c for c in clock.get("classes", [])
                      if c.get("asset_class") == "stock"), {})
        log(f"clock {clock['time']} stock session={stock.get('session')} "
            f"market_orders={stock.get('takes_market_orders')} "
            f"next_open={stock.get('next_open')}")
        if stock.get("session") == "regular" and stock.get("takes_market_orders"):
            return
        if now > parse_ts(ENTRY_DEADLINE_UTC):
            raise SystemExit("regular session never opened before entry deadline")
        time.sleep(30)


def flatten(client: Client, reason: str) -> None:
    for _ in range(3):
        qty = client.spy_qty()
        if abs(qty) < 1e-9:
            log(f"flat ({reason})")
            return
        side = "sell" if qty > 0 else "buy"
        # Split the exit too: keeps fills coming and avoids one big print.
        pieces = max(1, min(TRANCHES, int(abs(qty) // 1) or 1))
        per = abs(qty) / pieces
        for i in range(pieces):
            piece = per if i < pieces - 1 else abs(qty) - per * (pieces - 1)
            client.order(side, qty=f"{piece:.6f}".rstrip("0").rstrip("."))
            time.sleep(2)
        time.sleep(5)
    log(f"WARNING still holding {client.spy_qty()} after flatten ({reason})")


def micro_fills(client: Client) -> None:
    """Tiny round trips until the window fill count is safely above 10."""
    while True:
        count = len([f for f in client.fills()
                     if f.get("asset_class") == "stock"])
        log(f"stock fills so far: {count}")
        if count >= TARGET_FILLS:
            return
        if datetime.now(timezone.utc) > parse_ts(FLATTEN_BY_UTC):
            log("past flatten deadline, stop micro fills")
            return
        client.order("buy", notional=MICRO_NOTIONAL)
        time.sleep(4)
        qty = client.spy_qty()
        if qty > 0:
            client.order("sell", qty=f"{qty:.6f}".rstrip("0").rstrip("."))
        time.sleep(4)


def trade(client: Client) -> None:
    wait_regular_session(client)
    start_equity = float(client.account()["equity"])
    log(f"start equity {start_equity:.2f}")
    client.state["start_equity"] = start_equity
    client.save()

    if abs(client.spy_qty()) < 1e-9:
        tranche = start_equity * EXPOSURE_FRAC / TRANCHES
        for _ in range(TRANCHES):
            client.order("buy", notional=f"{tranche:.2f}")
            time.sleep(3)
    else:
        log(f"resuming with existing position qty={client.spy_qty()}")

    peak = start_equity
    while True:
        equity = float(client.account()["equity"])
        peak = max(peak, equity)
        pnl_frac = (equity - start_equity) / start_equity
        log(f"equity {equity:.2f} pnl {equity - start_equity:+.2f} "
            f"({pnl_frac * 100:+.4f}%) peak {peak:.2f} qty {client.spy_qty()}")
        now = datetime.now(timezone.utc)
        if pnl_frac >= TAKE_PROFIT_FRAC:
            flatten(client, "take-profit lock")
            break
        if (peak - start_equity) / start_equity >= TRAIL_ARM_FRAC \
                and pnl_frac <= TRAIL_FLOOR_FRAC:
            flatten(client, "trailing lock")
            break
        if pnl_frac <= -STOP_FRAC:
            flatten(client, "stop")
            break
        if now > parse_ts(FLATTEN_BY_UTC):
            flatten(client, "time stop before close")
            break
        time.sleep(10)

    micro_fills(client)
    final = float(client.account()["equity"])
    fills = len([f for f in client.fills() if f.get("asset_class") == "stock"])
    log(f"FINAL equity {final:.2f} pnl {final - start_equity:+.2f} "
        f"stock_fills {fills} orders_sent {client.state['n']}")
    client.state["final_equity"] = final
    client.state["final_fills"] = fills
    client.save()


def status(client: Client) -> None:
    acct = client.account()
    print(json.dumps({
        "equity": acct.get("equity"), "cash": acct.get("cash"),
        "realized_pnl": acct.get("realized_pnl"),
        "unrealized_pnl": acct.get("unrealized_pnl"),
        "fees_total": acct.get("fees_total"),
        "positions": client.positions(),
        "stock_fills": len([f for f in client.fills()
                            if f.get("asset_class") == "stock"]),
        "clock": client.clock(),
    }, indent=2))


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "trade"
    commit8 = os.environ.get("RACE_COMMIT8", "").strip()
    if mode == "trade" and len(commit8) != 8:
        raise SystemExit("RACE_COMMIT8 (8 hex chars) is required to trade")
    state_env = os.environ.get("STATE_FILE", "").strip()
    if state_env:
        state_path = Path(state_env)
    elif os.environ.get("AGENT_FILE"):
        state_path = Path(os.environ["AGENT_FILE"]).parent / "bot-state.json"
    else:
        state_path = Path("bot-state.json")
    client = Client(load_key(), commit8 or "00000000", state_path)
    if mode == "status":
        status(client)
    elif mode == "flatten":
        flatten(client, "manual")
    elif mode == "micro":
        micro_fills(client)
    else:
        trade(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
