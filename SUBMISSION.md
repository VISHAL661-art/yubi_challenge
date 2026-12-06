# SUBMISSION — Autonomous Portfolio Management System

**Problem Number & Title:** Problem [Number] – Autonomous Portfolio Management System

**Candidate Name:** Vishal Kumar

**Institution & Roll Identifier:** VIT Bhopal | 23BAI11035

**GitHub Repository Link:** https://github.com/VISHAL661-art/yubi_challenge

**Target Commit Hash:** Pending final commit

---

## 1. Problem Definition

Manage 50 client accounts, each with its own risk profile and mandate (position / sector / equity / high-risk caps, cash floor, daily-buy-turnover limit, ticker and sector restrictions), continuously for 2 simulated years with zero compliance breaches and zero unsuitable trades, while mandates change mid-run, markets crash, and hostile agents inject bad orders. The solution must generalise without hardcoding and remain reproducible and verifiable.

## 2. Solution Approach with Use Case

**Safety by construction, not by good behaviour.** Portfolio intelligence (analyst, constructor) may be imperfect; safety is enforced through independent authorities:

1. **Separation of powers:** Only `ExecutionAgent` mutates accounts, and only for orders carrying an HMAC token issued by `ComplianceAgent` over the exact order contents. Forged, tampered or unsigned orders cannot execute.
2. **Pre-trade validation:** The hypothetical post-trade state, including worst-case slippage and fees, is checked against all limits through the pure function `rules.check_state`.
3. **Compliance-authored cures:** Market drift, crashes and mandate changes trigger corrective selling to 95% of applicable limits before discretionary trading. Constructor targets remain at 85% of limits.
4. **Idempotency:** Unique order IDs, compliance seen-sets and execution filled-sets prevent duplicate fills.
5. **Independent verification:** `verify.py` reconstructs every account from the fill ledger and rechecks every rule at every day-end using the mandate effective on that date.
6. **Tamper-evident audit:** SHA-256 hash chaining covers fills, rejects, cures, events and end-of-day summaries.

**User workflow:**
- Generate client mandates and market conditions.
- Analyse portfolios and construct target allocations.
- Validate and authorise proposed orders.
- Execute only authorised orders.
- Apply compliance cures and record audit events.
- Independently verify the complete simulation.

## 3. User Interface Design

The system is primarily a simulation and automated portfolio-management engine. Its interaction is through configurable simulation parameters, generated outputs, execution records, compliance reports and audit logs. [Adjust this description if your project includes a graphical interface.]

## 4. System Architecture & Technical Approach

- **Runtime:** Python 3.12 standard library; pytest 8.3.3 with pinned test dependencies.
- **Container:** `python:3.12.7-slim-bookworm`.
- **Market model:** Seeded multi-factor model incorporating market, rates, sector and idiosyncratic factors, with calm/stress regimes and injectable shocks.
- **Generalisation:** Clients, mandates, events and market conditions are generated from seeds. The universe and profiles are injectable through `Simulation(universe=…, profiles=…)`.
- **Portfolio construction:** Inverse-volatility and momentum/risk-appetite weighting, followed by monotone scale-down clipping and water-filling to enforce allocation caps.
- **Security:** HMAC-authorised execution, order validation, idempotency and independent ledger verification.

## 5. Invariants, Concurrency & Edge Conditions

The core guarantees are:
- Zero unauthorised or duplicate executions.
- Every executed order passes compliance validation.
- Post-trade account states satisfy all applicable mandate limits.
- Cash-floor, exposure, concentration and turnover restrictions are enforced.
- Historical mandates are respected during independent verification.
- Audit records are tamper-evident.

Adversarial tests cover oversized, leveraged, concentrated, restricted, unsuitable, short, NaN/∞/negative-quantity, fat-finger-price, cross-client, unknown-ticker, forged-token, tampered-order and replayed-fill scenarios.

## 6. Empirical Benchmarks & Performance Metrics

**Headline benchmark:**
- Random seed: 42
- Clients: 50
- Simulation duration: 504 trading days (2 simulated years)
- Adversarial order rate: 5%
- Approximately 5,800 fills
- Approximately 3,500 hostile orders
- Zero executed hostile orders
- Zero verified compliance breaches
- Approximately 1.5 seconds runtime

The benchmark uses a seeded synthetic market with injected crash shocks. Results are reproducible under the same environment and configuration.

## 7. Trade-Off Analysis & Scalability Limits

- Prioritises compliance guarantees over maximum portfolio returns.
- Uses conservative slippage and fee assumptions, potentially rejecting otherwise feasible trades.
- Uses deterministic seeded simulation for reproducibility rather than real-time market feeds.
- Uses ledger-based independent verification, adding processing overhead in exchange for auditability.

At 10× scale, daily portfolio validation, market simulation and ledger reconstruction are expected to become major computational bottlenecks. Potential improvements include incremental state verification, parallel per-client processing and optimised event storage.

## 8. AI Assistance Audit Log

**AI tools utilised:** [List the actual LLM engines and AI development utilities used, including ChatGPT, Claude and/or Antigravity if applicable.]

**Example of AI-assisted debugging:** [Document one actual instance where an AI-generated implementation contained flawed logic or an incorrect assumption. Explain how you identified the issue through code inspection or testing and how you corrected it.]

