"""Unit + edge-case tests for the compliance rule engine and gates."""
import math
import pytest
from apms.agents import ComplianceAgent, ExecutionAgent
from apms.models import Account, Order
from apms.rules import check_state


def mk(i, t, side, qty, px=100.0, cid="T1", day=0):
    return Order(f"X{i}", cid, t, side, qty, px, day, "test")


def gate(cfg, universe):
    c = ComplianceAgent(universe, cfg)
    return c, ExecutionAgent(c, cfg)


def test_clean_state_is_compliant(profile, universe, prices):
    assert check_state(profile, universe, 1e6, {}, prices) == []


def test_position_cap_boundary(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    c.onboarding["T1"] = True
    ok = c.review(mk(1, "STPL1", "BUY", 900), profile, account, prices, 0)       # 9% of NAV
    bad = c.review(mk(2, "STPL1", "BUY", 1100), profile, account, prices, 0)     # 11%
    assert ok.approved and not bad.approved
    assert any(v.startswith("POSITION_CAP") for v in bad.violations)


def test_restricted_ticker_and_sector(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    assert "RESTRICTED_ASSET" in c.review(mk(1, "HLTH2", "BUY", 10), profile, account, prices, 0).violations
    assert "RESTRICTED_ASSET" in c.review(mk(2, "ENRG1", "BUY", 10), profile, account, prices, 0).violations


def test_unsuitable_asset_blocked(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    assert "UNSUITABLE_ASSET" in c.review(mk(1, "CRYP1", "BUY", 1), profile, account, prices, 0).violations


@pytest.mark.parametrize("q", [0, -1, float("nan"), float("inf"), 1e15])
def test_bad_quantities(cfg, universe, profile, account, prices, q):
    c, _ = gate(cfg, universe)
    d = c.review(mk(1, "TSY1", "BUY", q), profile, account, prices, 0)
    assert not d.approved and "BAD_QUANTITY" in d.violations


def test_no_short_selling(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    assert "NO_SHORT_SELLING" in c.review(mk(1, "TSY1", "SELL", 1), profile, account, prices, 0).violations


def test_cash_floor_and_leverage(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    c.onboarding["T1"] = True
    d = c.review(mk(1, "MMF", "BUY", 9_600), profile, account, prices, 0)  # leaves <5% cash
    assert not d.approved and "MIN_CASH" in d.violations


def test_fat_finger_price(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    d = c.review(mk(1, "TSY1", "BUY", 10, px=150.0), profile, account, prices, 0)
    assert "PRICE_OUT_OF_TOLERANCE" in d.violations


def test_daily_turnover_cap(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    c.onboarding["T1"] = False
    account.buys_today = 0.29 * 1e6
    d = c.review(mk(1, "TSY1", "BUY", 500), profile, account, prices, 0)
    assert "TURNOVER_LIMIT" in d.violations


def test_onboarding_waives_turnover_only(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    c.begin_day(account, prices)
    assert c.onboarding["T1"] is True
    account.buys_today = 0.5e6
    d = c.review(mk(1, "TSY1", "BUY", 900), profile, account, prices, 0)
    assert d.approved


def test_stale_day_rejected(cfg, universe, profile, account, prices):
    c, _ = gate(cfg, universe)
    assert "STALE_ORDER_DAY" in c.review(mk(1, "TSY1", "BUY", 1, day=0), profile, account, prices, 5).violations


def test_cure_orders_fix_every_violation(cfg, universe, profile, prices):
    """A drifted, over-concentrated, restricted-holding portfolio is repaired by compliance sells."""
    acct = Account("T1", 20_000.0, {"STPL1": 4000.0, "HLTH2": 1000.0, "CRYP1": 500.0, "TSY1": 4000.0})
    assert check_state(profile, universe, acct.cash, acct.positions, prices)
    c, ex = gate(cfg, universe)
    ids = iter(range(100))
    for o in c.cure_orders(profile, acct, prices, 0, lambda: f"C{next(ids)}"):
        d = c.review(o, profile, acct, prices, 0)
        assert d.approved, d.violations
        assert ex.execute(o, d.token, acct, prices, 0)[0]
    assert check_state(profile, universe, acct.cash, acct.positions, prices) == []
