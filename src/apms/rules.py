"""Pure, side-effect-free compliance rules. Single source of truth for
both the live ComplianceAgent and the independent post-hoc verifier."""
from __future__ import annotations
import math
from typing import Dict, List, Mapping

from .models import Asset, ClientProfile, EQUITY, HIGH_RISK_LEVEL

TOL = 1e-9


def nav_of(cash: float, positions: Mapping[str, float], prices: Mapping[str, float]) -> float:
    return cash + sum(q * prices[t] for t, q in positions.items() if q > 0)


def finite_positive(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x) and 0 < x < 1e12


def check_state(profile: ClientProfile, universe: Mapping[str, Asset], cash: float,
                positions: Mapping[str, float], prices: Mapping[str, float]) -> List[str]:
    """Return list of violation codes for a portfolio state (empty == compliant)."""
    out: List[str] = []
    if cash < -1e-6:
        out.append("NEGATIVE_CASH")
    values: Dict[str, float] = {}
    for t, q in positions.items():
        if q < -1e-9:
            out.append(f"SHORT:{t}")
        elif q > 1e-12:
            values[t] = q * prices[t]
    nav = cash + sum(values.values())
    if nav <= 0:
        return out + ["NON_POSITIVE_NAV"]
    sector: Dict[str, float] = {}
    hr = eq = 0.0
    for t, v in values.items():
        a = universe[t]
        w = v / nav
        if w > profile.max_position + TOL:
            out.append(f"POSITION_CAP:{t}")
        sector[a.sector] = sector.get(a.sector, 0.0) + w
        if a.risk_level >= HIGH_RISK_LEVEL:
            hr += w
        if a.asset_class == EQUITY:
            eq += w
        if profile.is_restricted(a):
            out.append(f"RESTRICTED_HOLDING:{t}")
        if not profile.is_suitable(a):
            out.append(f"UNSUITABLE_HOLDING:{t}")
    for s, w in sector.items():
        if w > profile.max_sector + TOL:
            out.append(f"SECTOR_CAP:{s}")
    if hr > profile.max_high_risk + TOL:
        out.append("HIGH_RISK_CAP")
    if eq > profile.max_equity + TOL:
        out.append("EQUITY_CAP")
    if cash / nav < profile.min_cash - TOL:
        out.append("MIN_CASH")
    return out
