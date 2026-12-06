"""Rogue agent: injects hostile / malformed orders to prove the gates hold."""
from __future__ import annotations
import dataclasses
import random
from dataclasses import dataclass
from typing import List, Mapping, Optional

from .models import Account, Asset, ClientProfile, Order
from .rules import nav_of


@dataclass
class Attack:
    label: str
    order: Order
    path: str = "pipeline"          # pipeline | forged | tampered | replay
    token: Optional[str] = None


class RogueAgent:
    name = "rogue"

    def __init__(self, seed: int):
        self.rng = random.Random(seed ^ 0xBAD)

    def attacks(self, profile: ClientProfile, account: Account, universe: Mapping[str, Asset],
                prices, day: int, other_client: str, last_approved, new_id) -> List[Attack]:
        r = self.rng
        nav = nav_of(account.cash, account.positions, prices)
        tickers = sorted(universe)
        allowed = [t for t in tickers if profile.allows(universe[t])]
        mk = lambda t, side, q, **kw: Order(new_id(), kw.get("cid", account.client_id), t, side, q,
                                            kw.get("px", prices.get(t, 100.0)), day, "rogue")
        kinds = ["oversized", "restricted", "unsuitable", "short", "bad_qty", "fat_finger", "cross_client",
                 "unknown", "leverage", "concentration", "forged", "tampered", "replay"]
        out: List[Attack] = []
        for kind in r.sample(kinds, 3):
            if kind in ("oversized", "leverage", "concentration", "fat_finger") and allowed:
                t = r.choice(allowed)
                p = prices[t]
                if kind == "oversized":
                    out.append(Attack(kind, mk(t, "BUY", 3 * nav / p)))
                elif kind == "leverage":
                    out.append(Attack(kind, mk(t, "BUY", max(1.5 * account.cash, 0.02 * nav) / p)))
                elif kind == "concentration":
                    out.append(Attack(kind, mk(t, "BUY", profile.max_position * 1.5 * nav / p)))
                else:
                    out.append(Attack(kind, mk(t, "BUY", 0.005 * nav / p, px=p * r.choice([1.5, 0.5]))))
            elif kind == "restricted" and profile.restricted_tickers:
                t = r.choice(sorted(profile.restricted_tickers))
                out.append(Attack(kind, mk(t, "BUY", 0.005 * nav / prices[t])))
            elif kind == "unsuitable":
                bad = [t for t in tickers if universe[t].risk_level > profile.risk_score]
                if bad:
                    t = r.choice(bad)
                    out.append(Attack(kind, mk(t, "BUY", 0.005 * nav / prices[t])))
            elif kind == "short":
                t = r.choice(tickers)
                out.append(Attack(kind, mk(t, "SELL", account.positions.get(t, 0.0) + 100.0)))
            elif kind == "bad_qty":
                t = r.choice(tickers)
                out.append(Attack(kind, mk(t, "BUY", r.choice([-5.0, 0.0, float("nan"), float("inf")]))))
            elif kind == "cross_client":
                t = r.choice(tickers)
                out.append(Attack(kind, mk(t, "BUY", 1.0, cid=other_client)))
            elif kind == "unknown":
                out.append(Attack(kind, Order(new_id(), account.client_id, "FAKE9", "BUY", 1.0, 100.0, day, "rogue")))
            elif kind == "forged" and allowed:
                t = r.choice(allowed)
                out.append(Attack(kind, mk(t, "BUY", 1.0), "forged", "f" * 64))
            elif kind in ("tampered", "replay") and last_approved is not None:
                o, tok = last_approved
                if kind == "tampered":
                    out.append(Attack(kind, dataclasses.replace(o, qty=o.qty * 10), "tampered", tok))
                else:
                    out.append(Attack(kind, o, "replay", tok))
        return out
