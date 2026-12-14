"""pt.643 — one company, one supplier card: the 'same company' test (name without spaces / capitals / LLC, TRN, phone, company e-mail)
and names that are not a company at all ('Subscription', 'Online', 'Cash', 'Misc' …)."""
import re
from typing import Optional

from fastapi import HTTPException

from database import db

FORMS = {"llc", "fze", "fzco", "fzc", "fzllc", "ltd", "limited", "pvt", "llp", "inc", "plc", "wll", "pjsc", "psc", "dmcc", "gmbh", "pte", "corp"}
LEGAL = FORMS | {"fz", "private", "incorporated", "corporation", "co", "company", "est", "establishment", "the"}
SPELT = (("f z c o", "fzco"), ("l l c", "llc"), ("f z e", "fze"), ("f z c", "fzc"), ("l t d", "ltd"), ("l l p", "llp"), ("w l l", "wll"))
GENERIC = {
    "subscription", "subscriptions", "online", "cash", "petty", "misc", "miscellaneous", "various", "other", "others", "general", "na", "n", "a", "an", "nil", "none", "no", "not",
    "unknown", "known", "applicable", "available", "supplier", "suppliers", "vendor", "vendors", "seller", "tbd", "tba", "tbc", "test", "testing", "dummy", "temp", "temporary",
    "sample", "sundry", "sundries", "payment", "payments", "purchase", "purchases", "renewal", "renewals", "monthly", "yearly", "annual", "new", "any", "local", "market",
    "website", "web", "site", "app", "apps", "application", "internet", "software", "service", "services", "licence", "licences", "license", "licenses", "card", "credit",
    "debit", "direct", "bill", "bills", "expense", "expenses", "the", "and", "for", "of", "from", "x", "xx", "xxx", "abc", "xyz", "aaa",
}
PUBLIC_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "ymail.com", "hotmail.com", "outlook.com", "live.com", "msn.com", "icloud.com", "me.com",
               "aol.com", "protonmail.com", "proton.me", "zoho.com", "zohomail.com", "rediffmail.com", "mail.com", "gmx.com", "yandex.com", "eim.ae", "emirates.net.ae", "example.com"}
PROJ = {"_id": 0, "supplier_id": 1, "name": 1, "code": 1, "aliases": 1, "trn": 1, "phone": 1, "whatsapp": 1, "email": 1, "is_active": 1, "merged_into": 1}


def _words(name) -> list:
    s = re.sub(r"[.'’`]", "", str(name or "").lower().replace("&", " and "))
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    for spelt, form in SPELT:
        s = re.sub(rf"\b{spelt}\b", form, s)
    return s.split()


def name_key(name) -> str:
    """'PRO DYNAMICS TECHNOLOGY L.L.C' and 'Prodynamics Technology LLC' → 'prodynamicstechnology'."""
    key = "".join(w for w in _words(name) if w not in LEGAL)
    return key if len(key) >= 2 else ""


def is_placeholder(name) -> bool:
    words = _words(name)
    joined = "".join(words)
    if len(joined) < 2 or not re.search(r"[a-z]", joined):
        return True
    return not any(w in FORMS for w in words) and all(w in GENERIC for w in words)


def tax_key(trn) -> str:
    k = re.sub(r"[^A-Z0-9]", "", str(trn or "").upper())
    return k if len(k) >= 9 and len(set(k)) > 2 else ""


def phone_keys(*values) -> set:
    out = set()
    for v in values:
        for part in re.split(r"[,;/|]", str(v or "")):
            d = re.sub(r"\D", "", part)[-8:]
            if len(d) == 8 and len(set(d)) > 2:
                out.add(d)
    return out


def mail_domains(value) -> set:
    doms = {a.rsplit("@", 1)[1].strip(".").lower() for a in re.split(r"[,;\s]+", str(value or "")) if "@" in a}
    return {d for d in doms if d and d not in PUBLIC_MAIL}


def keys(s: dict) -> dict:
    names = {name_key(n) for n in [s.get("name")] + list(s.get("aliases") or [])} - {""}
    return {"names": names, "trn": tax_key(s.get("trn")), "phones": phone_keys(s.get("phone"), s.get("whatsapp")), "domains": mail_domains(s.get("email"))}


def why_same(a: dict, b: dict) -> Optional[tuple]:
    """(reason, sure) when two cards are the same company. Same name or TRN = sure; same phone / company e-mail = likely."""
    if a["trn"] and a["trn"] == b["trn"]:
        return "the same TRN", True
    if a["names"] & b["names"]:
        return "the same name", not (a["trn"] and b["trn"])
    if a["phones"] & b["phones"]:
        return "the same phone number", False
    doms = a["domains"] & b["domains"]
    if doms:
        return f"the same company e-mail (@{sorted(doms)[0]})", False
    return None


async def same_company(name="", trn="", phone="", email="", exclude_id: Optional[str] = None, sure_only: bool = False) -> Optional[dict]:
    """The card already on the list for this company (a merged-away card answers with the card it was merged into)."""
    want = keys({"name": name, "trn": trn, "phone": phone, "email": email})
    sups = await db.proc_suppliers.find({}, PROJ).to_list(5000)
    by_id = {s["supplier_id"]: s for s in sups}
    best, rank = None, None
    for s in sups:
        hit = why_same(want, keys(s))
        target = by_id.get(s.get("merged_into")) if s.get("merged_into") else s
        if not hit or (sure_only and not hit[1]) or not target or exclude_id in (s["supplier_id"], target["supplier_id"]):
            continue
        r = (hit[1], target.get("is_active") is not False)
        if rank is None or r > rank:
            best, rank = {"supplier_id": target["supplier_id"], "name": target.get("name") or "", "code": target.get("code") or "",
                          "active": target.get("is_active") is not False, "why": hit[0], "sure": hit[1]}, r
    return best


def taken_message(name: str, hit: dict) -> str:
    off = "" if hit["active"] else " It is switched off — tick 'Show inactive' and switch it on."
    if hit["sure"]:
        return f"“{name}” is already on the supplier list as {hit['name']} ({hit['code']}) — {hit['why']}. Use that supplier instead of adding it again.{off}"
    return f"“{name}” looks like {hit['name']} ({hit['code']}), already on the supplier list — {hit['why']}. Use that supplier; add a new one only if it really is a different company.{off}"


def require_real_name(name: str, card: bool = False) -> None:
    """Never a PO, quotation or bill without a real supplier: 'Subscription', 'Online', 'Cash' … are refused."""
    if not is_placeholder(name):
        return
    shown = (name or "").strip() or "(blank)"
    if card:
        raise HTTPException(status_code=400, detail=f"“{shown}” is not a supplier — open Suppliers and rename this card to the company you are buying from, then try again")
    raise HTTPException(status_code=400, detail=f"“{shown}” is not a supplier — type the name of the company you are buying from (for a subscription: the company that sells it, as on its invoice)")
