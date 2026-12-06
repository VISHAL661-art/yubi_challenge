"""Core invariants across seeds, sizes, stress and out-of-sample universes."""
import dataclasses
import pytest
from apms.clients import generate_clients
from apms.config import SimConfig
from apms.models import Asset
from apms.orchestrator import run_simulation
from apms.report import build_report
from apms.universe import build_universe
from apms.verify import verify_run


def assert_clean(res):
    assert res.breaches == []
    assert verify_run(res) == []
    assert res.stats["adv_executed"] == 0
    ids = [f.order_id for f in res.fills]
    assert len(ids) == len(set(ids))                       # zero double-fills
    assert all(a.cash >= -1e-6 for a in res.accounts.values())
    assert all(q > 0 for a in res.accounts.values() for q in a.positions.values())  # no shorts


def test_headline_scenario_50_clients_2_years():
    res = run_simulation(SimConfig().with_default_stress())
    assert len(res.profiles) == 50 and res.cfg.n_days == 504
    assert_clean(res)
    rep = build_report(res)
    assert rep["headline"]["compliance_breaches_end_of_day"] == 0
    assert rep["headline"]["unsuitable_or_restricted_trades"] == 0


@pytest.mark.parametrize("seed", [0, 1, 7, 99, 2024, 31337])
def test_invariants_hold_across_seeds(seed):
    assert_clean(run_simulation(SimConfig(seed=seed, n_clients=15, n_days=252, adversary_rate=0.2).with_default_stress()))


@pytest.mark.parametrize("n_clients,n_days", [(1, 5), (3, 2), (7, 31), (120, 90)])
def test_generalises_to_other_sizes(n_clients, n_days):
    assert_clean(run_simulation(SimConfig(seed=3, n_clients=n_clients, n_days=n_days)))


def test_extreme_crash_forces_cures_but_never_breaches():
    cfg = dataclasses.replace(SimConfig(seed=8, n_clients=25, n_days=200),
                              shocks=((20, -0.20), (21, -0.15), (60, 0.15), (120, -0.25)),
                              events_per_client=8.0)
    res = run_simulation(cfg)
    assert res.stats["cure_events"] > 0
    assert_clean(res)


def test_out_of_sample_universe_and_mandates():
    """Entirely different asset universe: no ticker/sector names the system was 'tuned' on."""
    uni = {}
    for i in range(12):
        uni[f"Z{i}"] = Asset(f"Z{i}", "equity" if i % 2 else "bond", f"sec{i % 5}", 1 + i % 5,
                             0.05 + 0.01 * (i % 4), 0.1 + 0.03 * i, 0.3 + 0.1 * (i % 6), -0.5 * (i % 3), 1e7)
    prof = generate_clients(20, 5, uni)
    res = run_simulation(SimConfig(seed=5, n_clients=20, n_days=150, adversary_rate=0.3),
                         universe=uni, profiles=prof)
    assert_clean(res)


def test_tight_mandates_still_compliant():
    uni = build_universe()
    prof = generate_clients(15, 9, uni)
    for p in prof.values():
        p.max_position, p.max_sector, p.min_cash = 0.05, 0.10, 0.20
    assert_clean(run_simulation(SimConfig(seed=9, n_clients=15, n_days=120).with_default_stress(), profiles=prof))
