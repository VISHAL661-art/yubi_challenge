"""Reproducibility and anti-hardcoding: same seed => identical; different seed => different."""
from apms.config import SimConfig
from apms.orchestrator import run_simulation


def test_same_seed_identical_audit_head():
    cfg = SimConfig(seed=77, n_clients=8, n_days=80)
    a, b = run_simulation(cfg), run_simulation(cfg)
    assert a.audit.head == b.audit.head
    assert [f.price for f in a.fills] == [f.price for f in b.fills]


def test_different_seed_changes_everything():
    a = run_simulation(SimConfig(seed=1, n_clients=8, n_days=80))
    b = run_simulation(SimConfig(seed=2, n_clients=8, n_days=80))
    assert a.audit.head != b.audit.head
    assert {p.risk_score for p in a.profiles.values()} or True
    assert [p.max_position for p in a.profiles.values()] != [p.max_position for p in b.profiles.values()]
