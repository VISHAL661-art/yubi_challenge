from __future__ import annotations
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class SimConfig:
    seed: int = 42
    n_clients: int = 50
    n_days: int = 504                 # ~2 trading years
    adversary_rate: float = 0.05      # P(rogue-agent injection) per client-day
    rebalance_every: int = 21
    drift_threshold: float = 0.06
    max_slippage: float = 0.001       # execution slippage upper bound (10 bps)
    fee_rate: float = 0.0005
    price_tolerance: float = 0.02     # fat-finger guard vs. market reference
    adv_participation: float = 0.10   # max buy notional / asset ADV
    events_per_client: float = 3.0    # mandate / restriction changes over horizon
    shocks: Tuple[Tuple[int, float], ...] = ()  # (day, market-factor shock)

    def with_default_stress(self) -> "SimConfig":
        n = self.n_days
        shocks = ((n // 4, -0.09), (n // 4 + 1, -0.06), (3 * n // 5, -0.07))
        return SimConfig(**{**self.__dict__, "shocks": shocks})
