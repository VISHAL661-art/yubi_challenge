from __future__ import annotations
import copy
from dataclasses import dataclass, field
from typing import Dict, Set

HIGH_RISK_LEVEL = 4
EQUITY = "equity"


@dataclass(frozen=True)
class Asset:
    ticker: str
    asset_class: str
    sector: str
    risk_level: int          # 1 (cash-like) .. 5 (speculative)
    mu: float                # annual drift
    vol: float               # annual vol (prior)
    beta_mkt: float
    beta_rate: float
    adv: float               # average daily traded notional


@dataclass
class ClientProfile:
    client_id: str
    risk_score: int          # 1 conservative .. 5 aggressive
    max_position: float
    max_sector: float
    max_equity: float
    max_high_risk: float
    min_cash: float
    max_daily_buy_turnover: float
    max_drawdown: float
    initial_cash: float
    restricted_tickers: Set[str] = field(default_factory=set)
    restricted_sectors: Set[str] = field(default_factory=set)

    def is_restricted(self, a: Asset) -> bool:
        return a.ticker in self.restricted_tickers or a.sector in self.restricted_sectors

    def is_suitable(self, a: Asset) -> bool:
        return a.risk_level <= self.risk_score

    def allows(self, a: Asset) -> bool:
        return self.is_suitable(a) and not self.is_restricted(a)

    def snapshot(self) -> "ClientProfile":
        return copy.deepcopy(self)


@dataclass
class Account:
    client_id: str
    cash: float
    positions: Dict[str, float] = field(default_factory=dict)
    buys_today: float = 0.0


@dataclass(frozen=True)
class Order:
    order_id: str
    client_id: str
    ticker: str
    side: str                # "BUY" | "SELL"
    qty: float
    ref_price: float
    day: int
    origin: str = "unknown"


@dataclass(frozen=True)
class Fill:
    order_id: str
    client_id: str
    ticker: str
    side: str
    qty: float
    price: float
    fee: float
    day: int


@dataclass(frozen=True)
class Decision:
    approved: bool
    token: str | None
    violations: tuple = ()
