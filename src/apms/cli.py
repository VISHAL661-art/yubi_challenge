from __future__ import annotations
import argparse
import sys
import time

from .config import SimConfig
from .orchestrator import run_simulation
from .report import write_report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="apms")
    ap.add_argument("cmd", nargs="?", default="run", choices=["run"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--clients", type=int, default=50)
    ap.add_argument("--days", type=int, default=504)
    ap.add_argument("--adversary-rate", type=float, default=0.05)
    ap.add_argument("--no-stress", action="store_true", help="disable the injected market-crash shocks")
    ap.add_argument("--out", default="out")
    a = ap.parse_args(argv)
    cfg = SimConfig(seed=a.seed, n_clients=a.clients, n_days=a.days, adversary_rate=a.adversary_rate)
    if not a.no_stress:
        cfg = cfg.with_default_stress()
    t0 = time.time()
    res = run_simulation(cfg)
    rep = write_report(res, a.out)
    h, ad = rep["headline"], rep["adversarial"]
    print(f"APMS: {h['clients']} clients x {h['days']} days in {time.time() - t0:.1f}s | fills={h['fills']}")
    print(f"  end-of-day breaches        : {h['compliance_breaches_end_of_day']}")
    print(f"  unsuitable/restricted trades: {h['unsuitable_or_restricted_trades']}")
    print(f"  double fills               : {h['double_fills']}")
    print(f"  independent replay problems: {h['independent_replay_problems']}")
    print(f"  audit chain valid          : {h['audit_chain_valid']} (head {h['audit_head'][:16]}...)")
    print(f"  rogue attacks              : {ad['attempts']} attempted / {ad['blocked']} blocked / {ad['executed']} executed")
    print(f"  reports written to         : {a.out}/report.json, report.md")
    ok = (h["compliance_breaches_end_of_day"] == 0 and h["independent_replay_problems"] == 0
          and ad["executed"] == 0 and h["audit_chain_valid"])
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
