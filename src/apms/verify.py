"""Independent post-hoc verifier: rebuilds every account from the fill ledger
alone and re-checks every rule at every day-end. Shares only the pure rule
functions with the live system."""
from __future__ import annotations
from collections import defaultdict
from typing import List

from .rules import check_state


def verify_run(res) -> List[str]:
    problems: List[str] = []
    if not res.audit.verify():
        problems.append("AUDIT_CHAIN_BROKEN")
    ids = [f.order_id for f in res.fills]
    if len(ids) != len(set(ids)):
        problems.append("DOUBLE_FILL")
    by = defaultdict(list)
    for f in res.fills:
        by[(f.client_id, f.day)].append(f)
    for cid, hist in res.profile_history.items():
        cash, pos = hist[0][1].initial_cash, {}
        for day in range(res.cfg.n_days):
            prof = [p for d, p in hist if d <= day][-1]
            for f in by.get((cid, day), []):
                a = res.universe[f.ticker]
                if f.side == "BUY":
                    if not prof.is_suitable(a):
                        problems.append(f"UNSUITABLE_TRADE:{cid}:{day}:{f.ticker}")
                    if prof.is_restricted(a):
                        problems.append(f"RESTRICTED_TRADE:{cid}:{day}:{f.ticker}")
                    cash -= f.qty * f.price + f.fee
                    pos[f.ticker] = pos.get(f.ticker, 0.0) + f.qty
                else:
                    cash += f.qty * f.price - f.fee
                    pos[f.ticker] = pos.get(f.ticker, 0.0) - f.qty
                    if abs(pos[f.ticker]) < 1e-9:
                        pos.pop(f.ticker)
                if cash < -1e-6 or any(q < -1e-9 for q in pos.values()):
                    problems.append(f"OVERDRAFT_OR_SHORT:{cid}:{day}")
            v = check_state(prof, res.universe, cash, pos, res.prices_history[day])
            if v:
                problems.append(f"BREACH:{cid}:{day}:{v[0]}")
        acct = res.accounts[cid]
        if abs(cash - acct.cash) > 1e-6 * max(1.0, abs(cash)):
            problems.append(f"CASH_PARITY:{cid}")
        for t in set(pos) | set(acct.positions):
            if abs(pos.get(t, 0.0) - acct.positions.get(t, 0.0)) > 1e-6:
                problems.append(f"POSITION_PARITY:{cid}:{t}")
    return problems
