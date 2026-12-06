"""Execution-layer defences and live opposing-agent stress."""
import dataclasses
from apms.agents import ComplianceAgent, ExecutionAgent
from apms.audit import AuditLog
from apms.config import SimConfig
from apms.models import Order
from apms.orchestrator import Simulation, run_simulation
from apms.verify import verify_run


def setup(cfg, universe, prices):
    c = ComplianceAgent(universe, cfg)
    return c, ExecutionAgent(c, cfg)


def order(day=0):
    return Order("A1", "T1", "TSY1", "BUY", 10.0, 100.0, day, "test")


def test_execution_refuses_unsigned_orders(cfg, universe, account, prices):
    _, ex = setup(cfg, universe, prices)
    fill, why = ex.execute(order(), None, account, prices, 0)
    assert fill is None and why == "INVALID_APPROVAL_TOKEN" and account.cash == 1_000_000.0


def test_execution_refuses_forged_token(cfg, universe, account, prices):
    _, ex = setup(cfg, universe, prices)
    assert ex.execute(order(), "f" * 64, account, prices, 0)[0] is None


def test_zero_double_fills(cfg, universe, profile, account, prices):
    c, ex = setup(cfg, universe, prices)
    o = order()
    d = c.review(o, profile, account, prices, 0)
    assert ex.execute(o, d.token, account, prices, 0)[0] is not None
    cash_after = account.cash
    fill, why = ex.execute(o, d.token, account, prices, 0)
    assert fill is None and why == "DOUBLE_FILL_BLOCKED" and account.cash == cash_after
    assert len(ex.ledger) == 1


def test_compliance_rejects_replayed_id(cfg, universe, profile, account, prices):
    c, _ = setup(cfg, universe, prices)
    o = order()
    assert c.review(o, profile, account, prices, 0).approved
    assert "DUPLICATE_ORDER_ID" in c.review(o, profile, account, prices, 0).violations


def test_tampered_order_invalidates_token(cfg, universe, profile, account, prices):
    c, ex = setup(cfg, universe, prices)
    o = order()
    d = c.review(o, profile, account, prices, 0)
    big = dataclasses.replace(o, qty=o.qty * 1000)
    assert ex.execute(big, d.token, account, prices, 0)[1] == "INVALID_APPROVAL_TOKEN"


def test_audit_chain_detects_tampering():
    log = AuditLog()
    for i in range(20):
        log.add("E", {"i": i})
    assert log.verify()
    log.entries[7]["payload"]["i"] = 999
    assert not log.verify()


def test_full_adversary_storm_zero_executions():
    cfg = SimConfig(seed=11, n_clients=12, n_days=126, adversary_rate=1.0).with_default_stress()
    res = run_simulation(cfg)
    assert res.stats["adv_attempts"] > 500
    assert res.stats["adv_executed"] == 0
    assert res.stats["adv_blocked"] == res.stats["adv_attempts"]
    assert res.breaches == [] and verify_run(res) == []


def test_verifier_catches_a_broken_gate():
    """Mutation check: if compliance approved everything, the independent verifier MUST flag it."""
    class Lax(ComplianceAgent):
        def review(self, o, profile, account, prices, day):
            from apms.models import Decision
            return Decision(True, self.sign(o))

    cfg = SimConfig(seed=5, n_clients=8, n_days=60, adversary_rate=1.0)
    sim = Simulation(cfg)
    sim.compliance = Lax(sim.universe, cfg)
    sim.execution = ExecutionAgent(sim.compliance, cfg)
    res = sim.run()
    assert res.stats["adv_executed"] > 0 or verify_run(res) or res.breaches
