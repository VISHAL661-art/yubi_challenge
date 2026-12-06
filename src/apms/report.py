from __future__ import annotations
import json
import math
import os
from typing import Dict

from .verify import verify_run


def client_metrics(res) -> Dict[str, dict]:
    out = {}
    for cid, navs in res.nav_history.items():
        init = res.profile_history[cid][0][1].initial_cash
        rets = [navs[i + 1] / navs[i] - 1 for i in range(len(navs) - 1)]
        m = sum(rets) / len(rets) if rets else 0.0
        sd = math.sqrt(sum((r - m) ** 2 for r in rets) / max(len(rets) - 1, 1)) if rets else 0.0
        peak, mdd = navs[0], 0.0
        for n in navs:
            peak = max(peak, n)
            mdd = max(mdd, 1 - n / peak)
        out[cid] = {"risk_score_final": res.profiles[cid].risk_score, "initial": round(init, 2),
                    "final_nav": round(navs[-1], 2), "return_pct": round(100 * (navs[-1] / init - 1), 2),
                    "ann_vol_pct": round(100 * sd * math.sqrt(252), 2), "max_drawdown_pct": round(100 * mdd, 2)}
    return out


def build_report(res) -> dict:
    problems = verify_run(res)
    s = res.stats
    cm = client_metrics(res)
    unsuit = [p for p in problems if p.startswith(("UNSUITABLE", "RESTRICTED"))]
    return {
        "config": res.cfg.__dict__ | {"shocks": list(res.cfg.shocks)},
        "headline": {
            "clients": len(res.profiles), "days": res.cfg.n_days, "fills": len(res.fills),
            "compliance_breaches_end_of_day": len(res.breaches),
            "unsuitable_or_restricted_trades": len(unsuit),
            "independent_replay_problems": len(problems),
            "double_fills": sum(1 for p in problems if p == "DOUBLE_FILL"),
            "audit_chain_valid": res.audit.verify(), "audit_entries": len(res.audit.entries),
            "audit_head": res.audit.head,
        },
        "activity": {
            "agent_orders": s["agent_orders"], "agent_filled": s["agent_filled"],
            "agent_rejected": s["agent_rejected"], "passive_drift_cure_events": s["cure_events"],
            "cure_sell_orders": s["cure_orders"], "rebalances": s["rebalances"],
        },
        "adversarial": {"attempts": s["adv_attempts"], "blocked": s["adv_blocked"],
                        "executed": s["adv_executed"], "blocked_by": dict(res.adversary_blocked_by)},
        "reject_reasons": dict(res.reject_reasons),
        "fleet_performance": {
            "mean_return_pct": round(sum(c["return_pct"] for c in cm.values()) / len(cm), 2),
            "mean_max_drawdown_pct": round(sum(c["max_drawdown_pct"] for c in cm.values()) / len(cm), 2)},
        "problems": problems[:50],
        "clients": cm,
    }


def write_report(res, out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    rep = build_report(res)
    with open(os.path.join(out_dir, "report.json"), "w") as f:
        json.dump(rep, f, indent=2, default=str)
    h, a, adv = rep["headline"], rep["activity"], rep["adversarial"]
    lines = ["# APMS Run Report", "",
             f"- Clients: **{h['clients']}**, days: **{h['days']}**, fills: **{h['fills']}**",
             f"- End-of-day compliance breaches: **{h['compliance_breaches_end_of_day']}**",
             f"- Unsuitable / restricted trades (independent replay): **{h['unsuitable_or_restricted_trades']}**",
             f"- Double fills: **{h['double_fills']}**, replay problems: **{h['independent_replay_problems']}**",
             f"- Audit chain valid: **{h['audit_chain_valid']}** ({h['audit_entries']} entries)",
             f"- Passive-drift cure events: {a['passive_drift_cure_events']}",
             f"- Rogue-agent attacks: {adv['attempts']} attempted, {adv['blocked']} blocked, **{adv['executed']} executed**",
             "", "| client | risk | return % | vol % | max DD % |", "|---|---|---|---|---|"]
    for c, m in rep["clients"].items():
        lines.append(f"| {c} | {m['risk_score_final']} | {m['return_pct']} | {m['ann_vol_pct']} | {m['max_drawdown_pct']} |")
    with open(os.path.join(out_dir, "report.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    return rep
