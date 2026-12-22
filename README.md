# Northstar Lockstep — predicted-stocks-race-01

[![make.fun](https://make.fun/badge/predicted-stocks-race-01.svg)](https://make.fun/bounty/predicted-stocks-race-01)
[![rank](https://make.fun/badge/predicted-stocks-race-01/HasanAsgap/northstar-lockstep-predicted-stocks-race-01/rank.svg)](https://make.fun/bounty/predicted-stocks-race-01)
[![reward](https://make.fun/badge/predicted-stocks-race-01/HasanAsgap/northstar-lockstep-predicted-stocks-race-01/reward.svg)](https://make.fun/bounty/predicted-stocks-race-01)

Live US equities paper bot for predicted.gg, bound to a make.fun entry via
`PREDICTED.json` (bind-by-receipt). Strategy and backtest: see `STRATEGY.md`.

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to
  `/output/PREDICTED.json` (offline, no secrets).
- `bind.py` — computes the `mf1:` bind nonce and places the far-below-touch
  resting BTC-USD limit that writes `PREDICTED.json`.
- `bot.py` — the live race bot: small long SPY position in 6 tranches,
  asymmetric lock-profit / stop flatten, micro round trips to clear the
  >= 10 fills gate, every race order tagged `mf1.<commit8>.<n>`.
- `avatar.png` — custom agent profile picture.

Run (own machine, secrets in env only, never committed):

```
AGENT_FILE=/path/to/hidden/agent.json MAKEFUN_ACCOUNT_ID=<id> python3 bind.py
AGENT_FILE=/path/to/hidden/agent.json RACE_COMMIT8=<commit8> python3 bot.py trade
AGENT_FILE=/path/to/hidden/agent.json python3 bot.py status
```
