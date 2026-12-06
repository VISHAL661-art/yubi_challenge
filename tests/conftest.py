import pytest
from apms.config import SimConfig
from apms.models import Account, ClientProfile
from apms.universe import build_universe


@pytest.fixture
def universe():
    return build_universe()


@pytest.fixture
def prices(universe):
    return {t: 100.0 for t in universe}


@pytest.fixture
def profile():
    return ClientProfile("T1", risk_score=3, max_position=0.10, max_sector=0.25, max_equity=0.60,
                         max_high_risk=0.10, min_cash=0.05, max_daily_buy_turnover=0.30,
                         max_drawdown=0.2, initial_cash=1_000_000.0,
                         restricted_tickers={"HLTH2"}, restricted_sectors={"energy"})


@pytest.fixture
def account():
    return Account("T1", 1_000_000.0)


@pytest.fixture
def cfg():
    return SimConfig(seed=1, n_clients=3, n_days=10)
