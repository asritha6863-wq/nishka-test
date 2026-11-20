"""pt.559 / pt.560 — SIM card details on the device request (ITH018, device type 'sim'). The requester says what the SIM is for (local calls /
international calls / mobile data) and may suggest a network, SIM type and a number to keep — every field is optional; IT picks the network
and the package (routes/ticket_sim.py, cost check against the monthly limit). `text` is the one-line summary IT and Procurement read."""
import re
from typing import Optional

USES = {"local": "local calls", "international": "international calls", "data": "mobile data"}
FORMS = {"physical": "Physical SIM", "esim": "eSIM"}
NETWORKS = {"etisalat": "e&", "du": "du", "virgin": "Virgin Mobile"}
NUMBER_MODES = {"new": "New number", "keep": "Keep existing number"}


def uae_mobile(v: str) -> Optional[str]:
    """'050 123 4567' / '+971501234567' / '00971 50…' / '971…' → '0501234567'; None when it is not a UAE mobile number."""
    d = re.sub(r"\D", "", str(v or ""))
    d = re.sub(r"^(00971|971)", "0", d)
    if len(d) == 9 and d.startswith("5"):
        d = "0" + d
    return d if re.fullmatch(r"05\d{8}", d) else None


def text(d: dict) -> str:
    uses = [USES[u] for u in USES if u in (d.get("uses") or [])]
    num = f"keep {d['number'][:3]} {d['number'][3:6]} {d['number'][6:]}" if d.get("number_mode") == "keep" and d.get("number") else NUMBER_MODES.get(d.get("number_mode"), "").lower()
    parts = [f"for {', '.join(uses)}" if uses else "", f"suggested network {NETWORKS[d['network']]}" if d.get("network") in NETWORKS else "", FORMS.get(d.get("form"), ""), num]
    return " · ".join(p for p in parts if p)


def clean(raw: Optional[dict]) -> dict:
    """Validated SIM details (+ text). Raises ValueError with a message for the person filling the form."""
    r = raw or {}
    pick = lambda k: str(r.get(k) or "").strip().lower()  # noqa: E731
    uses = [u for u in USES if u in {str(x).strip().lower() for x in (r.get("uses") or [])}]
    net, form, mode = pick("network"), pick("form"), pick("number_mode")
    if net and net not in NETWORKS:
        raise ValueError("Suggested network must be e&, du or Virgin Mobile")
    if form and form not in FORMS:
        raise ValueError("SIM type must be a physical SIM or an eSIM")
    if mode and mode not in NUMBER_MODES:
        raise ValueError("Pick a new number or keep an existing one")
    number = None
    if mode == "keep":
        number = uae_mobile(r.get("number"))
        if not number:
            raise ValueError("Type the UAE mobile number to keep, e.g. 050 123 4567")
    out = {"uses": uses, "network": net or None, "form": form or None, "number_mode": mode or None, "number": number}
    out["text"] = text(out)
    return out
