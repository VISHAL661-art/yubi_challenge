# yubi-challenge- — Autonomous Portfolio Management System (APMS)

Multi-agent system managing **50 client accounts over a simulated 2-year (504-day) horizon**
with **zero compliance breaches and zero unsuitable trades**, proven by an independent replay verifier.

## One-command run (< 3 min; actually ~2 s + tests)

```bash
make run          # == docker build -t yubi-apms . && docker run --rm yubi-apms
```

Without Docker: `pip install -r requirements.txt && make local` (runtime uses only the Python 3.12 stdlib).
Tests only: `make test`. Options: `python -m apms.cli run --seed 7 --clients 100 --days 756 --adversary-rate 0.2`.

## Architecture / execution flow

```
 MarketSimulator ─► MarketAnalyst ─► PortfolioConstructor ─► orders
 (seeded factors,    (momentum/vol     (inverse-vol + tilt,        │
  regimes, shocks)    signals)          targets @85% of limits)    ▼
 Mandate events ───► profiles        SuitabilityAgent  (gate 1: asset fit, restrictions)
 (restrictions,          │                  ▼
  re-profiling)          │           ComplianceAgent   (gate 2: veto + HMAC-signs approval;
 RiskMonitor (drawdown ──┘                  ▼            hypothetical post-trade state check)
  → defensive mode)                  ExecutionAgent    (gate 3: only mutator of accounts;
 RogueAgent (hostile orders) ─────►         ▼            token check, idempotency, cash/short guard)
                                     AuditLog (SHA-256 hash chain)
                                            ▼
                         verify.py: rebuild every account from fills ONLY,
                         re-check every rule at every day-end (independent of live state)
```

Per client per day: apply mandate events → **compliance cure** (mandatory de-risking sells if market drift
or a mandate change created a violation) → rebalance (monthly / drift / event / defensive toggle) →
optional rogue injection → end-of-day state check (a second cure pass is the safety net).

## Layout

```
src/apms/   config, models, universe, market, clients(+events), rules (pure), agents, adversary,
            orchestrator, verify, audit, report, cli
tests/      unit/edge (test_rules), adversarial (test_adversarial), invariants (test_invariants), determinism
```

## Invariants proven by tests (40 tests, ~6 s)

| Invariant | Test |
|---|---|
| 0 end-of-day compliance breaches (50×504, stress shocks, 6 seeds, 1–120 clients, tight mandates, unseen universe) | `test_invariants.py` |
| 0 unsuitable / restricted trades (replayed with profile-as-of-fill-date) | `verify.py`, `test_invariants.py` |
| 0 double-fills; replayed/forged/tampered orders never execute | `test_adversarial.py` |
| Ledger replay == live accounts (cash & positions parity) | `verify_run` |
| Audit log tamper-evident | `test_audit_chain_detects_tampering` |
| Verifier is not vacuous: a deliberately broken gate IS caught | `test_verifier_catches_a_broken_gate` |
| Same seed ⇒ identical audit head; different seed ⇒ different run | `test_determinism.py` |

Reports are written to `out/report.json` and `out/report.md`; the CLI exits non-zero on any invariant failure.
