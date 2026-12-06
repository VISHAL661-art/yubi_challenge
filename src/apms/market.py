from __future__ import annotations
import math
import random
from typing import Dict, Mapping

from .models import Asset


class MarketSimulator:
    """Seeded multi-factor market with calm/stress regimes and optional shocks."""

    def __init__(self, universe: Mapping[str, Asset], seed: int, shocks=()):
        self.u = universe
        self.rng = random.Random(seed ^ 0x5EED)
        self.shocks = dict(shocks)
        self.day = -1
        self.stress = False
        self.sectors = sorted({a.sector for a in universe.values()})
        self.prices: Dict[str, float] = {t: 50 + 100 * self.rng.random() for t in sorted(universe)}

    def step(self) -> Dict[str, float]:
        r = self.rng
        self.day += 1
        if self.day > 0:
            self.stress = (r.random() > 0.08) if self.stress else (r.random() < 0.01)
        vm = 2.2 if self.stress else 1.0
        f_m = r.gauss(0, 0.009 * vm) + (-0.0004 if self.stress else 0.0) + self.shocks.get(self.day, 0.0)
        f_r = r.gauss(0, 0.0008 * vm)
        f_s = {s: r.gauss(0, 0.006 * vm) for s in self.sectors}
        for t in sorted(self.u):
            a = self.u[t]
            idio = r.gauss(0, max(a.vol, 0.002) / math.sqrt(252) * 0.6 * vm)
            ret = a.mu / 252 + a.beta_mkt * f_m + a.beta_rate * f_r + 0.5 * f_s[a.sector] * (a.vol > 0.01) + idio
            if a.asset_class == "bond" and a.risk_level == 1 and a.vol < 0.01:
                ret = a.mu / 252 + idio  # money-market style
            self.prices[t] = max(0.01, self.prices[t] * (1 + max(-0.5, min(0.5, ret))))
        return dict(self.prices)
