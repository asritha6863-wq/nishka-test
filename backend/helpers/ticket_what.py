"""pt.588 — what a ticket actually asks for, for alert subjects / WhatsApp / approve e-mails.
Device / software requests say the item ("New software", "New laptop + SIM card", "New item — Phone charger") instead of the long type name."""


def ticket_what(t: dict) -> str:
    from routes.tickets import DEVICE_KINDS, DEVICE_TYPE_CODES
    kinds = [k for k in (t.get("device_kinds") or ([t.get("device_kind")] if t.get("device_kind") else [])) if k in DEVICE_KINDS]
    if not kinds or t.get("type_code") not in DEVICE_TYPE_CODES:
        return t.get("type_name") or ""
    named = [DEVICE_KINDS[k] if k == "sim" else DEVICE_KINDS[k].lower() for k in kinds if k != "other"]
    out = ("New " + " + ".join(named)) if named else "New item"
    if "other" in kinds:
        title = (t.get("title") or "").replace("[TEST]", "").strip()
        out += (" + other" if named else "") + (f" — {title[:60]}" if title else "")
    return out
