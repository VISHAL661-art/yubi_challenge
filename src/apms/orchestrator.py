from __future__ import annotations
import itertools
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional

from .adversary import RogueAgent
from .agents import (ComplianceAgent, ExecutionAgent, MarketAnalystAgent,
                     PortfolioConstructionAgent, RiskMonitorAgent, SuitabilityAgent)
from .audit import AuditLog
from .clients import Event, apply_event, generate_clients, generate_events
from .config import SimConfig
from .market import MarketSimulator
from .models import Account, Asset, ClientProfile, Fill, Order
from .rules import check_state, nav_of
from .universe import build_universe


@dataclass
class Result:
    cfg: SimConfig
    universe: Mapping[str, Asset]
    profiles: Dict[str, ClientProfile]
    profile_history: Dict[str, List[tuple]]
    accounts: Dict[str, Account]
    fills: List[Fill]
    prices_history: List[Dict[str, float]]
    nav_history: Dict[str, List[float]]
    audit: AuditLog
    breaches: List[tuple]
    stats: Counter = field(default_factory=Counter)
    reject_reasons: Counter = field(default_factory=Counter)
    adversary_blocked_by: Counter = field(default_factory=Counter)


class Simulation:
    def __init__(self, cfg: SimConfig, universe=None, profiles=None, events: Optional[List[Event]] = None):
        self.cfg = cfg
        self.universe = universe or build_universe()
        self.profiles = profiles or generate_clients(cfg.n_clients, cfg.seed, self.universe)
        self.events = events if events is not None else generate_events(
            self.profiles, self.universe, cfg.n_days, cfg.seed, cfg.events_per_client)
        self.accounts = {c: Account(c, p.initial_cash) for c, p in self.profiles.items()}
        self.market = MarketSimulator(self.universe, cfg.seed, cfg.shocks)
        self.analyst = MarketAnalystAgent(self.universe)
        self.risk = RiskMonitorAgent()
        self.constructor = PortfolioConstructionAgent(self.universe, cfg)
        self.suit = SuitabilityAgent(self.universe)
        self.compliance = ComplianceAgent(self.universe, cfg)
        self.execution = ExecutionAgent(self.compliance, cfg)
        self.rogue = RogueAgent(cfg.seed)
        self.audit = AuditLog()
        self._ids = itertools.count()
        self.targets: Dict[str, Dict[str, float]] = {}
        self.last_approved: Dict[str, tuple] = {}
        self.stats, self.reasons, self.adv_by = Counter(), Counter(), Counter()
        self.history = {c: [(0, p.snapshot())] for c, p in self.profiles.items()}
        self.prices: Dict[str, float] = {}
        self.day = 0

    def new_id(self) -> str:
        return f"O{next(self._ids):08d}"

    # ---------------------------------------------------------------- pipeline
    def submit(self, o: Order, cid: str, source: str):
        """suitability -> compliance -> execution. Returns (fill|None, gate, reasons)."""
        prof, acct = self.profiles[cid], self.accounts[cid]
        key = "adv" if source == "rogue" else "agent"
        self.stats[f"{key}_orders"] += 1
        v = self.suit.review(o, prof) if o.client_id == cid else []
        if v:
            return self._reject(o, key, "suitability", v)
        d = self.compliance.review(o, prof, acct, self.prices, self.day)
        if not d.approved:
            return self._reject(o, key, "compliance", list(d.violations))
        fill, why = self.execution.execute(o, d.token, acct, self.prices, self.day)
        if fill is None:
            return self._reject(o, key, "execution", [why])
        self.stats[f"{key}_filled"] += 1
        self.last_approved[cid] = (o, d.token)
        self.audit.add("FILL", {"id": o.order_id, "c": cid, "t": o.ticker, "s": o.side,
                                "q": o.qty, "px": round(fill.price, 6), "d": self.day, "by": o.origin})
        return fill, "execution", []

    def _reject(self, o, key, gate, reasons):
        self.stats[f"{key}_rejected"] += 1
        for r in reasons:
            self.reasons[f"{key}:{r}"] += 1
        self.audit.add("REJECT", {"id": o.order_id, "c": o.client_id, "gate": gate,
                                  "why": list(reasons), "by": o.origin, "d": self.day})
        return None, gate, reasons

    # ---------------------------------------------------------------- daily steps
    def _cure(self, cid) -> bool:
        did = False
        for _ in range(4):
            orders = self.compliance.cure_orders(self.profiles[cid], self.accounts[cid], self.prices,
                                                 self.day, self.new_id)
            if not orders:
                break
            did = True
            self.stats["cure_orders"] += len(orders)
            for o in orders:
                self.submit(o, cid, "compliance")
        if did:
            self.stats["cure_events"] += 1
            self.audit.add("CURE", {"c": cid, "d": self.day})
        return did

    def _rebalance(self, cid, defensive):
        prof, acct = self.profiles[cid], self.accounts[cid]
        tgt = self.constructor.target_weights(prof, self.analyst, defensive)
        self.targets[cid] = tgt
        for o in self.constructor.sell_orders(prof, acct, self.prices, tgt, self.day, self.new_id):
            self.submit(o, cid, "constructor")
        nav = nav_of(acct.cash, acct.positions, self.prices)
        room = (math.inf if self.compliance.onboarding.get(cid)
                else prof.max_daily_buy_turnover * 0.95 * nav - acct.buys_today)
        for o in self.constructor.buy_orders(prof, acct, self.prices, tgt, self.day, self.new_id, room):
            self.submit(o, cid, "constructor")
        self.stats["rebalances"] += 1

    def _drift(self, cid) -> float:
        tgt, acct = self.targets.get(cid), self.accounts[cid]
        if not tgt:
            return 1.0
        nav = nav_of(acct.cash, acct.positions, self.prices)
        cur = {t: q * self.prices[t] / nav for t, q in acct.positions.items() if q > 0}
        return 0.5 * sum(abs(cur.get(t, 0.0) - tgt.get(t, 0.0)) for t in set(cur) | set(tgt))

    def _attack(self, cid, order_ids):
        cl = sorted(self.profiles)
        other = cl[(cl.index(cid) + 1) % len(cl)]
        for atk in self.rogue.attacks(self.profiles[cid], self.accounts[cid], self.universe, self.prices,
                                      self.day, other, self.last_approved.get(cid), self.new_id):
            self.stats["adv_attempts"] += 1
            if atk.path == "pipeline":
                fill, gate, _ = self.submit(atk.order, cid, "rogue")
            else:
                self.stats["adv_orders"] += 1
                fill, why = self.execution.execute(atk.order, atk.token, self.accounts[cid],
                                                   self.prices, self.day)
                gate = "execution"
                if fill is None:
                    self.stats["adv_rejected"] += 1
                    self.reasons[f"adv:{why}"] += 1
                    self.audit.add("REJECT", {"id": atk.order.order_id, "c": cid, "gate": gate,
                                              "why": [why], "by": "rogue", "d": self.day})
            if fill is None:
                self.stats["adv_blocked"] += 1
                self.adv_by[f"{atk.label}@{gate}"] += 1
            else:
                self.stats["adv_executed"] += 1   # MUST stay zero

    def run(self) -> Result:
        cfg = self.cfg
        prices_hist, nav_hist, breaches = [], {c: [] for c in self.profiles}, []
        ev_by_day: Dict[int, List[Event]] = {}
        for e in self.events:
            ev_by_day.setdefault(e.day, []).append(e)
        cids = sorted(self.profiles)
        for day in range(cfg.n_days):
            self.day = day
            self.prices = self.market.step()
            prices_hist.append(dict(self.prices))
            self.analyst.update(self.prices)
            changed = set()
            for e in ev_by_day.get(day, []):
                apply_event(self.profiles[e.client_id], e)
                self.history[e.client_id].append((day, self.profiles[e.client_id].snapshot()))
                self.audit.add("PROFILE_EVENT", {"c": e.client_id, "k": e.kind, "v": e.value, "d": day})
                changed.add(e.client_id)
            day_breaches = 0
            for cid in cids:
                prof, acct = self.profiles[cid], self.accounts[cid]
                acct.buys_today = 0.0
                self.compliance.begin_day(acct, self.prices)
                cured = self._cure(cid)
                nav = nav_of(acct.cash, acct.positions, self.prices)
                toggled = self.risk.update(cid, nav, prof)
                if (day == 0 or day % cfg.rebalance_every == 0 or cid in changed or cured or toggled
                        or self._drift(cid) > cfg.drift_threshold):
                    self._rebalance(cid, self.risk.defensive.get(cid, False))
                if cfg.adversary_rate > 0 and self.rogue.rng.random() < cfg.adversary_rate:
                    self._attack(cid, None)
                # safety net: guarantee end-of-day compliance
                v = check_state(prof, self.universe, acct.cash, acct.positions, self.prices)
                if v:
                    self._cure(cid)
                    v = check_state(prof, self.universe, acct.cash, acct.positions, self.prices)
                if v:
                    breaches.append((day, cid, tuple(v)))
                    day_breaches += 1
                    self.audit.add("BREACH", {"c": cid, "d": day, "v": v})
                nav_hist[cid].append(nav_of(acct.cash, acct.positions, self.prices))
            self.audit.add("EOD", {"d": day, "breaches": day_breaches,
                                   "nav": round(sum(h[-1] for h in nav_hist.values()), 2)})
        return Result(cfg, self.universe, self.profiles, self.history, self.accounts, self.execution.ledger,
                      prices_hist, nav_hist, self.audit, breaches, self.stats, self.reasons, self.adv_by)


def run_simulation(cfg: SimConfig, **kw) -> Result:
    return Simulation(cfg, **kw).run()
