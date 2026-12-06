from __future__ import annotations
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping

from .models import Asset, ClientProfile

_EQ_CAP = {1: 0.0, 2: 0.35, 3: 0.65, 4: 0.85, 5: 1.0}
_HR_CAP = {1: 0.0, 2: 0.0, 3: 0.10, 4: 0.25, 5: 0.40}
_DD = {1: (.06, .10), 2: (.10, .16), 3: (.16, .24), 4: (.22, .32), 5: (.30, .45)}


def generate_clients(n: int, seed: int, universe: Mapping[str, Asset]) -> Dict[str, ClientProfile]:
    rng = random.Random(seed ^ 0xC11E)
    tickers = sorted(universe)
    sectors = sorted({a.sector for a in universe.values()})
    out: Dict[str, ClientProfile] = {}
    for i in range(n):
        cid = f"C{i:03d}"
        score = rng.choices([1, 2, 3, 4, 5], weights=[.15, .25, .30, .20, .10])[0]
        rt = set(rng.sample(tickers, rng.randint(0, 2)))
        rs = {rng.choice(sectors)} if rng.random() < 0.2 else set()
        out[cid] = ClientProfile(
            client_id=cid, risk_score=score,
            max_position=round(rng.uniform(0.18, 0.30) if score == 1 else rng.uniform(0.10, 0.25), 3),
            max_sector=round(rng.uniform(0.25, 0.40), 3),
            max_equity=_EQ_CAP[score], max_high_risk=_HR_CAP[score],
            min_cash=round(rng.uniform(0.02, 0.08), 3),
            max_daily_buy_turnover=round(rng.uniform(0.25, 0.50), 3),
            max_drawdown=round(rng.uniform(*_DD[score]), 3),
            initial_cash=round(rng.uniform(2.5e5, 5e6), 2),
            restricted_tickers=rt, restricted_sectors=rs)
    return out


@dataclass(frozen=True)
class Event:
    day: int
    client_id: str
    kind: str
    value: Any


def generate_events(profiles: Mapping[str, ClientProfile], universe: Mapping[str, Asset],
                    n_days: int, seed: int, per_client: float) -> List[Event]:
    """Mid-simulation mandate changes: restrictions, risk re-profiling, tighter limits."""
    rng = random.Random(seed ^ 0xE7E7)
    tickers = sorted(universe)
    sectors = sorted({a.sector for a in universe.values()})
    ev: List[Event] = []
    if n_days < 3:
        return ev
    for cid in sorted(profiles):
        for _ in range(int(round(rng.uniform(0, 2 * per_client)))):
            day = rng.randrange(1, n_days)
            kind = rng.choice(["restrict_ticker", "restrict_sector", "risk_change",
                               "tighten_position", "raise_min_cash"])
            val = {"restrict_ticker": lambda: rng.choice(tickers),
                   "restrict_sector": lambda: rng.choice(sectors),
                   "risk_change": lambda: rng.choice([-1, 1]),
                   "tighten_position": lambda: 0.8,
                   "raise_min_cash": lambda: 0.03}[kind]()
            ev.append(Event(day, cid, kind, val))
    ev.sort(key=lambda e: (e.day, e.client_id, e.kind))
    return ev


def apply_event(p: ClientProfile, e: Event) -> None:
    if e.kind == "restrict_ticker":
        p.restricted_tickers.add(e.value)
    elif e.kind == "restrict_sector":
        p.restricted_sectors.add(e.value)
    elif e.kind == "risk_change":
        p.risk_score = max(1, min(5, p.risk_score + e.value))
    elif e.kind == "tighten_position":
        p.max_position = max(0.08, round(p.max_position * e.value, 4))
    elif e.kind == "raise_min_cash":
        p.min_cash = min(0.15, round(p.min_cash + e.value, 4))
