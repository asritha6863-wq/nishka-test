"""pt.297 — Gold GP % colour tiers, per karat (user-approved defaults).

Gold GP % = (Making GP + Stone GP) / Net Sales. 22K margins are structurally
lower than 18K / 14K and 24K (coins & bars) is ~1 %, so every karat carries its
own green / amber floor. Values live in the `gp_thresholds` settings document
(`gold_gp_tiers`) and are applied LIVE via `set_gold_gp_tiers()`.
"""
from copy import deepcopy
from typing import Optional

TIER_COLORS = {
    "green": {"hex": "15803D", "fill": "DCFCE7"},
    "amber": {"hex": "B45309", "fill": "FEF3C7"},
    "red": {"hex": "B91C1C", "fill": "FEE2E2"},
}

DEFAULT_GOLD_GP_TIERS = {
    "24K": {"green": 1.5, "amber": 0.75},
    "22K": {"green": 5.0, "amber": 3.0},
    "18K": {"green": 10.0, "amber": 7.0},
    "14K": {"green": 15.0, "amber": 10.0},
}

_TIERS: dict = deepcopy(DEFAULT_GOLD_GP_TIERS)


def normalize_gold_gp_tiers(raw) -> dict:
    """Validate + coerce a user payload; raises ValueError with a friendly message."""
    if not isinstance(raw, dict) or not raw:
        raise ValueError("Gold GP tiers must be a map of karat -> {green, amber}.")
    out = {}
    for karat, v in raw.items():
        k = str(karat).strip().upper()
        if not k.endswith("K") or not k[:-1].isdigit():
            raise ValueError(f"'{karat}' is not a karat label (use 14K, 18K, 22K, 24K …).")
        try:
            g, a = float((v or {}).get("green")), float((v or {}).get("amber"))
        except (TypeError, ValueError, AttributeError):
            raise ValueError(f"{k}: green and amber must be numbers.")
        if not (0 <= a <= 100 and 0 <= g <= 100):
            raise ValueError(f"{k}: percentages must be between 0 and 100.")
        if a > g:
            raise ValueError(f"{k}: amber floor ({a}%) cannot be above the green floor ({g}%).")
        out[k] = {"green": round(g, 2), "amber": round(a, 2)}
    return out


def set_gold_gp_tiers(cfg: dict) -> dict:
    global _TIERS
    _TIERS = normalize_gold_gp_tiers(cfg) if cfg else deepcopy(DEFAULT_GOLD_GP_TIERS)
    return _TIERS


def get_gold_gp_tiers() -> dict:
    return deepcopy(_TIERS)


def tier_for(purity, pct) -> Optional[str]:
    """'green' | 'amber' | 'red' — or None when the karat has no configured tier."""
    if pct is None or purity is None:
        return None
    rule = _TIERS.get(str(purity).strip().upper())
    if not rule:
        return None
    try:
        p = float(pct)
    except (TypeError, ValueError):
        return None
    if p >= rule["green"]:
        return "green"
    if p >= rule["amber"]:
        return "amber"
    return "red"


def tier_colors(tier: Optional[str]) -> Optional[dict]:
    return TIER_COLORS.get(tier or "")
