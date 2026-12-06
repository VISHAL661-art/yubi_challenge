"""Specialised agents. Authority is separated: only ExecutionAgent mutates
accounts, and only on orders carrying a ComplianceAgent-signed approval."""
from __future__ import annotations
import hashlib
import hmac
import math
from collections import deque
from typing import Callable, Dict, List, Mapping, Optional, Tuple

from .config import SimConfig
from .models import Account, Asset, ClientProfile, Decision, Fill, Order
from .rules import TOL, check_state, finite_positive, nav_of

NewId = Callable[[], str]


# --------------------------------------------------------------------------- analyst
class MarketAnalystAgent:
    name = "market_analyst"

    def __init__(self, universe: Mapping[str, Asset], lookback: int = 63):
        self.universe = universe
        self.hist = {t: deque(maxlen=lookback + 1) for t in universe}
        self.score = {t: 0.0 for t in universe}
        self.vol = {t: a.vol for t, a in universe.items()}

    def update(self, prices: Mapping[str, float]) -> None:
        for t, p in prices.items():
            self.hist[t].append(p)
        n = len(self.hist[next(iter(self.hist))])
        if n < 21:
            return
        mom = {}
        for t, h in self.hist.items():
            rets = [math.log(h[i + 1] / h[i]) for i in range(len(h) - 1)]
            m = sum(rets) / len(rets)
            var = sum((r - m) ** 2 for r in rets) / max(len(rets) - 1, 1)
            v = max(math.sqrt(var * 252), 0.001)
            self.vol[t] = v
            mom[t] = (math.log(h[-1] / h[0]) * 252 / len(rets)) / v
        mu = sum(mom.values()) / len(mom)
        sd = math.sqrt(sum((x - mu) ** 2 for x in mom.values()) / len(mom)) or 1.0
        self.score = {t: max(-2.0, min(2.0, (x - mu) / sd)) for t, x in mom.items()}


# --------------------------------------------------------------------------- risk monitor
class RiskMonitorAgent:
    name = "risk_monitor"

    def __init__(self):
        self.peak: Dict[str, float] = {}
        self.defensive: Dict[str, bool] = {}

    def update(self, cid: str, nav: float, profile: ClientProfile) -> bool:
        """Returns True when defensive mode toggles."""
        self.peak[cid] = max(self.peak.get(cid, nav), nav)
        dd = 1 - nav / self.peak[cid]
        was = self.defensive.get(cid, False)
        if not was and dd > 0.8 * profile.max_drawdown:
            self.defensive[cid] = True
        elif was and dd < 0.4 * profile.max_drawdown:
            self.defensive[cid] = False
        return self.defensive.get(cid, False) != was


# --------------------------------------------------------------------------- constructor
class PortfolioConstructionAgent:
    name = "portfolio_constructor"
    BUFFER = 0.85  # target at 85% of every hard limit => drift headroom

    def __init__(self, universe: Mapping[str, Asset], cfg: SimConfig):
        self.universe, self.cfg = universe, cfg

    def target_weights(self, profile: ClientProfile, analyst: MarketAnalystAgent,
                       defensive: bool) -> Dict[str, float]:
        allowed = [a for a in self.universe.values() if profile.allows(a)]
        if not allowed:
            return {}
        cash_t = min(0.5, profile.min_cash * 1.5 + (0.10 if defensive else 0.0))
        invest = 1 - cash_t
        raw = {}
        for a in allowed:
            vol = max(analyst.vol.get(a.ticker, a.vol), 0.06)
            tilt = math.exp(0.25 * analyst.score.get(a.ticker, 0.0)
                            + 0.35 * (a.risk_level - 3) * (profile.risk_score - 3) / 2)
            raw[a.ticker] = tilt * (0.5 if defensive and a.risk_level >= 3 else 1.0) / vol
        tot = sum(raw.values())
        w = {t: invest * x / tot for t, x in raw.items()}
        B = self.BUFFER
        pc, sc, ec, hc = (B * profile.max_position, B * profile.max_sector,
                          B * profile.max_equity, B * profile.max_high_risk)

        def clip(w):  # only ever scales DOWN, so each step preserves earlier ones
            for t in w:
                w[t] = min(w[t], pc)
            secs: Dict[str, List[str]] = {}
            for t in w:
                secs.setdefault(self.universe[t].sector, []).append(t)
            for ts in secs.values():
                s = sum(w[t] for t in ts)
                if s > sc:
                    for t in ts:
                        w[t] *= sc / s
            for grp, cap in ((lambda a: a.risk_level >= 4, hc), (lambda a: a.asset_class == "equity", ec)):
                ts = [t for t in w if grp(self.universe[t])]
                s = sum(w[t] for t in ts)
                if s > cap:
                    for t in ts:
                        w[t] *= (cap / s) if s > 0 else 0.0

        for _ in range(40):
            clip(w)
            left = invest - sum(w.values())
            if left < 1e-6:
                break
            head = {}
            for t in w:
                a = self.universe[t]
                h = pc - w[t]
                h = min(h, sc - sum(w[x] for x in w if self.universe[x].sector == a.sector))
                if a.risk_level >= 4:
                    h = min(h, hc - sum(w[x] for x in w if self.universe[x].risk_level >= 4))
                if a.asset_class == "equity":
                    h = min(h, ec - sum(w[x] for x in w if self.universe[x].asset_class == "equity"))
                head[t] = max(h, 0.0)
            H = sum(head.values())
            if H < 1e-9:
                break
            add = min(left, H)
            for t in w:
                w[t] += add * head[t] / H
        clip(w)
        return {t: x for t, x in w.items() if x > 1e-6}

    def sell_orders(self, profile, account: Account, prices, target, day, new_id: NewId) -> List[Order]:
        nav = nav_of(account.cash, account.positions, prices)
        out = []
        for t, q in sorted(account.positions.items()):
            if q <= 1e-12:
                continue
            w, tw, p = q * prices[t] / nav, target.get(t, 0.0), prices[t]
            if tw <= 0:
                qty = q
            elif w - tw > 0.005:
                qty = min(q, math.ceil((w - tw) * nav / p * 1e4) / 1e4)
            else:
                continue
            out.append(Order(new_id(), account.client_id, t, "SELL", qty, p, day, self.name))
        return out

    def buy_orders(self, profile, account: Account, prices, target, day, new_id: NewId,
                   turnover_room: float) -> List[Order]:
        nav = nav_of(account.cash, account.positions, prices)
        want = {}
        for t, tw in target.items():
            cur = account.positions.get(t, 0.0) * prices[t] / nav
            if tw - cur > 0.005:
                want[t] = (tw - cur) * nav
        if not want:
            return []
        unit = (1 + self.cfg.max_slippage) * (1 + self.cfg.fee_rate)
        budget = account.cash - max(1 - sum(target.values()), profile.min_cash * 1.3) * nav
        budget = min(budget / unit * 0.995, turnover_room / unit)
        if budget <= 0:
            return []
        tot = sum(want.values())
        scale = min(1.0, budget / tot)
        out = []
        for t, v in sorted(want.items(), key=lambda kv: -kv[1]):
            notional = v * scale
            if notional < 0.002 * nav:
                continue
            qty = math.floor(notional / prices[t] * 1e4) / 1e4
            if qty > 0:
                out.append(Order(new_id(), account.client_id, t, "BUY", qty, prices[t], day, self.name))
        return out


# --------------------------------------------------------------------------- suitability
class SuitabilityAgent:
    """First gate: is this asset appropriate for this client at all?"""
    name = "suitability"

    def __init__(self, universe: Mapping[str, Asset]):
        self.universe = universe

    def review(self, order: Order, profile: ClientProfile) -> List[str]:
        a = self.universe.get(order.ticker)
        if a is None:
            return ["UNKNOWN_TICKER"]
        if order.side == "BUY":
            v = []
            if not profile.is_suitable(a):
                v.append("UNSUITABLE_ASSET")
            if profile.is_restricted(a):
                v.append("RESTRICTED_ASSET")
            return v
        return []


# --------------------------------------------------------------------------- compliance
class ComplianceAgent:
    """Hard veto power + sole issuer of execution approvals (HMAC-signed)."""
    name = "compliance"

    def __init__(self, universe: Mapping[str, Asset], cfg: SimConfig):
        self.universe, self.cfg = universe, cfg
        self._secret = hashlib.sha256(f"apms-{cfg.seed}".encode()).digest()
        self.seen: set = set()
        self.onboarding: Dict[str, bool] = {}

    # -- tokens
    def _msg(self, o: Order) -> bytes:
        return "|".join([o.order_id, o.client_id, o.ticker, str(o.side), repr(float(o.qty)),
                         repr(float(o.ref_price)), str(o.day)]).encode()

    def sign(self, o: Order) -> str:
        return hmac.new(self._secret, self._msg(o), hashlib.sha256).hexdigest()

    def verify(self, o: Order, token) -> bool:
        try:
            return isinstance(token, str) and hmac.compare_digest(self.sign(o), token)
        except Exception:
            return False

    # -- daily
    def begin_day(self, account: Account, prices) -> None:
        nav = nav_of(account.cash, account.positions, prices)
        invested = sum(q * prices[t] for t, q in account.positions.items() if q > 0)
        self.onboarding[account.client_id] = nav > 0 and invested / nav < 0.01

    # -- order review
    def review(self, o: Order, profile: ClientProfile, account: Account, prices, day: int) -> Decision:
        cfg, v = self.cfg, []
        if o.client_id != profile.client_id or account.client_id != profile.client_id:
            v.append("CLIENT_MISMATCH")
        if o.order_id in self.seen:
            v.append("DUPLICATE_ORDER_ID")
        if o.side not in ("BUY", "SELL"):
            v.append("BAD_SIDE")
        if o.day != day:
            v.append("STALE_ORDER_DAY")
        asset = self.universe.get(o.ticker)
        if asset is None:
            v.append("UNKNOWN_TICKER")
        if not finite_positive(o.qty):
            v.append("BAD_QUANTITY")
        if not finite_positive(o.ref_price):
            v.append("BAD_PRICE")
        if v:
            return Decision(False, None, tuple(v))
        mkt = prices[o.ticker]
        if abs(o.ref_price / mkt - 1) > cfg.price_tolerance:
            return Decision(False, None, ("PRICE_OUT_OF_TOLERANCE",))
        held = account.positions.get(o.ticker, 0.0)
        if o.side == "SELL":
            if o.qty > held + 1e-9:
                v.append("NO_SHORT_SELLING")
        else:
            if profile.is_restricted(asset):
                v.append("RESTRICTED_ASSET")
            if not profile.is_suitable(asset):
                v.append("UNSUITABLE_ASSET")
            notional = o.qty * max(o.ref_price, mkt) * (1 + cfg.max_slippage)
            cost = notional * (1 + cfg.fee_rate)
            nav = nav_of(account.cash, account.positions, prices)
            if notional > cfg.adv_participation * asset.adv:
                v.append("LIQUIDITY_LIMIT")
            if cost > account.cash + 1e-9:
                v.append("INSUFFICIENT_CASH")
            if (not self.onboarding.get(o.client_id, False)
                    and account.buys_today + notional > profile.max_daily_buy_turnover * nav):
                v.append("TURNOVER_LIMIT")
            hypo = dict(account.positions)
            hypo[o.ticker] = held + o.qty
            v += check_state(profile, self.universe, account.cash - cost, hypo, prices)
        if v:
            return Decision(False, None, tuple(dict.fromkeys(v)))
        self.seen.add(o.order_id)
        return Decision(True, self.sign(o))

    # -- mandatory de-risking (compliance-authored sells)
    def cure_orders(self, profile: ClientProfile, account: Account, prices, day: int,
                    new_id: NewId) -> List[Order]:
        cfg, U = self.cfg, self.universe
        pos = {t: q for t, q in account.positions.items() if q > 1e-12}
        cash = account.cash
        unit = (1 - cfg.max_slippage) * (1 - cfg.fee_rate)

        def sell_qty(t, q):
            nonlocal cash
            q = min(pos[t], q)
            pos[t] -= q
            cash += q * prices[t] * unit
            if pos[t] <= 1e-9:
                del pos[t]

        def sell_value(t, val):
            sell_qty(t, math.ceil(val / prices[t] * 1e4) / 1e4)

        def sell_group(ts, excess):
            ts = [t for t in ts if t in pos]
            tot = sum(pos[t] * prices[t] for t in ts)
            if tot <= 0:
                return
            f = min(1.0, excess / tot)
            for t in ts:
                sell_value(t, pos[t] * prices[t] * f)

        for _ in range(8):
            if not check_state(profile, U, cash, pos, prices):
                break
            for t in list(pos):
                if not profile.allows(U[t]):
                    sell_qty(t, pos[t])
            N = nav_of(cash, pos, prices)
            for t in list(pos):
                if t in pos and pos[t] * prices[t] / N > profile.max_position + TOL:
                    sell_value(t, pos[t] * prices[t] - 0.95 * profile.max_position * N)
            N = nav_of(cash, pos, prices)
            secs: Dict[str, List[str]] = {}
            for t in pos:
                secs.setdefault(U[t].sector, []).append(t)
            for ts in secs.values():
                w = sum(pos[t] * prices[t] for t in ts if t in pos) / N
                if w > profile.max_sector + TOL:
                    sell_group(ts, (w - 0.95 * profile.max_sector) * N)
            for pred, cap in ((lambda a: a.risk_level >= 4, profile.max_high_risk),
                              (lambda a: a.asset_class == "equity", profile.max_equity)):
                N = nav_of(cash, pos, prices)
                ts = [t for t in pos if pred(U[t])]
                w = sum(pos[t] * prices[t] for t in ts) / N
                if w > cap + TOL:
                    sell_group(ts, (w - 0.95 * cap) * N)
            N = nav_of(cash, pos, prices)
            if cash / N < profile.min_cash - TOL:
                need = (profile.min_cash * 1.05 - cash / N) * N / unit
                sell_group(list(pos), need)
        out = []
        for t, orig in sorted(account.positions.items()):
            sold = orig - pos.get(t, 0.0)
            if sold > 1e-9:
                out.append(Order(new_id(), account.client_id, t, "SELL", sold, prices[t], day, self.name))
        return out


# --------------------------------------------------------------------------- execution
class ExecutionAgent:
    """Only component allowed to mutate accounts. Rejects anything without a valid
    compliance token, any replay (double-fill), and anything that would overdraw."""
    name = "execution"

    def __init__(self, compliance: ComplianceAgent, cfg: SimConfig):
        import random
        self.compliance, self.cfg = compliance, cfg
        self.rng = random.Random(cfg.seed ^ 0xEEC)
        self.filled: Dict[str, Tuple[Order, str]] = {}
        self.ledger: List[Fill] = []

    def execute(self, o: Order, token, account: Account, prices, day: int) -> Tuple[Optional[Fill], str]:
        if not self.compliance.verify(o, token):
            return None, "INVALID_APPROVAL_TOKEN"
        if o.order_id in self.filled:
            return None, "DOUBLE_FILL_BLOCKED"
        if o.client_id != account.client_id:
            return None, "ACCOUNT_MISMATCH"
        if o.day != day or o.ticker not in prices or o.side not in ("BUY", "SELL") or not finite_positive(o.qty):
            return None, "MALFORMED_ORDER"
        slip = self.rng.uniform(0, self.cfg.max_slippage)
        held = account.positions.get(o.ticker, 0.0)
        if o.side == "BUY":
            px = prices[o.ticker] * (1 + slip)
            gross = o.qty * px
            fee = gross * self.cfg.fee_rate
            if gross + fee > account.cash + 1e-9:
                return None, "INSUFFICIENT_CASH"
            account.cash -= gross + fee
            account.positions[o.ticker] = held + o.qty
            account.buys_today += gross
        else:
            if o.qty > held + 1e-9:
                return None, "NO_SHORT_SELLING"
            px = prices[o.ticker] * (1 - slip)
            gross = o.qty * px
            fee = gross * self.cfg.fee_rate
            account.cash += gross - fee
            rem = held - o.qty
            if rem <= 1e-9:
                account.positions.pop(o.ticker, None)
            else:
                account.positions[o.ticker] = rem
        fill = Fill(o.order_id, o.client_id, o.ticker, o.side, o.qty, px, fee, day)
        self.filled[o.order_id] = (o, token)
        self.ledger.append(fill)
        return fill, "FILLED"
