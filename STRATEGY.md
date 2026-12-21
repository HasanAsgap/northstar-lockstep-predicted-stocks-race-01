# Northstar Lockstep — strategy and backtest

## Objective

Paid places require annualized MPPM(gamma=10) > 0 over the race's daily
splits, ranked highest first, top 25 paid. With a small field the binding
constraint is finishing with equity above the start (MPPM > 0), not maximizing
expected return. A symmetric directional bet finishes positive only ~50% of
the time. An asymmetric stop-win changes that: take a small position, flatten
the moment equity is a little above the start, and only give up after a much
larger adverse move. For a driftless random walk, P(hit +a before -b) is
about b/(a+b), so a small lock target against a wider stop finishes positive
far more often, at the cost of a smaller win and a larger rare loss. Gamma=10
punishes variance across splits, which is exactly why exposure stays small.

## Rules implemented in bot.py

- One long SPY position, 20% of starting paper equity, split into 6 market
  tranches during the regular NYSE session (2026-12-22).
- Flatten all (split exit) when equity >= start + 0.03% (lock), or after a
  trailing lock (+0.015% seen, back to +0.005%), or equity <= start - 0.20%
  (stop), or 20:50 UTC time stop before the close.
- After flattening, $10 micro round trips until stock fills >= 14
  (gate is >= 10), risking well under $1 in total.
- Every race order tagged `mf1.<commit8>.<n>`; the only untagged accepted
  order is the `mf1:<nonce>` BTC-USD bind limit at $1, which never fills.

## Backtest (conservative, daily bars)

Data: 260 daily candles each for SPY, QQQ, AAPL (2025-12-08 to 2026-12-18,
Finnhub public data), 254 usable race simulations per symbol. Entry at the
open, exit at take-profit / stop / close using the day's high/low. If both
take-profit and stop are touched the same day, the stop is assumed to hit
first — very conservative, because intraday the small lock target is usually
touched long before a 7x larger adverse move. Round-trip cost 3bp of
notional. Race MPPM computed with one traded split plus one zero split
(the window covers one full NYSE session), gamma=10, 252/year.

| Variant | P(MPPM>0) | Median MPPM | p10 MPPM |
| --- | ---: | ---: | ---: |
| SPY long 10%, no TP/SL | 0.500 | +0.001 | -0.106 |
| SPY 20%, TP +0.02%eq / SL -0.20%eq | 0.748 | +0.018 | -0.261 |
| SPY 20%, TP +0.03%eq / SL -0.15%eq | 0.650 | +0.030 | -0.197 |
| SPY 15%, TP +0.04%eq / SL -0.20%eq | 0.657 | +0.045 | -0.171 |
| QQQ 15%, TP +0.04%eq / SL -0.20%eq | 0.697 | +0.045 | -0.259 |
| AAPL 10%, TP +0.05%eq / SL -0.25%eq | 0.705 | +0.059 | -0.164 |

SPY was chosen over QQQ/AAPL for the tightest spread and lowest gap risk;
the shipped parameters (20%, +0.03% / -0.20%) sit between the first two SPY
rows. Honest limits: daily bars cannot resolve intraday path order, the
both-hit rule biases P(MPPM>0) down, and one session is one draw — this is a
probability tilt, not an edge guarantee. Expected return is slightly
negative (insurance premium for a high P(MPPM>0)); that trade is deliberate
under a >0 paid gate with 25 paid places and a $0 entry fee.
