from __future__ import annotations
from typing import Dict
from .models import Asset

# ticker, class, sector, risk, mu, vol, beta_mkt, beta_rate, adv
_TABLE = [
    ("TECH1", "equity", "technology", 3, .11, .30, 1.3, 0.0, 5e7),
    ("TECH2", "equity", "technology", 3, .10, .27, 1.2, 0.0, 5e7),
    ("TECH3", "equity", "technology", 4, .13, .38, 1.5, 0.0, 2e7),
    ("HLTH1", "equity", "healthcare", 3, .08, .20, .8, 0.0, 4e7),
    ("HLTH2", "equity", "healthcare", 3, .09, .22, .9, 0.0, 4e7),
    ("FIN1", "equity", "financials", 3, .08, .24, 1.1, 0.5, 4e7),
    ("FIN2", "equity", "financials", 3, .07, .22, 1.0, 0.5, 4e7),
    ("ENRG1", "equity", "energy", 4, .07, .32, 1.0, 0.0, 3e7),
    ("ENRG2", "equity", "energy", 4, .06, .30, .9, 0.0, 3e7),
    ("STPL1", "equity", "staples", 2, .06, .14, .5, 0.0, 4e7),
    ("STPL2", "equity", "staples", 2, .06, .15, .55, 0.0, 4e7),
    ("UTIL1", "equity", "utilities", 2, .05, .15, .4, -0.4, 3e7),
    ("UTIL2", "equity", "utilities", 2, .05, .16, .45, -0.4, 3e7),
    ("TSY1", "bond", "government", 1, .03, .02, 0.0, -1.5, 9e7),
    ("TIPS", "bond", "inflation_linked", 1, .035, .03, 0.0, -2.5, 5e7),
    ("MUNI", "bond", "municipal", 1, .03, .03, 0.0, -3.0, 3e7),
    ("MMF", "bond", "money_market", 1, .035, .002, 0.0, 0.0, 9e7),
    ("IGC", "bond", "credit_ig", 2, .045, .06, .15, -4.0, 4e7),
    ("LTTSY", "bond", "treasury_long", 2, .035, .10, -.1, -10.0, 4e7),
    ("HYC", "bond", "credit_hy", 4, .07, .10, .4, -3.0, 2e7),
    ("GOLD", "commodity", "commodities", 3, .04, .15, 0.0, 0.0, 3e7),
    ("REIT1", "reit", "real_estate", 3, .07, .20, .8, -2.0, 2e7),
    ("CRYP1", "crypto", "crypto", 5, .20, .70, 1.5, 0.0, 5e6),
    ("CRYP2", "crypto", "crypto", 5, .25, .85, 1.6, 0.0, 5e6),
]


def build_universe() -> Dict[str, Asset]:
    return {r[0]: Asset(*r) for r in _TABLE}
