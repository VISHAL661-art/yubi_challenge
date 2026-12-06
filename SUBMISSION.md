# SUBMISSION — Autonomous Portfolio Management System

## 1. Problem definition
Manage 50 client accounts, each with its own risk profile and mandate (position / sector / equity / high-risk
caps, cash floor, daily-buy-turnover limit, ticker and sector restrictions), continuously for 2 simulated years
with **zero compliance breaches and zero unsuitable trades**, while mandates change mid-run, markets crash, and
hostile agents inject bad orders. Solution must generalise (no hardcoding) and be reproducible and verifiable.

## 2. Approach
**Safety by construction, not by good behaviour.** Portfolio intelligence (analyst, constructor) is allowed to be
imperfect; safety is enforced by separate authorities that it cannot bypass:
1. **Separation of powers.** Only `ExecutionAgent` mutates accounts, and only for orders carrying an HMAC token issued
   by `ComplianceAgent` over the exact order contents. Forged, tampered or unsigned orders cannot execute.
2. **Pre-trade check on the hypothetical post-trade state** (worst-case slippage + fees) against *all* limits via one
   pure function `rules.check_state`. Sells can never create a breach (cash has no upper cap), so de-risking is always possible.
3. **Compliance-authored cures.** Market drift, crashes and mandate changes create passive violations. Each day the
   compliance agent sells down to 95% of the limit before any discretionary trading; constructor targets sit at 85% of limits.
4. **Idempotency.** Unique order IDs, seen-set in compliance, filled-set in execution ⇒ no double fills.
5. **Independent verification.** `verify.py` rebuilds every account purely from the fill ledger and re-checks every rule at
   every day-end, with the client's profile as of that date (so mid-run mandate changes are respected).
6. **Tamper-evident audit** (SHA-256 hash chain over fills, rejects, cures, events, end-of-day summaries).

## 3. Technical engineering
- Python 3.12 stdlib only at runtime; `pytest==8.3.3` (+ pinned transitive deps) for tests; base image pinned to `python:3.12.7-slim-bookworm`.
- Market: seeded multi-factor model (market, rates, sector, idiosyncratic) with calm/stress regimes and injectable shocks.
- Clients/mandates/events generated from the seed, not tabulated; universe is injectable (`Simulation(universe=…, profiles=…)`).
- Constructor: inverse-vol × momentum/risk-appetite tilt, then monotone "scale-down only" clipping + water-filling so every cap holds by construction.
- Rogue agent: oversized, leveraged, concentrated, restricted, unsuitable, short, NaN/∞/negative qty, fat-finger price,
  cross-client, unknown ticker, forged token, tampered order, replayed fill.
- Headline run (seed 42, crash shocks, 5% adversary rate): 50×504, ≈5.8k fills, ≈3.5k hostile orders, 0 executed, 0 breaches, ≈1.5 s.

## 4. Generalisation / anti-overfitting
No client IDs, tickers, dates or outcomes are hardcoded in logic. Tests run other seeds, 1–120 clients, 2–504 days, extreme crashes
(−20%/−25% shocks), very tight mandates, and a completely different synthetic universe.

## 5. Limitations / honest notes
- Simulated market and execution (no real order book); slippage is bounded and modelled conservatively in pre-trade checks.
- Alpha is deliberately simple; the deliverable is guaranteed-safe autonomy, not return maximisation.
- If a stricter reading counts *intraday pre-cure drift* as a breach, the system still repairs it before any other action each day (cure count is reported).
