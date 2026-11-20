"""pt.559 — SIM card details on the device request (ITH018, device type 'sim'): physical / eSIM, network, new or kept number, plan (+ GB),
monthly cost limit. Network and plan are required; the rest is optional. `text` is the one-line summary IT and Procurement read."""
import re
from typing import Optional

FORMS = {"physical": "Physical SIM", "esim": "eSIM"}
NETWORKS = {"etisalat": "e&", "du": "du", "virgin": "Virgin Mobile"}
NUMBER_MODES = {"new": "New number", "keep": "Keep existing number"}
PLANS = {"voice": "Voice only", "voice_data": "Voice + data", "data": "Data only"}


def uae_mobile(v: str) -> Optional[str]:
    """'050 123 4567' / '+971501234567' / '00971 50…' / '971…' → '0501234567'; None when it is not a UAE mobile number."""
    d = re.sub(r"\D", "", str(v or ""))
    d = re.sub(r"^(00971|971)", "0", d)
    if len(d) == 9 and d.startswith("5"):
        d = "0" + d
    return d if re.fullmatch(r"05\d{8}", d) else None


def _num(v, label: str, hi: float) -> Optional[float]:
    if v in (None, ""):
        return None
    try:
        n = round(float(v), 2)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number")
    if n <= 0 or n > hi:
        raise ValueError(f"{label} must be between 0 and {hi:,.0f}")
    return n


def text(d: dict) -> str:
    plan = PLANS.get(d.get("plan"), "").lower()
    if d.get("data_gb"):
        plan += f" {d['data_gb']:g} GB"
    num = f"keep {d['number'][:3]} {d['number'][3:6]} {d['number'][6:]}" if d.get("number_mode") == "keep" and d.get("number") else NUMBER_MODES.get(d.get("number_mode"), "").lower()
    parts = [NETWORKS.get(d.get("network"), ""), FORMS.get(d.get("form"), ""), num, plan,
             f"up to AED {d['cost_limit']:,.2f} / month" if d.get("cost_limit") else ""]
    return " · ".join(p for p in parts if p)


def clean(raw: Optional[dict]) -> dict:
    """Validated SIM details (+ text). Raises ValueError with a message for the person filling the form."""
    r = raw or {}
    pick = lambda k: str(r.get(k) or "").strip().lower()  # noqa: E731
    net, plan, form, mode = pick("network"), pick("plan"), pick("form"), pick("number_mode")
    if net not in NETWORKS:
        raise ValueError("Pick the SIM network — e&, du or Virgin Mobile")
    if plan not in PLANS:
        raise ValueError("Pick the SIM plan — voice only, voice + data or data only")
    if form and form not in FORMS:
        raise ValueError("SIM type must be a physical SIM or an eSIM")
    if mode and mode not in NUMBER_MODES:
        raise ValueError("Pick a new number or keep an existing one")
    number = None
    if mode == "keep":
        number = uae_mobile(r.get("number"))
        if not number:
            raise ValueError("Type the UAE mobile number to keep, e.g. 050 123 4567")
    out = {"form": form or None, "network": net, "number_mode": mode or None, "number": number, "plan": plan,
           "data_gb": _num(r.get("data_gb"), "Data (GB)", 1000) if plan != "voice" else None, "cost_limit": _num(r.get("cost_limit"), "Monthly cost limit", 10000)}
    out["text"] = text(out)
    return out
