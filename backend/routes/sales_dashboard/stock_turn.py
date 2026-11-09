# ruff: noqa: F403, F405
"""Stock Turn — product- and category-level stock-turn (inventory velocity)
for jewellery, computed branch-wise from live sales weight/pieces against an
admin-uploaded "Average Stock" and "Proposal Stock" (grams + pieces).

Formula (per user):
    stock_turn = ((sales_qty / days_in_range) * 365) / average_stock

Applied on WEIGHT (grams, `gross_wt`) — matching the user's worked example —
and on PIECES (`pcs`). Sales are NET of returns (return lines carry negative
gross_wt / pcs so a plain $sum yields the net figure).

The "Average Stock" and "Proposal Stock" are uploaded via an Excel template at
the branch + category + product level (collection `stock_turn_inventory`).
Category-level figures are a roll-up of that branch/category's products.

Branch scope: a director sees only the branch(es) they lead; HQ/SuperAdmin see
all — enforced via `get_user_allowed_branches` exactly like the drill-downs.
"""
from .core import *  # noqa: F401,F403

STOCK_INV_COL = "stock_turn_inventory"

# Report TTL cache — the all-branches roll-up is a CPU-bound aggregation that
# can cold-start slowly and 502 at the ingress under load. Mirrors the
# /v2/targets cache. Invalidated immediately on upload so a freshly-saved stock
# reflects on the next load.
import time as _st_time  # noqa: E402
from fastapi import Request as _Request  # noqa: E402
from helpers.session_auth import current_actor as _current_actor  # noqa: E402
_ST_REPORT_CACHE: Dict[str, tuple] = {}
_ST_VALUE_CACHE: Dict[str, tuple] = {}  # pt.173 — value-report (Value Turn) cache
_ST_SCRAP_CACHE: Dict[str, tuple] = {}  # pt.196 — scrap + old-jewellery panel cache
_ST_PURITY_CACHE: Dict[str, tuple] = {}  # pt.197.1 — purity-audit (data-quality) cache
_ST_REPORT_TTL = 900.0  # pt.269 — 15 min: every data change clears the cache anyway, and stale entries are served instantly while refreshing (SWR)

# pt.196 — background warmer. All users with the same branch access get identical
# report data, so the cache is keyed by resolved SCOPE (see _scope_sig) and a
# background task keeps the common presets + recently-used ranges hot, so the
# first open is instant instead of a ~25s cold aggregation.
import asyncio as _st_asyncio  # noqa: E402
_ST_WARM_REGISTRY: Dict[str, dict] = {}
_ST_WARM_ACCESS_TTL = 900.0      # keep-warm anything opened in the last 15 min
_ST_WARM_INTERVAL = 120.0        # refresh cadence (< the 300s cache TTL)
_ST_WARM_MAX = 60                # safety cap on entries refreshed per cycle
_ST_WARM_TASK = None
_ST_REWARM_TASK = None

# pt.269 — PERSISTENT snapshot of every computed report (Mongo), so the first
# open after a deploy/restart is served instantly from the last snapshot while
# a background recompute refreshes it (stale-while-revalidate). Cleared with
# the in-memory cache on every stock upload / settings change.
_ST_SNAPSHOT_COL = "stock_turn_report_cache"
_ST_INFLIGHT: set = set()


def _snapshot_kick(kind: str, ck: str, params: dict):
    """Recompute ONE entry in the background (deduped per key)."""
    key = f"{kind}|{ck}"
    if key in _ST_INFLIGHT:
        return

    async def _run():
        try:
            await _warm_one(kind, params)
        finally:
            _ST_INFLIGHT.discard(key)

    try:
        _ST_INFLIGHT.add(key)
        _st_asyncio.create_task(_run())
    except RuntimeError:
        _ST_INFLIGHT.discard(key)


async def _snapshot_load(ck: str):
    try:
        doc = await db[_ST_SNAPSHOT_COL].find_one({"_id": f"report|{ck}"}, {"payload": 1, "computed_at": 1})
        if doc and doc.get("payload"):
            import json as _json
            return float(doc.get("computed_at") or 0), _json.loads(doc["payload"])
    except Exception as e:
        logger.warning(f"[stock-turn] snapshot load failed: {e}")
    return None


async def _snapshot_save(ck: str, payload: dict, computed_at: float):
    try:
        import json as _json
        await db[_ST_SNAPSHOT_COL].replace_one(
            {"_id": f"report|{ck}"},
            {"_id": f"report|{ck}", "kind": "report", "ck": ck, "computed_at": computed_at,
             "payload": _json.dumps(payload, default=str)},
            upsert=True)
    except Exception as e:
        logger.warning(f"[stock-turn] snapshot save failed: {e}")


def _snapshot_clear():
    # Motor methods return Futures, not coroutines — wrap so create_task accepts it.
    async def _wipe():
        try:
            await db[_ST_SNAPSHOT_COL].delete_many({})
        except Exception:
            pass
    try:
        _st_asyncio.create_task(_wipe())
    except Exception:
        pass


def _with_cache_meta(payload: dict, computed_ts: float, served_from: str, ck: str) -> dict:
    """pt.270 — shallow copy + `cache_meta` so clients can show 'Figures as of
    HH:MM · refreshing…' and silently re-fetch once the background recompute lands.
    Never mutates the shared cached payload."""
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    uae = _dt.fromtimestamp(computed_ts, tz=_tz.utc) + _td(hours=4)
    return {**payload, "cache_meta": {
        "computed_at": uae.strftime("%Y-%m-%dT%H:%M:%S+04:00"),
        "computed_hhmm": uae.strftime("%H:%M"),
        "computed_ts": round(computed_ts, 3),
        "age_sec": int(max(0.0, _st_time.time() - computed_ts)),
        "served_from": served_from,
        "refreshing": f"report|{ck}" in _ST_INFLIGHT,
    }}


def _kick_rewarm():
    """pt.197 — after an upload/change clears the cache, immediately re-warm the
    common presets in the background so the numbers are hot again within seconds
    (deduped so rapid changes don't pile up)."""
    global _ST_REWARM_TASK
    if _ST_REWARM_TASK is not None and not _ST_REWARM_TASK.done():
        return
    try:
        _ST_REWARM_TASK = _st_asyncio.create_task(_prewarm_leadership())
    except RuntimeError:
        pass


def _clear_stock_turn_cache():
    _ST_REPORT_CACHE.clear()
    _ST_VALUE_CACHE.clear()
    _ST_SCRAP_CACHE.clear()
    _ST_PURITY_CACHE.clear()
    _snapshot_clear()  # pt.269 — persisted snapshots are stale too
    _kick_rewarm()   # pt.197 — warm-on-change: rebuild the common presets now


def _scope_sig(final) -> str:
    """Stable signature for a resolved branch scope so every user who can see the
    same branches shares ONE cache entry ('ALL' for full/HQ access)."""
    return "ALL" if final is None else ",".join(sorted(final))


def _register_warm(kind: str, dedupe_key: str, params: dict):
    _ST_WARM_REGISTRY[f"{kind}|{dedupe_key}"] = {
        "kind": kind, "ck": dedupe_key, "params": dict(params), "last": _st_time.time()}


def _uae_today():
    from datetime import datetime, timedelta
    return (datetime.utcnow() + timedelta(hours=4)).date()


def _preset_ranges():
    """Every quick-range the app offers (UAE time, matching what the UAE-based
    clients send): This Month (till yesterday — today's stock isn't uploaded yet) · Last Month · Last 90 Days · This Year."""
    from datetime import timedelta
    t = _uae_today()
    first_this = t.replace(day=1)
    last_prev = first_this - timedelta(days=1)
    first_prev = last_prev.replace(day=1)
    s = lambda d: d.isoformat()
    tm_end = max(first_this, t - timedelta(days=1))   # pt.480
    return [(s(first_this), s(tm_end)), (s(first_prev), s(last_prev)),
            (s(t - timedelta(days=89)), s(t)), (s(t.replace(month=1, day=1)), s(t))]


def _prev_window(f: str, t: str):
    """Equal-length window immediately before [f, t] — the app fetches it for the
    trend arrows, so it must be warm too."""
    from datetime import date, timedelta
    d1, d2 = date.fromisoformat(f), date.fromisoformat(t)
    p_to = d1 - timedelta(days=1)
    p_from = p_to - timedelta(days=(d2 - d1).days)
    return p_from.isoformat(), p_to.isoformat()


_ST_CACHE_BY_KIND = None  # (reserved)


def _cache_for(kind):
    return {"report": _ST_REPORT_CACHE, "value": _ST_VALUE_CACHE, "scrap": _ST_SCRAP_CACHE,
            "purity": _ST_PURITY_CACHE}.get(kind)


async def _warm_one(kind: str, params: dict):
    try:
        if kind == "report":
            await get_stock_turn_report(refresh=True, **params)
        elif kind == "value":
            await stock_turn_value_report(refresh=True, **params)
        elif kind == "scrap":
            await list_scrap_snapshots(refresh=True, **params)
        elif kind == "purity":
            await stock_turn_purity_audit(refresh=True, **params)
    except Exception:
        pass


async def _prewarm_leadership(skip_fresh: bool = False):
    # Warm the leadership (superadmin) scope across EVERY quick range (+ Till Date
    # and each range's previous window for the trend arrows) for report +
    # value-report + scrap + purity, so the first open after a deploy is hot.
    # skip_fresh (boot path): a persisted snapshot younger than 12 h is simply
    # hydrated into memory instead of recomputed — every data change clears the
    # snapshots, so an existing one is still correct and the CPU is spared.
    ranges = _preset_ranges()
    try:
        first = await db[DAILY_STOCK_COL].find({}, {"_id": 0, "date": 1}).sort("date", 1).limit(1).to_list(1)
        fd = (first[0].get("date") if first else None)
        if fd and (fd, _uae_today().isoformat()) not in ranges:
            ranges.append((str(fd)[:10], _uae_today().isoformat()))
    except Exception:
        pass

    async def _warm_report(f, t):
        ck = f"ALL|{f}|{t}|None"
        if skip_fresh:
            snap = await _snapshot_load(ck)
            if snap and (_st_time.time() - snap[0]) < 12 * 3600:
                _ST_REPORT_CACHE[ck] = snap
                return
        await _warm_one("report", {"employee_id": "superadmin", "from_date": f, "to_date": t, "branch": None, "category": None})

    for (f, t) in ranges:
        await _warm_report(f, t)
        try:
            pf, pt = _prev_window(f, t)
            await _warm_report(pf, pt)
        except Exception:
            pass
        await _warm_one("value", {"employee_id": "superadmin", "from_date": f, "to_date": t, "branch": None})
        await _warm_one("scrap", {"employee_id": "superadmin", "from_date": f, "to_date": t, "branch": None})
        await _warm_one("purity", {"employee_id": "superadmin", "from_date": f, "to_date": t})
        await _st_asyncio.sleep(1)


async def _warm_loop():
    await _st_asyncio.sleep(3)
    try:
        await _prewarm_leadership(skip_fresh=True)
    except Exception:
        pass
    while True:
        try:
            await _st_asyncio.sleep(_ST_WARM_INTERVAL)
            now = _st_time.time()
            done = 0
            for k, e in list(_ST_WARM_REGISTRY.items()):
                idle = now - e["last"]
                if idle >= _ST_WARM_ACCESS_TTL:
                    _ST_WARM_REGISTRY.pop(k, None)     # drop queries nobody opened lately
                    continue
                # Only refresh entries whose cache is MISSING or about to expire,
                # so we don't re-run heavy aggregations that are still fresh.
                cache = _cache_for(e["kind"])
                hit = cache.get(e["ck"]) if cache is not None else None
                age = (now - hit[0]) if hit else 1e9
                if age >= (_ST_REPORT_TTL - _ST_WARM_INTERVAL) and done < _ST_WARM_MAX:
                    await _warm_one(e["kind"], e["params"])   # serial → no DB burst
                    done += 1
        except Exception:
            pass


def _ensure_warmer_started():
    global _ST_WARM_TASK
    if _ST_WARM_TASK is None:
        try:
            _ST_WARM_TASK = _st_asyncio.create_task(_warm_loop())
        except RuntimeError:
            pass


def _cat_label(article_type: Optional[str]) -> str:
    """Map the reliable `article_type` code to the app's canonical category
    label (uppercased). The raw `category` field is legacy/polluted (holds
    collection/origin values like UAE, KUWAITI, CASTING), so we never group on
    it — we use article_type, matching the Sales Dashboard everywhere else."""
    at = (article_type or "").strip().upper()
    return (ARTICLE_LABELS.get(at) or at or "OTHER").upper()


# pt.105 — Diamond Jewellery is measured in CARATS (stone weight), not grams.
# Only Diamond Jewellery (DJW) switches unit; every other line stays in grams.
# The carat weight counted is `diamond_carat` (diamonds only, per user).
CARAT_CATEGORIES = {"DIAMOND JEWELLERY"}
CARAT_ARTICLE_TYPES = {"DJW"}

# pt.126.12 — studded categories are valued by COST (AED), not weight. The
# standard drill-down keeps its gram/carat columns for these but ALSO shows
# value columns (Sold Cost / Avg Stock Cost / raw Value Turn), using the same
# formula as the Value Turn view (Cost of Sale ÷ Average Stock Value).
STUDDED_LABELS = {_cat_label(c) for c in STUDDED_TYPES}

# pt.194 — "Old jewellery" (customer's exchanged / old pieces) is named with the
# standalone word OLD, e.g. "22 KARAT OLD UD BANGLE", "18 KARAT OLD DMD PENDANT"
# (the \b word boundary never matches GOLD). It is EXCLUDED from every Stock-Turn
# velocity view AND from each category's Average-Stock / turn math, then surfaced
# ONLY in the Old-Gold / Scrap panel. Platinum has no karat — all platinum is
# fineness 950 — so its purity collapses to a single "PT950" bucket (the source
# data carries spurious 18K/22K/24K/OTHER values for platinum).
import re as _re  # noqa: E402
_OLD_WORD_RE = _re.compile(r"\bOLD\b")
_OLD_MONGO_REGEX = r"\bOLD\b"            # PCRE word-boundary, used in $regexMatch
PLATINUM_LABEL = _cat_label("PTJW")     # "PLATINUM JEWELLERY"


# pt.301 — a per-item stock report sometimes carries a GROUP / sub-total line whose
# "product" is just the category label ("UNCUT JEWELLERY", "DIAMOND JEWELLERY" …).
# It has no karat → it landed in the OTHER purity bucket and double-counted the
# category's stock (user: "OTHER is simply adding up in the above category").
_GROUP_ROW_RE = _re.compile(
    r"^(UNCUT|DIAMOND|PRECIOUS(\s+STONE)?|PLATINUM|GOLD|SILVER|STUDDED|POLKI|KUNDAN)"
    r"(\s+(DIAMOND|STONE))?(\s+(JEWELLERY|JEWELRY|JEWELS|ORNAMENTS|TOTAL))?$"
)


def _is_group_total_row(name) -> bool:
    n = _re.sub(r"\s+", " ", (name or "").strip().upper())
    return bool(n) and bool(_GROUP_ROW_RE.match(n))


async def purge_group_rows_from_snapshots() -> dict:
    """pt.301 — one-off / idempotent hygiene: strip category-label lines (see
    `_is_group_total_row`) out of every stored daily stock snapshot and correct the
    document totals they inflated. Safe to run on every boot (no-op once clean)."""
    fixed = 0
    removed = 0
    async for d in db[DAILY_STOCK_COL].find({"products.0": {"$exists": True}},
                                            {"_id": 1, "products": 1, "gross_wt": 1, "net_wt": 1, "qty": 1, "lines": 1, "purchase_amount": 1}):
        prods = d.get("products") or []
        bad = [p for p in prods if _is_group_total_row(p.get("product"))]
        if not bad:
            continue
        keep = [p for p in prods if not _is_group_total_row(p.get("product"))]
        upd = {
            "products": keep,
            "gross_wt": round(float(d.get("gross_wt") or 0) - sum(float(p.get("gross_wt") or 0) for p in bad), 3),
            "net_wt": round(float(d.get("net_wt") or 0) - sum(float(p.get("net_wt") or 0) for p in bad), 3),
            "qty": round(float(d.get("qty") or 0) - sum(float(p.get("qty") or 0) for p in bad), 2),
            "purchase_amount": round(float(d.get("purchase_amount") or 0) - sum(float(p.get("purchase_amount") or 0) for p in bad), 3),
            "lines": max(int(d.get("lines") or 0) - len(bad), len(keep)),
            "group_rows_purged": [p.get("product") for p in bad],
        }
        await db[DAILY_STOCK_COL].update_one({"_id": d["_id"]}, {"$set": upd})
        fixed += 1
        removed += len(bad)
    if fixed:
        _snapshot_clear()
    return {"snapshots_fixed": fixed, "group_rows_removed": removed}


def _is_old_jewellery(name) -> bool:
    return bool(_OLD_WORD_RE.search((name or "").upper()))


def _norm_purity(cat_label, purity) -> str:
    """Platinum → single 'PT950' bucket; every other category keeps its purity."""
    if cat_label == PLATINUM_LABEL:
        return "PT950"
    return (str(purity or "").strip().upper()) or "—"


def _cat_unit(cat: Optional[str]) -> str:
    return "ct" if (cat or "").strip().upper() in CARAT_CATEGORIES else "g"


# Per-row weight expression for aggregations: DJW contributes diamond carats,
# everything else contributes gross grams. Sums stay NET of returns (return
# lines carry negative values).
_SALES_WT_EXPR = {"$sum": {"$cond": [
    {"$eq": ["$article_type", "DJW"]},
    {"$ifNull": ["$diamond_carat", 0]},
    {"$ifNull": ["$gross_wt", 0]},
]}}


# pt.106 — configurable healthy-turn GOALS per group. Diamonds move slower than
# gold and coins faster, so one fixed target no longer fits all. Admins set
# these in the portal; the mobile app reads them. They drive the on-screen
# velocity colours, the alert bands, and the template's proposal prefill.
_ST_SETTINGS_KEY = "stock_turn_settings"
# pt.126.1 — value/weight Turn Health colour cutoffs (admin-configurable). The
# Value-turn (studded) is a small raw ratio while the Weight-turn (gold) can be
# large, so each basis carries its own green/amber cutoff:
#   turn ≥ green → 🟢 healthy · amber ≤ turn < green → 🟡 watch · below → 🔴 slow
# pt.348 — Monday trailing digest (WhatsApp + in-app + e-mail): store Directors get their stores, extra_ids get the chain
_TRAILING_DIGEST_DEFAULTS = {"enabled": True, "pct": 25.0, "hour_uae": 10, "minute_uae": 30, "top_n": 10, "days": 30, "extra_ids": []}
_ST_SETTINGS_DEFAULTS = {
    "jewellery_turn": 4.0, "coins_turn": 6.0, "diamond_turn": 2.0,
    "value_turn_green": 0.15, "value_turn_amber": 0.05,
    "weight_turn_green": 1.0, "weight_turn_amber": 0.4,
    "diff_amber_pct": 10.0,
    "overstock_pct": 25.0,
    "old_stock_days": 90.0,
}
_ST_SETTINGS_ADMIN_ROLES = {"superadmin", "coo", "chairman", "md", "hr"}


async def _is_goal_admin(employee_id: Optional[str]) -> bool:
    """pt.361 — who may set turn goals / targets: SuperAdmin, plus anyone granted the Stock Turn "set_targets" action in the
    Permission Center (per user or per role). Role alone (COO / MD / Chairman / HR) no longer qualifies."""
    if not employee_id:
        return False
    from helpers.permissions import DEFAULT_RBAC_PERMISSIONS, is_full_access
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not u:
        return False
    role = (u.get("role") or "employee").lower()
    if is_full_access(employee_id, role):
        return True
    ov = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0, "permissions": 1})
    perms = ((ov or {}).get("permissions") or {}).get("stock_turn")
    if perms is not None:
        return "set_targets" in perms
    merged = dict(DEFAULT_RBAC_PERMISSIONS.get(role, {}))
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0, "permissions": 1})
    if saved and "permissions" in saved:
        merged.update(saved["permissions"])
    return "set_targets" in (merged.get("stock_turn") or [])


# ---------------------------------------------------------------------------
# pt.349 — Target history: every change to turn goals / targets is logged with a before + after snapshot
# (one entry per save — the portal passes the same save_id to both PUTs) and can be restored in one tap.
# ---------------------------------------------------------------------------
_ST_HISTORY_COL = "stock_turn_target_history"
_ST_TARGET_KEYS = ["jewellery_turn", "coins_turn", "diamond_turn", "diamond_aed_per_ct_override", "value_turn_green", "value_turn_amber",
                   "weight_turn_green", "weight_turn_amber", "old_stock_days", "diff_amber_pct", "diff_thresholds", "branch_targets",
                   "branch_type_targets", "branch_type_karat_targets", "custom_product_types", "branch_proposal", "branch_proposal_val",
                   "overstock_pct", "trailing_digest"]
_ST_KEY_LABELS = {"jewellery_turn": "Jewellery turn goal", "coins_turn": "Coins turn goal", "diamond_turn": "Diamond turn goal",
                  "diamond_aed_per_ct_override": "Diamond AED/ct", "value_turn_green": "Value turn green", "value_turn_amber": "Value turn amber",
                  "weight_turn_green": "Weight turn green", "weight_turn_amber": "Weight turn amber", "old_stock_days": "Old-stock days",
                  "diff_amber_pct": "Global diff %", "diff_thresholds": "Diff %", "branch_targets": "Store target", "branch_type_targets": "Type target",
                  "branch_type_karat_targets": "Karat target", "custom_product_types": "Product types", "branch_proposal": "Proposal (wt)",
                  "branch_proposal_val": "Proposal (AED)", "overstock_pct": "Overstock %", "trailing_digest": "Monday digest"}


def _targets_snapshot(doc: Optional[dict]) -> dict:
    doc = doc or {}
    snap = {k: doc[k] for k in _ST_TARGET_KEYS if k in doc}
    if isinstance(snap.get("trailing_digest"), dict):
        snap["trailing_digest"] = {k: v for k, v in snap["trailing_digest"].items() if k != "last_sent"}
    return snap


def _flatten_targets(snap: dict) -> dict:
    out: dict = {}

    def walk(prefix: str, v):
        if isinstance(v, dict):
            for k2, v2 in v.items():
                walk(f"{prefix} › {k2}" if prefix else str(k2), v2)
        elif isinstance(v, list):
            out[prefix] = ", ".join(sorted(str(x.get("label") if isinstance(x, dict) else x) for x in v)) or "—"
        else:
            out[prefix] = v
    for k in _ST_TARGET_KEYS:
        if k in snap:
            walk(k, snap[k])
    return out


def _fmt_target_val(v) -> str:
    if v is None or v == "" or v == {}:
        return "—"
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def _diff_lines(before: dict, after: dict) -> list:
    fb, fa = _flatten_targets(before), _flatten_targets(after)
    lines = []
    for path in sorted(set(fb) | set(fa)):
        b, a = fb.get(path), fa.get(path)
        if b == a:
            continue
        top, _, rest = path.partition(" › ")
        rest = rest.replace(" › ", " › ")
        lines.append(f"{_ST_KEY_LABELS.get(top, top)}{(' ' + rest) if rest else ''}: {_fmt_target_val(b)} → {_fmt_target_val(a)}")
    return lines


async def _record_target_history(before_doc: Optional[dict], employee_id: str, source: str, save_id: Optional[str] = None, note: str = "") -> Optional[dict]:
    """Compare the settings doc before this change with the stored doc now; log one history entry (merged by save_id)."""
    after_doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}
    before, after = _targets_snapshot(before_doc), _targets_snapshot(after_doc)
    lines = _diff_lines(before, after)
    if not lines and not note:
        return None
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1}) or {}
    now = datetime.now(timezone.utc).isoformat()
    if save_id:
        existing = await db[_ST_HISTORY_COL].find_one({"save_id": save_id}, {"_id": 0, "history_id": 1, "changes": 1})
        if existing:
            await db[_ST_HISTORY_COL].update_one({"save_id": save_id}, {"$set": {"after": after, "at": now, "changes": (existing.get("changes") or []) + lines}})
            return await db[_ST_HISTORY_COL].find_one({"save_id": save_id}, {"_id": 0})
    entry = {"history_id": str(uuid.uuid4()), "save_id": save_id or None, "at": now, "by": employee_id, "by_name": u.get("name") or employee_id,
             "source": source, "note": note, "changes": lines, "before": before, "after": after}
    await db[_ST_HISTORY_COL].insert_one(entry)
    entry.pop("_id", None)
    return entry


async def _get_turn_settings() -> dict:
    global _CUSTOM_PTYPES
    doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}
    # pt.347 — admin-defined product types must be known before the per-type targets below are validated
    _CUSTOM_PTYPES = _clean_custom_ptypes(doc.get("custom_product_types"))
    out = dict(_ST_SETTINGS_DEFAULTS)
    out["custom_product_types"] = [{"code": c, "label": l, "keywords": list(k)} for c, l, k in _CUSTOM_PTYPES]
    out["product_types"] = _product_types_payload()
    out["fixed_karats"] = {k: list(v) for k, v in _FIXED_KARATS.items()}
    out["trailing_digest"] = {**_TRAILING_DIGEST_DEFAULTS, **(doc.get("trailing_digest") or {})}   # pt.348
    for k in list(out.keys()):
        try:
            v = float(doc.get(k))
            if v > 0:
                out[k] = round(v, 3)
        except (TypeError, ValueError):
            pass
    # pt.106 — optional admin override for the diamond AED/carat valuation.
    # 0 (or unset) means "use the auto-derived rate from sales history".
    try:
        ov = float(doc.get("diamond_aed_per_ct_override") or 0)
        out["diamond_aed_per_ct_override"] = round(ov, 2) if ov > 0 else 0.0
    except (TypeError, ValueError):
        out["diamond_aed_per_ct_override"] = 0.0
    # pt.197 — optional ERP invoice deep-link template. When set (e.g.
    # "https://erp.example.com/invoice/{invoice_no}"), the Purity Data Alert
    # drill-down turns each invoice number into a real clickable link.
    _erp = doc.get("erp_invoice_url")
    out["erp_invoice_url"] = _erp.strip() if isinstance(_erp, str) else ""
    # pt.160.1 — per-store × per-category turn targets (Value-Turn scale). Shape:
    # { "<BRANCH>": { "<CODE>": target_float } }. A branch+category with a
    # target colours its Value-Turn cell against that target; otherwise the
    # global green/amber cutoffs apply.
    bt_raw = doc.get("branch_targets") or {}
    bt: Dict[str, dict] = {}
    if isinstance(bt_raw, dict):
        for br, cats in bt_raw.items():
            if not isinstance(cats, dict):
                continue
            nb = normalize_branch(br) or br
            keep = {}
            for code, val in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES:
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    continue
                if fv > 0:
                    keep[c] = round(fv, 3)
            if keep:
                bt[nb] = keep
    out["branch_targets"] = bt
    # pt.169 — per-store × category PROPOSED stock (grams / carat), entered in the
    # Turn Goals dialog. Shape: { "<BRANCH>": { "<CODE>": proposed_float } }.
    bp_raw = doc.get("branch_proposal") or {}
    bp: Dict[str, dict] = {}
    if isinstance(bp_raw, dict):
        for br, cats in bp_raw.items():
            if not isinstance(cats, dict):
                continue
            nb = normalize_branch(br) or br
            keep = {}
            for code, val in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES:
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    continue
                if fv > 0:
                    keep[c] = round(fv, 3)
            if keep:
                bp[nb] = keep
    out["branch_proposal"] = bp
    # pt.171 — per-store × STUDDED-category PROPOSED stock VALUE (AED). Diamond /
    # Precious / Uncut / Platinum carry both a weight/carat proposal (above) AND
    # an AED value proposal. Shape: { "<BRANCH>": { "<CODE>": aed_float } }.
    bpv_raw = doc.get("branch_proposal_val") or {}
    bpv: Dict[str, dict] = {}
    if isinstance(bpv_raw, dict):
        for br, cats in bpv_raw.items():
            if not isinstance(cats, dict):
                continue
            nb = normalize_branch(br) or br
            keep = {}
            for code, val in cats.items():
                c = str(code).strip().upper()
                if c not in STUDDED_CODES:
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    continue
                if fv > 0:
                    keep[c] = round(fv, 2)
            if keep:
                bpv[nb] = keep
    out["branch_proposal_val"] = bpv
    # pt.162 — per-store × category × product-TYPE targets. Shape:
    # { "<BRANCH>": { "<CODE>": { "<PTYPE>": target_float } } }.
    btt_raw = doc.get("branch_type_targets") or {}
    btt: Dict[str, dict] = {}
    if isinstance(btt_raw, dict):
        for br, cats in btt_raw.items():
            if not isinstance(cats, dict):
                continue
            nb = normalize_branch(br) or br
            keep_cats: Dict[str, dict] = {}
            for code, types in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES or not isinstance(types, dict):
                    continue
                keep_t = {}
                for pt, val in types.items():
                    pc = str(pt).strip().upper()
                    if pc not in _ptype_codes():
                        continue
                    try:
                        fv = float(val)
                    except (TypeError, ValueError):
                        continue
                    if fv > 0:
                        keep_t[pc] = round(fv, 3)
                if keep_t:
                    keep_cats[c] = keep_t
            if keep_cats:
                btt[nb] = keep_cats
    out["branch_type_targets"] = btt
    # pt.227 — per-store × category × product-TYPE × KARAT targets. Shape:
    # { "<BRANCH>": { "<CODE>": { "<PTYPE>": { "<KARAT>": target_float } } } }.
    # A finer 4th dimension under a product type (e.g. 18K vs 14K Necklace).
    btk_raw = doc.get("branch_type_karat_targets") or {}
    btk: Dict[str, dict] = {}
    if isinstance(btk_raw, dict):
        for br, cats in btk_raw.items():
            if not isinstance(cats, dict):
                continue
            nb = normalize_branch(br) or br
            keep_cats: Dict[str, dict] = {}
            for code, types in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES or not isinstance(types, dict):
                    continue
                keep_types: Dict[str, dict] = {}
                for pt, karats in types.items():
                    pc = str(pt).strip().upper()
                    if pc not in _ptype_codes() or not isinstance(karats, dict):
                        continue
                    keep_k = {}
                    for kar, val in karats.items():
                        kc = str(kar).strip().upper()
                        if not kc:
                            continue
                        try:
                            fv = float(val)
                        except (TypeError, ValueError):
                            continue
                        if fv > 0:
                            keep_k[kc] = round(fv, 3)
                    if keep_k:
                        keep_types[pc] = keep_k
                if keep_types:
                    keep_cats[c] = keep_types
            if keep_cats:
                btk[nb] = keep_cats
    out["branch_type_karat_targets"] = btk
    # pt.160.1 — per-category "amber jump" thresholds for the upload Preview Diff.
    dt_raw = doc.get("diff_thresholds") or {}
    dt: Dict[str, float] = {}
    if isinstance(dt_raw, dict):
        for code, val in dt_raw.items():
            c = str(code).strip().upper()
            if c not in DAILY_STOCK_CODES:
                continue
            try:
                fv = float(val)
            except (TypeError, ValueError):
                continue
            if fv > 0:
                dt[c] = round(fv, 2)
    out["diff_thresholds"] = dt
    # pt.167 — per-branch WhatsApp number for the Old-Gold click-to-send. Stored
    # as entered (normalised to intl at send). { "<BRANCH>": "<number>" }.
    bw_raw = doc.get("branch_whatsapp") or {}
    bw: Dict[str, str] = {}
    if isinstance(bw_raw, dict):
        for br, num in bw_raw.items():
            nb = normalize_branch(br) or br
            s = str(num or "").strip()
            if s:
                bw[nb] = s
    out["branch_whatsapp"] = bw
    return out


def _turn_goal(category: str, settings: dict) -> float:
    u = (category or "").strip().upper()
    if u == "GOLD COINS & BARS":
        return settings.get("coins_turn", 6.0)
    if u == "DIAMOND JEWELLERY":
        return settings.get("diamond_turn", 2.0)
    return settings.get("jewellery_turn", 4.0)


def _branch_target(branch: str, code: str, settings: dict):
    """pt.160.1 — resolved per-store×category turn target (or None → use global
    health cutoffs)."""
    t = ((settings.get("branch_targets") or {}).get(branch) or {}).get((code or "").strip().upper())
    try:
        t = float(t)
    except (TypeError, ValueError):
        return None
    return t if t > 0 else None


def _branch_proposal(branch: str, code: str, settings: dict):
    """pt.169 — resolved per-store×category PROPOSED stock (grams/carat) or None."""
    v = ((settings.get("branch_proposal") or {}).get(branch) or {}).get((code or "").strip().upper())
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _branch_proposal_val(branch: str, code: str, settings: dict):
    """pt.171 — resolved per-store×category PROPOSED stock VALUE (AED) or None."""
    v = ((settings.get("branch_proposal_val") or {}).get(branch) or {}).get((code or "").strip().upper())
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _branch_type_target(branch: str, code: str, ptype: str, settings: dict):
    """pt.162 — resolved per-store×category×product-type target (or None)."""
    t = (((settings.get("branch_type_targets") or {}).get(branch) or {}).get((code or "").strip().upper()) or {}).get((ptype or "").strip().upper())
    try:
        t = float(t)
    except (TypeError, ValueError):
        return None
    return t if t > 0 else None


def _branch_type_karat_target(branch: str, code: str, ptype: str, karat: str, settings: dict):
    """pt.227 — resolved per-store×category×product-type×KARAT target (or None)."""
    t = ((((settings.get("branch_type_karat_targets") or {}).get(branch) or {})
          .get((code or "").strip().upper()) or {})
         .get((ptype or "").strip().upper()) or {}).get((karat or "").strip().upper())
    try:
        t = float(t)
    except (TypeError, ValueError):
        return None
    return t if t > 0 else None


def _band_for_target(turn, target):
    """Green ≥ target, amber ≥ half, red below (None when turn unknown)."""
    if turn is None:
        return None
    if turn >= target:
        return "green"
    if turn >= target / 2:
        return "amber"
    return "red"


def _turn_health(turn, basis: str, settings: dict):
    """Map a raw value/weight turn to a health band using the admin cutoffs.
    Returns 'green' | 'amber' | 'red' | None (when turn is unknown)."""
    if turn is None:
        return None
    if basis == "value":
        g = settings.get("value_turn_green", 0.15)
        a = settings.get("value_turn_amber", 0.05)
    else:
        g = settings.get("weight_turn_green", 1.0)
        a = settings.get("weight_turn_amber", 0.4)
    if turn >= g:
        return "green"
    if turn >= a:
        return "amber"
    return "red"


def _turn_health_for(turn, basis: str, branch: str, code: str, settings: dict):
    """pt.160.1 — health band using this store's own target when set (green ≥
    target, amber ≥ half, red below), else the global cutoffs."""
    t = _branch_target(branch, code, settings)
    if t is not None:
        return _band_for_target(turn, t)
    return _turn_health(turn, basis, settings)


def _iso_to_ddmmyyyy(iso: str) -> str:
    try:
        y, m, d = str(iso)[:10].split("-")
        return f"{d}/{m}/{y}"
    except Exception:
        return iso or ""


# ---------------------------------------------------------------------------
# Scope helper — mirrors purity_pivot._scoped_branch_filter.
# ---------------------------------------------------------------------------
async def _stock_view_all(employee_id: str) -> bool:
    """True when the caller's effective `stock_turn` RBAC actions include `view_all`."""
    from helpers.module_scope import _effective_actions
    u = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "role": 1})
    if not u:
        return False
    return "view_all" in (await _effective_actions(str(employee_id), (u.get("role") or "").lower(), "stock_turn"))


async def _stock_scope(employee_id: Optional[str], branch: Optional[str]):
    """Resolve the caller's allowed branch set + a Mongo clause for
    `sales_invoices.branch`.

    Returns (final_canon:set|None, mongo_clause:dict|None):
      • final_canon = None → all branches (HQ/management)
      • final_canon = {"KARAMA", ...} → only these
      • mongo_clause = {"$in": [...spelling variants...]} or None (all)
    Raises 403 if `branch` requests something outside scope.
    """
    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)
    # pt.278 — Stock Turn "View All (all stores)" RBAC tick (Permission Center → Stock Turn →
    # view_all, per role or per employee) lifts the station/directorship scope for THIS module
    # only — e.g. the HO Procurement manager needs the chain-wide stock picture without
    # widening his sales-target / CRM scope (can_view_all_branches would do that).
    if allowed is not None and employee_id and await _stock_view_all(employee_id):
        allowed = None
    allowed_norm = {normalize_branch(b) for b in allowed} if allowed is not None else None

    requested = None
    if branch:
        requested = {normalize_branch(b) for b in branch.split(",") if b.strip()}
        if allowed_norm is not None and not requested.issubset(allowed_norm):
            raise HTTPException(status_code=403, detail="Requested branches outside your scope.")

    final = requested if requested is not None else allowed_norm
    if final is None:
        return None, None
    expanded = set()
    for cn in final:
        expanded.update(get_all_variants(cn))
    return final, ({"$in": list(expanded)} if expanded else {"$in": ["__none__"]})


def _parse_range(from_date: str, to_date: str):
    from datetime import date as _date
    try:
        d1 = _date.fromisoformat(str(from_date)[:10])
        d2 = _date.fromisoformat(str(to_date)[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid from_date / to_date. Expected YYYY-MM-DD.")
    if d2 < d1:
        d1, d2 = d2, d1
    days = (d2 - d1).days + 1
    return d1.isoformat(), d2.isoformat(), days


def _turn(sales_qty: float, days: int, avg_stock: float):
    """((sales/days)*365)/avg_stock — None when avg_stock not set (>0)."""
    if not avg_stock or avg_stock <= 0:
        return None
    annualized = (sales_qty / days) * 365 if days else 0.0
    return round(annualized / avg_stock, 2)


def _annualized(sales_qty: float, days: int):
    return round((sales_qty / days) * 365, 3) if days else 0.0


# ---------------------------------------------------------------------------
# REPORT — the computed stock-turn view (product + category, branch-wise).
# ---------------------------------------------------------------------------
@router.get("/stock-turn/report")
async def get_stock_turn_report(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    from_date: str = Query(..., description="YYYY-MM-DD (inclusive)"),
    to_date: str = Query(..., description="YYYY-MM-DD (inclusive)"),
    branch: Optional[str] = Query(None, description="Optional CSV of branches on top of role scope"),
    category: Optional[str] = Query(None, description="Optional exact category filter"),
    refresh: bool = Query(False, include_in_schema=False),
):
    _ensure_warmer_started()
    final, clause = await _stock_scope(employee_id, branch)
    d_from, d_to, days = _parse_range(from_date, to_date)
    settings = await _get_turn_settings()
    cat_filter = category.strip().upper() if category else None

    # pt.196 — cache keyed by resolved SCOPE (not employee_id) so every user with
    # the same branch access shares one warm entry; the warmer keeps it hot.
    _ck = f"v480|{_scope_sig(final)}|{d_from}|{d_to}|{cat_filter}"   # pt.480 — schema tag busts pre-closing-stock snapshots
    _params = {"employee_id": employee_id, "from_date": from_date, "to_date": to_date, "branch": branch, "category": category}
    _register_warm("report", _ck, _params)
    if not refresh:
        _hit = _ST_REPORT_CACHE.get(_ck)
        if _hit:
            if (_st_time.time() - _hit[0]) >= _ST_REPORT_TTL:
                _snapshot_kick("report", _ck, _params)   # pt.269 — serve stale, refresh in background
            return _with_cache_meta(_hit[1], _hit[0], "memory", _ck)
        _snap = await _snapshot_load(_ck)                 # pt.269 — cold process → last persisted snapshot
        if _snap:
            _ST_REPORT_CACHE[_ck] = _snap
            if (_st_time.time() - _snap[0]) >= _ST_REPORT_TTL:
                _snapshot_kick("report", _ck, _params)
            return _with_cache_meta(_snap[1], _snap[0], "snapshot", _ck)

    match: Dict = {"date": {"$gte": d_from, "$lte": d_to}}
    if clause:
        match["branch"] = clause

    pipeline = [
        {"$match": match},
        {"$addFields": {"_eff": _EFF_SALES_CODE_EXPR}},
        {"$group": {
            "_id": {"branch": "$branch", "article_type": "$_eff", "purity": "$purity", "product": "$product"},
            "sales_wt": _SALES_WT_EXPR,
            "sales_pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
            "cost": {"$sum": {"$subtract": [{"$ifNull": ["$net_amount", 0]}, {"$ifNull": ["$profit", 0]}]}},
        }},
    ]

    # key = (branch_canon, CATEGORY_LABEL, PURITY_UPPER, PRODUCT_UPPER) → aggregate
    sales_map: Dict[tuple, dict] = {}
    async for r in db.sales_invoices.aggregate(pipeline):
        _id = r["_id"]
        b = normalize_branch(_id.get("branch") or "")
        cat = _cat_label(_id.get("article_type"))
        prod = (_id.get("product") or "").strip().upper()
        if not b or not prod:
            continue
        if _is_old_jewellery(prod):            # pt.194 — old/exchanged pieces never enter velocity
            continue
        pur = _canonical_purity(cat, prod, _id.get("purity"))   # pt.194 platinum→PT950 · pt.195 name-authoritative karat
        if cat_filter and cat != cat_filter:
            continue
        k = (b, cat, pur, prod)
        cur = sales_map.get(k)
        if cur:
            cur["sales_wt"] = round(cur["sales_wt"] + (r.get("sales_wt") or 0), 3)
            cur["sales_pcs"] += int(r.get("sales_pcs") or 0)
            cur["cost"] = round(cur["cost"] + (r.get("cost") or 0), 2)
        else:
            sales_map[k] = {
                "sales_wt": round(r.get("sales_wt") or 0, 3),
                "sales_pcs": int(r.get("sales_pcs") or 0),
                "cost": round(r.get("cost") or 0, 2),
            }

    # Inventory (avg + proposal stock) in scope.
    inv_q: Dict = {}
    if final is not None:
        inv_q["branch"] = {"$in": [normalize_branch(b) for b in final]}
    if cat_filter:
        inv_q["category"] = cat_filter
    inv_map: Dict[tuple, dict] = {}
    async for d in db[STOCK_INV_COL].find(inv_q, {"_id": 0}):
        _pname = (d.get("product") or "").strip().upper()
        if _is_old_jewellery(_pname):          # pt.194 — old pieces excluded from velocity
            continue
        _clbl = (d.get("category") or "").strip().upper()
        key = (normalize_branch(d.get("branch") or ""), _clbl,
               _canonical_purity(_clbl, _pname, d.get("purity")), _pname)
        inv_map[key] = d

    # pt.126.8 — Auto-fill Average Stock from the daily current-stock uploads,
    # now down to PER-PRODUCT & PER-PURITY (the daily files carry product rows
    # with the purity in the name). Average = Σ(daily) ÷ days uploaded. Gold/
    # Precious/Uncut/Platinum use gross_wt (grams); Diamond weight uses carats
    # (from the file's 'Diamond Ct' column). Pieces fill for every category.
    # daily_prod is per (branch, category, PRODUCT_UPPER); daily_avg keeps the
    # category total as a fallback for old snapshots that lack the products list.
    daily_q: Dict = {"date": {"$gte": d_from, "$lte": d_to}}
    if clause:
        daily_q["branch"] = clause
    daily_avg: Dict[tuple, dict] = {}
    daily_avg_by_date: Dict[tuple, dict] = {}
    daily_prod: Dict[tuple, dict] = {}
    _cat_dates: Dict[tuple, set] = {}
    _yield_n = 0
    async for doc in db[DAILY_STOCK_COL].find(
        daily_q, {"_id": 0, "branch": 1, "article_type": 1, "date": 1, "gross_wt": 1, "qty": 1, "purchase_amount": 1, "products": 1}
    ):
        _yield_n += 1
        if _yield_n % 40 == 0:
            await _st_asyncio.sleep(0)   # pt.270 — let other requests through during a long recompute (this is the CPU-heavy loop)
        b_ = normalize_branch(doc.get("branch") or "")
        cat_ = _cat_label(doc.get("article_type"))
        dt_ = doc.get("date")
        _cat_dates.setdefault((b_, cat_), set()).add(dt_)
        _dab = daily_avg_by_date.setdefault((b_, cat_), {}).setdefault(dt_, [0.0, 0.0, 0.0])   # pt.480 — [wt, qty, value] per day
        _dab[0] += float(doc.get("gross_wt") or 0)
        _dab[1] += float(doc.get("qty") or 0)
        _dab[2] += float(doc.get("purchase_amount") or 0)
        ct = daily_avg.setdefault((b_, cat_), {"gwt": 0.0, "qty": 0.0, "pur": 0.0, "is_carat": cat_ in CARAT_CATEGORIES})
        ct["gwt"] += float(doc.get("gross_wt") or 0)
        ct["qty"] += float(doc.get("qty") or 0)
        ct["pur"] += float(doc.get("purchase_amount") or 0)
        for p in (doc.get("products") or []):
            pname = (p.get("product") or "").strip()
            if not pname:
                continue
            if _is_old_jewellery(pname):        # pt.194 — old pieces kept OUT of velocity + totals
                continue
            if _is_group_total_row(pname):      # pt.301 — category label line: never a product, never in totals
                ct["gwt"] -= float(p.get("gross_wt") or 0)
                ct["qty"] -= float(p.get("qty") or 0)
                ct["pur"] -= float(p.get("purchase_amount") or 0)
                continue
            e = daily_prod.setdefault((b_, cat_, pname.upper()), {
                "gwt": 0.0, "qty": 0.0, "carat": 0.0, "pur": 0.0,
                "purity": _canonical_purity(cat_, pname, p.get("purity")), "product": pname, "dates": set(), "by_date": {},
            })
            e["gwt"] += float(p.get("gross_wt") or 0)
            e["qty"] += float(p.get("qty") or 0)
            e["carat"] += float(p.get("carat") or 0)
            e["pur"] += float(p.get("purchase_amount") or 0)
            e["dates"].add(dt_)
            _bd = e["by_date"].setdefault(dt_, [0.0, 0.0, 0.0])   # pt.480 — [wt-or-carat, qty, value] per day → closing stock
            _bd[0] += float((p.get("carat") if cat_ in CARAT_CATEGORIES else p.get("gross_wt")) or 0)
            _bd[1] += float(p.get("qty") or 0)
            _bd[2] += float(p.get("purchase_amount") or 0)
    for k_, ct in daily_avg.items():
        nd = len(_cat_dates.get(k_, set())) or 1
        ct["avg_wt"] = round(ct["gwt"] / nd, 3)
        ct["avg_pcs"] = round(ct["qty"] / nd, 2)
        ct["avg_val"] = round(ct["pur"] / nd, 2)
        ct["days"] = nd
        ct["last_date"] = max(_cat_dates.get(k_) or [None]) if _cat_dates.get(k_) else None   # pt.480
    daily_prod_cats = {(b_, c_) for (b_, c_, _p) in daily_prod.keys()}
    has_daily = bool(daily_avg)
    # pt.480 — daily files that carried VALUE but no weight / pieces (the POS export changed on 12-Oct-2026): Avg + Closing
    # stock read 0 for those categories. Surface them so the stores know exactly which days to re-upload.
    _zero_wt: Dict[str, Dict[str, list]] = {}
    for (b_, c_), by_dt in daily_avg_by_date.items():
        for dt_, (w_, q_, v_) in by_dt.items():
            if v_ > 0 and w_ == 0 and q_ == 0:
                _zero_wt.setdefault(b_, {}).setdefault(c_, []).append(dt_)
    zero_weight_uploads = [{"branch": b_, "category": c_, "dates": sorted(ds), "count": len(ds)}
                           for b_, cats in sorted(_zero_wt.items()) for c_, ds in sorted(cats.items())]

    def _closing(b, cat, prod_upper):
        """pt.480 — (closing wt/ct, closing pcs, date): the product's figure on the category's LAST uploaded day in the
        range (a product missing from that day's file closed at 0)."""
        last = (daily_avg.get((b, cat)) or {}).get("last_date")
        e = daily_prod.get((b, cat, prod_upper))
        if not last or not e:
            return 0.0, 0.0, last
        v = e["by_date"].get(last) or [0.0, 0.0, 0.0]
        return round(v[0], 3), round(v[1], 2), last

    def _daily_prod_avg(b, cat, prod_upper):
        """Return (avg_wt, avg_pcs, days) for a product from daily uploads, or None."""
        e = daily_prod.get((b, cat, prod_upper))
        if not e:
            return None
        nd = len(e["dates"]) or 1
        aw = (e["carat"] if cat in CARAT_CATEGORIES else e["gwt"]) / nd
        return round(aw, 3), round(e["qty"] / nd, 2), nd

    def _daily_prod_val(b, cat, prod_upper):
        """pt.126.12 — Average Stock COST (AED) for a product from daily uploads
        (Σ purchase_amount ÷ days uploaded), or 0.0 when no daily stock."""
        e = daily_prod.get((b, cat, prod_upper))
        if not e:
            return 0.0
        nd = len(e["dates"]) or 1
        return round(e["pur"] / nd, 2)

    # Merge sales + inventory keys (a product with stock but no sales = dead
    # stock, turn 0; a product with sales but no stock = turn unknown/None).
    all_keys = set(sales_map.keys()) | set(inv_map.keys())
    # Add products that have daily stock but no sales/template row (dead stock),
    # honouring the category filter and inheriting a name-derived purity.
    _present_prod = {(b, cat, prod) for (b, cat, pur, prod) in all_keys}
    for (b_, cat_, pu_), e in daily_prod.items():
        if cat_filter and cat_ != cat_filter:
            continue
        if (b_, cat_, pu_) not in _present_prod:
            all_keys.add((b_, cat_, (e["purity"] or "—"), e["product"].upper()))

    # branch -> category -> purity -> list[product rows]
    grouped: Dict[str, Dict[str, Dict[str, list]]] = {}
    for _i_key, key in enumerate(all_keys):
        if _i_key % 200 == 199:
            await _st_asyncio.sleep(0)   # pt.270 — keep the event loop responsive
        b, cat, pur, prod = key
        s = sales_map.get(key) or {}
        inv = inv_map.get(key) or {}
        sales_wt = float(s.get("sales_wt") or 0)
        sales_pcs = int(s.get("sales_pcs") or 0)
        avg_wt = float(inv.get("avg_stock_wt") or 0)
        avg_pcs = float(inv.get("avg_stock_pcs") or 0)
        prop_wt = float(inv.get("proposal_stock_wt") or 0)
        prop_pcs = float(inv.get("proposal_stock_pcs") or 0)
        # pt.126.8 — product-level Average Stock from the daily uploads takes
        # precedence over the template (per user: auto-fill from daily).
        _dp = _daily_prod_avg(b, cat, prod)
        avg_source = None
        if _dp is not None:
            avg_wt, avg_pcs, _dp_days = _dp
            avg_source = "daily"
        # pt.126.12 — value columns for studded (cost basis). Cost of sale =
        # net_amount − profit; avg stock cost = Σ purchase_amount ÷ days uploaded.
        # Raw Value Turn = sold_cost ÷ avg_stock_cost (matches the Value Turn view).
        is_value_cat = cat in STUDDED_LABELS
        if is_value_cat:
            sold_cost = round(float(s.get("cost") or 0), 2)
            avg_cost = _daily_prod_val(b, cat, prod)
            value_turn = round(sold_cost / avg_cost, 2) if avg_cost > 0 else None
        else:
            sold_cost, avg_cost, value_turn = 0.0, 0.0, None
        _cl_wt, _cl_pcs, _cl_date = _closing(b, cat, prod)
        row = {
            "product": prod,
            "purity": pur,
            "unit": _cat_unit(cat),
            "sales_wt": round(sales_wt, 3),
            "sales_pcs": sales_pcs,
            "avg_stock_wt": round(avg_wt, 3),
            "avg_stock_pcs": round(avg_pcs, 2),
            "avg_source": avg_source,
            "closing_stock_wt": _cl_wt,
            "closing_stock_pcs": _cl_pcs,
            "closing_date": _cl_date,
            "proposal_stock_wt": round(prop_wt, 3),
            "proposal_stock_pcs": round(prop_pcs, 2),
            "annualized_wt": _annualized(sales_wt, days),
            "annualized_pcs": _annualized(sales_pcs, days),
            "stock_turn_wt": _turn(sales_wt, days, avg_wt),
            "stock_turn_pcs": _turn(sales_pcs, days, avg_pcs),
            "is_value_cat": is_value_cat,
            "sold_cost": sold_cost,
            "avg_stock_cost": avg_cost,
            "value_turn": value_turn,
        }
        grouped.setdefault(b, {}).setdefault(cat, {}).setdefault(pur, []).append(row)

    def _agg(rows):
        return {
            "sales_wt": sum(r["sales_wt"] for r in rows),
            "sales_pcs": sum(r["sales_pcs"] for r in rows),
            "avg_stock_wt": sum(r["avg_stock_wt"] for r in rows),
            "avg_stock_pcs": sum(r["avg_stock_pcs"] for r in rows),
            "closing_stock_wt": sum(r.get("closing_stock_wt") or 0 for r in rows),
            "closing_stock_pcs": sum(r.get("closing_stock_pcs") or 0 for r in rows),
            "closing_date": max([r.get("closing_date") for r in rows if r.get("closing_date")] or [None]),
            "proposal_stock_wt": sum(r["proposal_stock_wt"] for r in rows),
            "proposal_stock_pcs": sum(r["proposal_stock_pcs"] for r in rows),
            "sold_cost": sum(r.get("sold_cost") or 0 for r in rows),
            "avg_stock_cost": sum(r.get("avg_stock_cost") or 0 for r in rows),
        }

    def _metrics(a):
        _sc = round(a.get("sold_cost") or 0, 2)
        _ac = round(a.get("avg_stock_cost") or 0, 2)
        return {
            "sales_wt": round(a["sales_wt"], 3),
            "sales_pcs": int(a["sales_pcs"]),
            "avg_stock_wt": round(a["avg_stock_wt"], 3),
            "avg_stock_pcs": round(a["avg_stock_pcs"], 2),
            "closing_stock_wt": round(a.get("closing_stock_wt") or 0, 3),
            "closing_stock_pcs": round(a.get("closing_stock_pcs") or 0, 2),
            "closing_date": a.get("closing_date"),
            "proposal_stock_wt": round(a["proposal_stock_wt"], 3),
            "proposal_stock_pcs": round(a["proposal_stock_pcs"], 2),
            "annualized_wt": _annualized(a["sales_wt"], days),
            "annualized_pcs": _annualized(a["sales_pcs"], days),
            "stock_turn_wt": _turn(a["sales_wt"], days, a["avg_stock_wt"]),
            "stock_turn_pcs": _turn(a["sales_pcs"], days, a["avg_stock_pcs"]),
            "sold_cost": _sc,
            "avg_stock_cost": _ac,
            "value_turn": round(_sc / _ac, 2) if _ac > 0 else None,
        }

    # pt.445 — every ACTIVE store from Branch Management is listed even before its first upload (empty card + "upload" hint)
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1}):
        _mb = normalize_branch(m.get("value") or "")
        if _mb and _mb != "HO" and (final is None or _mb in final):
            grouped.setdefault(_mb, {})

    branches_out = []
    for b in sorted(grouped.keys()):
        cats_out = []
        b_rows: list = []
        for cat in grouped[b]:
            purities_out = []
            cat_rows: list = []
            for pur in grouped[b][cat]:
                prods = grouped[b][cat][pur]
                prods.sort(key=lambda p: p["sales_wt"], reverse=True)
                cat_rows.extend(prods)
                pm = _metrics(_agg(prods))
                pm.update({"purity": pur, "unit": _cat_unit(cat), "product_count": len(prods),
                           "is_value_cat": cat in STUDDED_LABELS, "products": prods})
                purities_out.append(pm)
            purities_out.sort(key=lambda x: x["sales_wt"], reverse=True)
            cm = _metrics(_agg(cat_rows))
            cm.update({"category": cat, "unit": _cat_unit(cat), "turn_goal": _turn_goal(cat, settings),
                       "product_count": len(cat_rows), "is_value_cat": cat in STUDDED_LABELS,
                       "purity_count": len(purities_out), "purities": purities_out})
            # pt.126.8 — category avg is normally the SUM of product rows (now
            # daily-filled). Only when a category has daily stock but NO product
            # breakdown (old snapshots without a products list) do we fall back
            # to the category TOTAL ÷ days.
            da = daily_avg.get((b, cat))
            if da and (b, cat) not in daily_prod_cats:
                if not da["is_carat"]:
                    cm["avg_stock_wt"] = da["avg_wt"]
                    cm["closing_stock_wt"] = round(float((daily_avg_by_date.get((b, cat)) or {}).get(da.get("last_date"), [0, 0])[0]), 3)
                cm["avg_stock_pcs"] = da["avg_pcs"]
                cm["closing_stock_pcs"] = round(float((daily_avg_by_date.get((b, cat)) or {}).get(da.get("last_date"), [0, 0])[1]), 2)
                cm["closing_date"] = da.get("last_date")
                cm["stock_turn_wt"] = _turn(cm["sales_wt"], days, cm["avg_stock_wt"])
                cm["stock_turn_pcs"] = _turn(cm["sales_pcs"], days, cm["avg_stock_pcs"])
                # pt.126.12 — value fallback for studded old snapshots.
                if cm["is_value_cat"]:
                    cm["avg_stock_cost"] = da.get("avg_val") or 0.0
                    cm["value_turn"] = round(cm["sold_cost"] / cm["avg_stock_cost"], 2) if cm["avg_stock_cost"] > 0 else None
            if da:
                cm["avg_source"] = "daily"
                cm["avg_days"] = da["days"]
            cats_out.append(cm)
            b_rows.extend(cat_rows)
        cats_out.sort(key=lambda c: c["sales_wt"], reverse=True)
        # pt.105 — branch weight totals can't mix grams (metal) with carats
        # (diamonds), so split them; pieces are unit-agnostic. Turn is shown
        # per unit-group (metal vs stone), never as one mixed branch number.
        metal_cats = [c for c in cats_out if c["unit"] == "g"]
        stone_cats = [c for c in cats_out if c["unit"] == "ct"]
        sw_metal = sum(c["sales_wt"] for c in metal_cats)
        sw_stone = sum(c["sales_wt"] for c in stone_cats)
        aw_metal = sum(c["avg_stock_wt"] for c in metal_cats)
        aw_stone = sum(c["avg_stock_wt"] for c in stone_cats)
        pw_metal = sum(c["proposal_stock_wt"] for c in metal_cats)
        pw_stone = sum(c["proposal_stock_wt"] for c in stone_cats)
        tot_pcs = sum(c["sales_pcs"] for c in cats_out)
        tot_avg_pcs = sum(c["avg_stock_pcs"] for c in cats_out)
        bm = {
            "branch": b,
            "categories": cats_out,
            "sales_wt": round(sw_metal, 3),
            "sales_wt_stone": round(sw_stone, 3),
            "sales_pcs": int(tot_pcs),
            "avg_stock_wt": round(aw_metal, 3),
            "avg_stock_wt_stone": round(aw_stone, 3),
            "closing_stock_wt": round(sum(c.get("closing_stock_wt") or 0 for c in metal_cats), 3),
            "closing_stock_wt_stone": round(sum(c.get("closing_stock_wt") or 0 for c in stone_cats), 3),
            "closing_stock_pcs": round(sum(c.get("closing_stock_pcs") or 0 for c in cats_out), 2),
            "closing_date": max([c.get("closing_date") for c in cats_out if c.get("closing_date")] or [None]),
            "proposal_stock_wt": round(pw_metal, 3),
            "proposal_stock_wt_stone": round(pw_stone, 3),
            "annualized_wt": _annualized(sw_metal, days),
            "stock_turn_wt": _turn(sw_metal, days, aw_metal),
            "stock_turn_wt_stone": _turn(sw_stone, days, aw_stone),
            "stock_turn_pcs": _turn(tot_pcs, days, tot_avg_pcs),
            "has_metal": bool(metal_cats),
            "has_stone": bool(stone_cats),
            "no_data": not cats_out,  # pt.445 — store exists in Branch Management but has no sales / stock in this window yet
            "studded_stock_value": round(sum((c.get("avg_stock_cost") or 0) for c in cats_out if c.get("is_value_cat")), 2),
        }
        branches_out.append(bm)

    # pt.106 — average realised AED per diamond carat, from Diamond Jewellery
    # sales in this same window/scope, so directors can value diamond stock.
    dia_rate = 0.0
    dia_match = dict(match)
    dia_match["article_type"] = "DJW"
    dia_agg = await db.sales_invoices.aggregate([
        {"$match": dia_match},
        {"$group": {"_id": None,
                    "amt": {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "ct": {"$sum": {"$ifNull": ["$diamond_carat", 0]}}}},
    ]).to_list(1)
    if dia_agg and dia_agg[0].get("ct"):
        dia_rate = round((dia_agg[0].get("amt") or 0) / dia_agg[0]["ct"], 2)

    # pt.106 — an admin can pin the valuation rate; otherwise use the auto rate.
    dia_override = float(settings.get("diamond_aed_per_ct_override") or 0)
    dia_effective = dia_override if dia_override > 0 else dia_rate

    _payload = {
        "from_date": d_from,
        "to_date": d_to,
        "days": days,
        "scope_branches": (sorted(final) if final is not None else None),
        "has_inventory": bool(inv_map),
        "has_daily_stock": has_daily,
        "turn_goals": settings,
        "diamond_aed_per_ct": dia_effective,
        "diamond_aed_per_ct_auto": dia_rate,
        "diamond_aed_per_ct_override": dia_override,
        "zero_weight_uploads": zero_weight_uploads,   # pt.480
        "branches": branches_out,
    }
    _now_ts = _st_time.time()
    _ST_REPORT_CACHE[_ck] = (_now_ts, _payload)
    try:
        _st_asyncio.create_task(_snapshot_save(_ck, _payload, _now_ts))   # pt.269 — persist for the next cold start
    except RuntimeError:
        pass
    return _with_cache_meta(_payload, _now_ts, "live", _ck)


# ---------------------------------------------------------------------------
# MONTH-vs-MONTH — per-category rotation this month against last month.
# ---------------------------------------------------------------------------
def _aggregate_categories(payload: dict) -> dict:
    """Roll a report payload up to a scope-wide per-category view (turn is
    re-derived from summed sales/avg, never averaged across branches)."""
    days = payload.get("days") or 1
    agg: Dict[str, dict] = {}
    for b in payload.get("branches", []):
        for c in b.get("categories", []):
            cat = c["category"]
            a = agg.setdefault(cat, {"category": cat, "unit": c.get("unit"), "is_value_cat": c.get("is_value_cat"),
                                     "sales_wt": 0.0, "avg_stock_wt": 0.0, "sales_pcs": 0.0, "avg_stock_pcs": 0.0,
                                     "sold_cost": 0.0, "avg_stock_cost": 0.0})
            a["sales_wt"] += c.get("sales_wt") or 0
            a["avg_stock_wt"] += c.get("avg_stock_wt") or 0
            a["sales_pcs"] += c.get("sales_pcs") or 0
            a["avg_stock_pcs"] += c.get("avg_stock_pcs") or 0
            a["sold_cost"] += c.get("sold_cost") or 0
            a["avg_stock_cost"] += c.get("avg_stock_cost") or 0
    for a in agg.values():
        if a["is_value_cat"]:
            a["turn"] = round(_annualized(a["sold_cost"], days) / a["avg_stock_cost"], 2) if a["avg_stock_cost"] > 0 else None
        else:
            a["turn"] = _turn(a["sales_wt"], days, a["avg_stock_wt"])
        a["turn_pcs"] = _turn(a["sales_pcs"], days, a["avg_stock_pcs"])
        a["sales_wt"] = round(a["sales_wt"], 3)
    return agg


@router.get("/stock-turn/month-compare")
async def stock_turn_month_compare(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    branch: Optional[str] = Query(None),
    month: Optional[str] = Query(None, description="YYYY-MM; defaults to current UAE month"),
):
    """Each category's annualised rotation THIS month vs LAST month + the trend."""
    from datetime import date as _date
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    if month and re.match(r"^\d{4}-\d{2}$", month):
        yr, mo = int(month[:4]), int(month[5:7])
    else:
        yr, mo = today.year, today.month
    first_this = _date(yr, mo, 1)
    if (yr, mo) == (today.year, today.month):
        end_this = today  # till-date within the running month
    else:
        nxt = _date(yr + (1 if mo == 12 else 0), 1 if mo == 12 else mo + 1, 1)
        end_this = nxt - timedelta(days=1)
    lm_year, lm_month = (yr - 1, 12) if mo == 1 else (yr, mo - 1)
    first_last = _date(lm_year, lm_month, 1)
    nxt_last = _date(lm_year + (1 if lm_month == 12 else 0), 1 if lm_month == 12 else lm_month + 1, 1)
    end_last = nxt_last - timedelta(days=1)

    rep_this = await get_stock_turn_report(employee_id, first_this.isoformat(), end_this.isoformat(), branch, None)
    rep_last = await get_stock_turn_report(employee_id, first_last.isoformat(), end_last.isoformat(), branch, None)
    agg_this, agg_last = _aggregate_categories(rep_this), _aggregate_categories(rep_last)
    rows = []
    for cat in sorted(set(agg_this) | set(agg_last)):
        t, l = agg_this.get(cat), agg_last.get(cat)
        ref = t or l
        this_turn = (t or {}).get("turn")
        last_turn = (l or {}).get("turn")
        delta = round(this_turn - last_turn, 2) if (this_turn is not None and last_turn is not None) else None
        trend = "flat"
        if delta is not None:
            trend = "up" if delta > 0.05 else ("down" if delta < -0.05 else "flat")
        rows.append({
            "category": cat, "unit": ref.get("unit"), "is_value_cat": ref.get("is_value_cat"),
            "this_turn": this_turn, "last_turn": last_turn,
            "this_turn_pcs": (t or {}).get("turn_pcs"), "last_turn_pcs": (l or {}).get("turn_pcs"),
            "this_sales_wt": (t or {}).get("sales_wt", 0), "last_sales_wt": (l or {}).get("sales_wt", 0),
            "delta": delta, "trend": trend,
        })
    rows.sort(key=lambda r: (r["delta"] is None, -abs(r["delta"]) if r["delta"] is not None else 0, r["category"]))
    return {
        "this_month": f"{yr:04d}-{mo:02d}", "last_month": f"{lm_year:04d}-{lm_month:02d}",
        "this_range": {"from": first_this.isoformat(), "to": end_this.isoformat()},
        "last_range": {"from": first_last.isoformat(), "to": end_last.isoformat()},
        "categories": rows,
    }


# ---------------------------------------------------------------------------
# SETTINGS — configurable turn goals (admins set; mobile reads).
# ---------------------------------------------------------------------------
@router.get("/stock-turn/settings")
async def get_stock_turn_settings(employee_id: Optional[str] = Query(None)):
    s = await _get_turn_settings()
    if not employee_id:
        return s
    # pt.365 — the portal shows "Turn Goals & Targets" only on this server-decided flag (same rule as the PUTs).
    return {**s, "can_edit_targets": await _is_goal_admin(employee_id)}


@router.post("/stock-turn/targets/request-access")
async def request_targets_access(employee_id: str = Query(...)):
    """pt.367 — one-tap "Ask an admin" from the Stock Turn page: in-app note to SuperAdmin / admins / 007,
    at most once per 24 h per requester."""
    if await _is_goal_admin(employee_id):
        return {"ok": True, "already": True, "message": "You can already set targets."}
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    now_ts = _st_time.time()
    recent = await db.stock_turn_access_requests.find_one({"employee_id": employee_id, "at_ts": {"$gte": now_ts - 86400}}, {"_id": 0})
    if recent:
        return {"ok": True, "repeat": True, "told": recent.get("told") or [], "message": "You already asked in the last 24 hours — the admins have been told."}
    admins = await db.users.find({"is_active": {"$ne": False}, "$or": [{"role": "superadmin"}, {"is_admin": True}, {"employee_id": "007"}]},
                                 {"_id": 0, "employee_id": 1}).to_list(50)
    told = sorted({a["employee_id"] for a in admins})
    from helpers.notifications import create_notification
    for eid in told:
        await create_notification(title="Stock Turn — 'Set targets' access requested",
                                  message=f"{u.get('name') or employee_id} ({employee_id}) asked for permission to set stock-turn targets. "
                                          f"Tap Grant below, or Permission Center → Stock Turn → tick 'Set targets' for them.",
                                  notification_type="stock_turn_access_request", recipient_employee_id=eid,
                                  reference_type="employee", reference_id=employee_id)
    await db.stock_turn_access_requests.insert_one({"employee_id": employee_id, "name": u.get("name"), "at_ts": now_ts, "told": told})
    return {"ok": True, "told": told, "message": f"Asked {len(told)} admin(s) — you will be told when it is granted."}


@router.post("/stock-turn/targets/grant")
async def grant_targets_access(request: _Request, employee_id: str = Query(...), granted_by: Optional[str] = Query(None)):
    """pt.368 — one tap from the "Set targets requested" notification: adds `set_targets` (+ view) to the user's
    Stock Turn override via the Permission Center logic, tells the requester, and marks the admins' notifications done."""
    actor = _current_actor(request) or {}
    granted_by = str(actor.get("employee_id") or granted_by or "").strip()   # the signed-in admin, never a spoofed query param
    if not granted_by or not await _can_delete_stock_upload(granted_by):
        raise HTTPException(status_code=403, detail="Only an admin can grant 'Set targets'")
    target = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "role": 1})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    granter = await db.users.find_one({"employee_id": granted_by}, {"_id": 0, "name": 1}) or {}
    gname = granter.get("name") or granted_by
    done = {"$set": {"action_done": True, "action_label": f"Granted by {gname}", "is_read": True}}
    if await _is_goal_admin(employee_id):
        await db.notifications.update_many({"notification_type": "stock_turn_access_request", "reference_id": employee_id, "action_done": {"$ne": True}}, done)
        return {"ok": True, "already": True, "employee_id": employee_id, "name": target.get("name"), "message": f"{target.get('name')} can already set targets"}
    from routes.permissions import get_user_rbac, update_user_rbac, UserRbacOverride, log_permission_change
    cur = await get_user_rbac(employee_id)
    before = list((cur.get("effective_permissions") or {}).get("stock_turn") or [])
    acts = list(before)
    for a in ("view", "set_targets"):
        if a not in acts:
            acts.append(a)
    await update_user_rbac(employee_id, UserRbacOverride(permissions={**(cur.get("override_permissions") or {}), "stock_turn": acts}), updated_by=granted_by)
    now_iso = datetime.now(timezone.utc).isoformat()
    req = await db.stock_turn_access_requests.find_one({"employee_id": employee_id, "granted_at": {"$exists": False}}, {"_id": 0, "at_ts": 1})
    # pt.369 — Permission Center → History: who granted what to whom from the notification
    await log_permission_change("rbac_grant_from_notification", "employee", employee_id, granted_by,
                                {"action": f"Granted 'Set targets' on Stock Turn to {target.get('name') or employee_id} from the access-request notification",
                                 "source": "notification", "module": "stock_turn", "permission": "set_targets", "target_name": target.get("name"),
                                 "requested_at": datetime.fromtimestamp(req["at_ts"], tz=timezone.utc).isoformat() if req and req.get("at_ts") else None,
                                 "modules_changed": {"stock_turn": {"added": [a for a in acts if a not in before], "removed": []}}},
                                before={"stock_turn": before}, after={"stock_turn": acts})
    await db.stock_turn_access_requests.update_many({"employee_id": employee_id, "granted_at": {"$exists": False}}, {"$set": {"granted_at": now_iso, "granted_by": granted_by}})
    await db.notifications.update_many({"notification_type": "stock_turn_access_request", "reference_id": employee_id, "action_done": {"$ne": True}}, done)
    from helpers.notifications import create_notification
    await create_notification(title="You can now set stock-turn targets", message=f"{gname} granted you 'Set targets' on Stock Turn. Open Stock Turn → Turn Goals & Targets. (Sign out and in if the button does not appear.)",
                              notification_type="stock_turn_access_granted", recipient_employee_id=employee_id, reference_type="stock_turn", reference_id=employee_id)
    return {"ok": True, "employee_id": employee_id, "name": target.get("name"), "granted_by": gname, "message": f"{target.get('name')} can now set stock-turn targets"}


@router.put("/stock-turn/settings")
async def update_stock_turn_settings(
    employee_id: str = Query(...),
    jewellery_turn: Optional[float] = Query(None),
    coins_turn: Optional[float] = Query(None),
    diamond_turn: Optional[float] = Query(None),
    diamond_aed_per_ct: Optional[float] = Query(None),
    value_turn_green: Optional[float] = Query(None),
    value_turn_amber: Optional[float] = Query(None),
    weight_turn_green: Optional[float] = Query(None),
    weight_turn_amber: Optional[float] = Query(None),
    old_stock_days: Optional[float] = Query(None),
    erp_invoice_url: Optional[str] = Query(None),
    save_id: Optional[str] = Query(None, description="pt.349 — groups this PUT with the targets PUT of the same save in the history"),
):
    from datetime import datetime, timezone
    if not await _is_goal_admin(employee_id):
        raise HTTPException(status_code=403, detail="Only admins can change turn goals.")
    before_doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}   # pt.349
    upd: Dict = {}
    for k, v in {"jewellery_turn": jewellery_turn, "coins_turn": coins_turn, "diamond_turn": diamond_turn,
                 "value_turn_green": value_turn_green, "value_turn_amber": value_turn_amber,
                 "weight_turn_green": weight_turn_green, "weight_turn_amber": weight_turn_amber,
                 "old_stock_days": old_stock_days}.items():
        if v is not None:
            if v <= 0 or v > 100000:
                raise HTTPException(status_code=400, detail=f"{k} must be greater than 0.")
            upd[k] = round(float(v), 3)
    # pt.106 — diamond valuation override; pass 0 to clear it (revert to auto).
    if diamond_aed_per_ct is not None:
        if diamond_aed_per_ct < 0 or diamond_aed_per_ct > 10_000_000:
            raise HTTPException(status_code=400, detail="diamond_aed_per_ct out of range.")
        upd["diamond_aed_per_ct_override"] = round(float(diamond_aed_per_ct), 2)
    # pt.197 — optional ERP invoice deep-link template (blank clears it).
    if erp_invoice_url is not None:
        s = erp_invoice_url.strip()
        if s and (not s.lower().startswith("http") or "{invoice_no}" not in s):
            raise HTTPException(status_code=400, detail="ERP invoice URL must start with http and contain {invoice_no}.")
        upd["erp_invoice_url"] = s
    if not upd:
        raise HTTPException(status_code=400, detail="No goals provided.")
    upd["updated_at"] = datetime.now(timezone.utc).isoformat()
    upd["updated_by"] = employee_id
    await db.app_settings.update_one({"_id": _ST_SETTINGS_KEY}, {"$set": upd}, upsert=True)
    await _record_target_history(before_doc, employee_id, "portal", save_id)   # pt.349
    _clear_stock_turn_cache()
    return await _get_turn_settings()


@router.put("/stock-turn/settings/whatsapp")
async def update_branch_whatsapp(employee_id: str = Query(...), payload: dict = Body(...)):
    """pt.167 — save per-branch WhatsApp numbers for the Old-Gold click-to-send.
    Body: { "branch_whatsapp": { "KARAMA": "+9715...", "HO": "0501234567", ... } }.
    A blank value clears a branch (falls back to the branch Manager/Director)."""
    from datetime import datetime, timezone
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not u or (u.get("role") or "").lower() not in _ST_SETTINGS_ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Only admins can set WhatsApp numbers.")
    raw = payload.get("branch_whatsapp")
    if not isinstance(raw, dict):
        raise HTTPException(status_code=400, detail="branch_whatsapp must be an object.")
    clean: Dict[str, str] = {}
    for br, num in raw.items():
        nb = normalize_branch(br) or (br or "").strip().upper()
        if not nb:
            continue
        s = str(num or "").strip()
        if not s:
            continue
        if len(s) > 40 or not any(ch.isdigit() for ch in s):
            raise HTTPException(status_code=400, detail=f"Invalid WhatsApp number for {nb}.")
        clean[nb] = s
    await db.app_settings.update_one(
        {"_id": _ST_SETTINGS_KEY},
        {"$set": {"branch_whatsapp": clean,
                  "updated_at": datetime.now(timezone.utc).isoformat(),
                  "updated_by": employee_id}},
        upsert=True,
    )
    return await _get_turn_settings()


@router.put("/stock-turn/settings/targets")
async def update_stock_turn_targets(employee_id: str = Query(...), payload: dict = Body(...)):
    """pt.160.1 — save the per-store×category turn targets, the global Preview-
    Diff amber % and any per-category diff overrides. Body:
      { "branch_targets": {"KARAMA": {"GJW": 1.5, ...}, ...},
        "diff_amber_pct": 10, "diff_thresholds": {"GJW": 12, ...} }
    A 0/blank target clears that store+category (falls back to global colours)."""
    global _CUSTOM_PTYPES
    from datetime import datetime, timezone
    if not await _is_goal_admin(employee_id):
        raise HTTPException(status_code=403, detail="Only admins can change turn targets.")
    before_doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}   # pt.349
    save_id = str(payload.get("save_id") or "").strip()[:64] or None
    upd: Dict = {}
    await _get_turn_settings()   # pt.347 — hydrates the admin-defined product types before any per-type validation
    # pt.347 — admin-defined product types (name + name keywords), validated before the per-type targets below
    if "custom_product_types" in payload:
        raw_pt = payload.get("custom_product_types") or []
        if not isinstance(raw_pt, list):
            raise HTTPException(status_code=400, detail="custom_product_types must be a list.")
        if len(raw_pt) > 20:
            raise HTTPException(status_code=400, detail="Up to 20 custom product types.")
        cleaned_pt = _clean_custom_ptypes(raw_pt)
        kept = {c[1] for c in cleaned_pt}
        for it in raw_pt:
            lbl = str((it or {}).get("label") or "").strip()[:30] if isinstance(it, dict) else ""
            if lbl and lbl not in kept:
                raise HTTPException(status_code=400, detail=f"Product type “{lbl}”: give it a name of 2+ letters (not a built-in type) and at least one keyword of 2+ letters found in the product names.")
        _CUSTOM_PTYPES = cleaned_pt
        upd["custom_product_types"] = [{"code": c, "label": l, "keywords": list(k)} for c, l, k in cleaned_pt]
    if "branch_targets" in payload:
        raw = payload.get("branch_targets") or {}
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="branch_targets must be an object.")
        clean: Dict[str, dict] = {}
        for br, cats in raw.items():
            nb = normalize_branch(br) or (br or "").strip().upper()
            if not nb or not isinstance(cats, dict):
                continue
            keep = {}
            for code, val in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES:
                    continue
                if val in (None, ""):
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail=f"Target for {nb}/{c} must be a number.")
                if fv < 0 or fv > 100000:
                    raise HTTPException(status_code=400, detail=f"Target for {nb}/{c} out of range.")
                if fv > 0:
                    keep[c] = round(fv, 3)
            if keep:
                clean[nb] = keep
        upd["branch_targets"] = clean
    if "branch_proposal" in payload:
        raw = payload.get("branch_proposal") or {}
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="branch_proposal must be an object.")
        clean_bp: Dict[str, dict] = {}
        for br, cats in raw.items():
            nb = normalize_branch(br) or (br or "").strip().upper()
            if not nb or not isinstance(cats, dict):
                continue
            keep = {}
            for code, val in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES:
                    continue
                if val in (None, ""):
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail=f"Proposed stock for {nb}/{c} must be a number.")
                if fv < 0 or fv > 100000000:
                    raise HTTPException(status_code=400, detail=f"Proposed stock for {nb}/{c} out of range.")
                if fv > 0:
                    keep[c] = round(fv, 3)
            if keep:
                clean_bp[nb] = keep
        upd["branch_proposal"] = clean_bp
    if "branch_type_targets" in payload:   # pt.347 — no longer nested under branch_proposal
        raw = payload.get("branch_type_targets") or {}
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="branch_type_targets must be an object.")
        clean_bt: Dict[str, dict] = {}
        for br, cats in raw.items():
            nb = normalize_branch(br) or (br or "").strip().upper()
            if not nb or not isinstance(cats, dict):
                continue
            keep_c: Dict[str, dict] = {}
            for code, types in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES or not isinstance(types, dict):
                    continue
                keep_t = {}
                for pt, val in types.items():
                    pc = str(pt).strip().upper()
                    if pc not in _ptype_codes() or val in (None, ""):
                        continue
                    try:
                        fv = float(val)
                    except (TypeError, ValueError):
                        raise HTTPException(status_code=400, detail=f"Target for {nb}/{c}/{pc} must be a number.")
                    if 0 < fv <= 100000:
                        keep_t[pc] = round(fv, 3)
                if keep_t:
                    keep_c[c] = keep_t
            if keep_c:
                clean_bt[nb] = keep_c
        upd["branch_type_targets"] = clean_bt
    # pt.227 — per-store × category × product-type × KARAT targets.
    if "branch_type_karat_targets" in payload:
        raw = payload.get("branch_type_karat_targets") or {}
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="branch_type_karat_targets must be an object.")
        clean_btk: Dict[str, dict] = {}
        for br, cats in raw.items():
            nb = normalize_branch(br) or (br or "").strip().upper()
            if not nb or not isinstance(cats, dict):
                continue
            bk_cats: Dict[str, dict] = {}
            for code, types in cats.items():
                c = str(code).strip().upper()
                if c not in DAILY_STOCK_CODES or not isinstance(types, dict):
                    continue
                bk_types: Dict[str, dict] = {}
                for pt, karats in types.items():
                    pc = str(pt).strip().upper()
                    if pc not in _ptype_codes() or not isinstance(karats, dict):
                        continue
                    bk_k = {}
                    for kar, val in karats.items():
                        kc = str(kar).strip().upper()
                        if not kc or val in (None, ""):
                            continue
                        try:
                            fv = float(val)
                        except (TypeError, ValueError):
                            raise HTTPException(status_code=400, detail=f"Target for {nb}/{c}/{pc}/{kc} must be a number.")
                        if 0 < fv <= 100000:
                            bk_k[kc] = round(fv, 3)
                    if bk_k:
                        bk_types[pc] = bk_k
                if bk_types:
                    bk_cats[c] = bk_types
            if bk_cats:
                clean_btk[nb] = bk_cats
        upd["branch_type_karat_targets"] = clean_btk
    if "diff_amber_pct" in payload and payload.get("diff_amber_pct") not in (None, ""):
        try:
            p = float(payload["diff_amber_pct"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="diff_amber_pct must be a number.")
        if p <= 0 or p > 1000:
            raise HTTPException(status_code=400, detail="diff_amber_pct must be between 0 and 1000.")
        upd["diff_amber_pct"] = round(p, 2)
    if "diff_thresholds" in payload:
        raw = payload.get("diff_thresholds") or {}
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="diff_thresholds must be an object.")
        clean_dt: Dict[str, float] = {}
        for code, val in raw.items():
            c = str(code).strip().upper()
            if c not in DAILY_STOCK_CODES or val in (None, ""):
                continue
            try:
                fv = float(val)
            except (TypeError, ValueError):
                continue
            if 0 < fv <= 1000:
                clean_dt[c] = round(fv, 2)
        upd["diff_thresholds"] = clean_dt
    # pt.171 — per-store × studded-category PROPOSED VALUE (AED).
    if "branch_proposal_val" in payload:
        raw = payload.get("branch_proposal_val") or {}
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="branch_proposal_val must be an object.")
        clean_bpv: Dict[str, dict] = {}
        for br, cats in raw.items():
            nb = normalize_branch(br) or (br or "").strip().upper()
            if not nb or not isinstance(cats, dict):
                continue
            keep = {}
            for code, val in cats.items():
                c = str(code).strip().upper()
                if c not in STUDDED_CODES or val in (None, ""):
                    continue
                try:
                    fv = float(val)
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail=f"Proposed value for {nb}/{c} must be a number.")
                if fv < 0 or fv > 100000000000:
                    raise HTTPException(status_code=400, detail=f"Proposed value for {nb}/{c} out of range.")
                if fv > 0:
                    keep[c] = round(fv, 2)
            if keep:
                clean_bpv[nb] = keep
        upd["branch_proposal_val"] = clean_bpv
    # pt.171 — overstock flag threshold (% average above proposal).
    if "overstock_pct" in payload and payload.get("overstock_pct") not in (None, ""):
        try:
            op = float(payload["overstock_pct"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="overstock_pct must be a number.")
        if op <= 0 or op > 1000:
            raise HTTPException(status_code=400, detail="overstock_pct must be between 0 and 1000.")
        upd["overstock_pct"] = round(op, 2)
    if "trailing_digest" in payload:   # pt.348
        raw_td = payload.get("trailing_digest") or {}
        if not isinstance(raw_td, dict):
            raise HTTPException(status_code=400, detail="trailing_digest must be an object.")
        cur_td = {**_TRAILING_DIGEST_DEFAULTS, **(((await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}, {"trailing_digest": 1})) or {}).get("trailing_digest") or {})}
        td = dict(cur_td)
        if "enabled" in raw_td:
            td["enabled"] = bool(raw_td.get("enabled"))
        for key, lo, hi, cast in (("pct", 1, 100, float), ("hour_uae", 0, 23, int), ("minute_uae", 0, 59, int), ("top_n", 1, 50, int), ("days", 7, 120, int)):
            if raw_td.get(key) in (None, ""):
                continue
            try:
                v = cast(float(raw_td[key]))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"trailing_digest.{key} must be a number.")
            if v < lo or v > hi:
                raise HTTPException(status_code=400, detail=f"trailing_digest.{key} must be between {lo} and {hi}.")
            td[key] = v
        if "extra_ids" in raw_td:
            ids = raw_td.get("extra_ids") or []
            if isinstance(ids, str):
                ids = ids.split(",")
            ids = [str(x).strip() for x in ids if str(x).strip()][:20]
            known = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1})}
            bad = [x for x in ids if x not in known]
            if bad:
                raise HTTPException(status_code=400, detail=f"Unknown employee ID(s) for the digest: {', '.join(bad)}")
            td["extra_ids"] = ids
        upd["trailing_digest"] = td
    if not upd:
        raise HTTPException(status_code=400, detail="Nothing to update.")
    upd["targets_updated_at"] = datetime.now(timezone.utc).isoformat()
    upd["targets_updated_by"] = employee_id
    await db.app_settings.update_one({"_id": _ST_SETTINGS_KEY}, {"$set": upd}, upsert=True)
    _clear_stock_turn_cache()
    await _record_target_history(before_doc, employee_id, str(payload.get("source") or "portal")[:20], save_id)   # pt.349
    return await _get_turn_settings()


# ---------------------------------------------------------------------------
# pt.349 — one type / karat target cell from the app (SuperAdmin & co.), optionally for every store.
# ---------------------------------------------------------------------------
@router.put("/stock-turn/settings/targets/cell")
async def update_stock_turn_target_cell(payload: dict = Body(...), employee_id: str = Query(...)):
    """body {branch, code, type?, karat?, value (null/0 clears), all_stores?} → writes branch_targets (no type · pt.350 store × category),
    branch_type_targets (type) or branch_type_karat_targets (type + karat)."""
    if not await _is_goal_admin(employee_id):
        raise HTTPException(status_code=403, detail="Only admins can change turn targets.")
    await _get_turn_settings()
    code = str(payload.get("code") or "").upper()
    ptype = str(payload.get("type") or "").upper()
    karat = str(payload.get("karat") or "").upper().strip()
    branch = normalize_branch(str(payload.get("branch") or "")) or str(payload.get("branch") or "").strip().upper()
    if code not in DAILY_STOCK_CODES or (ptype and ptype not in _ptype_codes()):
        raise HTTPException(status_code=400, detail="Unknown category or product type.")
    if karat and not ptype:
        raise HTTPException(status_code=400, detail="A karat target needs its product type.")
    if not branch and not payload.get("all_stores"):
        raise HTTPException(status_code=400, detail="branch is required.")
    val = payload.get("value")
    if val in (None, "", 0, "0"):
        fv = None
    else:
        try:
            fv = round(float(val), 3)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="value must be a number.")
        if fv <= 0 or fv > 100000:
            raise HTTPException(status_code=400, detail="value must be greater than 0.")
    before_doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}
    key = "branch_type_karat_targets" if karat else ("branch_type_targets" if ptype else "branch_targets")
    import copy
    cur = copy.deepcopy(before_doc.get(key) or {})   # deep — the nested dicts must not leak into the "before" snapshot
    if payload.get("all_stores"):   # every store that uploads daily stock (∪ stores already carrying targets)
        snap_branches = {normalize_branch(b) or b for b in await db[DAILY_STOCK_COL].distinct("branch") if b}
        stores = sorted(snap_branches | set(cur.keys()) | ({branch} if branch else set()))
    else:
        stores = [branch]
    for b in stores:
        if not ptype:   # pt.350 — store × category target
            cur.setdefault(b, {})
            if fv is None:
                cur[b].pop(code, None)
            else:
                cur[b][code] = fv
            if not cur[b]:
                cur.pop(b, None)
            continue
        cur.setdefault(b, {}).setdefault(code, {})
        if karat:
            tk = cur[b][code].setdefault(ptype, {})
            if fv is None:
                tk.pop(karat, None)
            else:
                tk[karat] = fv
            if not tk:
                cur[b][code].pop(ptype, None)
        else:
            if fv is None:
                cur[b][code].pop(ptype, None)
            else:
                cur[b][code][ptype] = fv
        if not cur[b][code]:
            cur[b].pop(code, None)
        if not cur[b]:
            cur.pop(b, None)
    await db.app_settings.update_one({"_id": _ST_SETTINGS_KEY}, {"$set": {key: cur, "targets_updated_at": datetime.now(timezone.utc).isoformat(), "targets_updated_by": employee_id}}, upsert=True)
    _clear_stock_turn_cache()
    await _record_target_history(before_doc, employee_id, "app")
    return await _get_turn_settings()


@router.get("/stock-turn/settings/history")
async def stock_turn_target_history(employee_id: str = Query(...), limit: int = Query(30, ge=1, le=200)):
    if not await _is_goal_admin(employee_id):
        raise HTTPException(status_code=403, detail="Only admins can see the target history.")
    rows = await db[_ST_HISTORY_COL].find({}, {"_id": 0, "before": 0, "after": 0}).sort("at", -1).to_list(limit)
    return {"rows": rows, "count": len(rows)}


@router.post("/stock-turn/settings/history/{history_id}/restore")
async def stock_turn_target_history_restore(history_id: str, employee_id: str = Query(...), to: str = Query("before", description="before = undo this change · after = re-apply it")):
    """One-tap restore: put every goal / target back to the snapshot taken BEFORE that change (or AFTER it)."""
    if not await _is_goal_admin(employee_id):
        raise HTTPException(status_code=403, detail="Only admins can restore targets.")
    entry = await db[_ST_HISTORY_COL].find_one({"history_id": history_id}, {"_id": 0})
    if not entry:
        raise HTTPException(status_code=404, detail="History entry not found.")
    snap = entry.get("after" if to == "after" else "before") or {}
    before_doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}
    cur_td = before_doc.get("trailing_digest") or {}
    upd: Dict = {}
    unset: Dict = {}
    for k in _ST_TARGET_KEYS:
        if k in snap:
            v = snap[k]
            if k == "trailing_digest" and isinstance(v, dict) and cur_td.get("last_sent"):
                v = {**v, "last_sent": cur_td["last_sent"]}
            upd[k] = v
        elif k in before_doc:
            unset[k] = ""
    upd["targets_updated_at"] = datetime.now(timezone.utc).isoformat()
    upd["targets_updated_by"] = employee_id
    ops: Dict = {"$set": upd}
    if unset:
        ops["$unset"] = unset
    await db.app_settings.update_one({"_id": _ST_SETTINGS_KEY}, ops, upsert=True)
    _clear_stock_turn_cache()
    when = _ddmmyyyy_hhmm(entry.get("at"))
    hist = await _record_target_history(before_doc, employee_id, "restore", None, note=f"Restored the set from {'after' if to == 'after' else 'before'} {entry.get('by_name') or entry.get('by')}'s change of {when}")
    return {"restored": True, "to": to, "from_entry": history_id, "history": hist, "settings": await _get_turn_settings()}


def _ddmmyyyy_hhmm(iso: Optional[str]) -> str:
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00")) + timedelta(hours=4)
        return d.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(iso or "")[:16]


# ---------------------------------------------------------------------------
# pt.348 — Type keyword preview: which real product names (latest upload per store × category) land in each type.
# ---------------------------------------------------------------------------
@router.get("/stock-turn/product-type-preview")
async def stock_turn_product_type_preview(employee_id: str = Query(...)):
    final, _clause = await _stock_scope(employee_id, None)
    await _get_turn_settings()
    match: Dict = {"article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if final is not None:
        match["branch"] = {"$in": [normalize_branch(x) for x in final]}
    names: Dict[tuple, dict] = {}
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": match}, {"$sort": {"date": -1}},
        {"$group": {"_id": {"b": "$branch", "c": "$article_type"}, "date": {"$first": "$date"}, "products": {"$first": "$products"}}},
    ]):
        code = (r["_id"].get("c") or "").upper()
        for p in r.get("products") or []:
            nm = str(p.get("product") or "").strip().upper()
            if not nm:
                continue
            a = names.setdefault((code, nm), {"wt": 0.0, "qty": 0.0, "branches": set()})
            a["wt"] += float(p.get("gross_wt") or 0)
            a["qty"] += float(p.get("qty") or 0)
            a["branches"].add(normalize_branch(r["_id"].get("b")) or r["_id"].get("b"))
    by_type: Dict[str, list] = {}
    flat = []
    for (code, nm), a in names.items():
        pt = _product_type(nm) or _OTHER_PTYPE
        row = {"name": nm, "category": code, "type": pt, "karat": _karat_bucket(code, nm), "wt_g": round(a["wt"], 1), "qty": int(a["qty"]), "stores": len(a["branches"])}
        by_type.setdefault(pt, []).append(row)
        flat.append(row)
    for rows in by_type.values():
        rows.sort(key=lambda x: -x["wt_g"])
    flat.sort(key=lambda x: (x["type"], -x["wt_g"]))
    types = []
    for t in _product_types_payload():
        rows = by_type.get(t["code"], [])
        types.append({**t, "count": len(rows), "wt_g": round(sum(r["wt_g"] for r in rows), 1), "names": rows})
    return {"types": types, "names": flat, "total_names": len(flat), "other_count": len(by_type.get(_OTHER_PTYPE, []))}


# ---------------------------------------------------------------------------
# TEMPLATE — download an Excel to fill in Average + Proposal stock.
# ---------------------------------------------------------------------------
_TEMPLATE_HEADERS = [
    "branch", "category", "purity", "product", "unit",
    "Avg Stock (g / ct)", "Avg Stock (pcs)",
    "Proposal (g / ct)", "Proposal (pcs)",
]


@router.get("/stock-turn/template")
async def download_stock_turn_template(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    branch: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD — seeds a reference 'sales' column for the range"),
    to_date: Optional[str] = Query(None),
):
    """Excel template listing every branch+category+product that has sold (in
    scope), pre-filled with any already-saved Average/Proposal stock. Edit the
    stock columns and re-upload via `/stock-turn/upload`."""
    final, clause = await _stock_scope(employee_id, branch)

    d_from = d_to = None
    days = 0
    if from_date and to_date:
        d_from, d_to, days = _parse_range(from_date, to_date)

    match: Dict = {"sales_person": {"$ne": None}}
    if clause:
        match["branch"] = clause
    if d_from:
        match["date"] = {"$gte": d_from, "$lte": d_to}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": {"branch": "$branch", "article_type": "$article_type", "purity": "$purity", "product": "$product"},
            "sales_wt": _SALES_WT_EXPR,
            "sales_pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
        }},
    ]
    rows: Dict[tuple, dict] = {}
    async for r in db.sales_invoices.aggregate(pipeline):
        _id = r["_id"]
        b = normalize_branch(_id.get("branch") or "")
        cat = _cat_label(_id.get("article_type"))
        pur = (_id.get("purity") or "").strip().upper() or "—"
        prod = (_id.get("product") or "").strip().upper()
        if not b or not prod:
            continue
        k = (b, cat, pur, prod)
        cur = rows.get(k)
        if cur:
            cur["sales_wt"] = round(cur["sales_wt"] + (r.get("sales_wt") or 0), 3)
            cur["sales_pcs"] += int(r.get("sales_pcs") or 0)
        else:
            rows[k] = {
                "sales_wt": round(r.get("sales_wt") or 0, 3),
                "sales_pcs": int(r.get("sales_pcs") or 0),
            }

    # Existing saved inventory (so admins don't lose prior values on re-download).
    inv_q: Dict = {}
    if final is not None:
        inv_q["branch"] = {"$in": [normalize_branch(b) for b in final]}
    inv_map: Dict[tuple, dict] = {}
    async for d in db[STOCK_INV_COL].find(inv_q, {"_id": 0}):
        key = (normalize_branch(d.get("branch") or ""), (d.get("category") or "").strip().upper(),
               (d.get("purity") or "").strip().upper() or "—", (d.get("product") or "").strip().upper())
        inv_map[key] = d
        if key not in rows:
            rows[key] = {"sales_wt": 0, "sales_pcs": 0}

    wb = Workbook()
    ws = wb.active
    ws.title = "Stock Turn"
    ref = bool(d_from)
    headers = list(_TEMPLATE_HEADERS)
    if ref:
        headers += ["sales_wt_ref", "sales_pcs_ref"]
    ws.append(headers)
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="C04365")
    for c in ws[1]:
        c.font = hf
        c.fill = hfill
        c.alignment = Alignment(horizontal="center", vertical="center")

    settings = await _get_turn_settings()
    for key in sorted(rows.keys()):
        b, cat, pur, prod = key
        inv = inv_map.get(key) or {}
        r = rows[key]
        prop_wt = float(inv.get("proposal_stock_wt") or 0)
        prop_pcs = float(inv.get("proposal_stock_pcs") or 0)
        # pt.104/106 — Proposal Prefill: when no proposal has been saved yet, seed
        # a SUGGESTION from recent sales = annualised sales ÷ the category's turn
        # goal (jewellery/coins/diamonds are admin-configurable), so branches like
        # Safari Mall aren't left blank. Editable.
        if ref and days and prop_wt == 0 and prop_pcs == 0:
            _tt = _turn_goal(cat, settings)
            _ann_wt = (float(r.get("sales_wt", 0)) / days) * 365
            _ann_pcs = (float(r.get("sales_pcs", 0)) / days) * 365
            if _ann_wt > 0:
                prop_wt = round(_ann_wt / _tt, 2)
            if _ann_pcs > 0:
                prop_pcs = round(_ann_pcs / _tt)
        line = [
            b, cat, pur, prod, _cat_unit(cat),
            float(inv.get("avg_stock_wt") or 0),
            float(inv.get("avg_stock_pcs") or 0),
            prop_wt,
            prop_pcs,
        ]
        if ref:
            line += [r.get("sales_wt", 0), r.get("sales_pcs", 0)]
        ws.append(line)

    ws.freeze_panes = "A2"
    widths = {"A": 16, "B": 22, "C": 9, "D": 34, "E": 7, "F": 16, "G": 14, "H": 18, "I": 18, "J": 16, "K": 14}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    ins = wb.create_sheet("README")
    notes = [
        ["How to use the Stock Turn template"],
        [""],
        ["1. Fill in these four columns per product row:"],
        ["   • Avg Stock (g / ct)   — average stock held, in the row's UNIT (see 'unit' column)"],
        ["   • Avg Stock (pcs)      — average stock held, in PIECES"],
        ["   • Proposal (g / ct)    — proposed / recommended stock, same UNIT"],
        ["   • Proposal (pcs)       — proposed / recommended stock, PIECES"],
        [""],
        ["   UNIT column: 'g' = grams (Gold, Coins & Bars, Platinum, etc.);"],
        ["   'ct' = CARATS. Diamond Jewellery is measured in CARATS (diamond stone weight),"],
        ["   so for Diamond Jewellery rows enter the '(g / ct)' columns in CARATS — NOT grams."],
        [""],
        ["2. branch + category + purity + product form the unique key — re-uploading overwrites."],
        ["3. Do NOT rename or reorder the header row."],
        ["4. Stock Turn = ((sales_qty / days) * 365) / average_stock, computed by the app."],
        ["   Weight turn uses the '(g / ct)' avg stock (in the row's unit); pieces turn uses the '(pcs)' avg stock."],
    ]
    if ref:
        notes.append([f"5. sales_wt_ref / sales_pcs_ref show NET sales for {_iso_to_ddmmyyyy(d_from)} → {_iso_to_ddmmyyyy(d_to)} ({days} days) — reference only, not re-uploaded. Diamond Jewellery is in carats."])
        notes.append(["6. Blank proposal cells are pre-seeded with a SUGGESTED level = annualised sales ÷ target turn (jewellery 4×, coins & bars 6×) so no row is left blank. Overwrite with your own figure any time."])
    for r in notes:
        ins.append(r)
    ins.column_dimensions["A"].width = 92

    try:
        from helpers.excel_branding import brand_workbook
        subtitle = f"Branch: {branch or 'ALL IN SCOPE'}"
        if ref:
            subtitle += f"  ·  Sales ref {_iso_to_ddmmyyyy(d_from)}→{_iso_to_ddmmyyyy(d_to)}"
        brand_workbook(wb, title="Stock Turn Template", subtitle=subtitle, span_cols=len(headers))
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    bname = (branch or "all-branches").upper().replace(" ", "-")
    filename = f"stock-turn-template_{bname}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# UPLOAD — parse the filled template, upsert Average + Proposal stock.
# ---------------------------------------------------------------------------
@router.post("/stock-turn/upload")
async def upload_stock_turn_excel(
    file: UploadFile = File(...),
    employee_id: Optional[str] = Form(None),
):
    # pt.107 — Upload is a distinct RBAC capability (the "add" action on the
    # stock_turn module). Directors are view-only by default; only roles/users
    # granted "add" in the Permission Center may upload.
    from helpers.permissions import verify_permission
    if not employee_id:
        raise HTTPException(status_code=403, detail="Sign-in required to upload stock.")
    if not await verify_permission(employee_id, "stock_turn", "add"):
        raise HTTPException(status_code=403, detail="You don't have permission to upload stock. Ask an admin to enable Stock Turn upload for your role.")
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not open Excel: {e}")

    # Locate header row.
    raw_headers = []
    header_row_idx = 1
    for r_idx in range(1, min(15, ws.max_row + 1)):
        vals = [str(c.value or "").strip().lower() for c in ws[r_idx]]
        if "branch" in vals and "category" in vals and "product" in vals:
            raw_headers = vals
            header_row_idx = r_idx
            break
    if not raw_headers:
        raw_headers = [str(c.value or "").strip().lower() for c in ws[1]]
    required = {"branch", "category", "product"}
    missing = required - set(raw_headers)
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing required columns: {sorted(missing)}")
    col = {h: i for i, h in enumerate(raw_headers)}
    # pt.107 — space-insensitive lookup so friendly headers like
    # "Avg Stock (g / ct)" match regardless of internal spacing.
    col_ns = {h.replace(" ", ""): i for h, i in col.items()}

    # Scope guard — a scoped caller can only write their own branches.
    final = None
    if employee_id:
        final, _ = await _stock_scope(employee_id, None)

    def _num(row, *names):
        for name in names:
            i = col.get(name)
            if i is None:
                i = col_ns.get(name.replace(" ", ""))
            if i is None or i >= len(row):
                continue
            v = row[i]
            if v in (None, ""):
                continue
            try:
                return float(v)
            except (TypeError, ValueError):
                continue
        return 0.0

    updated = inserted = skipped_scope = 0
    errors: List[str] = []
    now = datetime.now(timezone.utc)

    for row_idx, row in enumerate(ws.iter_rows(min_row=header_row_idx + 1, values_only=True), start=header_row_idx + 1):
        try:
            b = normalize_branch(str(row[col["branch"]] or "").strip())
            cat = str(row[col["category"]] or "").strip().upper()
            pur = (str(row[col["purity"]] or "").strip().upper() if "purity" in col else "") or "—"
            prod = str(row[col["product"]] or "").strip().upper()
        except Exception as e:
            errors.append(f"Row {row_idx}: parse error — {e}")
            continue
        if not b or not prod:
            continue
        if final is not None and b not in final:
            skipped_scope += 1
            continue

        key = {"branch": b, "category": cat, "purity": pur, "product": prod}
        prev = await db[STOCK_INV_COL].find_one(key, {"_id": 1})
        await db[STOCK_INV_COL].update_one(
            key,
            {"$set": {
                **key,
                "avg_stock_wt": _num(row, "avg_stock_wt", "avg_stock_wt_g", "avg stock (g / ct)", "avg stock (g/ct)", "avg stock"),
                "avg_stock_pcs": _num(row, "avg_stock_pcs", "avg stock (pcs)"),
                "proposal_stock_wt": _num(row, "proposal_stock_wt", "proposal_stock_wt_g", "proposal (g / ct)", "proposal (g/ct)", "proposal stock (g / ct)"),
                "proposal_stock_pcs": _num(row, "proposal_stock_pcs", "proposal (pcs)", "proposal stock (pcs)"),
                "updated_at": now,
                "updated_by": employee_id or "excel-upload",
            }, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        if prev:
            updated += 1
        else:
            inserted += 1

    _clear_stock_turn_cache()  # reflect new stock on the next report load
    out = {
        "success": True,
        "rows_processed": updated + inserted,
        "inserted": inserted,
        "updated": updated,
        "skipped_out_of_scope": skipped_scope,
        "errors": errors,
    }
    try:  # pt.460 — plain-English note on what this stock file changed (Claude, in the background)
        import uuid as _uuid
        from routes.ai_assistant import schedule_upload_summary
        out["ai_summary_ref"] = f"st-{_uuid.uuid4().hex[:10]}"
        schedule_upload_summary("stock_turn", out["ai_summary_ref"], {**out, "filename": file.filename, "errors": errors[:15], "error_count": len(errors)},
                                title="Stock Turn product stock upload", actor=employee_id or "")
    except Exception:  # noqa: BLE001
        pass
    return out

# ---------------------------------------------------------------------------
# EXPORT — the computed report as Excel (Products + Categories sheets).
# ---------------------------------------------------------------------------
def _gap_bucket(g):
    """pt.270 — heatmap colour bucket for a weight GAP % (None = no proposal).
    Returns (fill hex, text hex, label)."""
    if g is None:
        return "F1F5F9", "94A3B8", "no proposal"
    if g <= -25:
        return "991B1B", "FFFFFF", "heavily overstocked"
    if g < -5:
        return "FCA5A5", "7F1D1D", "overstocked"
    if g <= 5:
        return "BBF7D0", "14532D", "balanced"
    if g <= 25:
        return "FDE68A", "78350F", "short"
    return "FDBA74", "7C2D12", "very short"


def _gap_matrix(data: dict) -> dict:
    """Branch × Category weight GAP % matrix (+ ALL column / TOTAL row on summed
    proposal vs summed average stock). Categories ordered by total sales."""
    def gap(prop, avg):
        return None if not prop or prop <= 0 else ((prop - avg) / prop) * 100.0

    cells, cat_sales, cat_tot, br_tot = {}, {}, {}, {}
    all_tot = [0.0, 0.0]
    branches = []
    for b in data.get("branches", []):
        br = b["branch"]
        branches.append(br)
        br_tot.setdefault(br, [0.0, 0.0])
        for c in b.get("categories", []):
            cat = c["category"]
            prop = float(c.get("proposal_stock_wt") or 0)
            avg = float(c.get("avg_stock_wt") or 0)
            cells[(br, cat)] = gap(prop, avg)
            cat_sales[cat] = cat_sales.get(cat, 0.0) + float(c.get("sales_wt") or 0)
            ct = cat_tot.setdefault(cat, [0.0, 0.0])
            ct[0] += prop
            ct[1] += avg
            br_tot[br][0] += prop
            br_tot[br][1] += avg
            all_tot[0] += prop
            all_tot[1] += avg
    cats = sorted(cat_sales.keys(), key=lambda k: -cat_sales[k])
    return {
        "branches": branches, "categories": cats, "cells": cells,
        "branch_all": {br: gap(*br_tot[br]) for br in branches},
        "category_total": {cat: gap(*cat_tot[cat]) for cat in cats},
        "grand": gap(*all_tot),
    }


def _gap_txt(g):
    return "—" if g is None else f"{'+' if g >= 0 else '-'}{abs(g):.0f}%"


@router.get("/stock-turn/report/export")
async def export_stock_turn_report(
    employee_id: str = Query(...),
    from_date: str = Query(...),
    to_date: str = Query(...),
    branch: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    gap_sort: Optional[str] = Query(None, description="pt.269 — over (most overstocked first) | short (most short first); mirrors the GAP % header sort"),
):
    data = await get_stock_turn_report(
        employee_id=employee_id, from_date=from_date, to_date=to_date,
        branch=branch, category=category,
    )

    # pt.126.13 — studded (value-basis) categories carry AED cost columns; gold
    # rows leave them blank (weight-based). Shared by the Excel + PDF exports.
    def _vcost(row, key):
        return round(row.get(key) or 0, 2) if row.get("is_value_cat") else ""

    def _vturn(row):
        if not row.get("is_value_cat"):
            return ""
        return "" if row.get("value_turn") is None else round(row["value_turn"], 2)

    # pt.269 — GAP % = (proposal − avg) ÷ proposal on the weight basis; negative =
    # holding MORE than proposed (overstocked), positive = short. Same formula as
    # the app / portal GAP % column so the export matches what leaders see.
    def _gap(row):
        prop = row.get("proposal_stock_wt") or 0
        if not prop or prop <= 0:
            return None
        return ((prop - (row.get("avg_stock_wt") or 0)) / prop) * 100.0

    _gs = (gap_sort or "").strip().lower()
    _gs = _gs if _gs in ("over", "short") else None

    def _gap_sorted(rows):
        if not _gs:
            return list(rows)
        with_gap = [r for r in rows if _gap(r) is not None]
        no_gap = [r for r in rows if _gap(r) is None]
        with_gap.sort(key=_gap, reverse=(_gs == "short"))
        return with_gap + no_gap

    if _gs:
        import copy as _copy
        data = _copy.deepcopy(data)   # never reorder the shared cached payload
        for _b in data.get("branches", []):
            _b["categories"] = _gap_sorted(_b.get("categories", []))
            for _c in _b["categories"]:
                _c["purities"] = _gap_sorted(_c.get("purities", []))
                for _pu in _c["purities"]:
                    _pu["products"] = _gap_sorted(_pu.get("products", []))

    def _gap_xl(row):
        g = _gap(row)
        return "" if g is None else round(g, 1)

    _period = f"{_iso_to_ddmmyyyy(data['from_date'])} → {_iso_to_ddmmyyyy(data['to_date'])}  ·  {data['days']} days"
    _sort_note = {"over": "Sorted: most overstocked first (GAP %)", "short": "Sorted: most short first (GAP %)"}.get(_gs or "", "")

    if (format or "xlsx").lower() == "pdf":
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

        def _wt_str(row):
            u = row.get("unit", "g")
            return f"{(row.get('avg_stock_wt') or 0):,.2f} {u}"

        def _prop_str(row):
            u = row.get("unit", "g")
            p = row.get("proposal_stock_wt") or 0
            return "—" if not p else f"{p:,.2f} {u}"

        def _gap_pdf(row):
            g = _gap(row)
            if g is None:
                return "—"
            return f"{'+' if g >= 0 else '-'}{abs(g):.0f}%"

        def _sold_str(row):
            u = row.get("unit", "g")
            return f"{(row.get('sales_wt') or 0):,.2f} {u}"

        def _t_str(t):
            return "—" if t is None else f"{t:.2f}×"

        def _aed(row, key):
            return "" if not row.get("is_value_cat") else f"AED {(row.get(key) or 0):,.0f}"

        def _vturn_pdf(row):
            if not row.get("is_value_cat"):
                return ""
            return "—" if row.get("value_turn") is None else f"{row['value_turn']:.2f}×"

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
        styles = getSampleStyleSheet()
        title_st = ParagraphStyle("t", parent=styles["Title"], fontSize=16, textColor=colors.HexColor("#1A1A2E"))
        sub_st = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#64748B"))
        cat_st = ParagraphStyle("c", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#7C3AED"))

        # pt.270 — PAGE 1: Overstock heatmap (Branch × Category, weight GAP %)
        from reportlab.platypus import PageBreak
        hm = _gap_matrix(data)
        elems = [Paragraph("Overstock Heatmap — Branch × Category", title_st),
                 Paragraph(_period + "  ·  GAP % = (Proposal − Avg Stock) ÷ Proposal, weight basis. Negative = holding more than proposed.", sub_st),
                 Spacer(1, 8)]
        if hm["branches"] and hm["categories"]:
            hcats = hm["categories"]
            hm_rows = [["Branch"] + hcats + ["ALL"]]
            hm_style = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.white),
                ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#F8FAFC")),
            ]

            def _paint(ri, ci, g):
                fill, fg, _ = _gap_bucket(g)
                hm_style.append(("BACKGROUND", (ci, ri), (ci, ri), colors.HexColor("#" + fill)))
                hm_style.append(("TEXTCOLOR", (ci, ri), (ci, ri), colors.HexColor("#" + fg)))

            for br in hm["branches"]:
                ri = len(hm_rows)
                row = [br]
                for ci, cat in enumerate(hcats, start=1):
                    g = hm["cells"].get((br, cat))
                    row.append(_gap_txt(g))
                    _paint(ri, ci, g if (br, cat) in hm["cells"] else None)
                g_all = hm["branch_all"].get(br)
                row.append(_gap_txt(g_all))
                _paint(ri, len(hcats) + 1, g_all)
                hm_rows.append(row)
            ri = len(hm_rows)
            trow = ["TOTAL"]
            for ci, cat in enumerate(hcats, start=1):
                g = hm["category_total"].get(cat)
                trow.append(_gap_txt(g))
                _paint(ri, ci, g)
            trow.append(_gap_txt(hm["grand"]))
            _paint(ri, len(hcats) + 1, hm["grand"])
            hm_rows.append(trow)
            hm_style.append(("FONTNAME", (0, ri), (-1, ri), "Helvetica-Bold"))
            hm_style.append(("LINEABOVE", (0, ri), (-1, ri), 1.2, colors.HexColor("#1A1A2E")))
            avail = landscape(A4)[0] - 24 * mm
            first_w = 34 * mm
            col_w = max(16 * mm, (avail - first_w) / (len(hcats) + 1))
            hm_t = Table(hm_rows, repeatRows=1, hAlign="LEFT", colWidths=[first_w] + [col_w] * (len(hcats) + 1))
            hm_t.setStyle(TableStyle(hm_style))
            elems.append(hm_t)
            elems.append(Spacer(1, 10))
            legend_rows = [["≤ -25%  heavily overstocked", "-25 … -5%  overstocked", "-5 … +5%  balanced", "+5 … +25%  short", "> +25%  very short", "—  no proposal"]]
            lg = Table(legend_rows, hAlign="LEFT", colWidths=[avail / 6] * 6)
            lg_style = [("FONTSIZE", (0, 0), (-1, -1), 7), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
            for ci, g in enumerate([-30, -10, 0, 10, 30, None]):
                fill, fg, _ = _gap_bucket(g)
                lg_style.append(("BACKGROUND", (ci, 0), (ci, 0), colors.HexColor("#" + fill)))
                lg_style.append(("TEXTCOLOR", (ci, 0), (ci, 0), colors.HexColor("#" + fg)))
            lg.setStyle(TableStyle(lg_style))
            elems.append(lg)
            elems.append(Spacer(1, 6))
            elems.append(Paragraph("ALL column / TOTAL row compare summed proposal vs summed average stock. Read down a column to spot a category that is overstocked chain-wide; read across a row to spot a branch holding too much overall.", sub_st))
        else:
            elems.append(Paragraph("No stock-turn data for this period — heatmap not available.", sub_st))
        elems.append(PageBreak())
        elems += [Paragraph("Stock Turn Report", title_st), Paragraph(_period + (f"  ·  {_sort_note}" if _sort_note else ""), sub_st), Spacer(1, 8)]
        HEAD = ["Branch", "Category", "Purity", "Sold", "Avg Stock", "Proposal", "Gap %", "Turn",
                "Sold Cost", "Avg Stock Cost", "Value Turn"]
        table_rows = [HEAD]
        val_cells = []  # row indexes with value data → tint the value turn cell
        gap_cells = []  # (row index, colour) for the GAP % cell
        for b in data.get("branches", []):
            for c in b.get("categories", []):
                for pu in c.get("purities", []):
                    ri = len(table_rows)
                    table_rows.append([
                        b["branch"], c["category"], pu["purity"], _sold_str(pu), _wt_str(pu),
                        _prop_str(pu), _gap_pdf(pu),
                        _t_str(pu.get("stock_turn_wt")),
                        _aed(pu, "sold_cost"), _aed(pu, "avg_stock_cost"),
                        _vturn_pdf(pu),
                    ])
                    if pu.get("is_value_cat"):
                        val_cells.append(ri)
                    g = _gap(pu)
                    if g is not None and g <= -5:
                        gap_cells.append((ri, colors.HexColor("#B42318")))
                    elif g is not None and g >= 5:
                        gap_cells.append((ri, colors.HexColor("#C2620E")))
        if len(table_rows) == 1:
            table_rows.append(["—", "No stock-turn data for this period", "", "", "", "", "", "", "", "", ""])
        t = Table(table_rows, repeatRows=1, hAlign="LEFT")
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#C04365")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TEXTCOLOR", (8, 1), (10, -1), colors.HexColor("#7C3AED")),
        ]
        for ri, col in gap_cells:
            style.append(("TEXTCOLOR", (6, ri), (6, ri), col))
            style.append(("FONTNAME", (6, ri), (6, ri), "Helvetica-Bold"))
        t.setStyle(TableStyle(style))
        elems.append(t)
        elems.append(Spacer(1, 8))
        elems.append(Paragraph("Gap % = (Proposal − Avg Stock) ÷ Proposal. Negative (red) = holding more than proposed (overstocked); positive (amber) = short of the proposal. "
                               "Value columns (Sold Cost / Avg Stock Cost / Value Turn) apply to studded lines — Diamond, Precious Stone, Uncut Diamond, Platinum. Value Turn = Cost of Sale ÷ Average Stock Value (raw). Gold lines are weight-based.", sub_st))
        # pt.174 — per-branch studded (Diamond/Precious/Uncut/Platinum) stock value.
        _brows = [["Branch", "Studded Stock Value (AED)"]]
        _btot = 0.0
        for _b in data.get("branches", []):
            _sv = round(_b.get("studded_stock_value") or 0, 2)
            _btot += _sv
            _brows.append([_b["branch"], f"AED {_sv:,.0f}"])
        _brows.append(["TOTAL", f"AED {_btot:,.0f}"])
        _bt = Table(_brows, repeatRows=1, hAlign="LEFT", colWidths=[60 * mm, 60 * mm])
        _bt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F3E8FF")),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elems.append(Spacer(1, 8))
        elems.append(Paragraph("Studded stock value by branch (average)", cat_st))
        elems.append(_bt)
        doc.build(elems)
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/pdf",
                                 headers={"Content-Disposition": f'attachment; filename="stock-turn_{data["from_date"]}_to_{data["to_date"]}.pdf"'})

    wb = Workbook()
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="C04365")

    def _style_header(ws):
        for c in ws[1]:
            c.font = hf
            c.fill = hfill
            c.alignment = Alignment(horizontal="center", vertical="center")

    ws1 = wb.active
    ws1.title = "Products"
    phead = ["Branch", "Category", "Purity", "Product", "Unit", "Sales Wt", "Sales Pcs",
             "Avg Stock", "Proposal Stock", "Gap % (+short / -over)", "Annualized Wt",
             "Stock Turn (Wt)", "Avg Stock (pcs)", "Stock Turn (Pcs)", "Stock Value (AED)",
             "Sold Cost (AED)", "Avg Stock Cost (AED)", "Value Turn"]
    ws1.append(phead)
    _style_header(ws1)

    ws2 = wb.create_sheet("Categories")
    chead = ["Branch", "Category", "Unit", "Purities", "Products", "Sales Wt", "Sales Pcs",
             "Avg Stock", "Proposal Stock", "Gap % (+short / -over)", "Annualized Wt",
             "Stock Turn (Wt)", "Stock Turn (Pcs)", "Stock Value (AED)",
             "Sold Cost (AED)", "Avg Stock Cost (AED)", "Value Turn"]
    ws2.append(chead)
    _style_header(ws2)

    ws3 = wb.create_sheet("Purities")
    puhead = ["Branch", "Category", "Purity", "Unit", "Products", "Sales Wt", "Sales Pcs",
              "Avg Stock", "Proposal Stock", "Gap % (+short / -over)", "Annualized Wt",
              "Stock Turn (Wt)", "Stock Turn (Pcs)", "Stock Value (AED)",
              "Sold Cost (AED)", "Avg Stock Cost (AED)", "Value Turn"]
    ws3.append(puhead)
    _style_header(ws3)

    # pt.174 — Branch Summary sheet (first tab) with per-branch studded value.
    ws4 = wb.create_sheet("Branch Summary", 0)
    ws4.append(["Branch", "Sales Wt (g)", "Sales (ct)", "Avg Stock (g)", "Avg Stock (ct)", "Studded Stock Value (AED)"])
    _style_header(ws4)
    _stud_total = 0.0
    for b in data.get("branches", []):
        _sv = round(b.get("studded_stock_value") or 0, 2)
        _stud_total += _sv
        ws4.append([b["branch"], b.get("sales_wt", 0), b.get("sales_wt_stone", 0),
                    b.get("avg_stock_wt", 0), b.get("avg_stock_wt_stone", 0), _sv])
    ws4.append(["TOTAL", "", "", "", "", round(_stud_total, 2)])
    ws4.freeze_panes = "A2"
    from openpyxl.utils import get_column_letter as _gcl4
    for i, w in enumerate([18, 14, 12, 16, 14, 24], start=1):
        ws4.column_dimensions[_gcl4(i)].width = w

    # pt.270 — Heatmap sheet (very first tab): Branch × Category weight GAP %, colour-coded.
    hm = _gap_matrix(data)
    ws0 = wb.create_sheet("Heatmap", 0)
    hcats = hm["categories"]
    ws0.append(["Branch"] + hcats + ["ALL"])
    _style_header(ws0)

    def _hm_cell(cell, g):
        fill, fg, _lbl = _gap_bucket(g)
        cell.fill = PatternFill("solid", fgColor=fill)
        cell.font = Font(bold=True, color=fg, size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.number_format = '+0"%";-0"%";0"%"'

    for br in hm["branches"]:
        vals = [hm["cells"].get((br, cat)) for cat in hcats]
        ws0.append([br] + [("" if g is None else round(g, 1)) for g in vals] + [("" if hm["branch_all"].get(br) is None else round(hm["branch_all"][br], 1))])
        r = ws0.max_row
        ws0.cell(row=r, column=1).font = Font(bold=True)
        for ci, g in enumerate(vals, start=2):
            _hm_cell(ws0.cell(row=r, column=ci), g if (br, hcats[ci - 2]) in hm["cells"] else None)
        _hm_cell(ws0.cell(row=r, column=len(hcats) + 2), hm["branch_all"].get(br))
    tot_vals = [hm["category_total"].get(cat) for cat in hcats]
    ws0.append(["TOTAL"] + [("" if g is None else round(g, 1)) for g in tot_vals] + [("" if hm["grand"] is None else round(hm["grand"], 1))])
    r = ws0.max_row
    ws0.cell(row=r, column=1).font = Font(bold=True)
    for ci, g in enumerate(tot_vals, start=2):
        _hm_cell(ws0.cell(row=r, column=ci), g)
    _hm_cell(ws0.cell(row=r, column=len(hcats) + 2), hm["grand"])
    ws0.append([])
    ws0.append(["GAP % = (Proposal − Avg Stock) ÷ Proposal on the weight basis. Negative = holding MORE than proposed (overstocked); positive = short. ALL / TOTAL compare summed proposal vs summed average stock."])
    ws0.append(["Legend:"])
    for g, lbl in ((-30, "≤ -25%  heavily overstocked"), (-10, "-25 … -5%  overstocked"), (0, "-5 … +5%  balanced"), (10, "+5 … +25%  short"), (30, "> +25%  very short"), (None, "no proposal set")):
        ws0.append(["", lbl])
        c = ws0.cell(row=ws0.max_row, column=2)
        fill, fg, _lbl = _gap_bucket(g)
        c.fill = PatternFill("solid", fgColor=fill)
        c.font = Font(bold=True, color=fg)
    ws0.freeze_panes = "B2"
    ws0.column_dimensions["A"].width = 20
    for i in range(2, len(hcats) + 3):
        ws0.column_dimensions[_gcl4(i)].width = 20

    def _v(x):
        return "" if x is None else x

    _dia_rate = data.get("diamond_aed_per_ct", 0) or 0

    def _stock_value(row):
        # Diamond stock value = avg stock carats × realised AED/carat (diamonds only)
        if row.get("unit") == "ct" and _dia_rate > 0:
            return round((row.get("avg_stock_wt") or 0) * _dia_rate)
        return ""

    for b in data.get("branches", []):
        for c in b.get("categories", []):
            ws2.append([
                b["branch"], c["category"], c.get("unit", "g"), c.get("purity_count", 0), c["product_count"], c["sales_wt"], c["sales_pcs"],
                c["avg_stock_wt"], c["proposal_stock_wt"], _gap_xl(c), c["annualized_wt"],
                _v(c["stock_turn_wt"]), _v(c["stock_turn_pcs"]), _stock_value(c),
                _vcost(c, "sold_cost"), _vcost(c, "avg_stock_cost"), _vturn(c),
            ])
            for pu in c.get("purities", []):
                ws3.append([
                    b["branch"], c["category"], pu["purity"], pu.get("unit", "g"), pu["product_count"], pu["sales_wt"], pu["sales_pcs"],
                    pu["avg_stock_wt"], pu["proposal_stock_wt"], _gap_xl(pu), pu["annualized_wt"],
                    _v(pu["stock_turn_wt"]), _v(pu["stock_turn_pcs"]), _stock_value(pu),
                    _vcost(pu, "sold_cost"), _vcost(pu, "avg_stock_cost"), _vturn(pu),
                ])
                for p in pu.get("products", []):
                    ws1.append([
                        b["branch"], c["category"], pu["purity"], p["product"], p.get("unit", "g"), p["sales_wt"], p["sales_pcs"],
                        p["avg_stock_wt"], p["proposal_stock_wt"], _gap_xl(p), p["annualized_wt"],
                        _v(p["stock_turn_wt"]), p["avg_stock_pcs"], _v(p["stock_turn_pcs"]), _stock_value(p),
                        _vcost(p, "sold_cost"), _vcost(p, "avg_stock_cost"), _vturn(p),
                    ])

    # pt.269 — tint the GAP % column: red = overstocked (negative), amber = short (≥ +5%)
    _red = Font(bold=True, color="B42318")
    _amber = Font(bold=True, color="C2620E")
    for ws, col in ((ws1, 10), (ws2, 10), (ws3, 10)):
        for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            cell = row[0]
            if isinstance(cell.value, (int, float)):
                if cell.value <= -5:
                    cell.font = _red
                elif cell.value >= 5:
                    cell.font = _amber

    for ws, widths in ((ws1, [16, 22, 9, 34, 7, 14, 10, 14, 16, 20, 16, 14, 14, 14, 16, 16, 18, 12]),
                       (ws2, [16, 22, 7, 10, 10, 14, 10, 14, 16, 20, 16, 14, 14, 16, 16, 18, 12]),
                       (ws3, [16, 22, 9, 7, 10, 14, 10, 14, 16, 20, 16, 14, 14, 16, 16, 18, 12])):
        ws.freeze_panes = "A2"
        for i, w in enumerate(widths, start=1):
            from openpyxl.utils import get_column_letter
            ws.column_dimensions[get_column_letter(i)].width = w

    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title="Stock Turn Report",
                       subtitle=f"{_iso_to_ddmmyyyy(data['from_date'])} → {_iso_to_ddmmyyyy(data['to_date'])}  ·  {data['days']} days" + (f"  ·  {_sort_note}" if _sort_note else ""),
                       span_cols=len(phead))
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    filename = f"stock-turn_{data['from_date']}_to_{data['to_date']}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



# ---------------------------------------------------------------------------
# COMPARE EXPORT — one category's turn side-by-side across branches (matrix).
# ---------------------------------------------------------------------------
_PUR_ORDER = {"24K": 0, "22K": 1, "18K": 2, "14K": 3}


@router.get("/stock-turn/compare/export")
async def export_stock_turn_compare(
    employee_id: str = Query(...),
    from_date: str = Query(...),
    to_date: str = Query(...),
    category: Optional[str] = Query(None, description="Category to compare; defaults to the top category by sales"),
    unit: str = Query("wt", description="wt | pcs"),
):
    data = await get_stock_turn_report(
        employee_id=employee_id, from_date=from_date, to_date=to_date, branch=None, category=None,
    )
    wt = unit != "pcs"
    branches = data.get("branches", [])

    # Category totals to pick the default (top by sales) if none supplied.
    cat_totals: Dict[str, float] = {}
    for b in branches:
        for c in b.get("categories", []):
            cat_totals[c["category"]] = cat_totals.get(c["category"], 0) + c["sales_wt"]
    ordered_cats = sorted(cat_totals, key=lambda k: cat_totals[k], reverse=True)
    active = (category.strip().upper() if category else None)
    if not active or active not in cat_totals:
        active = ordered_cats[0] if ordered_cats else ""

    # Union of purities for the active category, ordered 24K→14K then alpha.
    pur_set = set()
    for b in branches:
        c = next((x for x in b.get("categories", []) if x["category"] == active), None)
        if c:
            for pu in c.get("purities", []):
                pur_set.add(pu["purity"])
    purities = sorted(pur_set, key=lambda p: (_PUR_ORDER.get(p, 90), p))

    wb = Workbook()
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="0D9488")
    from openpyxl.utils import get_column_letter

    def _matrix(ws, value_getter, is_turn):
        head = ["Branch"] + purities + ["Total"]
        ws.append(head)
        for cell in ws[1]:
            cell.font = hf
            cell.fill = hfill
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for b in branches:
            c = next((x for x in b.get("categories", []) if x["category"] == active), None)
            row = [b["branch"]]
            for pu in purities:
                pr = next((x for x in (c.get("purities", []) if c else []) if x["purity"] == pu), None)
                row.append(value_getter(pr) if pr else "")
            row.append(value_getter(c) if c else "")
            ws.append(row)
        ws.freeze_panes = "B2"
        ws.column_dimensions["A"].width = 18
        for i in range(2, len(head) + 1):
            ws.column_dimensions[get_column_letter(i)].width = 12

    ws1 = wb.active
    ws1.title = "Turn"
    _matrix(ws1, lambda o: (o["stock_turn_wt"] if wt else o["stock_turn_pcs"]) if o else "", True)
    ws2 = wb.create_sheet("Sales")
    _matrix(ws2, lambda o: round(o["sales_wt"] if wt else o["sales_pcs"], 3) if o else "", False)

    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title=f"Branch Compare — {active}",
                       subtitle=f"Stock Turn ({'weight (' + _cat_unit(active) + ')' if wt else 'pieces'})  ·  {_iso_to_ddmmyyyy(data['from_date'])} → {_iso_to_ddmmyyyy(data['to_date'])}  ·  {data['days']} days",
                       span_cols=len(purities) + 2)
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    safe = (active or "category").replace(" ", "-").replace("/", "-")
    filename = f"stock-turn-compare_{safe}_{data['from_date']}_to_{data['to_date']}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



# ============================================================================
# pt.126 — DAILY CURRENT STOCK  →  value/weight Stock Turn (new model)
# ----------------------------------------------------------------------------
# Per user (Aug 2026): Average Stock now comes from a daily "Current Stock"
# Excel uploaded branch-wise (Purchase Amount + Gross Weight per item; the
# category code lives in the 'Article' column). Average Stock = Σ(daily totals
# in the range) ÷ CALENDAR days in the range. Stock Turn is a RAW ratio (NOT
# annualised):
#   • Studded — DJW Diamond, PRJW Precious, UDJW Uncut, PTJW Platinum:
#         turn = Σ cost-of-sale (net_amount − profit)  ÷  Avg Stock VALUE
#   • Gold — GJW Gold Jewellery, GCGB Gold Coins & Bars:
#         turn = Σ sale GROSS weight  ÷  Avg Stock GROSS weight
# The daily upload is the SINGLE source of Average Stock (retires the old
# per-product template for these category-level figures).
# ============================================================================
DAILY_STOCK_COL = "stock_daily_snapshots"
STUDDED_CODES = {"DJW", "PRJW", "UDJW", "PTJW"}
GOLD_CODES = {"GJW", "GCGB"}
SILVER_CODES = {"SJW", "SCSB"}   # pt.229 — silver line, weight-based like gold
DAILY_STOCK_CODES = STUDDED_CODES | GOLD_CODES | SILVER_CODES
_CODE_BY_LABEL = {_cat_label(c): c for c in DAILY_STOCK_CODES}  # pt.196 — reverse label→code
# pt.129 (user Aug 2026) — Diamond, Precious & Uncut ALSO get a weight/carat
# rotation shown BESIDE their existing value turn. Diamond is measured in CARATS
# (diamond stone weight); Precious & Uncut in GRAMS (the source data carries no
# carat figure for Precious/Uncut on either the sales or the stock side).
# Platinum (PTJW) stays VALUE-ONLY. Gold (GJW/GCGB) is weight-only as before.
WEIGHT_ALSO_CODES = {"DJW", "PRJW", "UDJW"}
CARAT_WEIGHT_CODES = {"DJW"}
_DAILY_CAT_ORDER = {c: i for i, c in enumerate(["GJW", "GCGB", "SJW", "SCSB", "DJW", "PRJW", "UDJW", "PTJW"])}

# pt.158.2 — Scrap / Dust snapshots. A gold Stock Summary Report carries a
# non-jewellery SCRAP section (scrap, dust, melting gold). We capture its
# closing figures SEPARATELY (own collection) so it is visible on a side panel
# but NEVER mixed into any category's stock turn.
STOCK_SCRAP_COL = "stock_scrap_snapshots"
_SCRAP_SECTION_LABELS = {"SCRAP", "OLD GOLD", "MELTING", "MELTING GOLD",
                         "OLD JEWELLERY", "MELTING SCRAP", "SCRAP GOLD"}

# pt.127 — Upload History access carve-outs (user request 2026-06):
#   • Cross-branch upload-history VIEW — HO finance/inventory staff who monitor
#     every branch's stock uploads though they aren't branch directors. They are
#     unscoped ONLY for the upload-history list (their main report stays scoped).
#     107 (Tharique) already gets it via can_view_all_branches; 081 (Bimal) is
#     an HO employee whose station scope (HO) has no uploads, so he's added here.
#   • DELETE of a snapshot is destructive → restricted to named staff (Tharique)
#     plus true admins / superadmin (who bypass every permission check anyway).
STOCK_UPLOAD_HISTORY_ALL_IDS = {"107", "081"}
STOCK_UPLOAD_DELETE_IDS = {"107"}


async def _can_delete_stock_upload(employee_id: Optional[str]) -> bool:
    """True if the caller may delete a daily-stock snapshot: an explicitly named
    deleter, a real admin, or a full-access/superadmin user."""
    if not employee_id:
        return False
    if str(employee_id) in STOCK_UPLOAD_DELETE_IDS:
        return True
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "is_admin": 1})
    if not u:
        return False
    from helpers.permissions import is_full_access
    return bool(u.get("is_admin")) or is_full_access(employee_id, u.get("role") or "")


async def _stock_upload_allowed_branches(employee_id: Optional[str]):
    """pt.204 — branches a user may UPLOAD daily stock for. This is WIDER than the
    read scope (`_stock_scope`): back-office stock staff (e.g. BIMAL #081) are
    stationed at HO — so `_stock_scope` returns just {'HO'} and blocked every
    store file with '<branch> is outside your branch scope' — yet they are
    explicitly assigned the stores via `portal_branches`, and the designated
    all-branch stock uploaders (STOCK_UPLOAD_HISTORY_ALL_IDS) may upload for any
    branch. Returns None = every branch, or a set of allowed canonical names."""
    if str(employee_id) in STOCK_UPLOAD_HISTORY_ALL_IDS:
        return None
    final, _ = await _stock_scope(employee_id, None)
    if final is None:
        return None
    allowed = set(final)
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "portal_branches": 1})
    for b in (u or {}).get("portal_branches") or []:
        if b:
            allowed.add(normalize_branch(b))
    return allowed


# pt.128 — Upload Audit Trail: uploads already carry `uploaded_by`/`uploaded_at`
# on each snapshot, but a delete HARD-removes the docs, losing all trace of who
# removed a file. We log every delete into `stock_upload_audit` so finance can
# trace every change. Upload events for the trail are derived live from the
# snapshots themselves (no duplication); deletes come from this collection.
STOCK_AUDIT_COL = "stock_upload_audit"


async def _emp_name_map(ids) -> Dict[str, str]:
    """Resolve a set of employee_ids → display names in one query."""
    wanted = {str(i) for i in ids if i}
    if not wanted:
        return {}
    out: Dict[str, str] = {}
    async for u in db.users.find({"employee_id": {"$in": list(wanted)}}, {"_id": 0, "employee_id": 1, "name": 1}):
        out[str(u.get("employee_id"))] = u.get("name") or str(u.get("employee_id"))
    return out


async def _log_stock_delete(branch: str, date_iso: str, employee_id: str, files, codes, snapshot_count: int):
    """Persist a delete event so the Audit Trail can show who removed what."""
    from datetime import datetime, timezone
    _GOLD = {"GJW", "GCGB"}
    types = sorted({("GOLD" if c in _GOLD else "DIAMOND") for c in (codes or [])})
    await db[STOCK_AUDIT_COL].insert_one({
        "action": "delete",
        "branch": branch,
        "date": date_iso,
        "files": [f for f in (files or []) if f],
        "codes": list(codes or []),
        "type_label": " + ".join("Gold" if t == "GOLD" else "Diamond" for t in types) or "—",
        "employee_id": str(employee_id),
        "at": datetime.now(timezone.utc).isoformat(),
        "snapshot_count": int(snapshot_count or 0),
    })


# pt.126.5 — In `sales_invoices` almost all coins/bars are (mis)tagged as GJW
# (product names like 'INGOT', '24 KARAT 99.9', '… GOLD COIN', 'GIFT COIN'),
# while the Stock Summary Report separates them into the GCGB section. So GCGB
# sales showed as 0. We reclassify gold SALES by product name so the sales side
# lines up with the stock side. Keyword set mirrors the file's GCGB section.
# pt.126.9 — the pattern now lives in core (GOLD_COINBAR_REGEX_STR) as the single
# source of truth, shared with the ingest-time normalisation in excel_upload.
_GOLD_COINBAR_REGEX = GOLD_COINBAR_REGEX_STR
# Effective gold code for a sales row: GCGB if already tagged GCGB, or a GJW row
# whose product name is a coin/bar; otherwise the raw article_type.
_EFF_SALES_CODE_EXPR = {
    "$let": {
        "vars": {
            "isGold": {"$in": ["$article_type", ["GJW", "GCGB"]]},
            "isCB": {"$regexMatch": {
                "input": {"$toUpper": {"$ifNull": ["$product", ""]}},
                "regex": _GOLD_COINBAR_REGEX,
            }},
        },
        "in": {"$cond": [
            {"$eq": ["$article_type", "GCGB"]}, "GCGB",
            {"$cond": [{"$and": ["$$isGold", "$$isCB"]}, "GCGB", "$article_type"]},
        ]},
    }
}


def _daily_basis(code: Optional[str]) -> str:
    return "weight" if (code or "").strip().upper() in (GOLD_CODES | SILVER_CODES) else "value"


def _infer_stock_code(product_name: Optional[str]) -> str:
    """Fallback category detection from the product name when the 'Article'
    code cell is blank. Studded keywords are checked BEFORE gold so a diamond
    item that also says 'KARAT' isn't mis-tagged as gold."""
    n = (product_name or "").upper()
    if "SILVER" in n:   # pt.229 — silver line (weight-based like gold)
        if any(w in n for w in ("COIN", "BAR", "INGOT", "BULLION", "BISCUIT", "IDOL", "BULK")):
            return "SCSB"
        return "SJW"
    if "PLATINUM" in n or "PTJW" in n:
        return "PTJW"
    if "UNCUT" in n or " UD " in n or n.startswith("UD ") or "UDJW" in n or "OUNJW" in n:
        return "UDJW"
    if "PRECIOUS" in n or "PRJW" in n:
        return "PRJW"
    if "DMD" in n or "DIAMOND" in n or "DJW" in n:
        return "DJW"
    if "COIN" in n or "BAR" in n or "GCGB" in n:
        return "GCGB"
    if "GOLD" in n or "KARAT" in n or "GJW" in n:
        return "GJW"
    return ""


# pt.162 — product-type classification (Chain, Bangle, Ring, …) from a product
# name, for finer per-store×category×type turn targets. Order = most specific
# first so e.g. 'PENDANT SET' → PENDANT before the broad SET keyword. No
# catch-all: names that match nothing simply don't roll into any type bucket.
_PRODUCT_TYPES = [
    ("COINBAR", "Coin / Bar", ("COIN", "BAR", "BISCUIT", "INGOT", "BULLION", "TOLA", "99.9", "99.99", "999", "995", "GIFT COIN")),
    ("BULK", "Bulk", ("BULK", "LOOSE GOLD")),
    ("CHAINPENDANT", "Chain Pendant", ("CHAIN PENDANT", "PENDANT CHAIN", "CHAIN WITH PENDANT", "PENDANT WITH CHAIN", "CHAIN & PENDANT", "CHAIN AND PENDANT")),
    ("NOSEPIN", "Nosepin", ("NOSEPIN", "NOSE PIN", "NOSE RING", "NOSERING", "NATH", "MUKKUTHI")),
    ("CHUTTY", "Chutty / Tikka", ("CHUTTY", "CHUTTI", "NETHICHUTTI", "TIKKA", "TIKA", "MAANG TIKKA")),
    ("ARMLET", "Armlet", ("ARMLET", "VANKI", "BAJUBAND", "ARM BAND")),
    ("MATTY", "Matty", ("MATTY", "MATTI", "MATTAL", "MATAL", "EAR CHAIN")),
    # pt.347 — EARRING must come before RING ("EARRING" contains "RING"; earrings used to be counted as rings)
    ("EARRING", "Earring", ("EARRING", "EAR RING", "EAR-RING", "EARING", "JHUMKA", "JHUMKI", "TOPS", "STUD", "HUGGIE", "BALI")),
    ("RING", "Ring", ("RING",)),
    ("MOGAPPU", "Mogappu", ("MOGAPPU", "MUGAPPU", "MOHAPPU")),
    ("BLACKBEADS", "Black Beads", ("BLACK BEAD", "BLACKBEAD", "BLACK BEED", "BLACKBEED", "KARIMANI", "KARUGAMANI", "NALLAPUSALU")),
    ("ANKLET", "Anklet", ("ANKLET", "PAYAL", "KOLUSU", "PAJEB", "PADASARAM")),
    ("PENDANT", "Pendant", ("PENDANT", "LOCKET")),
    ("NECKLACE", "Necklace", ("NECKLACE", "NECKLES", "NECKLES", "HARAM", "HARAAM", "MALA", "MANGALSUTRA", "MANGATSUTRA")),
    ("BRACELET", "Bracelet", ("BRACELET",)),
    ("BANGLE", "Bangle", ("BANGLE", "KADA", "KARA")),
    ("CHAIN", "Chain", ("CHAIN",)),
    ("SET", "Set", ("SET",)),
]
_OTHER_PTYPE = "OTHER"   # pt.347 — catch-all so unclassified names still roll into a visible "Other" row
_BUILTIN_PTYPE_CODES = {t[0] for t in _PRODUCT_TYPES} | {_OTHER_PTYPE}
_CUSTOM_PTYPES: list = []   # pt.347 — admin-defined [(code, label, keywords)] from Turn Goals → Product types
# pt.347 — fixed karat boxes per category (user rule): jewellery 22K/18K/14K only · coins & bars 24K/22K only.
# Platinum has no karat (PT950) so it stays data-driven.
_FIXED_KARATS = {"GJW": ("22K", "18K", "14K"), "DJW": ("22K", "18K", "14K"), "PRJW": ("22K", "18K", "14K"), "UDJW": ("22K", "18K", "14K"), "GCGB": ("24K", "22K")}


def _ptype_code_for(label: str) -> str:
    return "C_" + _re.sub(r"[^A-Z0-9]+", "_", (label or "").upper()).strip("_")[:24]


def _clean_custom_ptypes(raw) -> list:
    """[{label, keywords[]}] → [(code, label, keywords)] — 2–30 char label, 1–12 keywords of 2–30 chars, ≤ 20 types."""
    out, seen = [], set()
    if not isinstance(raw, list):
        return out
    for it in raw[:20]:
        if not isinstance(it, dict):
            continue
        label = str(it.get("label") or "").strip()[:30]
        kws = it.get("keywords") or []
        if isinstance(kws, str):
            kws = kws.split(",")
        kws = tuple(dict.fromkeys(k.strip().upper() for k in kws if isinstance(k, str) and 2 <= len(k.strip()) <= 30))[:12]
        code = _ptype_code_for(label)
        if len(label) < 2 or not kws or code == "C_" or code in seen or code in _BUILTIN_PTYPE_CODES:
            continue
        seen.add(code)
        out.append((code, label, kws))
    return out


def _all_ptypes() -> list:
    """Custom types first (their keywords win), then the built-ins."""
    return list(_CUSTOM_PTYPES) + _PRODUCT_TYPES


def _ptype_codes() -> set:
    return {t[0] for t in _all_ptypes()} | {_OTHER_PTYPE}


_PTYPE_DISPLAY = ["CHAIN", "BANGLE", "RING", "EARRING", "PENDANT", "NECKLACE", "BRACELET", "SET", "CHAINPENDANT", "ANKLET", "MOGAPPU", "BLACKBEADS", "NOSEPIN", "CHUTTY", "ARMLET", "MATTY", "BULK", "COINBAR"]


def _ptype_order(code: str) -> int:
    """Display order: the familiar types first, then the extra built-ins, then admin-defined types, Other last."""
    if code in _PTYPE_DISPLAY:
        return _PTYPE_DISPLAY.index(code)
    if code == _OTHER_PTYPE:
        return 9999
    for i, t in enumerate(_CUSTOM_PTYPES):
        if t[0] == code:
            return 100 + i
    return 999


def _fixed_types_for(code: str) -> list:
    """pt.347 — product types always listed under a category (stock or not): coins → Coin / Bar; jewellery → every other type."""
    if (code or "").upper() in ("GCGB", "SCSB"):
        return ["COINBAR"]
    return [t[0] for t in _all_ptypes() if t[0] != "COINBAR"]


def _gap_pct(turn, target):
    """pt.347 — how far a turn sits from its target, in % (negative = trailing)."""
    if turn is None or target is None or target <= 0:
        return None
    return round((turn - target) / target * 100)


def _product_types_payload() -> list:
    rows = [{"code": c, "label": l, "keywords": list(k), "builtin": c in _BUILTIN_PTYPE_CODES} for c, l, k in _all_ptypes()]
    rows.append({"code": _OTHER_PTYPE, "label": "Other", "keywords": [], "builtin": True})
    rows.sort(key=lambda r: _ptype_order(r["code"]))
    return rows


_PT_PATTERN_CACHE: dict = {}


def _ptype_patterns() -> list:
    """[(code, compiled regex)] — keywords match whole words only (pt.347: 'KARA' no longer matches '22 KARAT', 'STUD' not 'STUDDED')."""
    key = tuple((c, k) for c, _l, k in _all_ptypes())
    pats = _PT_PATTERN_CACHE.get(key)
    if pats is None:
        pats = [(c, _re.compile(r"(?<![A-Z0-9])(?:" + "|".join(_re.escape(x) for x in k) + r")S?(?![A-Z0-9])")) for c, _l, k in _all_ptypes() if k]
        _PT_PATTERN_CACHE.clear()
        _PT_PATTERN_CACHE[key] = pats
    return pats


def _product_type(name: Optional[str]) -> Optional[str]:
    """Map a product name → a product-type code ('OTHER' when it matches no keyword; None for a blank name)."""
    n = (name or "").upper()
    if not n:
        return None
    for code, rx in _ptype_patterns():
        if rx.search(n):
            return code
    return _OTHER_PTYPE


def _ptype_label(code: str) -> str:
    for c, label, _k in _all_ptypes():
        if c == code:
            return label
    return "Other" if code == _OTHER_PTYPE else code



# --- shared parsing helpers (used by both single + bulk daily-stock upload) ---
def _cell_float(row, i):
    if i is None or i >= len(row):
        return 0.0
    v = row[i]
    try:
        return float(v)
    except (TypeError, ValueError):
        pass
    # pt.480 — tolerate "1,234.5", "10.57 g", "0.96 ct" (some exports write numbers as text with units)
    import re as _re
    m = _re.search(r"-?\d[\d,]*\.?\d*", str(v or ""))
    if not m:
        return 0.0
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return 0.0


# pt.480 — header spellings seen across the POS exports (the 12-Oct-2026 export renamed the weight / pieces / carat
# columns and every studded file saved with 0 g / 0 ct / 0 pcs). Order matters: most specific first.
_HDR_GROSS = ("gross weight", "gross wt", "grosswt", "gr. wt", "gr wt", "g. wt", "g.wt", "gwt", "gross")
_HDR_QTY = ("qty", "quantity", "pcs", "pieces", "piece", "no. of pcs", "no of pcs")
_HDR_NET = ("net wt.", "net weight", "net wt", "n.wt", "nwt")
_HDR_DIA_CT = ("diamond ct", "diamond carat", "dia ct", "dia. ct", "dia carat", "diamond wt.", "diamond wt", "dia wt", "dia. wt", "carat", "cts")
_HDR_PUR = ("purchase amount", "purchase amt", "purchase value", "purchaseamount", "purchase")


def _merged_headers(ws, header_idx: int, headers: List[str]) -> List[str]:
    """Two-row headers: when the row under the detected header carries only text (no numbers), treat it as the
    header's second line — fill blanks and join split labels (e.g. 'Gross' / 'Wt.' → 'gross wt.', 'Diamond' / 'Ct' → 'diamond ct')."""
    if header_idx + 1 > (ws.max_row or 0):
        return headers
    nxt = [str(c.value or "").strip().lower() for c in ws[header_idx + 1]]
    raw_nxt = [c.value for c in ws[header_idx + 1]]
    if not any(nxt) or any(isinstance(v, (int, float)) for v in raw_nxt) or any(_re_num.fullmatch(s.replace(",", "")) for s in nxt if s):
        return headers
    out = list(headers)
    for i, h in enumerate(out):
        if i < len(nxt) and nxt[i]:
            out[i] = (f"{h} {nxt[i]}".strip() if h else nxt[i])
    return out


import re as _re_mod
_re_num = _re_mod.compile(r"-?\d+(\.\d+)?")


def _header_ci(headers: List[str], *names):
    """Case/space-insensitive column index lookup — exact match first, then
    substring, over a list of lowercased header strings."""
    for nm in names:
        t = nm.replace(" ", "")
        for i, h in enumerate(headers):
            if h.replace(" ", "") == t:
                return i
    for nm in names:
        t = nm.replace(" ", "")
        for i, h in enumerate(headers):
            if t in h.replace(" ", ""):
                return i
    return None


_KARATS = ("24", "22", "21", "18", "14", "10", "9")


def _purity_from_name(name: Optional[str]) -> str:
    """Derive the purity label (22K/18K/…) from a product name like
    '22 KARAT CHAIN'. Coins/bars/ingots default to 24K. Used only when a
    product has stock but no sales row to inherit the purity from."""
    n = (name or "").upper()
    if "SILVER" in n:   # pt.229 — silver purities (925 sterling / 999 fine / 45)
        if "99.9" in n or "999" in n:
            return "999"
        if n.strip().startswith("45 ") or "45 SILVER" in n:
            return "45"
        return "925"
    for k in _KARATS:
        if f"{k} KARAT" in n or f"{k}KARAT" in n or f"{k}KT" in n or f"{k}K " in n or n.strip() == f"{k}K":
            return f"{k}K"
    if any(w in n for w in ("99.9", "999", "INGOT", "COIN", "BULLION", "BISCUIT", "TOLA")):
        return "24K"
    return "OTHER"


_KARAT_SET = {f"{k}K" for k in _KARATS}   # {"24K","22K","21K","18K","14K","10K","9K"}
# Explicit karat stated in a product name: "22 KARAT …", "18KT …", "14K …".
_KARAT_NAME_RE = _re.compile(r"(?<!\d)(\d{1,2})\s*(?:KARAT|KT|K)(?![A-Z0-9])")


def _karat_from_name(name):
    """Return the karat purity EXPLICITLY stated in a product name
    ('22 KARAT NOSEPIN'→'22K', '18KT …'→'18K', '14K …'→'14K'); else None.
    Unlike _purity_from_name this does NOT fall back to coin/999 heuristics, so
    it only overrides the source purity when the name is unambiguous."""
    for m in _KARAT_NAME_RE.finditer((name or "").upper()):
        k = m.group(1)
        if f"{k}K" in _KARAT_SET:
            return f"{k}K"
    return None


# pt.209 — Scrap melt-yield estimate. Scrap karats can include 19/20/21 (which
# only ever appear in the scrap section), so this uses a WIDER range than
# _karat_from_name (limited to _KARATS for the velocity report).
def _scrap_fine_karat(name):
    """Gold karat (8..24) stated in a scrap product name, for melt-yield
    estimation ('22 KT SCRAP …'→22, '19 KT …'→19). Returns int or None
    (e.g. DUST, SCRAP BAR — purity unknown)."""
    for m in _KARAT_NAME_RE.finditer((name or "").upper()):
        try:
            k = int(m.group(1))
        except (TypeError, ValueError):
            continue
        if 8 <= k <= 24:
            return k
    return None


def _scrap_fine_gold(products):
    """Estimated melt-yield = pure 24K-equivalent grams from the RELIABLE gross
    weight × karat/24 of each karat-marked scrap item (net wt is ignored — it is
    unreliable in the source ERP). Karat-less items (DUST, SCRAP BAR) can't be
    estimated, so their gross is returned separately as `unclassified_gross`."""
    fine = classified = unclassified = 0.0
    by_karat: Dict[str, dict] = {}
    for p in (products or []):
        g = float(p.get("gross_wt") or 0)
        if g <= 0:
            continue
        k = _scrap_fine_karat(p.get("product"))
        if k:
            f = g * k / 24.0
            fine += f
            classified += g
            bk = by_karat.setdefault(f"{k}K", {"karat": f"{k}K", "gross_wt": 0.0, "fine_wt": 0.0})
            bk["gross_wt"] += g
            bk["fine_wt"] += f
        else:
            unclassified += g
    return {
        "fine_gold_est": round(fine, 3),
        "classified_gross": round(classified, 3),
        "unclassified_gross": round(unclassified, 3),
        "fine_by_karat": sorted(
            [{"karat": v["karat"], "gross_wt": round(v["gross_wt"], 3), "fine_wt": round(v["fine_wt"], 3)}
             for v in by_karat.values()],
            key=lambda x: -int(x["karat"][:-1])),
    }



def _canonical_purity(cat_label, product_name, source_purity):
    """pt.195 — authoritative purity for grouping. Platinum → PT950. Otherwise
    the karat stated in the product NAME wins over the source purity column, so a
    product can never split across purity buckets from a stray mis-keyed row
    (e.g. one of 600 '22 KARAT NOSEPIN' invoices wrongly tagged 14K, or a lone
    '24 KARAT 99.9' tagged 14K/22K). Falls back to the source purity column only
    when the name has no explicit karat (e.g. 'INGOT')."""
    if cat_label == PLATINUM_LABEL:
        return "PT950"
    nk = _karat_from_name(product_name)
    if nk:
        return nk
    return (str(source_purity or "").strip().upper()) or "—"


def _karat_bucket(code, product_name) -> str:
    """pt.227 — karat label for the Value-Turn product-type drill-down. Platinum
    collapses to PT950; everything else uses the karat stated in the product name
    (falling back to the coin/999 → 24K heuristic, else 'OTHER')."""
    if _cat_label(code) == PLATINUM_LABEL:
        return "PT950"
    return _purity_from_name(product_name)


def _karat_sort_key(karat):
    """Numeric karats first, descending (24K→9K), then PT950/OTHER alphabetically."""
    k = (karat or "").upper()
    m = _re.match(r"^(\d+)K$", k)
    if m:
        return (0, -int(m.group(1)), k)
    return (1, 0, k)


def _add_purity_mismatch(acc: dict, branch, article_type, product, purity, source, n, last, refs=None):
    """pt.196 — accumulate a data-quality mismatch: a product whose NAME states a
    karat that disagrees with its typed `purity` column. Platinum is skipped (its
    purity is intentionally normalised to PT950); products with no explicit karat
    in the name are skipped (nothing to compare). pt.197 — carries up to 25 source
    invoice refs so the team can find & fix each row at source."""
    cat = _cat_label(article_type)
    if cat == PLATINUM_LABEL:
        return
    nk = _karat_from_name(product)
    if not nk:
        return
    typed = (str(purity or "").strip().upper()) or "—"
    if typed == nk:
        return
    b = normalize_branch(branch or "")
    key = (b, cat, (product or "").strip().upper(), typed, source)
    e = acc.get(key)
    if not e:
        e = acc[key] = {"branch": b, "category": cat, "product": (product or "").strip(),
                        "name_karat": nk, "typed_purity": typed, "source": source,
                        "count": 0, "last_date": None, "last_display": None, "invoices": []}
    e["count"] += int(n or 0)
    if last and (not e["last_date"] or last > e["last_date"]):
        e["last_date"] = last
        e["last_display"] = _iso_to_ddmmyyyy(last)
    for rf in (refs or []):
        if len(e["invoices"]) >= 25:
            break
        e["invoices"].append({
            "invoice_no": (rf.get("invoice_no") or "").strip() or None,
            "date": rf.get("date"),
            "date_display": _iso_to_ddmmyyyy(rf.get("date")) if rf.get("date") else None,
            "sales_person": (rf.get("sales_person") or "").strip() or None,
            "barcode": (rf.get("barcode") or "").strip() or None,
        })



def _add_product(a: dict, product: str, gwt: float, nwt: float, qty: float, pur: float, carat: float):
    """Accumulate a per-product stock line inside a category's acc bucket
    (aggregating duplicate product names across rows)."""
    product = (product or "").strip()
    if not product:
        return
    p = a.setdefault("products", {}).setdefault(product, {
        "product": product, "purity": _purity_from_name(product),
        "gross_wt": 0.0, "net_wt": 0.0, "qty": 0.0, "purchase_amount": 0.0, "carat": 0.0,
    })
    p["gross_wt"] += gwt
    p["net_wt"] += nwt
    p["qty"] += qty
    p["purchase_amount"] += pur
    p["carat"] += carat


def _detect_daily_layout(ws):
    """Find the header row and classify the Excel as either the per-item
    'Current Stock' report (Article + Purchase Amount) or the section-based
    'Stock Summary Report' (Jewellery Type + Closing Gross Wt). The Stock
    Summary can have a TWO-ROW merged header — the 'Jewellery Type' label on one
    row and the 'Closing Gross Wt.' sub-headers on the next — so we also look at
    the following row. Returns (layout, header_idx, headers) or (None, None, [])."""
    maxr = ws.max_row
    for r in range(1, min(25, maxr + 1)):
        vals = [str(c.value or "").strip().lower() for c in ws[r]]
        has_article = "article" in vals
        has_purchase = any("purchase" in v for v in vals)   # pt.480 — 'Purchase Amount' / 'Purchase Amt' / 'Purchase Value'
        if has_article and has_purchase:
            return "current_stock", r, vals
        has_jtype = any("jewellery type" in v for v in vals)
        if has_jtype:
            nxt = [str(c.value or "").strip().lower() for c in ws[r + 1]] if r + 1 <= maxr else []
            if any("closing gross" in v for v in vals) or any("closing gross" in v for v in nxt):
                return "gold_summary", r, vals
    return None, None, []


def _classify_current_stock(ws, header_idx: int, data_rows, i_art, i_prod) -> str:
    """A per-item 'Current Stock' report comes in two flavours that share the
    same Article + Purchase-Amount header:
      • STUDDED file — Diamond/Precious/Uncut/Platinum (value basis).
      • GOLD file — per-item GJW/GCGB, e.g. a 'Gold Current Stock Report'
        (weight basis).
    Classify from the sheet title/metadata banner plus the codes actually
    present. Returns 'gold' or 'studded'."""
    n_gold = n_stud = n_silver = 0
    for row in data_rows:
        prod = str(row[i_prod]).strip() if (i_prod is not None and i_prod < len(row) and row[i_prod] not in (None, "")) else ""
        code_raw = str(row[i_art]).strip().upper() if (i_art is not None and i_art < len(row) and row[i_art] not in (None, "")) else ""
        if not code_raw and not prod:
            continue
        code = code_raw if code_raw in DAILY_STOCK_CODES else _infer_stock_code(prod)
        if code in GOLD_CODES:
            n_gold += 1
        elif code in SILVER_CODES:
            n_silver += 1
        elif code in STUDDED_CODES:
            n_stud += 1
    blob = f"{ws.title or ''} " + " ".join(
        str(ws.cell(r, c).value or "")
        for r in range(1, max(header_idx, 1))
        for c in range(1, min(ws.max_column, 4) + 1)
    )
    blob = blob.upper()
    title_gold = "GOLD" in blob and "DIAMOND" not in blob
    # pt.229 — a silver-only file (SJW/SCSB, no gold/studded rows) is a silver
    # current-stock report (weight basis).
    if n_silver > 0 and n_gold == 0 and n_stud == 0:
        return "silver"
    # A file with gold rows and no studded rows is a gold current-stock report;
    # a gold-titled file with gold rows likewise. Otherwise treat as studded so
    # a stray gold row in a diamond file can't clash with the gold snapshot.
    if (n_gold > 0 and n_stud == 0) or (title_gold and n_gold > 0):
        return "gold"
    return "studded"


def _parse_current_stock_rows(ws, header_idx: int, headers: List[str]):
    """Per-item 'Current Stock' report → roll Purchase Amount + weights up per
    category code (from the 'Article' column, name-inferred when blank).

    Handles BOTH the studded (Diamond/Precious/Uncut/Platinum, value basis) and
    the per-item GOLD current-stock report (GJW/GCGB, weight basis — its Gross
    Weight is the day's closing gold stock). The flavour is auto-detected so a
    'Gold Current Stock Report' is captured while a diamond file's stray gold
    row is still ignored (gold there comes from the Stock Summary Report)."""
    i_art = _header_ci(headers, "article")
    i_prod = _header_ci(headers, "product name", "product")
    headers = _merged_headers(ws, header_idx, headers)   # pt.480 — two-row header support
    i_qty = _header_ci(headers, *_HDR_QTY)
    i_gwt = _header_ci(headers, *_HDR_GROSS)
    i_nwt = _header_ci(headers, *_HDR_NET)
    i_pur = _header_ci(headers, *_HDR_PUR)
    i_dct = _header_ci(headers, *_HDR_DIA_CT)
    if i_pur is None:
        raise HTTPException(status_code=400, detail="No 'Purchase Amount' column found in the file.")
    # a 'Diamond Ct' column named plainly 'Carat' must not be confused with the gross-weight column
    if i_dct is not None and i_dct == i_gwt:
        i_dct = None
    data_rows = list(ws.iter_rows(min_row=header_idx + 1, values_only=True))
    flavour = _classify_current_stock(ws, header_idx, data_rows, i_art, i_prod)
    _parse_current_stock_rows.last_headers = [h for h in headers if h]   # surfaced in the upload error / snapshot
    _parse_current_stock_rows.last_columns = {"gross_wt": i_gwt, "qty": i_qty, "net_wt": i_nwt, "diamond_ct": i_dct, "purchase": i_pur}
    if flavour == "gold":
        target_codes = GOLD_CODES
    elif flavour == "silver":      # pt.229 — silver current-stock report
        target_codes = SILVER_CODES
    else:
        target_codes = STUDDED_CODES
    acc: Dict[str, dict] = {}
    unmapped: Dict[str, int] = {}
    group_rows: Dict[str, int] = {}
    rows_used = 0
    for row in data_rows:
        prod = str(row[i_prod]).strip() if (i_prod is not None and i_prod < len(row) and row[i_prod] not in (None, "")) else ""
        code_raw = str(row[i_art]).strip().upper() if (i_art is not None and i_art < len(row) and row[i_art] not in (None, "")) else ""
        pur, gwt, nwt, qty = _cell_float(row, i_pur), _cell_float(row, i_gwt), _cell_float(row, i_nwt), _cell_float(row, i_qty)
        if not code_raw and not prod:
            continue  # totals / blank row
        if _is_group_total_row(prod):
            # pt.301 — category label line (e.g. "UNCUT JEWELLERY"), not an item.
            group_rows[prod.upper()] = group_rows.get(prod.upper(), 0) + 1
            continue
        code = code_raw if code_raw in DAILY_STOCK_CODES else _infer_stock_code(prod)
        # Capture only the detected flavour's family. For a studded file this
        # skips any stray GJW/GCGB (gold arrives via the Stock Summary Report);
        # for a gold file it skips any stray studded row.
        if code not in target_codes:
            key = code_raw or (prod[:24] or "BLANK")
            unmapped[key] = unmapped.get(key, 0) + 1
            continue
        a = acc.setdefault(code, {"purchase_amount": 0.0, "gross_wt": 0.0, "net_wt": 0.0, "qty": 0.0, "lines": 0})
        a["purchase_amount"] += pur
        a["gross_wt"] += gwt
        a["net_wt"] += nwt
        a["qty"] += qty
        a["lines"] += 1
        # per-product detail (Diamond carats come from the 'Diamond Ct' column)
        _add_product(a, prod, gwt, nwt, qty, pur, _cell_float(row, i_dct) if code == "DJW" else 0.0)
        rows_used += 1
    for _lbl, _n in group_rows.items():
        # surfaced to the uploader as a skipped "group line" (not an item row)
        unmapped[f"GROUP LINE: {_lbl}"] = unmapped.get(f"GROUP LINE: {_lbl}", 0) + _n
    return acc, unmapped, rows_used


def _parse_gold_summary_rows(ws, header_idx: int, headers: List[str]):
    """Section-based 'Stock Summary Report'. Data is grouped under a bare code
    section header (GCGB / GJW), then a 'TOTAL =' row per section carries the
    day's Closing Gross Wt / Closing Pcs — that is the Gold daily stock. We take
    the CLOSING (end-of-day) figures and ignore the GRAND TOTAL footer.

    Handles BOTH a single-row header (Jewellery Type + Closing … on one row) and
    a two-row merged header (Jewellery Type label on `header_idx`, the
    Closing/Opening/Sales sub-columns on `header_idx + 1`)."""
    # The category column is wherever the 'Jewellery Type' label sits.
    i_type = None
    for i, h in enumerate(headers):
        if h.replace(" ", "") in ("jewellerytype", "jewellery"):
            i_type = i
            break
    if i_type is None:
        i_type = 0
    # The Closing sub-columns may be on the header row itself OR the next row.
    sub_vals = headers
    sub_idx = header_idx
    if _header_ci(headers, "closing gross wt.", "closing gross wt", "closing gross") is None:
        nxt = [str(c.value or "").strip().lower() for c in ws[header_idx + 1]] if header_idx + 1 <= ws.max_row else []
        if _header_ci(nxt, "closing gross wt.", "closing gross wt", "closing gross") is not None:
            sub_vals = nxt
            sub_idx = header_idx + 1
    i_cpcs = _header_ci(sub_vals, "closing pcs.", "closing pcs")
    i_cgwt = _header_ci(sub_vals, "closing gross wt.", "closing gross wt", "closing gross")
    i_cnwt = _header_ci(sub_vals, "closing net wt", "closing net wt.")
    if i_cgwt is None:
        raise HTTPException(status_code=400, detail="Stock Summary Report missing a 'Closing Gross Wt.' column.")
    acc: Dict[str, dict] = {}
    unmapped: Dict[str, int] = {}
    scrap: Dict[str, dict] = {"gross_wt": 0.0, "net_wt": 0.0, "qty": 0.0, "lines": 0, "products": {}}
    rows_used = 0
    current: Optional[str] = None
    for row in ws.iter_rows(min_row=sub_idx + 1, values_only=True):
        cell = str(row[i_type]).strip() if (i_type is not None and i_type < len(row) and row[i_type] not in (None, "")) else ""
        if not cell:
            continue
        up = cell.upper()
        if up in DAILY_STOCK_CODES:          # a bare code = section header
            current = up
            continue
        if up in _SCRAP_SECTION_LABELS:      # scrap/dust/melting section header
            current = "__SCRAP__"
            continue
        if up.startswith("TOTAL") and not up.startswith("GRAND"):
            # only Gold sections carry weight-based stock in this report; scrap
            # is captured separately and never enters a turn.
            if current in GOLD_CODES:
                a = acc.setdefault(current, {"purchase_amount": 0.0, "gross_wt": 0.0, "net_wt": 0.0, "qty": 0.0, "lines": 0})
                a["gross_wt"] += _cell_float(row, i_cgwt)
                a["net_wt"] += _cell_float(row, i_cnwt)
                a["qty"] += _cell_float(row, i_cpcs)
                a["lines"] += 1
                rows_used += 1
            elif current == "__SCRAP__":
                scrap["gross_wt"] += _cell_float(row, i_cgwt)
                # pt.209 — the source ERP's scrap 'Closing Net Wt' is unreliable
                # (net > gross, negatives); track Gross + Pieces only, never net.
                scrap["qty"] += _cell_float(row, i_cpcs)
                scrap["lines"] += 1
            elif current:
                unmapped[current] = unmapped.get(current, 0) + 1
            current = None                    # a TOTAL closes its section
            continue
        if up.startswith("GRAND"):
            current = None
            continue
        # per-product row inside a Gold section — capture its Closing figures
        if _is_group_total_row(cell):     # pt.301 — category label line, not an item
            continue
        if current in GOLD_CODES:
            a = acc.setdefault(current, {"purchase_amount": 0.0, "gross_wt": 0.0, "net_wt": 0.0, "qty": 0.0, "lines": 0})
            _add_product(a, cell, _cell_float(row, i_cgwt), _cell_float(row, i_cnwt), _cell_float(row, i_cpcs), 0.0, 0.0)
        elif current == "__SCRAP__":
            # pt.209 — scrap net wt is unreliable in the source (net > gross) → 0
            _add_product(scrap, cell, _cell_float(row, i_cgwt), 0.0, _cell_float(row, i_cpcs), 0.0, 0.0)
    scrap_out = scrap if (scrap["lines"] or scrap["products"]) else None
    return acc, unmapped, rows_used, scrap_out


def _parse_daily_stock_workbook(ws):
    """Detect the layout and return (layout, acc, unmapped, rows_used, scrap).
    `scrap` is the separate Scrap/Dust snapshot (dict) from a gold Stock Summary
    Report, or None — it is never mixed into any category's stock turn."""
    layout, header_idx, headers = _detect_daily_layout(ws)
    _parse_current_stock_rows.last_headers = []
    if layout == "current_stock":
        acc, unmapped, rows_used = _parse_current_stock_rows(ws, header_idx, headers)
        scrap = None
        _guard_zero_weights(acc)
    elif layout == "gold_summary":
        acc, unmapped, rows_used, scrap = _parse_gold_summary_rows(ws, header_idx, headers)
    else:
        raise HTTPException(status_code=400, detail="Unrecognised file. Expected a 'Current Stock' report (Article + Purchase Amount) or a 'Stock Summary Report' (Jewellery Type + Closing Gross Wt).")
    return layout, acc, unmapped, rows_used, scrap


def _guard_zero_weights(acc: dict):
    """pt.480 — refuse a per-item file whose weight / pieces / carat columns all read 0 while values are present:
    Avg Stock and Stock Turn would silently become 0 for every category in it (this is what happened from 12-Oct-2026)."""
    if not acc:
        return
    tot_pur = sum(float(a.get("purchase_amount") or 0) for a in acc.values())
    tot_wt = sum(float(a.get("gross_wt") or 0) for a in acc.values())
    tot_qty = sum(float(a.get("qty") or 0) for a in acc.values())
    tot_ct = sum(float(p.get("carat") or 0) for a in acc.values() for p in (a.get("products") or {}).values())
    if tot_pur > 0 and tot_wt == 0 and tot_qty == 0 and tot_ct == 0:
        hdrs = getattr(_parse_current_stock_rows, "last_headers", None) or []
        raise HTTPException(status_code=400, detail=(
            "This file has purchase values but NO weight / pieces / carat figures could be read, so Avg Stock and Stock Turn would show 0. "
            "Expected columns like 'Gross Wt', 'Qty' (or 'Pcs') and 'Diamond Ct'. Columns found: " + ", ".join(hdrs[:20]) +
            ". Please export the report with the weight columns, or send this file to support."))


def _scrap_response(scrap: Optional[dict]) -> Optional[dict]:
    """Shape a parsed scrap bucket for API responses (rounded, product list)."""
    if not scrap:
        return None
    return {
        "gross_wt": round(scrap.get("gross_wt") or 0, 3),
        "net_wt": round(scrap.get("net_wt") or 0, 3),
        "qty": round(scrap.get("qty") or 0, 2),
        "lines": scrap.get("lines") or 0,
        "products": [
            {"product": p["product"], "gross_wt": round(p["gross_wt"], 3),
             "net_wt": round(p["net_wt"], 3), "qty": round(p["qty"], 2)}
            for p in (scrap.get("products") or {}).values()
        ],
    }


async def _save_scrap_snapshot(branch: str, iso: str, scrap: Optional[dict], employee_id: str, source_file: str):
    """Upsert one branch+date Scrap/Dust snapshot (own collection, never in a
    turn). No-op when the file has no scrap section, so re-uploading a Diamond
    file for the same day doesn't wipe an existing gold scrap snapshot."""
    if not scrap or not (scrap.get("lines") or scrap.get("products")):
        return
    now = datetime.now(timezone.utc)
    await db[STOCK_SCRAP_COL].delete_many({"branch": branch, "date": iso})
    doc = _scrap_response(scrap) or {}
    doc.update({"branch": branch, "date": iso, "uploaded_at": now,
                "uploaded_by": employee_id, "source_file": source_file})
    await db[STOCK_SCRAP_COL].insert_one(doc)


def _detect_date_from_filename(name: Optional[str]) -> Optional[str]:
    """Pull an ISO date from a report filename, e.g.
    'Diamond_..._08_08_2026.xlsx' → 2026-08-08 or
    'Stock Summary Report-2026-08-08 (1).xlsx' → 2026-08-08."""
    import re
    from datetime import date as _date
    s = name or ""
    m = re.search(r"(20\d{2})[-_./](\d{1,2})[-_./](\d{1,2})", s)
    if m:
        y, mo, d = m.groups()
        try:
            return _date(int(y), int(mo), int(d)).isoformat()
        except ValueError:
            pass
    m = re.search(r"(\d{1,2})[-_./](\d{1,2})[-_./](20\d{2})", s)
    if m:
        d, mo, y = m.groups()
        try:
            return _date(int(y), int(mo), int(d)).isoformat()
        except ValueError:
            pass
    return None


def _branch_keyword_index():
    """pt.178 — {UPPER keyword -> {canonical branches}} for filename branch
    detection: every known spelling of each branch + its 3-letter first-word
    prefix (KAR/BAR/HAM/MUS/SAF/HO). A keyword that maps to >1 branch is
    treated as ambiguous by the caller.
    pt.451 — covers EVERY active store (Branch Management + aliases), not only the
    hardcoded legacy ones, so 'AL QUOZ GOLD 30-10-2026.xlsx' files under AL QUOZ."""
    from routes.sales_dashboard.core import active_canonical_branches, get_all_variants
    import re as _re
    kw: dict = {}

    def _add(k, canon):
        k = (k or "").upper().strip()
        if len(k) < 2:
            return
        kw.setdefault(k, set()).add(canon)

    for canon in active_canonical_branches():
        for v in get_all_variants(canon):
            vu = str(v).upper()
            _add(vu.replace(" ", ""), canon)          # SAFARIMALL, ALKARAMA, ALQUOZ
            for part in _re.split(r"[^A-Z0-9]+", vu):
                if part and part != "AL":
                    _add(part, canon)                  # SAFARI, MALL, KARAMA, HAMDAN, HO, QUOZ
        words = [w for w in _re.split(r"[^A-Z0-9]+", canon) if w and w != "AL"]
        first = words[0] if words else ""
        if len(first) >= 3:
            _add(first[:3], canon)                     # KAR, BAR, HAM, MUS, SAF, QUO
    return kw


_GENERIC_TOKENS = {  # pt.451 — words that appear in any store's address / report title and must never pick a store
    "MALL", "CENTER", "CENTRE", "STORE", "SHOP", "BRANCH", "ROAD", "STREET", "ST", "DUBAI", "SHARJAH", "ABU", "DHABI", "UAE", "AL",
    "THE", "OF", "AND", "GOLD", "DIAMOND", "DMD", "JEWELLERY", "JEWELRY", "JEWELLERS", "LLC", "REPORT", "STOCK", "CURRENT", "SUMMARY",
    "NISHKA", "MOMENTOUS", "FROM", "TO", "XLSX", "XLS", "PCS", "WT", "NEW", "OLD",
}


def _detect_branch_from_filename(name: Optional[str]) -> Optional[str]:
    """pt.178 — Guess the branch from a stock filename, e.g.
    'KAR DMD 06-07-2026.xlsx' → KARAMA, 'BARSHA GOLD ....xlsx' → BARSHA.
    Matches whole filename tokens against each branch's known spellings + a
    3-letter first-word prefix. Returns a canonical branch ONLY on a unique
    match (never guesses when ambiguous).
    pt.451 — generic address words ('Mall', 'Dubai'…) are ignored, so 'Al Quoz Mall' is AL QUOZ (not SAFARI MALL
    too); a spelling shared by two stores ('Mussafah' → MUSAFFAH / SILVER-MUSSAFAH) goes to the store it spells in
    full unless the other store's own word ('Silver') is present too."""
    import re as _re
    from routes.sales_dashboard.core import get_all_variants
    tokens = {t for t in _re.split(r"[^A-Z0-9]+", (name or "").upper()) if t} - _GENERIC_TOKENS
    if not tokens:
        return None
    kw = _branch_keyword_index()
    score: dict = {}
    for t in tokens:
        canons = kw.get(t) or set()
        for c in canons:
            score[c] = score.get(c, 0) + (2 if len(canons) == 1 else 1)
    if not score:
        return None
    best = max(score.values())
    winners = [c for c, v in score.items() if v == best]
    if len(winners) == 1:
        return winners[0]
    spelled = [c for c in winners if any(str(v).upper().replace(" ", "") in tokens or str(v).upper() in tokens for v in get_all_variants(c))]
    return spelled[0] if len(spelled) == 1 else None


def _extract_meta_from_workbook(ws) -> tuple:
    """pt.179 — Read the BRANCH and DATE straight from the report's own header
    rows, which the POS export always prints: the branch appears in the address
    line (row ~2, e.g. '... Karama Center ... Al Karama ...' or '... Safari Mall
    ...') and the stock date in a 'Report From :- YYYY/MM/DD To :- ...' line
    (row ~4). Returns (branch|None, iso_date|None) — branch only on a unique
    match. This is more reliable than the filename, which staff name loosely."""
    import re as _re
    from datetime import date as _date
    lines = []
    for r in range(1, min(9, (ws.max_row or 0) + 1)):
        parts = []
        for c in range(1, min(ws.max_column or 1, 8) + 1):
            v = ws.cell(row=r, column=c).value
            if v not in (None, ""):
                parts.append(str(v))
        if parts:
            lines.append(" ".join(parts))
    blob = "  ".join(lines)
    if not blob:
        return None, None
    # DATE — the stock date is the "To :- <date>". The Gold "Stock Summary
    # Report" prints 'From :- X To :- X' (same day), but the Diamond CURRENT-
    # STOCK report prints 'From :- <today/run-date> To :- <stock date>'. Using
    # "From" would file EVERY diamond report under the day it was generated, so a
    # whole month of files would collapse onto one date and overwrite each other.
    # Prefer To, then From, then any date in the header block. (pt.181)
    def _hdr_date(label):
        mm = _re.search(label + r"\s*:?\-?\s*(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", blob, _re.I)
        if mm:
            gy, gmo, gd = mm.groups()
        else:
            mm = _re.search(label + r"\s*:?\-?\s*(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})", blob, _re.I)
            if not mm:
                return None
            gd, gmo, gy = mm.groups()
        try:
            return _date(int(gy), int(gmo), int(gd)).isoformat()
        except (ValueError, TypeError):
            return None
    iso = _hdr_date(r"\bto\b") or _hdr_date(r"\bfrom\b")
    if not iso:
        m = _re.search(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", blob) or _re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})", blob)
        if m:
            g = m.groups()
            gy, gmo, gd = (g[0], g[1], g[2]) if len(g[0]) == 4 else (g[2], g[1], g[0])
            try:
                iso = _date(int(gy), int(gmo), int(gd)).isoformat()
            except (ValueError, TypeError):
                iso = None
    # BRANCH — match branch keywords against the address/header text.
    branch = _detect_branch_from_filename(blob)
    return branch, iso

async def _snapshot_exists(branch: str, iso: str, codes) -> bool:
    """pt.181 — True when a snapshot already exists for this branch + date + the
    same type-group (Gold vs studded) being uploaded, i.e. a re-upload would
    REPLACE it. Matches every branch spelling."""
    if not (branch and iso and codes):
        return False
    bvar = get_all_variants(branch) or [branch]
    n = await db[DAILY_STOCK_COL].count_documents(
        {"branch": {"$in": bvar}, "date": iso, "article_type": {"$in": list(codes)}})
    return n > 0





# Non-item / aggregate stock lines that must never trigger a purity warning:
# scrap, dust, and section/grand TOTAL rows are not real priced articles — the
# report already totals them and we compute our own category totals. A bare
# category name (e.g. 'GOLD JEWLLERY') is a generic catch-all, not a karat item.
_NON_ITEM_KEYWORDS = ("SCRAP", "DUST", "TOTAL", "GRAND")
_GENERIC_NAMES = {"GOLD JEWLLERY", "GOLD JEWELLERY", "GOLD JEWELERY", "GOLD"}


def _collect_no_purity_lines(acc: dict):
    """pt.126.17 — ENTRY-LEVEL validation. A stock line whose purity can't be
    determined (no 22K/18K/… in the name, e.g. a specific mis-named item) lands
    in the 'OTHER' bucket, so the uploader is warned to fix the purity at source
    and re-upload. Coins/bars default to 24K so they are never flagged.

    pt.158.1 — We only flag lines that ACTUALLY carry stock for the category's
    turn (gold → Gross Wt > 0, studded → Purchase Amount > 0). Non-priced /
    aggregate lines — scrap, dust, TOTAL rows, and generic catch-all names like
    'GOLD JEWLLERY' (which typically has 0 gross weight) — are ignored, so a
    clean Stock Summary upload no longer raises a spurious 'purity not found'."""
    warnings = []
    for code, a in acc.items():
        is_gold = code in GOLD_CODES
        for p in (a.get("products") or {}).values():
            name = (p.get("product") or "").strip().upper()
            if any(k in name for k in _NON_ITEM_KEYWORDS) or name in _GENERIC_NAMES:
                continue
            gwt = round(p.get("gross_wt") or 0, 3)
            pur = round(p.get("purchase_amount") or 0, 2)
            # skip lines that don't move this category's turn metric
            if (is_gold and gwt <= 0) or ((not is_gold) and pur <= 0):
                continue
            if (p.get("purity") or "").strip().upper() in ("", "OTHER", "—", "-"):
                warnings.append({
                    "category": _cat_label(code), "code": code,
                    "product": p.get("product") or "(unnamed)",
                    "gross_wt": gwt,
                    "qty": round(p.get("qty") or 0, 2),
                    "purchase_amount": pur,
                })
    warnings.sort(key=lambda x: (x["gross_wt"] + x["purchase_amount"]), reverse=True)
    return warnings


async def _save_daily_snapshot(branch: str, iso: str, acc: dict, employee_id: str, source_file: str):
    """Upsert one branch+date's category snapshots (replaces only the codes
    present in this file, so studded + gold uploads for the same day co-exist)."""
    import uuid as _uuid
    now = datetime.now(timezone.utc)
    batch = str(_uuid.uuid4())[:8]
    codes_present = list(acc.keys())
    await db[DAILY_STOCK_COL].delete_many({"branch": branch, "date": iso, "article_type": {"$in": codes_present}})
    docs = []
    for code, a in acc.items():
        docs.append({
            "branch": branch, "date": iso, "article_type": code, "category": _cat_label(code),
            "basis": _daily_basis(code),
            "purchase_amount": round(a["purchase_amount"], 3), "gross_wt": round(a["gross_wt"], 3),
            "net_wt": round(a["net_wt"], 3), "qty": round(a["qty"], 3), "lines": a["lines"],
            "products": [
                {"product": p["product"], "purity": p["purity"],
                 "gross_wt": round(p["gross_wt"], 3), "net_wt": round(p["net_wt"], 3),
                 "qty": round(p["qty"], 2), "purchase_amount": round(p["purchase_amount"], 3),
                 "carat": round(p["carat"], 3)}
                for p in (a.get("products") or {}).values()
            ],
            "uploaded_at": now, "uploaded_by": employee_id, "source_file": source_file,
            "upload_batch_id": batch,
            "source_headers": (getattr(_parse_current_stock_rows, "last_headers", None) or [])[:40],   # pt.480 — diagnostics
        })
    if docs:
        await db[DAILY_STOCK_COL].insert_many(docs)
    return codes_present


async def _prev_day_totals(branch: str, iso: str, codes: List[str]) -> Dict[str, dict]:
    """pt.159 (Preview Diff) — for each category code, the most recent snapshot
    STRICTLY BEFORE `iso` for this branch, so the preview can flag odd jumps vs
    the previous uploaded day."""
    out: Dict[str, dict] = {}
    for code in codes:
        doc = await db[DAILY_STOCK_COL].find_one(
            {"branch": branch, "article_type": code, "date": {"$lt": iso}},
            {"_id": 0, "date": 1, "gross_wt": 1, "purchase_amount": 1},
            sort=[("date", -1)],
        )
        if doc:
            out[code] = {
                "prev_date": doc.get("date"),
                "prev_date_display": _iso_to_ddmmyyyy(doc.get("date")),
                "prev_gross_wt": round(float(doc.get("gross_wt") or 0), 3),
                "prev_purchase_amount": round(float(doc.get("purchase_amount") or 0), 2),
            }
    return out



@router.post("/stock-turn/daily-stock/upload")
async def upload_daily_current_stock(
    file: UploadFile = File(...),
    employee_id: str = Form(...),
    branch: Optional[str] = Form(None),
    date: Optional[str] = Form(None),
    preview: bool = Form(False),
):
    """Upload one branch's daily stock for a given date. Auto-detects the file
    layout — the per-item 'Current Stock' report (studded categories, value
    basis) OR the section-based 'Stock Summary Report' (Gold GJW/GCGB, weight
    basis, from each section's Closing Gross Wt TOTAL). Stores one snapshot row
    per (branch, date, category); re-uploading replaces only the categories
    present in the new file, so a studded + a gold file for the same day
    co-exist.

    pt.158.2 — when `preview=true` the file is only PARSED (totals + warnings +
    scrap returned) and NOTHING is saved, so the uploader can confirm first."""
    from datetime import date as _date
    from helpers.permissions import verify_permission
    if not employee_id or not await verify_permission(employee_id, "stock_turn", "add"):
        raise HTTPException(status_code=403, detail="You don't have permission to upload stock. Ask an admin to enable Stock Turn upload for your role.")
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not open Excel: {e}")

    # pt.179 — read branch + date from the file's own header first (address line
    # + 'Report From :- date'); the filename and the pickers are only fallbacks.
    content_b, content_iso = _extract_meta_from_workbook(ws)
    form_iso = None
    if date:
        try:
            form_iso = _date.fromisoformat(str(date)[:10]).isoformat()
        except ValueError:
            form_iso = None
    iso = content_iso or _detect_date_from_filename(file.filename) or form_iso
    if not iso:
        raise HTTPException(status_code=400, detail="Couldn't find a date in the file or its name. Please pick a Stock Date above, or use a file whose header shows 'Report From :- date'.")
    b = content_b or _detect_branch_from_filename(file.filename) or (normalize_branch(branch) if branch else None)
    if not b:
        raise HTTPException(status_code=400, detail="Couldn't tell which branch this file is for. Please pick a Branch above, or use a file whose header shows the branch address.")
    final = await _stock_upload_allowed_branches(employee_id)
    if final is not None and b not in final:
        raise HTTPException(status_code=403, detail=f"'{b}' is outside your branch scope.")

    layout, acc, unmapped, rows_used, scrap = _parse_daily_stock_workbook(ws)
    if not acc and not scrap:
        raise HTTPException(status_code=400, detail="No recognisable stock rows (Diamond/Precious/Uncut/Platinum/Gold) found in the file.")

    if preview:
        codes_present = list(acc.keys())
        exists = await _snapshot_exists(b, iso, list(acc.keys()))
    else:
        codes_present = await _save_daily_snapshot(b, iso, acc, employee_id, file.filename)
        await _save_scrap_snapshot(b, iso, scrap, employee_id, file.filename)
        _clear_stock_turn_cache()
        exists = False
    no_purity = _collect_no_purity_lines(acc)
    prev = await _prev_day_totals(b, iso, list(acc.keys()))
    return {
        "success": True, "preview": bool(preview), "file": file.filename,
        "branch": b, "branch_detected": bool(content_b or _detect_branch_from_filename(file.filename)),
        "exists": exists,
        "date": iso, "date_display": _iso_to_ddmmyyyy(iso),
        "date_detected": bool(content_iso or _detect_date_from_filename(file.filename)),
        "layout": layout, "rows_used": rows_used,
        "categories": [{
            "code": c, "category": _cat_label(c), "basis": _daily_basis(c),
            "purchase_amount": round(acc[c]["purchase_amount"], 2),
            "gross_wt": round(acc[c]["gross_wt"], 3), "lines": acc[c]["lines"],
            **prev.get(c, {}),
        } for c in sorted(codes_present, key=lambda x: _DAILY_CAT_ORDER.get(x, 99))],
        "unmapped": unmapped,
        "warnings": no_purity,
        "no_purity_count": len(no_purity),
        "scrap": _scrap_response(scrap),
    }


@router.post("/stock-turn/daily-stock/bulk-upload")
async def bulk_upload_daily_current_stock(
    files: List[UploadFile] = File(...),
    employee_id: str = Form(...),
    branch: Optional[str] = Form(None),
    date: Optional[str] = Form(None),
    preview: bool = Form(False),
):
    """Upload SEVERAL daily stock files in one action. pt.178 — each file's
    BRANCH and DATE are auto-detected from its filename (e.g. 'KAR DMD
    06-07-2026.xlsx' → KARAMA · 06/07/2026); the layout (Diamond vs Gold) still
    comes from the file's contents. The picker `branch` / `date` are used only as
    a fallback when a file's name doesn't reveal them. Both layouts are
    auto-detected, so a whole week — or a day's studded + gold files together —
    can be loaded at once.

    pt.158.2 — `preview=true` parses every file and returns each file's totals /
    warnings / scrap WITHOUT saving, so the whole batch can be confirmed first."""
    from datetime import date as _date
    from helpers.permissions import verify_permission
    if not employee_id or not await verify_permission(employee_id, "stock_turn", "add"):
        raise HTTPException(status_code=403, detail="You don't have permission to upload stock. Ask an admin to enable Stock Turn upload for your role.")
    picker_b = normalize_branch(branch) if (branch and str(branch).strip().lower() != "auto") else None
    final = await _stock_upload_allowed_branches(employee_id)
    if picker_b and final is not None and picker_b not in final:
        raise HTTPException(status_code=403, detail="Branch outside your scope.")

    fallback_iso = None
    if date:
        try:
            fallback_iso = _date.fromisoformat(str(date)[:10]).isoformat()
        except ValueError:
            fallback_iso = None

    results = []
    saved = 0
    for f in files:
        try:
            contents = await f.read()
            wb = load_workbook(io.BytesIO(contents), data_only=True)
            ws = wb.active
        except Exception as e:
            results.append({"file": f.filename, "ok": False, "error": f"Could not open Excel: {e}"})
            continue
        # pt.179 — read branch + date from the file's header first, then the
        # filename, then the picker/fallback.
        content_b, content_iso = _extract_meta_from_workbook(ws)
        iso = content_iso or _detect_date_from_filename(f.filename) or fallback_iso
        det_b = content_b or _detect_branch_from_filename(f.filename)
        use_b = det_b or picker_b
        detected = bool(det_b)
        if not use_b:
            results.append({"file": f.filename, "ok": False, "date": iso,
                            "error": "Couldn't tell which branch this file is for — pick a branch above, or use a file whose header/name shows the branch."})
            continue
        if final is not None and use_b not in final:
            results.append({"file": f.filename, "ok": False, "date": iso, "branch": use_b,
                            "branch_detected": detected, "error": f"'{use_b}' is outside your branch scope."})
            continue
        if not iso:
            results.append({"file": f.filename, "ok": False, "branch": use_b, "branch_detected": detected,
                            "error": "Couldn't find a date in the file header or its name. Set a Stock Date above as a fallback."})
            continue
        try:
            layout, acc, unmapped, rows_used, scrap = _parse_daily_stock_workbook(ws)
            if not acc and not scrap:
                results.append({"file": f.filename, "ok": False, "date": iso, "branch": use_b,
                                "branch_detected": detected, "error": "No recognisable stock rows found."})
                continue
            if preview:
                codes = list(acc.keys())
                f_exists = await _snapshot_exists(use_b, iso, list(acc.keys()))
            else:
                codes = await _save_daily_snapshot(use_b, iso, acc, employee_id, f.filename)
                await _save_scrap_snapshot(use_b, iso, scrap, employee_id, f.filename)
                saved += 1
                f_exists = False
            no_purity = _collect_no_purity_lines(acc)
            prev = await _prev_day_totals(use_b, iso, list(acc.keys()))
            results.append({
                "file": f.filename, "ok": True, "date": iso, "date_display": _iso_to_ddmmyyyy(iso),
                "date_detected": bool(content_iso or _detect_date_from_filename(f.filename)),
                "branch": use_b, "branch_detected": detected, "exists": f_exists,
                "layout": layout, "rows_used": rows_used, "categories": codes,
                "categories_detail": [{
                    "code": c, "category": _cat_label(c), "basis": _daily_basis(c),
                    "purchase_amount": round(acc[c]["purchase_amount"], 2),
                    "gross_wt": round(acc[c]["gross_wt"], 3),
                    **prev.get(c, {}),
                } for c in sorted(acc.keys(), key=lambda x: _DAILY_CAT_ORDER.get(x, 99))],
                "unmapped": list((unmapped or {}).keys()),
                "warnings": no_purity, "no_purity_count": len(no_purity),
                "scrap": _scrap_response(scrap),
            })
        except HTTPException as he:
            results.append({"file": f.filename, "ok": False, "date": iso, "branch": use_b, "error": he.detail})
        except Exception as e:
            results.append({"file": f.filename, "ok": False, "date": iso, "branch": use_b, "error": str(e)})

    if not preview:
        _clear_stock_turn_cache()
    return {"success": (saved > 0) or (preview and any(r.get("ok") for r in results)),
            "preview": bool(preview), "branch": picker_b, "files": len(files), "saved": saved, "results": results}


@router.get("/stock-turn/value-report")
async def stock_turn_value_report(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    from_date: str = Query(..., description="YYYY-MM-DD (inclusive)"),
    to_date: str = Query(..., description="YYYY-MM-DD (inclusive)"),
    branch: Optional[str] = Query(None, description="Optional CSV of branches on top of role scope"),
    refresh: bool = Query(False, include_in_schema=False),
):
    """The NEW value/weight Stock Turn (per user, Aug 2026), branch × category.
    Avg Stock = Σ(daily snapshots in range) ÷ CALENDAR days. Raw ratio."""
    _ensure_warmer_started()
    final, clause = await _stock_scope(employee_id, branch)
    d_from, d_to, days = _parse_range(from_date, to_date)
    settings = await _get_turn_settings()
    # pt.173 — cache the Value Turn payload (mirrors the report cache). This
    # endpoint runs two full sales_invoices aggregations, so an uncached call is
    # ~8s; the cache is cleared on any upload / delete / settings change.
    # pt.196 — keyed by resolved scope so users with the same access share it.
    _vck = f"{_scope_sig(final)}|{d_from}|{d_to}"
    _register_warm("value", _vck, {"employee_id": employee_id, "from_date": from_date,
                                   "to_date": to_date, "branch": branch})
    can_edit = await _is_goal_admin(employee_id)   # pt.349 — per user, so it stays outside the scope-keyed cache
    if not refresh:
        _vhit = _ST_VALUE_CACHE.get(_vck)
        if _vhit and (_st_time.time() - _vhit[0]) < _ST_REPORT_TTL:
            return {**_vhit[1], "can_edit_targets": can_edit}
    match: Dict = {"date": {"$gte": d_from, "$lte": d_to}, "article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if clause:
        match["branch"] = clause
    sales: Dict[tuple, dict] = {}
    async for r in db.sales_invoices.aggregate([
        {"$match": match},
        {"$addFields": {"_eff": _EFF_SALES_CODE_EXPR}},
        {"$group": {
            "_id": {"branch": "$branch", "at": "$_eff"},
            "cost": {"$sum": {"$subtract": [{"$ifNull": ["$net_amount", 0]}, {"$ifNull": ["$profit", 0]}]}},
            "gross_wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}},
            "carat": {"$sum": {"$ifNull": ["$diamond_carat", 0]}},
        }},
    ]):
        b = normalize_branch(r["_id"].get("branch") or "")
        code = (r["_id"].get("at") or "").upper()
        if not b:
            continue
        sales[(b, code)] = {"cost": round(r.get("cost") or 0, 2), "gross_wt": round(r.get("gross_wt") or 0, 3),
                            "carat": round(r.get("carat") or 0, 3)}

    # pt.162 — per product-TYPE sales (group also by product name, classify in
    # Python) for the Chain/Bangle/Ring drill-down + per-type targets.
    sales_by_type: Dict[tuple, dict] = {}
    sales_by_type_karat: Dict[tuple, dict] = {}  # pt.227 — karat drill-down under a type
    async for r in db.sales_invoices.aggregate([
        {"$match": match},
        {"$addFields": {"_eff": _EFF_SALES_CODE_EXPR}},
        {"$group": {
            "_id": {"branch": "$branch", "at": "$_eff", "product": "$product"},
            "cost": {"$sum": {"$subtract": [{"$ifNull": ["$net_amount", 0]}, {"$ifNull": ["$profit", 0]}]}},
            "gross_wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}},
            "carat": {"$sum": {"$ifNull": ["$diamond_carat", 0]}},
        }},
    ]):
        b = normalize_branch(r["_id"].get("branch") or "")
        code = (r["_id"].get("at") or "").upper()
        if _is_old_jewellery(r["_id"].get("product")):   # pt.194 — old pieces excluded
            continue
        pt = _product_type(r["_id"].get("product"))
        if not b or not pt or code not in DAILY_STOCK_CODES:
            continue
        a = sales_by_type.setdefault((b, code, pt), {"cost": 0.0, "gross_wt": 0.0, "carat": 0.0})
        a["cost"] += r.get("cost") or 0
        a["gross_wt"] += r.get("gross_wt") or 0
        a["carat"] += r.get("carat") or 0
        kar = _karat_bucket(code, r["_id"].get("product"))
        ak = sales_by_type_karat.setdefault((b, code, pt, kar), {"cost": 0.0, "gross_wt": 0.0, "carat": 0.0})
        ak["cost"] += r.get("cost") or 0
        ak["gross_wt"] += r.get("gross_wt") or 0
        ak["carat"] += r.get("carat") or 0
    snap_match: Dict = {"date": {"$gte": d_from, "$lte": d_to}, "article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if final is not None:
        snap_match["branch"] = {"$in": [normalize_branch(x) for x in final]}
    snaps: Dict[tuple, dict] = {}
    snaps_by_type: Dict[tuple, dict] = {}
    snaps_by_type_karat: Dict[tuple, dict] = {}  # pt.227 — karat drill-down under a type
    # pt.184 — was a Python loop over EVERY daily doc (with its heavy `products`
    # array) → ~22s cold over the remote DB. Crunch the numbers in MongoDB now:
    # (A) doc-level totals per (branch,code,date); (B) per-product totals per
    # (branch,code,product) for the type drill-down. Branch/code are normalised
    # in Python (setdefault merges spelling variants), so totals are identical to
    # the old loop (verified byte-for-byte in tests/verify_vr_agg.py).
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": snap_match},
        {"$addFields": {"_dcarat": {"$sum": {"$ifNull": ["$products.carat", []]}}}},
        {"$group": {
            "_id": {"b": "$branch", "c": "$article_type", "d": "$date"},
            "value": {"$sum": {"$ifNull": ["$purchase_amount", 0]}},
            "wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}},
            "qty": {"$sum": {"$ifNull": ["$qty", 0]}},
            "carat": {"$sum": "$_dcarat"},
        }},
    ]):
        b = normalize_branch(r["_id"].get("b") or "")
        code = (r["_id"].get("c") or "").upper()
        dt = r["_id"].get("d")
        s = snaps.setdefault((b, code), {"value": 0.0, "wt": 0.0, "carat": 0.0, "dates": set(), "by_date": {}})
        s["value"] += float(r.get("value") or 0)
        s["wt"] += float(r.get("wt") or 0)
        s["carat"] += float(r.get("carat") or 0)
        s["dates"].add(dt)
        # pt.169 — keep each date's closing so we can show "current stock on the
        # last selected date" (not the summed total).
        bd = s["by_date"].setdefault(dt, {"value": 0.0, "wt": 0.0, "carat": 0.0, "qty": 0.0})
        bd["value"] += float(r.get("value") or 0)
        bd["wt"] += float(r.get("wt") or 0)
        bd["carat"] += float(r.get("carat") or 0)
        bd["qty"] += float(r.get("qty") or 0)
    # pt.194 — subtract OLD (exchanged) pieces from the category snapshot totals
    # so the Value Turn reflects only sellable NEW stock. Doc-level totals equal
    # the sum of product rows (verified 0-mismatch), so subtracting the old
    # products' figures per (branch,code,date) is exact.
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": snap_match},
        {"$unwind": "$products"},
        {"$match": {"products.product": {"$regex": _OLD_MONGO_REGEX, "$options": "i"}}},
        {"$group": {
            "_id": {"b": "$branch", "c": "$article_type", "d": "$date"},
            "value": {"$sum": {"$ifNull": ["$products.purchase_amount", 0]}},
            "wt": {"$sum": {"$ifNull": ["$products.gross_wt", 0]}},
            "carat": {"$sum": {"$ifNull": ["$products.carat", 0]}},
            "qty": {"$sum": {"$ifNull": ["$products.qty", 0]}},
        }},
    ]):
        b = normalize_branch(r["_id"].get("b") or "")
        code = (r["_id"].get("c") or "").upper()
        dt = r["_id"].get("d")
        s = snaps.get((b, code))
        if not s:
            continue
        ov, ow, oc, oq = (float(r.get("value") or 0), float(r.get("wt") or 0),
                          float(r.get("carat") or 0), float(r.get("qty") or 0))
        s["value"] = max(0.0, s["value"] - ov)
        s["wt"] = max(0.0, s["wt"] - ow)
        s["carat"] = max(0.0, s["carat"] - oc)
        bd = s["by_date"].get(dt)
        if bd:
            bd["value"] = max(0.0, bd["value"] - ov)
            bd["wt"] = max(0.0, bd["wt"] - ow)
            bd["carat"] = max(0.0, bd["carat"] - oc)
            bd["qty"] = max(0.0, bd["qty"] - oq)
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": snap_match},
        {"$unwind": "$products"},
        {"$match": {"products.product": {"$not": {"$regex": _OLD_MONGO_REGEX, "$options": "i"}}}},
        {"$group": {
            "_id": {"b": "$branch", "c": "$article_type", "p": "$products.product"},
            "value": {"$sum": {"$ifNull": ["$products.purchase_amount", 0]}},
            "wt": {"$sum": {"$ifNull": ["$products.gross_wt", 0]}},
            "carat": {"$sum": {"$ifNull": ["$products.carat", 0]}},
            "dates": {"$addToSet": "$date"},
        }},
    ]):
        pt = _product_type(r["_id"].get("p"))
        if not pt:
            continue
        b = normalize_branch(r["_id"].get("b") or "")
        code = (r["_id"].get("c") or "").upper()
        a = snaps_by_type.setdefault((b, code, pt), {"value": 0.0, "wt": 0.0, "carat": 0.0, "dates": set()})
        a["value"] += float(r.get("value") or 0)
        a["wt"] += float(r.get("wt") or 0)
        a["carat"] += float(r.get("carat") or 0)
        a["dates"].update(r.get("dates") or [])
        kar = _karat_bucket(code, r["_id"].get("p"))
        ak = snaps_by_type_karat.setdefault((b, code, pt, kar), {"value": 0.0, "wt": 0.0, "carat": 0.0, "dates": set()})
        ak["value"] += float(r.get("value") or 0)
        ak["wt"] += float(r.get("wt") or 0)
        ak["carat"] += float(r.get("carat") or 0)
        ak["dates"].update(r.get("dates") or [])

    # pt.163 — previous CALENDAR month turn per (branch,code) → "vs last month".
    from datetime import date as _date
    try:
        _dto = _date.fromisoformat(d_to)
    except (ValueError, TypeError):
        _dto = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    _lm_end = _dto.replace(day=1) - timedelta(days=1)
    _lm_start = _lm_end.replace(day=1)
    lm_from, lm_to = _lm_start.isoformat(), _lm_end.isoformat()
    prev_label = _lm_end.strftime("%b %Y")
    pm_match: Dict = {"date": {"$gte": lm_from, "$lte": lm_to}, "article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if clause:
        pm_match["branch"] = clause
    pm_sales: Dict[tuple, dict] = {}
    async for r in db.sales_invoices.aggregate([
        {"$match": pm_match},
        {"$addFields": {"_eff": _EFF_SALES_CODE_EXPR}},
        {"$group": {"_id": {"branch": "$branch", "at": "$_eff"},
                    "cost": {"$sum": {"$subtract": [{"$ifNull": ["$net_amount", 0]}, {"$ifNull": ["$profit", 0]}]}},
                    "gross_wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}}}},
    ]):
        b = normalize_branch(r["_id"].get("branch") or "")
        if b:
            pm_sales[(b, (r["_id"].get("at") or "").upper())] = {"cost": r.get("cost") or 0, "gross_wt": r.get("gross_wt") or 0}
    pm_snap_match: Dict = {"date": {"$gte": lm_from, "$lte": lm_to}, "article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if final is not None:
        pm_snap_match["branch"] = {"$in": [normalize_branch(x) for x in final]}
    pm_snaps: Dict[tuple, dict] = {}
    # pt.184 — doc-level group in MongoDB (was a per-doc fetch loop).
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": pm_snap_match},
        {"$group": {"_id": {"b": "$branch", "c": "$article_type"},
                    "value": {"$sum": {"$ifNull": ["$purchase_amount", 0]}},
                    "wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}},
                    "dates": {"$addToSet": "$date"}}},
    ]):
        b = normalize_branch(r["_id"].get("b") or "")
        a = pm_snaps.setdefault((b, (r["_id"].get("c") or "").upper()), {"value": 0.0, "wt": 0.0, "dates": set()})
        a["value"] += float(r.get("value") or 0)
        a["wt"] += float(r.get("wt") or 0)
        a["dates"].update(r.get("dates") or [])
    # pt.194 — subtract OLD pieces from last month's snapshot totals too, so the
    # "vs last month" comparison stays on a like-for-like (new-stock-only) basis.
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": pm_snap_match},
        {"$unwind": "$products"},
        {"$match": {"products.product": {"$regex": _OLD_MONGO_REGEX, "$options": "i"}}},
        {"$group": {"_id": {"b": "$branch", "c": "$article_type"},
                    "value": {"$sum": {"$ifNull": ["$products.purchase_amount", 0]}},
                    "wt": {"$sum": {"$ifNull": ["$products.gross_wt", 0]}}}},
    ]):
        b = normalize_branch(r["_id"].get("b") or "")
        a = pm_snaps.get((b, (r["_id"].get("c") or "").upper()))
        if a:
            a["value"] = max(0.0, a["value"] - float(r.get("value") or 0))
            a["wt"] = max(0.0, a["wt"] - float(r.get("wt") or 0))

    per_branch: Dict[str, list] = {}
    # pt.169 — proposal stock (admin's Avg+Proposal template) per branch×category,
    # to show "Proposed" and the "Avg − Proposed" gap in the Value Turn table.
    inv_prop: Dict[tuple, dict] = {}
    inv_q: Dict = {}
    if final is not None:
        inv_q["branch"] = {"$in": [normalize_branch(x) for x in final]}
    async for d in db[STOCK_INV_COL].find(inv_q, {"_id": 0, "branch": 1, "category": 1, "proposal_stock_wt": 1, "proposal_stock_pcs": 1}):
        bb = normalize_branch(d.get("branch") or "")
        catlabel = (d.get("category") or "").strip().upper()
        a = inv_prop.setdefault((bb, catlabel), {"wt": 0.0, "pcs": 0.0})
        a["wt"] += float(d.get("proposal_stock_wt") or 0)
        a["pcs"] += float(d.get("proposal_stock_pcs") or 0)
    for (b, code) in set(sales) | set(snaps):
        if code not in DAILY_STOCK_CODES:
            continue
        basis = _daily_basis(code)
        sv = sales.get((b, code), {})
        sn = snaps.get((b, code), {})
        value_sum = sn.get("value", 0.0)
        wt_sum = sn.get("wt", 0.0)
        snap_days = len(sn.get("dates", []) or [])
        # pt.126.6 — Average Stock = Σ(uploaded daily snapshots) ÷ the NUMBER OF
        # DAYS ACTUALLY UPLOADED (not the whole calendar range). Dividing a
        # single day's stock by 31 calendar days wrongly assumed 0 stock on the
        # 30 un-sampled days and understated the average ~31×.
        avg_value = round(value_sum / snap_days, 2) if snap_days else 0.0
        avg_wt = round(wt_sum / snap_days, 3) if snap_days else 0.0
        if basis == "value":
            sale_metric = sv.get("cost", 0.0)
            avg = avg_value
            turn = round(sale_metric / avg, 2) if avg > 0 else None
        else:
            sale_metric = sv.get("gross_wt", 0.0)
            avg = avg_wt
            turn = round(sale_metric / avg, 2) if avg > 0 else None
        # pt.126.11 — DEAD STOCK: the category is holding average stock in the
        # window but sold NOTHING (turn == 0). Flag it for management review.
        dead_stock = bool(avg > 0 and (sale_metric or 0) <= 0)
        # pt.129 — SECOND metric for Diamond/Precious/Uncut: a weight/carat
        # rotation alongside their value turn. Numerator = actual sales weight
        # (net of returns); denominator = Σ daily stock ÷ days uploaded.
        weight_block: Dict = {"has_weight_turn": False}
        if code in WEIGHT_ALSO_CODES:
            if code in CARAT_WEIGHT_CODES:
                w_sale = sv.get("carat", 0.0)
                w_stock_sum = sn.get("carat", 0.0)
                w_unit = "ct"
            else:
                w_sale = sv.get("gross_wt", 0.0)
                w_stock_sum = wt_sum
                w_unit = "g"
            w_avg = round(w_stock_sum / snap_days, 3) if snap_days else 0.0
            w_turn = round(w_sale / w_avg, 2) if w_avg > 0 else None
            weight_block = {
                "has_weight_turn": True,
                "weight_unit": w_unit,
                "weight_sale": round(w_sale, 3),
                "weight_stock_sum": round(w_stock_sum, 3),
                "weight_avg_stock": w_avg,
                "weight_turn": w_turn,
                "weight_health": _turn_health(w_turn, "weight", settings),
                "weight_dead_stock": bool(w_avg > 0 and (w_sale or 0) <= 0),
            }
        _target = _branch_target(b, code, settings)
        # pt.163 — last-month turn for this store×category (spot who's slipping).
        pm_sv = pm_sales.get((b, code), {})
        pm_sn = pm_snaps.get((b, code), {})
        pm_days = len(pm_sn.get("dates", []) or [])
        if basis == "value":
            pm_avg = pm_sn.get("value", 0.0) / pm_days if pm_days else 0.0
            pm_sale = pm_sv.get("cost", 0.0)
        else:
            pm_avg = pm_sn.get("wt", 0.0) / pm_days if pm_days else 0.0
            pm_sale = pm_sv.get("gross_wt", 0.0)
        prev_turn = round(pm_sale / pm_avg, 2) if pm_avg > 0 else None
        # pt.169 — current stock on the LAST selected date (closing, not summed).
        by_date = sn.get("by_date", {})
        last_dt = max(by_date) if by_date else None
        cur = by_date.get(last_dt) if last_dt else None
        if basis == "value":
            current_stock = round(cur["value"], 2) if cur else 0.0
        else:
            current_stock = round(cur["wt"], 3) if cur else 0.0
        # pt.169/171 — proposal: manual entry (Turn Goals) first, else the Avg+Proposal template.
        manual_prop = _branch_proposal(b, code, settings)
        prop = inv_prop.get((b, _cat_label(code).upper()), {})
        proposal_wt = round(manual_prop if manual_prop is not None else prop.get("wt", 0.0), 3)
        proposal_pcs = round(prop.get("pcs", 0.0), 2)
        # weight/carat AVERAGE the weight proposal is compared against:
        #   Diamond → carats · everything else (gold/precious/uncut/platinum) → grams.
        avg_carat = round(sn.get("carat", 0.0) / snap_days, 3) if snap_days else 0.0
        if code in CARAT_WEIGHT_CODES:
            wt_avg_for_prop, proposal_wt_unit = avg_carat, "ct"
        else:
            wt_avg_for_prop, proposal_wt_unit = avg_wt, "g"
        wt_diff_pct = (round((wt_avg_for_prop - proposal_wt) / proposal_wt * 100, 1)
                       if proposal_wt > 0 else None)
        # pt.171 — studded lines (DJW/PRJW/UDJW/PTJW) also carry an AED VALUE proposal.
        proposal_val = _branch_proposal_val(b, code, settings) if basis == "value" else None
        val_diff_pct = (round((avg_value - proposal_val) / proposal_val * 100, 1)
                        if (proposal_val and proposal_val > 0) else None)
        # pt.171 — OVERSTOCK: average sits far ABOVE the proposal (idle stock).
        over_pct = float(settings.get("overstock_pct", 25.0) or 25.0)
        over_f = 1 + over_pct / 100.0
        overstock_wt = bool(proposal_wt > 0 and wt_avg_for_prop > proposal_wt * over_f)
        overstock_val = bool(proposal_val and proposal_val > 0 and avg_value > proposal_val * over_f)
        overstock = bool(overstock_wt or overstock_val)
        # back-compat (pt.169/170)
        avg_minus_proposal = (round(avg_wt - proposal_wt, 3) if (basis != "value" and proposal_wt > 0) else None)
        types_out = []
        t_codes = set(_fixed_types_for(code))   # pt.347 — every type is listed, stock or not
        for (bb, cc, tt) in set(sales_by_type) | set(snaps_by_type):
            if bb == b and cc == code:
                t_codes.add(tt)
        for tt in t_codes:
            sv_t = sales_by_type.get((b, code, tt), {})
            sn_t = snaps_by_type.get((b, code, tt), {})
            t_days = len(sn_t.get("dates", []) or [])
            if basis == "value":
                t_sale = round(sv_t.get("cost", 0.0), 2)
                t_stock = sn_t.get("value", 0.0)
            else:
                t_sale = round(sv_t.get("gross_wt", 0.0), 3)
                t_stock = sn_t.get("wt", 0.0)
            t_avg = round(t_stock / t_days, 2 if basis == "value" else 3) if t_days else 0.0
            t_turn = round(t_sale / t_avg, 2) if t_avg > 0 else None
            t_target = _branch_type_target(b, code, tt, settings)
            t_health = _band_for_target(t_turn, t_target) if t_target is not None else _turn_health(t_turn, basis, settings)
            # pt.227 — karat drill-down under each product type (data-driven).
            k_codes = set(_FIXED_KARATS.get(code, ()))   # pt.347 — 22K/18K/14K (coins 24K/22K) always listed
            for (bb2, cc2, tt2, kk2) in set(sales_by_type_karat) | set(snaps_by_type_karat):
                if bb2 == b and cc2 == code and tt2 == tt:
                    k_codes.add(kk2)
            _cat_target = _branch_target(b, code, settings)   # fallback #3
            k_rows = []
            for kk in k_codes:
                skv = sales_by_type_karat.get((b, code, tt, kk), {})
                snk = snaps_by_type_karat.get((b, code, tt, kk), {})
                k_days = len(snk.get("dates", []) or [])
                if basis == "value":
                    k_sale = round(skv.get("cost", 0.0), 2)
                    k_stock = snk.get("value", 0.0)
                else:
                    k_sale = round(skv.get("gross_wt", 0.0), 3)
                    k_stock = snk.get("wt", 0.0)
                k_avg = round(k_stock / k_days, 2 if basis == "value" else 3) if k_days else 0.0
                k_turn = round(k_sale / k_avg, 2) if k_avg > 0 else None
                k_target = _branch_type_karat_target(b, code, tt, kk, settings)
                # fallback chain: karat target → type target → category target → global
                if k_target is not None:
                    k_health = _band_for_target(k_turn, k_target)
                elif t_target is not None:
                    k_health = _band_for_target(k_turn, t_target)
                elif _cat_target is not None:
                    k_health = _band_for_target(k_turn, _cat_target)
                else:
                    k_health = _turn_health(k_turn, basis, settings)
                k_rows.append({
                    "karat": kk, "basis": basis,
                    "unit": "AED" if basis == "value" else "g",
                    "sale_metric": k_sale, "avg_stock": k_avg, "turn": k_turn, "health": k_health,
                    "target": k_target,
                    "target_hit": (None if (k_turn is None or k_target is None) else bool(k_turn >= k_target)),
                    "gap_pct": _gap_pct(k_turn, k_target),
                    "snapshot_days": k_days, "has_stock": k_days > 0, "has_sales": k_sale > 0,
                })
            k_rows.sort(key=lambda x: _karat_sort_key(x["karat"]))
            types_out.append({
                "type": tt, "label": _ptype_label(tt), "basis": basis,
                "unit": "AED" if basis == "value" else "g",
                "sale_metric": t_sale, "avg_stock": t_avg, "turn": t_turn, "health": t_health,
                "target": t_target,
                "target_hit": (None if (t_turn is None or t_target is None) else bool(t_turn >= t_target)),
                "gap_pct": _gap_pct(t_turn, t_target),
                "snapshot_days": t_days, "has_stock": t_days > 0, "has_sales": t_sale > 0,
                "karats": k_rows,
            })
        types_out.sort(key=lambda x: _ptype_order(x["type"]))
        # pt.185 — Proposal-vs-Actual sparkline: daily closing stock across the
        # month (value for studded, weight for gold) for a small trend line vs the
        # flat proposal reference. Small payload (≤ one point per uploaded day).
        _series = []
        for _sd in sorted(by_date.keys()):
            _bd = by_date[_sd]
            _series.append({
                "date": _sd,
                "v": round(_bd["value"], 2) if basis == "value" else round(_bd["wt"], 3),
            })
        per_branch.setdefault(b, []).append({
            "code": code, "category": _cat_label(code), "basis": basis,
            "unit": "AED" if basis == "value" else "g",
            "sale_metric": round(sale_metric, 2 if basis == "value" else 3),
            "stock_sum": round(value_sum if basis == "value" else wt_sum, 2 if basis == "value" else 3),
            "avg_stock": avg, "turn": turn, "health": _turn_health_for(turn, basis, b, code, settings),
            "current_stock": current_stock,
            "proposal_wt": proposal_wt, "proposal_pcs": proposal_pcs,
            "avg_minus_proposal": avg_minus_proposal,
            "proposal_wt_unit": proposal_wt_unit,
            "wt_avg_stock": round(wt_avg_for_prop, 3), "wt_diff_pct": wt_diff_pct,
            "proposal_val": (round(proposal_val, 2) if proposal_val else None),
            "val_avg_stock": round(avg_value, 2), "val_diff_pct": val_diff_pct,
            "overstock": overstock, "overstock_wt": overstock_wt,
            "overstock_val": overstock_val, "overstock_pct": over_pct,
            "target": _target, "target_hit": (None if (turn is None or _target is None) else bool(turn >= _target)),
            "gap_pct": _gap_pct(turn, _target),
            "prev_turn": prev_turn, "prev_label": prev_label,
            "prev_avg": (round(pm_avg, 2 if basis == "value" else 3) if pm_avg else None),
            "slipping": bool(turn is not None and prev_turn is not None and turn < prev_turn),
            "snapshot_days": snap_days, "has_stock": snap_days > 0,
            "dead_stock": dead_stock,
            "series": _series,
            "types": types_out,
            **weight_block,
        })

    branches_out = []
    dead_items = []
    target_misses = []
    for b in sorted(per_branch):
        cats = sorted(per_branch[b], key=lambda x: _DAILY_CAT_ORDER.get(x["code"], 99))
        branches_out.append({"branch": b, "categories": cats})
        for c in cats:
            if c.get("dead_stock"):
                dead_items.append({
                    "branch": b, "code": c["code"], "category": c["category"],
                    "avg_stock": c["avg_stock"], "unit": c["unit"],
                })
            # pt.162 — Target Miss Alert (category + product-type level).
            if c.get("target") and c.get("turn") is not None and c.get("has_stock") and c["turn"] < c["target"]:
                target_misses.append({
                    "branch": b, "level": "category", "code": c["code"], "category": c["category"],
                    "turn": c["turn"], "target": c["target"], "basis": c["basis"], "unit": c["unit"],
                    "shortfall_pct": round((c["target"] - c["turn"]) / c["target"] * 100),
                })
            for t in c.get("types", []):
                if t.get("target") and t.get("turn") is not None and t.get("has_stock") and t["turn"] < t["target"]:
                    target_misses.append({
                        "branch": b, "level": "type", "code": c["code"], "category": c["category"],
                        "type": t["type"], "type_label": t["label"],
                        "turn": t["turn"], "target": t["target"], "basis": t["basis"], "unit": t.get("unit"),
                        "shortfall_pct": round((t["target"] - t["turn"]) / t["target"] * 100),
                    })
                for k in t.get("karats", []):
                    if k.get("target") and k.get("turn") is not None and k.get("has_stock") and k["turn"] < k["target"]:
                        target_misses.append({
                            "branch": b, "level": "karat", "code": c["code"], "category": c["category"],
                            "type": t["type"], "type_label": t["label"], "karat": k["karat"],
                            "turn": k["turn"], "target": k["target"], "basis": k["basis"], "unit": k.get("unit"),
                            "shortfall_pct": round((k["target"] - k["turn"]) / k["target"] * 100),
                        })
    target_misses.sort(key=lambda x: x["shortfall_pct"], reverse=True)
    _payload = {
        "from": d_from, "to": d_to, "from_display": _iso_to_ddmmyyyy(d_from), "to_display": _iso_to_ddmmyyyy(d_to),
        "calendar_days": days,
        "health_thresholds": {
            "value": {"green": settings.get("value_turn_green", 0.15), "amber": settings.get("value_turn_amber", 0.05)},
            "weight": {"green": settings.get("weight_turn_green", 1.0), "amber": settings.get("weight_turn_amber", 0.4)},
        },
        "dead_stock_count": len(dead_items),
        "dead_stock_items": dead_items,
        "target_misses": target_misses,
        "target_miss_count": len(target_misses),
        "settings": settings,
        "product_types": _product_types_payload(),
        "fixed_karats": {k: list(v) for k, v in _FIXED_KARATS.items()},
        "branches": branches_out,
    }
    _ST_VALUE_CACHE[_vck] = (_st_time.time(), _payload)
    return {**_payload, "can_edit_targets": can_edit}


@router.get("/stock-turn/target-misses")
async def stock_turn_target_misses(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
):
    """pt.162 — lightweight feed for the main Dashboard: every store×category
    (and product-type) below its turn target. Defaults to the daily-stock
    inception → today range so it matches the 'Till Date' Value-Turn view."""
    from datetime import date as _date
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date().isoformat()
    if not from_date:
        try:
            rng = await daily_stock_range(employee_id)
            from_date = (rng or {}).get("first_date") or (_date.fromisoformat(today).replace(month=1, day=1).isoformat())
        except Exception:
            from_date = _date.fromisoformat(today).replace(month=1, day=1).isoformat()
    to_date = to_date or today
    data = await stock_turn_value_report(employee_id=employee_id, from_date=from_date, to_date=to_date, branch=None)
    return {
        "from": data.get("from"), "to": data.get("to"),
        "from_display": data.get("from_display"), "to_display": data.get("to_display"),
        "target_misses": data.get("target_misses", []),
        "target_miss_count": data.get("target_miss_count", 0),
    }


@router.get("/stock-turn/type-trend")
async def stock_turn_type_trend(
    employee_id: str = Query(...),
    branch: str = Query(...),
    code: str = Query(..., description="Category code, e.g. GJW"),
    type: str = Query(..., description="Product-type code, e.g. CHAIN"),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
):
    """pt.163 — month-by-month turn for one store × category × product-type, so
    the drill-down can chart whether e.g. Karama's Chain is improving."""
    from datetime import date as _date
    final, clause = await _stock_scope(employee_id, branch)
    b = normalize_branch(branch)
    if not b:
        raise HTTPException(status_code=400, detail="Branch is required.")
    if final is not None and b not in final:
        raise HTTPException(status_code=403, detail="Branch outside your scope.")
    code = (code or "").upper()
    ptype = (type or "").upper()
    await _get_turn_settings()   # pt.347 — hydrate admin-defined product types
    if code not in DAILY_STOCK_CODES or ptype not in _ptype_codes():
        raise HTTPException(status_code=400, detail="Unknown category or product type.")
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    to_date = to_date or today.isoformat()
    from_date = from_date or (today - timedelta(days=185)).replace(day=1).isoformat()
    d_from, d_to, _ = _parse_range(from_date, to_date)
    basis = _daily_basis(code)

    match: Dict = {"date": {"$gte": d_from, "$lte": d_to}, "article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if clause:
        match["branch"] = clause
    sales_pm: Dict[str, dict] = {}
    async for r in db.sales_invoices.aggregate([
        {"$match": match},
        {"$addFields": {"_eff": _EFF_SALES_CODE_EXPR}},
        {"$match": {"_eff": code}},
        {"$group": {"_id": {"m": {"$substrBytes": ["$date", 0, 7]}, "product": "$product"},
                    "cost": {"$sum": {"$subtract": [{"$ifNull": ["$net_amount", 0]}, {"$ifNull": ["$profit", 0]}]}},
                    "gross_wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}}}},
    ]):
        if _product_type(r["_id"].get("product")) != ptype:
            continue
        m = r["_id"].get("m")
        a = sales_pm.setdefault(m, {"cost": 0.0, "gross_wt": 0.0})
        a["cost"] += r.get("cost") or 0
        a["gross_wt"] += r.get("gross_wt") or 0

    snap_match: Dict = {"date": {"$gte": d_from, "$lte": d_to}, "article_type": code, "branch": b}
    snaps_pm: Dict[str, dict] = {}
    async for d in db[DAILY_STOCK_COL].find(snap_match, {"_id": 0, "date": 1, "products": 1}):
        m = str(d.get("date"))[:7]
        for p in (d.get("products") or []):
            if _product_type(p.get("product")) != ptype:
                continue
            a = snaps_pm.setdefault(m, {"value": 0.0, "wt": 0.0, "dates": set()})
            a["value"] += float(p.get("purchase_amount") or 0)
            a["wt"] += float(p.get("gross_wt") or 0)
            a["dates"].add(d.get("date"))

    series = []
    for m in sorted(set(sales_pm) | set(snaps_pm)):
        sn = snaps_pm.get(m, {})
        days = len(sn.get("dates", []) or [])
        if basis == "value":
            avg = round(sn.get("value", 0.0) / days, 2) if days else 0.0
            sale = round(sales_pm.get(m, {}).get("cost", 0.0), 2)
        else:
            avg = round(sn.get("wt", 0.0) / days, 3) if days else 0.0
            sale = round(sales_pm.get(m, {}).get("gross_wt", 0.0), 3)
        turn = round(sale / avg, 2) if avg > 0 else None
        try:
            label = _date.fromisoformat(m + "-01").strftime("%b %y")
        except ValueError:
            label = m
        series.append({"bucket": m, "label": label, "turn": turn, "sale": sale, "avg_stock": avg, "days": days})
    return {
        "branch": b, "code": code, "category": _cat_label(code),
        "type": ptype, "type_label": _ptype_label(ptype),
        "basis": basis, "unit": "AED" if basis == "value" else "g",
        "from": d_from, "to": d_to, "series": series,
    }


@router.get("/stock-turn/daily-stock/range")
async def daily_stock_range(employee_id: str = Query(..., description="Caller — drives branch scope")):
    """Earliest & latest daily-stock snapshot date in the caller's scope — used
    by the 'Till Date' quick range (inception → today)."""
    final, _ = await _stock_scope(employee_id, None)
    q: Dict = {}
    if final is not None:
        q["branch"] = {"$in": [normalize_branch(b) for b in final]}
    first = await db[DAILY_STOCK_COL].find(q, {"_id": 0, "date": 1}).sort("date", 1).limit(1).to_list(1)
    last = await db[DAILY_STOCK_COL].find(q, {"_id": 0, "date": 1}).sort("date", -1).limit(1).to_list(1)
    fd = first[0]["date"] if first else None
    ld = last[0]["date"] if last else None
    return {
        "first_date": fd, "last_date": ld,
        "first_display": _iso_to_ddmmyyyy(fd) if fd else None,
        "last_display": _iso_to_ddmmyyyy(ld) if ld else None,
    }


@router.get("/stock-turn/upload-status")
async def stock_upload_status(employee_id: str = Query(..., description="Caller — drives branch scope"),
                              stale_days: int = Query(3, description="Flag branches with no upload in this many days")):
    """Per-branch last daily-stock upload + staleness, to nudge branches that
    haven't uploaded recently so the average-stock (and turn) stays accurate."""
    final, _ = await _stock_scope(employee_id, None)
    if final is not None:
        branch_names = sorted(final)
    else:
        masters = await db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}},
                                        {"_id": 0, "value": 1}).to_list(1000)
        names = {normalize_branch(m.get("value") or "") for m in masters}
        names.discard("")
        if not names:  # fall back to whatever has ever uploaded
            names = {normalize_branch(n) for n in await db[DAILY_STOCK_COL].distinct("branch") if n}
        branch_names = sorted(names)
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    rows = []
    for b in branch_names:
        bvar = get_all_variants(b) or [b]  # match every spelling this branch is stored under
        last = await db[DAILY_STOCK_COL].find({"branch": {"$in": bvar}}, {"_id": 0, "date": 1}).sort("date", -1).limit(1).to_list(1)
        ld = last[0]["date"] if last else None
        days_since = None
        if ld:
            try:
                days_since = (today - datetime.fromisoformat(str(ld)[:10]).date()).days
            except ValueError:
                days_since = None
        never = ld is None
        stale = never or (days_since is not None and days_since > stale_days)
        rows.append({"branch": b, "last_upload": ld,
                     "last_upload_display": _iso_to_ddmmyyyy(ld) if ld else None,
                     "days_since": days_since, "stale": stale, "never": never})
    rows.sort(key=lambda r: (10 ** 9 if r["never"] else (r["days_since"] or 0)), reverse=True)
    stale_rows = [r for r in rows if r["stale"]]
    return {"stale_days": stale_days, "today": today.isoformat(),
            "branches": rows, "stale_branches": stale_rows,
            "stale_count": len(stale_rows), "total_branches": len(rows)}


def _stock_scope_branch_names(final) -> List[str]:
    """Resolve the caller's scope to a concrete sorted branch-name list."""
    if final is not None:
        return sorted(final)
    return []


@router.get("/stock-turn/daily-stock/missing-days")
async def daily_stock_missing_days(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    days: int = Query(30, ge=1, le=400, description="Fallback look-back window when no from/to given"),
    from_date: Optional[str] = Query(None, description="Period start (YYYY-MM-DD) — aligns the alert to the view"),
    to_date: Optional[str] = Query(None, description="Period end (YYYY-MM-DD)"),
):
    """pt.158.2 / pt.178 — Missing-Day Alert. For each in-scope branch that has
    EVER uploaded, list the calendar dates in the window that are missing a
    daily-stock file — now TYPE-AWARE: a day is flagged if it's missing the
    Diamond (studded) OR the Gold file even when the other type WAS uploaded
    (e.g. a day with only the Gold file → 'Diamond' missing). The window is the
    viewed period (`from_date`→`to_date`, capped at yesterday) when provided,
    otherwise the last `days`. A branch is only expected to have a type it has
    uploaded at least once, and never before its first-ever upload."""
    from datetime import date as _date
    final, _ = await _stock_scope(employee_id, None)
    if final is not None:
        branch_names = sorted(final)
    else:
        names = {normalize_branch(n) for n in await db[DAILY_STOCK_COL].distinct("branch") if n}
        names.discard("")
        branch_names = sorted(names)
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    yesterday = today - timedelta(days=1)
    to_day = yesterday
    from_day = today - timedelta(days=days)
    if from_date:
        try:
            from_day = _date.fromisoformat(str(from_date)[:10])
        except ValueError:
            pass
    if to_date:
        try:
            to_day = min(_date.fromisoformat(str(to_date)[:10]), yesterday)
        except ValueError:
            pass
    # Safety cap — never iterate more than 400 days.
    if (to_day - from_day).days > 400:
        from_day = to_day - timedelta(days=400)
    window = [from_day + timedelta(days=i) for i in range((to_day - from_day).days + 1)] if to_day >= from_day else []

    gold_codes = list(GOLD_CODES)
    studded_codes = list(STUDDED_CODES)
    branches = []
    total_missing = 0
    for b in branch_names:
        bvar = get_all_variants(b) or [b]  # match every spelling this branch is stored under
        gold_dates = {str(d)[:10] for d in await db[DAILY_STOCK_COL].distinct("date", {"branch": {"$in": bvar}, "article_type": {"$in": gold_codes}}) if d}
        studded_dates = {str(d)[:10] for d in await db[DAILY_STOCK_COL].distinct("date", {"branch": {"$in": bvar}, "article_type": {"$in": studded_codes}}) if d}
        have_any = gold_dates | studded_dates
        if not have_any:
            continue  # never uploaded — the staleness reminder covers this case
        expects_gold = bool(gold_dates)
        expects_studded = bool(studded_dates)
        start = min(have_any)  # branch's first-ever upload (any type)
        items = []
        uploaded_in_window = 0
        for d in window:
            iso = d.isoformat()
            if iso < start:
                continue
            if iso in have_any:
                uploaded_in_window += 1
            gm = expects_gold and iso not in gold_dates
            sm = expects_studded and iso not in studded_dates
            if not (gm or sm):
                continue
            types = []
            if sm:
                types.append("Diamond")
            if gm:
                types.append("Gold")
            items.append({"date": iso, "display": _iso_to_ddmmyyyy(iso),
                          "types": types, "label": " + ".join(types)})
        row = {
            "branch": b,
            "first_date": start, "first_display": _iso_to_ddmmyyyy(start),
            "expects_gold": expects_gold, "expects_studded": expects_studded,
            "uploaded_count": uploaded_in_window,
            "missing": [it["date"] for it in items],
            "missing_display": [it["display"] for it in items],
            "missing_items": items,
            "missing_count": len(items),
        }
        branches.append(row)
        total_missing += len(items)
    gap_branches = [r for r in branches if r["missing_count"] > 0]
    gap_branches.sort(key=lambda r: r["missing_count"], reverse=True)
    return {
        "days": days, "today": today.isoformat(),
        "from": from_day.isoformat(), "to": to_day.isoformat(),
        "from_display": _iso_to_ddmmyyyy(from_day.isoformat()),
        "to_display": _iso_to_ddmmyyyy(to_day.isoformat()),
        "branches": branches, "gap_branches": gap_branches,
        "gap_branch_count": len(gap_branches), "total_missing": total_missing,
    }


@router.get("/stock-turn/daily-stock/coverage")
async def daily_stock_coverage(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    days: int = Query(31, ge=1, le=400),
):
    """pt.182 — Import Summary / Coverage grid. For each in-scope branch and each
    day in the window, report whether the Gold and the Diamond(studded) file was
    uploaded: 'ok' (present), 'missing' (expected but absent, on/after the
    branch's first-ever upload) or 'na' (never expected / before first upload).
    Powers the per-day grid so gaps are visible at a glance. Variant-spelling
    robust; period-aligned when from/to given (else last `days`)."""
    from datetime import date as _date
    final, _ = await _stock_scope(employee_id, None)
    if final is not None:
        canon_names = sorted(final)
    else:
        names = {normalize_branch(n) for n in await db[DAILY_STOCK_COL].distinct("branch") if n}
        names.discard("")
        canon_names = sorted(names)
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    yesterday = today - timedelta(days=1)
    to_day = yesterday
    from_day = today - timedelta(days=days)
    if from_date:
        try:
            from_day = _date.fromisoformat(str(from_date)[:10])
        except ValueError:
            pass
    if to_date:
        try:
            to_day = min(_date.fromisoformat(str(to_date)[:10]), yesterday)
        except ValueError:
            pass
    if (to_day - from_day).days > 400:
        from_day = to_day - timedelta(days=400)
    window = [from_day + timedelta(days=i) for i in range((to_day - from_day).days + 1)] if to_day >= from_day else []

    gold_codes = list(GOLD_CODES)
    studded_codes = list(STUDDED_CODES)
    branches_meta = []
    branch_data = {}
    for b in canon_names:
        bvar = get_all_variants(b) or [b]
        gold_dates = {str(d)[:10] for d in await db[DAILY_STOCK_COL].distinct("date", {"branch": {"$in": bvar}, "article_type": {"$in": gold_codes}}) if d}
        studded_dates = {str(d)[:10] for d in await db[DAILY_STOCK_COL].distinct("date", {"branch": {"$in": bvar}, "article_type": {"$in": studded_codes}}) if d}
        have_any = gold_dates | studded_dates
        if not have_any:
            continue  # branch never uploaded — omit from the grid
        branch_data[b] = {
            "gold": gold_dates, "studded": studded_dates,
            "expects_gold": bool(gold_dates), "expects_studded": bool(studded_dates),
            "start": min(have_any),
        }
        branches_meta.append({
            "branch": b, "expects_gold": bool(gold_dates), "expects_studded": bool(studded_dates),
            "first_date": min(have_any), "first_display": _iso_to_ddmmyyyy(min(have_any)),
        })

    rows = []
    tot_gold_missing = tot_studded_missing = 0
    for d in sorted(window, reverse=True):
        iso = d.isoformat()
        cells = {}
        for b in branch_data:
            bd = branch_data[b]
            before = iso < bd["start"]
            g = "na" if (not bd["expects_gold"] or before) else ("ok" if iso in bd["gold"] else "missing")
            s = "na" if (not bd["expects_studded"] or before) else ("ok" if iso in bd["studded"] else "missing")
            if g == "missing":
                tot_gold_missing += 1
            if s == "missing":
                tot_studded_missing += 1
            cells[b] = {"gold": g, "studded": s}
        rows.append({"date": iso, "display": _iso_to_ddmmyyyy(iso), "cells": cells})

    return {
        "from": from_day.isoformat(), "to": to_day.isoformat(),
        "from_display": _iso_to_ddmmyyyy(from_day.isoformat()),
        "to_display": _iso_to_ddmmyyyy(to_day.isoformat()),
        "branches": branches_meta,
        "rows": rows,
        "gold_missing": tot_gold_missing, "studded_missing": tot_studded_missing,
        "total_missing": tot_gold_missing + tot_studded_missing,
    }



@router.get("/stock-turn/purity-audit")
async def stock_turn_purity_audit(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    refresh: bool = Query(False, include_in_schema=False),
):
    """pt.196 — Data-quality alert: source rows whose typed karat (purity column)
    disagrees with the karat stated in the product NAME (e.g. a '22 KARAT NOSEPIN'
    tagged 14K). Scans BOTH sales invoices and daily stock snapshots so the team
    can clean the bad rows at source. Scope-aware (branch), platinum excluded.
    pt.197.1 — cached + warmed; sales runs in TWO passes (detect mismatches with a
    cheap group, then fetch invoice refs ONLY for the few mismatched groups) —
    the old single-pass `$push` of refs over EVERY product group made it ~51s."""
    _ensure_warmer_started()
    final, clause = await _stock_scope(employee_id, None)
    match: Dict = {}
    if clause:
        match["branch"] = clause
    date_clause = None
    if from_date and to_date:
        d_from, d_to, _ = _parse_range(from_date, to_date)
        date_clause = {"$gte": d_from, "$lte": d_to}
        match["date"] = date_clause

    _pck = f"{_scope_sig(final)}|{from_date}|{to_date}"  # date-fmt-ok (internal cache key)
    _register_warm("purity", _pck, {"employee_id": employee_id, "from_date": from_date, "to_date": to_date})
    if not refresh:
        _phit = _ST_PURITY_CACHE.get(_pck)
        if _phit and (_st_time.time() - _phit[0]) < _ST_REPORT_TTL:
            return _phit[1]

    acc: Dict[tuple, dict] = {}
    settings = await _get_turn_settings()

    # Sales — PASS 1: find mismatched (branch, code, product, purity) groups with a
    # cheap group (count + last date, NO refs push → ~2s vs ~51s with the push).
    sales_mismatch = []
    async for r in db.sales_invoices.aggregate([
        {"$match": match},
        {"$addFields": {"_eff": _EFF_SALES_CODE_EXPR}},
        {"$group": {"_id": {"b": "$branch", "at": "$_eff", "p": "$product", "pur": "$purity"},
                    "n": {"$sum": 1}, "last": {"$max": "$date"}}},
    ]):
        _id = r["_id"]
        if _cat_label(_id.get("at")) == PLATINUM_LABEL:
            continue
        nk = _karat_from_name(_id.get("p"))
        if not nk:
            continue
        typed = (str(_id.get("pur") or "").strip().upper()) or "—"
        if typed == nk:
            continue
        sales_mismatch.append({**_id, "n": r.get("n"), "last": r.get("last")})

    # Sales — PASS 2: fetch up to 25 invoice refs ONLY for the mismatched groups
    # (very few), by branch+product+purity within the same window.
    for g in sales_mismatch[:500]:
        rq: Dict = {"branch": g.get("b"), "product": g.get("p"), "purity": g.get("pur")}
        if date_clause:
            rq["date"] = date_clause
        refs = await db.sales_invoices.find(
            rq, {"_id": 0, "invoice_no": 1, "date": 1, "sales_person": 1, "barcode": 1}
        ).sort("date", -1).limit(25).to_list(25)
        _add_purity_mismatch(acc, g.get("b"), g.get("at"), g.get("p"), g.get("pur"),
                             "sales", g.get("n"), g.get("last"), refs)

    # Daily stock snapshots — unwind products (snapshot dates, no invoice numbers).
    smatch = dict(match)
    smatch["article_type"] = {"$in": list(DAILY_STOCK_CODES)}
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": smatch},
        {"$unwind": "$products"},
        {"$group": {"_id": {"b": "$branch", "at": "$article_type", "p": "$products.product", "pur": "$products.purity"},
                    "n": {"$sum": 1}, "last": {"$max": "$date"}, "dates": {"$addToSet": "$date"}}},
    ]):
        _id = r["_id"]
        _refs = [{"date": dt} for dt in sorted(r.get("dates") or [], reverse=True)[:25]]
        _add_purity_mismatch(acc, _id.get("b"), _id.get("at"), _id.get("p"), _id.get("pur"),
                             "stock", r.get("n"), r.get("last"), _refs)

    out = sorted(acc.values(), key=lambda x: (-x["count"], x["branch"], x["product"]))
    payload = {"mismatches": out, "total": len(out),
               "total_rows": sum(x["count"] for x in out),
               "branches_affected": len({x["branch"] for x in out}),
               "erp_invoice_url": settings.get("erp_invoice_url") or ""}
    _ST_PURITY_CACHE[_pck] = (_st_time.time(), payload)
    return payload



_NUDGE_ROLES = {"superadmin", "chairman", "coo", "md", "director", "hr"}


async def _stale_old_items(branch_norm: str, old_days: int):
    """pt.197 — old/exchanged pieces for ONE store held longer than `old_days`
    (age from the FIRST date each piece appeared in daily uploads). Latest closing
    weight/value per piece."""
    from datetime import date as _date
    today = _uae_today()

    def _age(iso):
        try:
            y, m, d2 = (int(x) for x in str(iso).split("-")[:3])
            return (today - _date(y, m, d2)).days
        except Exception:
            return None

    items = []
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": {"article_type": {"$in": list(DAILY_STOCK_CODES)},
                    "branch": {"$regex": f"^{_re.escape(branch_norm)}$", "$options": "i"}}},
        {"$unwind": "$products"},
        {"$match": {"products.product": {"$regex": _OLD_MONGO_REGEX, "$options": "i"}}},
        {"$sort": {"date": -1}},
        {"$group": {"_id": {"c": "$article_type", "p": {"$toUpper": "$products.product"}},
                    "latest": {"$first": "$date"}, "product": {"$first": "$products.product"},
                    "gross_wt": {"$first": {"$ifNull": ["$products.gross_wt", 0]}},
                    "value": {"$first": {"$ifNull": ["$products.purchase_amount", 0]}},
                    "first": {"$min": "$date"}}},
    ]):
        a = _age(r.get("first"))
        if a is not None and a > old_days:
            items.append({"product": r.get("product"), "category": _cat_label(r["_id"].get("c")),
                          "gross_wt": round(float(r.get("gross_wt") or 0), 3),
                          "value": round(float(r.get("value") or 0), 2),
                          "age_days": a, "first_display": _iso_to_ddmmyyyy(r.get("first"))})
    items.sort(key=lambda x: -x["age_days"])
    return items


@router.post("/stock-turn/old-stock-nudge")
async def old_stock_nudge(payload: dict = Body(...)):
    """pt.197 — a director sends a store's STALE old-jewellery list straight to
    that store's assigned manager on WhatsApp, to chase melting/selling."""
    employee_id = str(payload.get("employee_id") or "").strip()
    branch = (payload.get("branch") or "").strip()
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1})
    if not u or (u.get("role") or "").lower() not in _NUDGE_ROLES:
        raise HTTPException(status_code=403, detail="Only directors/leadership can nudge store managers.")
    branch_norm = normalize_branch(branch) or branch.upper()
    if not branch_norm:
        raise HTTPException(status_code=400, detail="Branch is required.")
    settings = await _get_turn_settings()
    old_days = int(settings.get("old_stock_days") or 90)
    items = await _stale_old_items(branch_norm, old_days)
    if not items:
        raise HTTPException(status_code=400, detail=f"No old jewellery held over {old_days} days in {branch_norm}.")
    mgr = await db.users.find_one(
        {"role": "manager", "is_active": True,
         "branch_id": {"$regex": f"^{_re.escape(branch_norm)}$", "$options": "i"},
         "mobile_number": {"$nin": [None, ""]}},
        {"_id": 0, "name": 1, "mobile_number": 1, "employee_id": 1})
    if not mgr:
        raise HTTPException(status_code=404, detail=f"No active manager with a WhatsApp number found for {branch_norm}.")
    phone = str(mgr.get("mobile_number") or "").strip()

    total_wt = sum(i["gross_wt"] for i in items)
    total_val = sum(i["value"] for i in items)
    lines = [f"*Nishka One — Old Stock to clear ({branch_norm})*",
             f"{len(items)} old/exchanged piece(s) held over {old_days} days. Please push to melt or sell:", ""]
    for it in items[:20]:
        val = f", AED {round(it['value']):,}" if it["value"] else ""
        lines.append(f"• {it['product']} — {it['gross_wt']:.1f}g{val} (held {it['age_days']}d)")
    if len(items) > 20:
        lines.append(f"…and {len(items) - 20} more.")
    lines.append("")
    lines.append(f"Total: {total_wt:.1f}g" + (f" · AED {round(total_val):,}" if total_val else ""))
    lines.append(f"— sent by {u.get('name') or employee_id}")
    msg = "\n".join(lines)

    from routes.whatsapp_service import send_whatsapp_text
    res = await send_whatsapp_text(phone, msg)
    ok = bool(res.get("success"))
    suppressed = bool(res.get("suppressed"))
    masked = (phone[:5] + "xxxx" + phone[-2:]) if len(phone) > 8 else phone
    return {"sent": ok, "suppressed": suppressed, "branch": branch_norm,
            "recipient_name": mgr.get("name"), "recipient_employee_id": mgr.get("employee_id"),
            "recipient_phone_masked": masked, "count": len(items),
            "message_preview": msg,
            "error": None if (ok or suppressed) else (res.get("error") or "WhatsApp send failed")}




@router.get("/stock-turn/daily-stock/scrap")
async def list_scrap_snapshots(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    refresh: bool = Query(False, include_in_schema=False),
):
    """pt.158.2 — Scrap & Dust snapshots (from gold Stock Summary uploads),
    branch-scoped like the upload list. These closing weights are shown on a
    side panel and are NEVER part of any stock turn."""
    _ensure_warmer_started()
    if str(employee_id) in STOCK_UPLOAD_HISTORY_ALL_IDS:
        final = ({normalize_branch(x) for x in branch.split(",") if x.strip()} if branch else None)
    else:
        final, _ = await _stock_scope(employee_id, branch)
    _sck = f"{_scope_sig(final)}|{from_date}|{to_date}"  # date-fmt-ok (internal cache key)
    _register_warm("scrap", _sck, {"employee_id": employee_id, "from_date": from_date,
                                   "to_date": to_date, "branch": branch})
    if not refresh:
        _shit = _ST_SCRAP_CACHE.get(_sck)
        if _shit and (_st_time.time() - _shit[0]) < _ST_REPORT_TTL:
            # pt.211/212 — gold rates (global default + per-store overrides) are NOT
            # part of the cache key, so re-apply them to the cached payload before
            # returning (cheap, idempotent) so a rate change reflects immediately.
            return _apply_gold_rates(_shit[1], await _get_gold_rate_doc())
    q: Dict = {}
    if final is not None:
        q["branch"] = {"$in": [normalize_branch(x) for x in final]}
    if from_date and to_date:
        d_from, d_to, _ = _parse_range(from_date, to_date)
        q["date"] = {"$gte": d_from, "$lte": d_to}
    rows = []
    latest: Dict[str, dict] = {}
    _raw = await db[STOCK_SCRAP_COL].find(q, {"_id": 0}).sort("date", -1).to_list(None)
    # pt.183 — hide ORPHANED scrap. A Scrap/Dust snapshot only makes sense while
    # its underlying daily-stock upload still exists for the SAME branch+date.
    # If that upload was deleted (so the branch has "no file in Upload History"),
    # the scrap must NOT keep showing. Deletes now cascade to scrap, but this
    # display guard also self-heals any pre-existing orphans (e.g. HAMDAN) the
    # moment it ships — no data migration required.
    _pairs = {(d.get("branch"), str(d.get("date"))[:10]) for d in _raw}
    _live: set = set()
    if _pairs:
        _brs = list({b for (b, _) in _pairs if b})
        _dts = list({dt for (_, dt) in _pairs if dt})
        async for e in db[DAILY_STOCK_COL].find(
            {"branch": {"$in": _brs}, "date": {"$in": _dts}}, {"_id": 0, "branch": 1, "date": 1}
        ):
            _live.add((e.get("branch"), str(e.get("date"))[:10]))
    for d in _raw:
        if (d.get("branch"), str(d.get("date"))[:10]) not in _live:
            continue  # orphaned — the backing upload was deleted; skip it
        r = {
            "branch": d.get("branch"), "date": d.get("date"),
            "date_display": _iso_to_ddmmyyyy(d.get("date")),
            "gross_wt": round(float(d.get("gross_wt") or 0), 3),
            "net_wt": round(float(d.get("net_wt") or 0), 3),
            "qty": round(float(d.get("qty") or 0), 2),
            "lines": d.get("lines") or 0,
            "products": d.get("products") or [],
            "source_file": d.get("source_file"),
        }
        r.update(_scrap_fine_gold(r["products"]))  # pt.209 — est. melt-yield
        rows.append(r)
        if d.get("branch") not in latest:   # rows are date-desc → first = latest
            latest[d.get("branch")] = r
    # pt.167 — per-store week-over-week trend so a growing old-gold pile (not
    # being melted) can be flagged. `latest` entries share row refs (harmless).
    from datetime import date as _d
    by_branch: Dict[str, list] = {}
    for r in rows:  # date-desc
        by_branch.setdefault(r["branch"], []).append(r)
    for b, series in by_branch.items():
        lt = latest.get(b)
        if not lt:
            continue
        prev = None
        try:
            ld = _d.fromisoformat(str(lt["date"])[:10])
            for r in series[1:]:
                if (ld - _d.fromisoformat(str(r["date"])[:10])).days >= 7:
                    prev = r
                    break
        except ValueError:
            prev = None
        if prev is None and len(series) > 1:
            prev = series[-1]  # oldest available in range
        if prev is not None:
            delta = round(lt["gross_wt"] - prev["gross_wt"], 3)
            margin = max(0.5, prev["gross_wt"] * 0.02)
            lt["prev_wt"] = prev["gross_wt"]
            lt["prev_display"] = prev["date_display"]
            lt["wow_delta"] = delta
            lt["growing"] = bool(delta > margin)
            lt["shrinking"] = bool(delta < -margin)
        else:
            lt["prev_wt"] = None
            lt["prev_display"] = None
            lt["wow_delta"] = None
            lt["growing"] = False
            lt["shrinking"] = False
    latest_list = sorted(latest.values(), key=lambda x: x["branch"])

    # pt.194 — OLD / exchanged jewellery (product name has the standalone word
    # OLD) is pulled OUT of every Stock-Turn velocity view; surface it HERE in the
    # Old-Gold / Scrap panel so directors can still see and push it. Latest
    # closing per (branch, category, product), scope-aware.
    old_q = dict(q)
    old_q["article_type"] = {"$in": list(DAILY_STOCK_CODES)}
    old_by_branch: Dict[str, dict] = {}
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": old_q},
        {"$unwind": "$products"},
        {"$match": {"products.product": {"$regex": _OLD_MONGO_REGEX, "$options": "i"}}},
        {"$sort": {"date": -1}},
        {"$group": {
            "_id": {"b": "$branch", "c": "$article_type", "p": {"$toUpper": "$products.product"}},
            "date": {"$first": "$date"},
            "product": {"$first": "$products.product"},
            "gross_wt": {"$first": {"$ifNull": ["$products.gross_wt", 0]}},
            "net_wt": {"$first": {"$ifNull": ["$products.net_wt", 0]}},
            "qty": {"$first": {"$ifNull": ["$products.qty", 0]}},
            "value": {"$first": {"$ifNull": ["$products.purchase_amount", 0]}},
            "carat": {"$first": {"$ifNull": ["$products.carat", 0]}},
        }},
    ]):
        _id = r["_id"]
        b = normalize_branch(_id.get("b") or "")
        if not b:
            continue
        cat = _cat_label(_id.get("c"))
        ob = old_by_branch.setdefault(b, {"branch": b, "date": r.get("date"), "items": [],
                                          "total_gross_wt": 0.0, "total_qty": 0.0, "total_value": 0.0})
        if str(r.get("date") or "") > str(ob["date"] or ""):
            ob["date"] = r.get("date")
        gwt = round(float(r.get("gross_wt") or 0), 3)
        val = round(float(r.get("value") or 0), 2)
        ob["items"].append({
            "product": r.get("product"), "category": cat,
            "gross_wt": gwt, "net_wt": round(float(r.get("net_wt") or 0), 3),
            "qty": round(float(r.get("qty") or 0), 2), "value": val,
            "carat": round(float(r.get("carat") or 0), 3), "date": r.get("date"),
        })
        ob["total_gross_wt"] = round(ob["total_gross_wt"] + gwt, 3)
        ob["total_qty"] = round(ob["total_qty"] + float(r.get("qty") or 0), 2)
        ob["total_value"] = round(ob["total_value"] + val, 2)

    # pt.196 — Old-Stock aging. Each old piece's AGE = days since it FIRST
    # appeared in the daily uploads (all-time, ignoring the current range). Pieces
    # held longer than `old_stock_days` (admin-tunable, default 90) are flagged
    # STALE so directors can chase them to melt or sell.
    settings = await _get_turn_settings()
    old_days = int(settings.get("old_stock_days") or 90)
    all_scope_q: Dict = {"article_type": {"$in": list(DAILY_STOCK_CODES)}}
    if final is not None:
        all_scope_q["branch"] = {"$in": [normalize_branch(x) for x in final]}
    first_seen: Dict[tuple, str] = {}
    async for r in db[DAILY_STOCK_COL].aggregate([
        {"$match": all_scope_q},
        {"$unwind": "$products"},
        {"$match": {"products.product": {"$regex": _OLD_MONGO_REGEX, "$options": "i"}}},
        {"$group": {"_id": {"b": "$branch", "c": "$article_type", "p": {"$toUpper": "$products.product"}},
                    "first": {"$min": "$date"}}},
    ]):
        _id = r["_id"]
        first_seen[(normalize_branch(_id.get("b") or ""), (_id.get("c") or ""), _id.get("p") or "")] = r.get("first")

    from datetime import date as _date
    today = _uae_today()

    def _age_days(iso):
        try:
            y, m, d2 = (int(x) for x in str(iso).split("-")[:3])
            return (today - _date(y, m, d2)).days
        except Exception:
            return None

    old_jewellery = []
    old_stale_count = 0
    for _b, ob in sorted(old_by_branch.items()):
        ob["date_display"] = _iso_to_ddmmyyyy(ob["date"])
        stale_here = 0
        for it in ob["items"]:
            fs = first_seen.get((ob["branch"], _CODE_BY_LABEL.get(it["category"], ""), (it["product"] or "").upper()))
            age = _age_days(fs) if fs else None
            it["first_seen"] = fs
            it["first_seen_display"] = _iso_to_ddmmyyyy(fs) if fs else None
            it["age_days"] = age
            it["stale"] = bool(age is not None and age > old_days)
            if it["stale"]:
                stale_here += 1
        old_stale_count += stale_here
        ob["stale_count"] = stale_here
        # stale first, then by value
        ob["items"].sort(key=lambda x: (0 if x.get("stale") else 1, -(x.get("value") or 0)))
        old_jewellery.append(ob)

    payload = {"snapshots": rows, "latest": latest_list,
               "total": len(rows), "total_gross_wt": round(sum(r["gross_wt"] for r in rows), 3),
               "old_jewellery": old_jewellery,
               "old_total_gross_wt": round(sum(o["total_gross_wt"] for o in old_jewellery), 3),
               "old_total_value": round(sum(o["total_value"] for o in old_jewellery), 2),
               "old_stock_days": old_days, "old_stale_count": old_stale_count}
    _apply_gold_rates(payload, await _get_gold_rate_doc())  # pt.211/212 — AED melt values
    _ST_SCRAP_CACHE[_sck] = (_st_time.time(), payload)
    return payload


async def _get_gold_rate_doc() -> dict:
    """pt.211/212 — the raw gold_rate singleton (global default + per-store overrides)."""
    return await db.app_settings.find_one({"key": "gold_rate"}, {"_id": 0}) or {}


async def _get_gold_rate_24k() -> float:
    """pt.211 — the shop 'rate of the day' (24K AED per gram) GLOBAL default used to value scrap."""
    doc = await _get_gold_rate_doc()
    try:
        return float(doc.get("rate_24k_aed_per_g") or 0)
    except (TypeError, ValueError):
        return 0.0


def _gold_rate_view(doc: dict) -> dict:
    """pt.212 — normalise the gold_rate singleton into a UI-friendly view: a global
    default rate + optional per-store overrides (each carrying who/when set it)."""
    doc = doc or {}
    try:
        g = float(doc.get("rate_24k_aed_per_g") or 0)
    except (TypeError, ValueError):
        g = 0.0
    branches: Dict[str, dict] = {}
    for b, v in (doc.get("by_branch") or {}).items():
        if not isinstance(v, dict):
            continue
        try:
            r = float(v.get("rate_24k_aed_per_g") or 0)
        except (TypeError, ValueError):
            r = 0.0
        if r > 0:
            branches[normalize_branch(b)] = {
                "rate_24k_aed_per_g": r,
                "updated_at": v.get("updated_at"),
                "updated_by": v.get("updated_by"),
            }
    return {"global": g, "global_updated_at": doc.get("updated_at"),
            "global_updated_by": doc.get("updated_by"), "branches": branches}


def _effective_rate_for(branch: str, view: dict):
    """pt.212 — (rate, source) for a store: its own override if set, else the global."""
    ov = (view.get("branches") or {}).get(normalize_branch(branch or ""))
    if ov and ov.get("rate_24k_aed_per_g"):
        return float(ov["rate_24k_aed_per_g"]), "branch"
    g = float(view.get("global") or 0)
    return (g, "global") if g else (0.0, None)


def _apply_gold_rates(payload: dict, doc: dict) -> dict:
    """pt.211/212 — value each scrap row's estimated fine gold in AED using that
    store's effective 24K rate (per-store override else global default). Idempotent
    — safe on a fresh payload OR a cached one."""
    view = _gold_rate_view(doc)

    def _do(r):
        rate, src = _effective_rate_for(r.get("branch"), view)
        r["fine_gold_value_aed"] = round((r.get("fine_gold_est") or 0) * rate) if rate else None
        r["gold_rate_used"] = rate or None
        r["gold_rate_source"] = src

    for r in payload.get("snapshots", []):
        _do(r)
    for r in payload.get("latest", []):
        _do(r)
    payload["gold_rate_24k"] = view["global"]
    payload["gold_rate_global_updated_at"] = view["global_updated_at"]
    payload["gold_rate_global_updated_by"] = view["global_updated_by"]
    payload["gold_rate_by_branch"] = view["branches"]
    return payload


@router.get("/stock-turn/gold-rate")
async def get_gold_rate():
    view = _gold_rate_view(await _get_gold_rate_doc())
    return {
        "rate_24k_aed_per_g": view["global"],
        "updated_at": view["global_updated_at"],
        "updated_by": view["global_updated_by"],
        "by_branch": view["branches"],
    }


@router.put("/stock-turn/gold-rate")
async def put_gold_rate(rate_24k_aed_per_g: float = Query(...), updated_by: str = Query(""),
                        branch: Optional[str] = Query(None)):
    """pt.211/212 — set the 24K AED/g rate. With no `branch` this sets the GLOBAL
    default (rate of the day); with a `branch` it sets that store's override (a rate
    of 0 clears the override so the store falls back to the global). Admins only."""
    from datetime import datetime as _dt
    who = (updated_by or "").strip()
    if not await _can_delete_stock_upload(who):
        raise HTTPException(status_code=403, detail="Only admins can set the gold rate.")
    rate = max(0.0, float(rate_24k_aed_per_g or 0))
    now = _dt.now(timezone.utc).isoformat()
    # pt.213 — capture the previous value so the change log can show old → new.
    _prev_doc = await _get_gold_rate_doc()
    _prev_view = _gold_rate_view(_prev_doc)
    if branch and branch.strip():
        b = normalize_branch(branch.strip())
        _prev_rate = float((_prev_view["branches"].get(b) or {}).get("rate_24k_aed_per_g") or 0)
        if rate > 0:
            await db.app_settings.update_one(
                {"key": "gold_rate"},
                {"$set": {"key": "gold_rate",
                          f"by_branch.{b}": {"rate_24k_aed_per_g": rate, "updated_at": now, "updated_by": who}}},
                upsert=True,
            )
        else:
            await db.app_settings.update_one(
                {"key": "gold_rate"}, {"$unset": {f"by_branch.{b}": ""}})
    else:
        b = None
        _prev_rate = float(_prev_view["global"] or 0)
        await db.app_settings.update_one(
            {"key": "gold_rate"},
            {"$set": {"key": "gold_rate", "rate_24k_aed_per_g": rate, "updated_at": now, "updated_by": who}},
            upsert=True,
        )
    # pt.213 — write an audit trail entry (only when the value actually changed).
    if rate != _prev_rate:
        _u = await db.users.find_one({"employee_id": who}, {"_id": 0, "name": 1}) or {}
        await db.gold_rate_history.insert_one({
            "id": str(uuid.uuid4()),
            "scope": "branch" if b else "global",
            "branch": b,
            "rate_24k_aed_per_g": rate,
            "prev_rate_24k_aed_per_g": _prev_rate,
            "updated_by": who,
            "updated_by_name": _u.get("name") or who,
            "updated_at": now,
        })
    # pt.211 — the scrap/value/report caches embed AED melt values derived from this
    # rate; invalidate them so the new rate reflects immediately.
    _clear_stock_turn_cache()
    view = _gold_rate_view(await _get_gold_rate_doc())
    return {"rate_24k_aed_per_g": view["global"], "by_branch": view["branches"],
            "branch": (normalize_branch(branch) if branch else None)}


@router.get("/stock-turn/gold-rate/history")
async def get_gold_rate_history(limit: int = Query(60, ge=1, le=300)):
    """pt.213 — recent 24K rate changes (global + per-store) for the audit log."""
    rows: List[dict] = []
    async for r in db.gold_rate_history.find({}, {"_id": 0}).sort("updated_at", -1).limit(limit):
        rows.append(r)
    return {"history": rows, "count": len(rows)}


def _scrap_wa_message(r: dict) -> str:
    """pt.167 — the WhatsApp text a store gets for its old-gold (scrap) holding.
    pt.209 — the Net line is intentionally omitted: the source ERP's scrap
    'closing net wt' is unreliable (net > gross), so we send Gross + Pieces —
    the figures a store actually needs to melt."""
    gross = float(r.get("gross_wt") or 0)
    pcs = int(round(float(r.get("qty") or 0)))
    fine = float(r.get("fine_gold_est") or 0)
    lines = [
        f"*Old-Gold (Scrap) — {r.get('branch')}*",
        f"As of {r.get('date_display')}",
        f"• Gross: {gross:,.3f} g",
        f"• Pieces: {pcs}",
    ]
    if fine > 0:
        lines.append(f"• Est. fine gold (24K eq): {fine:,.3f} g")
    val = float(r.get("fine_gold_value_aed") or 0)
    if val > 0:
        lines.append(f"• Est. value: AED {val:,.0f}")
    return "\n".join(lines) + "\n\nPlease push this old gold for melting this week. — Nishka"


@router.get("/stock-turn/scrap/whatsapp")
async def scrap_whatsapp(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """pt.167 — Old-Gold (Scrap) WhatsApp: for each store with an old-gold
    holding, return the latest closing figures + a ready-to-send WhatsApp
    message and the store's number (resolved from the branch Manager, then
    Director). NO automated send — the portal opens wa.me pre-filled so a
    manager taps Send (zero integration)."""
    from helpers.email_settings import normalize_phone_intl
    data = await list_scrap_snapshots(employee_id=employee_id, from_date=from_date, to_date=to_date, branch=branch)
    latest = data.get("latest", [])
    settings = await _get_turn_settings()
    bw = settings.get("branch_whatsapp") or {}
    stores = []
    for r in latest:
        b = r.get("branch")
        phone = None
        contact_name = None
        contact_role = None
        number_source = None
        # 1) admin-set per-branch number wins
        custom = bw.get(b) or bw.get(normalize_branch(b) or b)
        if custom:
            ph = normalize_phone_intl(custom)
            if ph:
                phone = ph
                contact_role = "Saved number"
                number_source = "custom"
        # 2) fall back to branch Manager, then Director
        if not phone:
            bdoc = await db.branches.find_one({"branch_id": b}, {"_id": 0, "manager_id": 1, "director_id": 1, "name": 1})
            for role, key in (("Manager", "manager_id"), ("Director", "director_id")):
                eid = (bdoc or {}).get(key)
                if not eid:
                    continue
                u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "name": 1, "mobile_number": 1})
                if u and u.get("mobile_number"):
                    ph = normalize_phone_intl(u.get("mobile_number"))
                    if ph:
                        phone = ph
                        contact_name = u.get("name")
                        contact_role = role
                        number_source = role.lower()
                        break
        wa = phone.lstrip("+") if phone else ""
        stores.append({
            "branch": b,
            "date_display": r.get("date_display"),
            "gross_wt": r.get("gross_wt"),
            "net_wt": r.get("net_wt"),
            "fine_gold_est": r.get("fine_gold_est"),
            "fine_gold_value_aed": r.get("fine_gold_value_aed"),
            "unclassified_gross": r.get("unclassified_gross"),
            "fine_by_karat": r.get("fine_by_karat"),
            "qty": r.get("qty"),
            "lines": r.get("lines"),
            "growing": r.get("growing", False),
            "wow_delta": r.get("wow_delta"),
            "prev_display": r.get("prev_display"),
            "phone": phone,
            "wa_number": wa,
            "contact_name": contact_name,
            "contact_role": contact_role,
            "number_source": number_source,
            "has_phone": bool(wa),
            "message": _scrap_wa_message(r),
        })
    return {"stores": stores, "count": len(stores),
            "gold_rate_24k": data.get("gold_rate_24k"),
            "with_phone": sum(1 for s in stores if s["has_phone"])}




@router.get("/stock-turn/daily-stock/scrap/export")
async def export_scrap_snapshots(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
):
    """pt.160.1 — download the Scrap / Dust (old-gold) review per shop: a
    per-store summary (latest holding) + the full day-by-day history, as a
    branded Excel or PDF (PDF also charts each store's trend)."""
    data = await list_scrap_snapshots(employee_id=employee_id, from_date=from_date, to_date=to_date, branch=branch)
    snaps = data.get("snapshots", [])           # date-desc
    latest = data.get("latest", [])
    period = ""
    if from_date and to_date:
        period = f"{_iso_to_ddmmyyyy(from_date)} → {_iso_to_ddmmyyyy(to_date)}"
    # per-branch ascending series for history/chart
    by_branch: Dict[str, list] = {}
    for s in snaps:
        by_branch.setdefault(s["branch"], []).append(s)
    for b in by_branch:
        by_branch[b] = sorted(by_branch[b], key=lambda x: x["date"])

    SUM_HEAD = ["Branch", "Latest Date", "Closing Gross Wt (g)", "Est. Fine Gold 24K (g)", "Pieces", "Lines"]
    HIST_HEAD = ["Branch", "Date", "Closing Gross Wt (g)", "Est. Fine Gold 24K (g)", "Pieces", "Lines"]
    fmt = (format or "xlsx").lower()

    if fmt == "pdf":
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.graphics.shapes import Drawing
        from reportlab.graphics.charts.barcharts import VerticalBarChart
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
        styles = getSampleStyleSheet()
        title_st = ParagraphStyle("t", parent=styles["Title"], fontSize=16, textColor=colors.HexColor("#9A3412"))
        sub_st = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#64748B"))
        h2_st = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#9A3412"))
        elems = [Paragraph("Scrap &amp; Dust — Old Gold Review", title_st)]
        if period:
            elems.append(Paragraph(period + "  ·  never part of any stock turn", sub_st))
        elems.append(Spacer(1, 8))
        elems.append(Paragraph("Current old-gold on hand (latest upload per store)", h2_st))
        srows = [SUM_HEAD] + [[l["branch"], l["date_display"], f"{l['gross_wt']:,.3f}", f"{l.get('fine_gold_est', 0):,.3f}",
                               f"{l['qty']:,.0f}", str(l.get("lines") or 0)] for l in latest]
        if len(srows) == 1:
            srows.append(["—", "no scrap uploaded yet", "", "", "", ""])
        st = Table(srows, repeatRows=1, hAlign="LEFT")
        st.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EA580C")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#FED7AA")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF7ED")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        elems.append(st)
        elems.append(Spacer(1, 12))
        for br, series in sorted(by_branch.items()):
            elems.append(Paragraph(f"{br} — scrap gross wt trend", h2_st))
            if len(series) >= 2:
                d = Drawing(500, 150)
                chart = VerticalBarChart()
                chart.x, chart.y, chart.width, chart.height = 30, 20, 450, 110
                chart.data = [[round(s["gross_wt"], 3) for s in series]]
                chart.categoryAxis.categoryNames = [s["date_display"][:5] for s in series]
                chart.categoryAxis.labels.fontSize = 6
                chart.categoryAxis.labels.angle = 60
                chart.categoryAxis.labels.dy = -6
                chart.valueAxis.valueMin = 0
                chart.bars[0].fillColor = colors.HexColor("#EA580C")
                d.add(chart)
                elems.append(d)
            hrows = [HIST_HEAD] + [[br, s["date_display"], f"{s['gross_wt']:,.3f}", f"{s.get('fine_gold_est', 0):,.3f}",
                                    f"{s['qty']:,.0f}", str(s.get("lines") or 0)] for s in series]
            ht = Table(hrows, repeatRows=1, hAlign="LEFT")
            ht.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FDBA74")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#7C2D12")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#FED7AA")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF7ED")]),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            elems.append(ht)
            elems.append(Spacer(1, 12))
        doc.build(elems)
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/pdf",
                                 headers={"Content-Disposition": 'attachment; filename="scrap-old-gold-review.pdf"'})

    # default: xlsx
    wb = Workbook()
    ws = wb.active
    ws.title = "Old Gold Summary"
    ws.append(SUM_HEAD)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF", size=11)
        c.fill = PatternFill("solid", fgColor="EA580C")
        c.alignment = Alignment(horizontal="center", vertical="center")
    for l in latest:
        ws.append([l["branch"], l["date_display"], round(l["gross_wt"], 3), round(l.get("fine_gold_est", 0), 3), round(l["qty"], 0), l.get("lines") or 0])
    ws.freeze_panes = "A2"
    for col, w in zip("ABCDEF", [16, 14, 20, 22, 10, 8]):
        ws.column_dimensions[col].width = w
    ws2 = wb.create_sheet("Daily History")
    ws2.append(HIST_HEAD)
    for c in ws2[1]:
        c.font = Font(bold=True, color="FFFFFF", size=11)
        c.fill = PatternFill("solid", fgColor="FDBA74")
        c.alignment = Alignment(horizontal="center", vertical="center")
    for br in sorted(by_branch):
        for s in by_branch[br]:
            ws2.append([br, s["date_display"], round(s["gross_wt"], 3), round(s.get("fine_gold_est", 0), 3), round(s["qty"], 0), s.get("lines") or 0])
    ws2.freeze_panes = "A2"
    for col, w in zip("ABCDEF", [16, 14, 20, 22, 10, 8]):
        ws2.column_dimensions[col].width = w
    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title="Scrap & Dust — Old Gold Review", subtitle=(period or "never part of any stock turn"), span_cols=len(SUM_HEAD))
    except Exception:
        pass
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out,
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="scrap-old-gold-review.xlsx"'})


@router.post("/stock-turn/daily-stock/scrap/clear")
async def clear_scrap_for_branch(
    employee_id: str = Query(...),
    branch: str = Query(...),
):
    """pt.184 — one-tap "clear old-gold for this store": remove ALL Scrap/Dust
    snapshots for a branch (e.g. the pile was melted / a bad capture). POST (not
    DELETE) so it works under preview Safety Mode. Restricted to the same named
    deleters / admins that may delete a stock upload, and to branches in scope."""
    from datetime import datetime, timezone
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to clear old-gold.")
    b = normalize_branch(branch)
    final, _ = await _stock_scope(employee_id, None)
    if final is not None and b not in final:
        raise HTTPException(status_code=403, detail="Branch outside your scope.")
    # pt.185 — capture the docs BEFORE deleting so the UI can offer a one-tap UNDO.
    removed = await db[STOCK_SCRAP_COL].find({"branch": b}, {"_id": 0}).to_list(None)
    res = await db[STOCK_SCRAP_COL].delete_many({"branch": b})
    if res.deleted_count:
        try:
            await db[STOCK_AUDIT_COL].insert_one({
                "action": "scrap_clear",
                "branch": b,
                "date": None,
                "employee_id": str(employee_id),
                "files": ["OLD-GOLD (Scrap / Dust)"],
                "codes": [],
                "snapshot_count": res.deleted_count,
                "removed": removed,
                "restored": False,
                "at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            pass
    _clear_stock_turn_cache()
    return {"success": True, "branch": b, "deleted": res.deleted_count, "removed": removed}


@router.post("/stock-turn/daily-stock/scrap/restore")
async def restore_scrap_for_branch(
    employee_id: str = Query(...),
    payload: dict = Body(...),
):
    """pt.185 — UNDO a scrap "clear": re-insert the exact docs returned by the
    clear call. Same permission + scope rules as clear."""
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to restore old-gold.")
    docs = payload.get("docs") or []
    if not isinstance(docs, list) or not docs:
        return {"success": True, "restored": 0}
    branches = {normalize_branch(d.get("branch") or "") for d in docs if isinstance(d, dict)}
    final, _ = await _stock_scope(employee_id, None)
    if final is not None and not branches.issubset(set(final)):
        raise HTTPException(status_code=403, detail="Branch outside your scope.")
    clean = []
    for d in docs:
        if not isinstance(d, dict):
            continue
        d.pop("_id", None)
        clean.append(d)
    if clean:
        await db[STOCK_SCRAP_COL].insert_many(clean)
    _clear_stock_turn_cache()
    return {"success": True, "restored": len(clean)}


@router.post("/stock-turn/daily-stock/scrap/clear-all")
async def clear_all_scrap(
    employee_id: str = Query(...),
):
    """pt.186 — Bulk "clear all old-gold": remove EVERY store's Scrap/Dust
    snapshot within the caller's branch scope in one action. Returns all removed
    docs so the UI can offer ONE combined undo (restore re-inserts them all).
    Same permission rules as the per-store clear."""
    from datetime import datetime, timezone
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to clear old-gold.")
    final, _ = await _stock_scope(employee_id, None)
    q: Dict = {}
    if final is not None:
        q["branch"] = {"$in": [normalize_branch(x) for x in final]}
    removed = await db[STOCK_SCRAP_COL].find(q, {"_id": 0}).to_list(None)
    res = await db[STOCK_SCRAP_COL].delete_many(q)
    branches = sorted({d.get("branch") for d in removed if d.get("branch")})
    if res.deleted_count:
        try:
            await db[STOCK_AUDIT_COL].insert_one({
                "action": "scrap_clear_all",
                "branch": ", ".join(branches) or "ALL",
                "branches": branches,
                "date": None,
                "employee_id": str(employee_id),
                "files": ["OLD-GOLD (Scrap / Dust) — bulk"],
                "codes": [],
                "snapshot_count": res.deleted_count,
                "removed": removed,
                "restored": False,
                "at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            pass
    _clear_stock_turn_cache()
    return {"success": True, "branches": branches, "deleted": res.deleted_count, "removed": removed}


@router.get("/stock-turn/daily-stock/scrap/clear-history")
async def scrap_clear_history(
    employee_id: str = Query(...),
    limit: int = Query(30, ge=1, le=200),
    branch: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
):
    """pt.201 — audit log of who cleared which store's old-gold (Scrap/Dust) and
    when. Entries whose removed docs are still stored are one-tap restorable.
    Admin/named-deleter only, branch-scoped. pt.217 — optional store + date-range
    filters; `all_branches` lists every store present (for the filter picker)."""
    from helpers.date_fmt import fmt_ddmmyyyy_hhmm
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to view the old-gold clear log.")
    final, _ = await _stock_scope(employee_id, None)
    scope = set(final) if final is not None else None
    want_branch = normalize_branch(branch) if branch else None
    fd = (from_date or "")[:10] or None
    td = (to_date or "")[:10] or None
    all_branches: set = set()
    matched = []
    async for d in db[STOCK_AUDIT_COL].find(
        {"action": {"$in": ["scrap_clear", "scrap_clear_all"]}}
    ).sort("at", -1).limit(400):
        ent_branches = d.get("branches") or ([d.get("branch")] if d.get("branch") and d.get("branch") != "ALL" else [])
        ent_branches = [normalize_branch(b) for b in ent_branches if b]
        if scope is not None and ent_branches and not any(b in scope for b in ent_branches):
            continue
        # full in-scope store set (drives the filter picker — before store/date filter)
        for b in ent_branches:
            if scope is None or b in scope:
                all_branches.add(b)
        # store filter
        if want_branch and want_branch not in ent_branches:
            continue
        # date-range filter (on the clear day)
        at_day = (d.get("at") or "")[:10]
        if fd and at_day and at_day < fd:
            continue
        if td and at_day and at_day > td:
            continue
        removed = d.get("removed") or []
        matched.append({
            "id": str(d.get("_id")),
            "action": d.get("action"),
            "branch": d.get("branch"),
            "snapshot_count": d.get("snapshot_count") or len(removed),
            "employee_id": d.get("employee_id"),
            "restored": bool(d.get("restored")),
            "restorable": (not bool(d.get("restored"))) and len(removed) > 0,
            "at_iso": d.get("at") or "",
        })
    rows = matched[:limit]
    names = await _emp_name_map({r["employee_id"] for r in rows})
    for r in rows:
        r["by_name"] = names.get(str(r["employee_id"]), r["employee_id"] or "—")
        r["at_display"] = fmt_ddmmyyyy_hhmm(r["at_iso"])
    return {"events": rows, "total": len(rows), "all_branches": sorted(all_branches)}


@router.post("/stock-turn/daily-stock/scrap/restore-from-history")
async def scrap_restore_from_history(
    employee_id: str = Query(...),
    payload: dict = Body(...),
):
    """pt.201 — restore a previously-cleared old-gold entry straight from the
    clear log (re-inserts the exact stored docs and marks the entry restored)."""
    from bson import ObjectId
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to restore old-gold.")
    audit_id = payload.get("audit_id") or payload.get("id")
    if not audit_id:
        raise HTTPException(status_code=400, detail="audit_id required.")
    try:
        oid = ObjectId(str(audit_id))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid audit id.")
    doc = await db[STOCK_AUDIT_COL].find_one({"_id": oid, "action": {"$in": ["scrap_clear", "scrap_clear_all"]}})
    if not doc:
        raise HTTPException(status_code=404, detail="Clear entry not found.")
    if doc.get("restored"):
        return {"success": True, "restored": 0, "already": True}
    removed = doc.get("removed") or []
    if not removed:
        raise HTTPException(status_code=410, detail="This entry can no longer be restored (records not stored).")
    final, _ = await _stock_scope(employee_id, None)
    if final is not None:
        brs = {normalize_branch(d.get("branch") or "") for d in removed if isinstance(d, dict)}
        if not brs.issubset(set(final)):
            raise HTTPException(status_code=403, detail="Branch outside your scope.")
    clean = []
    for d in removed:
        if not isinstance(d, dict):
            continue
        d = dict(d)
        d.pop("_id", None)
        clean.append(d)
    if clean:
        await db[STOCK_SCRAP_COL].insert_many(clean)
    await db[STOCK_AUDIT_COL].update_one({"_id": oid}, {"$set": {"restored": True}})
    _clear_stock_turn_cache()
    return {"success": True, "restored": len(clean)}






@router.get("/stock-turn/value-report/export")
async def export_value_report(
    employee_id: str = Query(...),
    from_date: str = Query(...),
    to_date: str = Query(...),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    karat_detail: bool = Query(True, description="include per-product-type × karat sub-rows"),
):
    """Download the Value/Weight Stock Turn table (per branch × category) as a
    branded Excel or PDF."""
    data = await stock_turn_value_report(
        employee_id=employee_id, from_date=from_date, to_date=to_date, branch=branch,
    )
    period = f"{data.get('from_display', '')} → {data.get('to_display', '')}  ·  {data.get('calendar_days', 0)} calendar days"
    # pt.171 — export matches the on-screen Value Turn layout.
    HEAD = ["Branch", "Category", "Sale (period)", "Proposed", "Current Stock",
            "Average Stock", "Difference", "Stock Turn", "Carat / Wt Turn"]

    def _wt2_turn(c):
        if not c.get("has_weight_turn"):
            return "—"
        return "—" if c.get("weight_turn") is None else f"{c['weight_turn']:.2f}× {c.get('weight_unit', '')}"

    def _sale_str(c):
        return (f"AED {round(c.get('sale_metric') or 0):,}" if c.get("basis") == "value"
                else f"{round(c.get('sale_metric') or 0, 1):,} g")

    def _stock_str(c, k):
        return (f"AED {round(c.get(k) or 0):,}" if c.get("basis") == "value"
                else f"{round(c.get(k) or 0, 1):,} g")

    def _proposed_str(c):
        if c.get("basis") == "value":
            parts = []
            if c.get("proposal_val"):
                parts.append(f"AED {round(c['proposal_val']):,}")
            if c.get("proposal_wt"):
                parts.append(f"{round(c['proposal_wt'], 1):,} {c.get('proposal_wt_unit', 'g')}")
            return " / ".join(parts) if parts else "—"
        return f"{round(c.get('proposal_wt') or 0, 1):,} g" if c.get("proposal_wt") else "—"

    def _diff_str(c):
        primary = c.get("val_diff_pct") if c.get("basis") == "value" else c.get("wt_diff_pct")
        base = "—" if primary is None else f"{'+' if primary >= 0 else ''}{primary:.1f}%"
        if c.get("basis") == "value" and c.get("wt_diff_pct") is not None:
            wp = c["wt_diff_pct"]
            base += f" ({'+' if wp >= 0 else ''}{wp:.1f}% {c.get('proposal_wt_unit', 'g')})"
        if c.get("overstock"):
            base += "  \u26A0 OVERSTOCK"
        return base

    def _turn_str(c):
        return "—" if c.get("turn") is None else f"{c['turn']:.2f}×"

    fmt = (format or "xlsx").lower()
    if fmt == "pdf":
        import os
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as RLImage
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.graphics.shapes import Drawing, PolyLine
        gen_ts = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST")
        _logo_path = os.path.join(os.path.dirname(__file__), "..", "..", "static", "img", "nishka-icon-512.png")

        def _footer(cv, dc):
            cv.saveState()
            cv.setFont("Helvetica", 7)
            cv.setFillColor(colors.HexColor("#94A3B8"))
            cv.drawString(14 * mm, 8 * mm, "Nishka One · Stock Turn (Value / Weight)")
            cv.drawRightString(landscape(A4)[0] - 14 * mm, 8 * mm, f"Generated {gen_ts}  ·  Page {dc.page}")
            cv.restoreState()

        def _spark(series):
            """Tiny per-row trend line from the daily stock series."""
            vals = [p.get("v", 0) for p in (series or [])]
            if len(vals) < 2:
                return ""
            w, h = 78, 20
            lo, hi = min(vals), max(vals)
            if hi == lo:
                hi = lo + 1
            n = len(vals)
            pts = []
            for i, v in enumerate(vals):
                pts.append(1 + i * (w - 2) / (n - 1))
                pts.append(2 + (v - lo) / (hi - lo) * (h - 4))
            up = vals[-1] >= vals[0]
            d = Drawing(w, h)
            d.add(PolyLine(pts, strokeColor=colors.HexColor("#15803D" if up else "#B91C1C"), strokeWidth=1.1))
            return d

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm)
        styles = getSampleStyleSheet()
        title_st = ParagraphStyle("t", parent=styles["Title"], fontSize=15, alignment=0, textColor=colors.HexColor("#1A1A2E"))
        sub_st = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#64748B"))
        # Branded header band: logo + title/period.
        try:
            _logo = RLImage(_logo_path, width=13 * mm, height=13 * mm)
            head_cells = [[_logo, [Paragraph("Stock Turn — Value / Weight", title_st), Paragraph(period, sub_st)]]]
            head_tbl = Table(head_cells, colWidths=[16 * mm, None])
            head_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, 0), 0)]))
            elems = [head_tbl, Spacer(1, 8)]
        except Exception:
            elems = [Paragraph("Stock Turn — Value / Weight", title_st), Paragraph(period, sub_st), Spacer(1, 8)]
        pdf_head = HEAD + ["Trend"]
        _HEALTH_BG = {"green": colors.HexColor("#DCFCE7"), "amber": colors.HexColor("#FEF9C3"), "red": colors.HexColor("#FEE2E2")}
        table_rows = [pdf_head]
        health_cells = []  # (row_idx, band)
        karat_rows_idx = []  # pt.227 — indices of karat detail rows (styled dim/italic)
        for b in data.get("branches", []):
            for c in b.get("categories", []):
                r = len(table_rows)
                table_rows.append([b["branch"], c["category"], _sale_str(c), _proposed_str(c),
                                   _stock_str(c, "current_stock"), _stock_str(c, "avg_stock"),
                                   _diff_str(c), _turn_str(c), _wt2_turn(c), _spark(c.get("series"))])
                if c.get("health"):
                    health_cells.append((r, c["health"]))
                if karat_detail:
                    for tp in c.get("types", []):
                        for k in (tp.get("karats") or []):
                            if not (k.get("has_stock") or k.get("has_sales") or k.get("target") is not None):
                                continue   # pt.347 — placeholder karat rows stay out of the PDF
                            kr = len(table_rows)
                            tgt = "" if k.get("target") is None else f"tgt {k['target']:.2f}\u00D7 {'hit' if k.get('target_hit') else 'miss'}"
                            table_rows.append(["", f"    \u21B3 {tp.get('label')} \u00B7 {k.get('karat')}",
                                               _sale_str(k), "", "", _stock_str(k, "avg_stock"),
                                               tgt, _turn_str(k), "", ""])
                            karat_rows_idx.append(kr)
                            if k.get("health"):
                                health_cells.append((kr, k["health"]))
        if len(table_rows) == 1:
            table_rows.append(["—", "No value-turn data for this period", "", "", "", "", "", "", "", ""])
        t = Table(table_rows, repeatRows=1, hAlign="LEFT")
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#C04365")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (2, 0), (8, -1), "RIGHT"),
            ("ALIGN", (1, 0), (1, -1), "LEFT"),
            ("ALIGN", (9, 0), (9, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        for (r, band) in health_cells:
            style.append(("BACKGROUND", (7, r), (7, r), _HEALTH_BG[band]))
        for kr in karat_rows_idx:
            style.append(("TEXTCOLOR", (1, kr), (1, kr), colors.HexColor("#64748B")))
            style.append(("FONTNAME", (1, kr), (1, kr), "Helvetica-Oblique"))
            style.append(("FONTSIZE", (0, kr), (-1, kr), 7))
        t.setStyle(TableStyle(style))
        elems.append(t)
        doc.build(elems, onFirstPage=_footer, onLaterPages=_footer)
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/pdf",
                                 headers={"Content-Disposition": f'attachment; filename="stock-turn-value_{data["from"]}_to_{data["to"]}.pdf"'})

    # default: xlsx
    wb = Workbook()
    ws = wb.active
    ws.title = "Value Turn"
    ws.append(HEAD)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF", size=11)
        c.fill = PatternFill("solid", fgColor="C04365")
        c.alignment = Alignment(horizontal="center", vertical="center")
    _HEALTH_FILL = {"green": PatternFill("solid", fgColor="DCFCE7"),
                    "amber": PatternFill("solid", fgColor="FEF9C3"),
                    "red": PatternFill("solid", fgColor="FEE2E2")}
    r = 2
    for b in data.get("branches", []):
        for c in b.get("categories", []):
            ws.append([b["branch"], c["category"], _sale_str(c), _proposed_str(c),
                       _stock_str(c, "current_stock"), _stock_str(c, "avg_stock"),
                       _diff_str(c),
                       ("" if c.get("turn") is None else round(c["turn"], 2)),
                       _wt2_turn(c)])
            if c.get("health"):
                ws.cell(row=r, column=8).fill = _HEALTH_FILL[c["health"]]
            r += 1
            if karat_detail:
                for tp in c.get("types", []):
                    for k in (tp.get("karats") or []):
                        if not (k.get("has_stock") or k.get("has_sales") or k.get("target") is not None):
                            continue   # pt.347 — placeholder karat rows stay out of the Excel
                        tgt = "" if k.get("target") is None else f"tgt {k['target']:.2f}\u00D7 {'hit' if k.get('target_hit') else 'miss'}"
                        ws.append(["", f"    \u21B3 {tp.get('label')} \u00B7 {k.get('karat')}",
                                   _sale_str(k), "", "", _stock_str(k, "avg_stock"), tgt,
                                   ("" if k.get("turn") is None else round(k["turn"], 2)), ""])
                        if k.get("health"):
                            ws.cell(row=r, column=8).fill = _HEALTH_FILL[k["health"]]
                        ws.cell(row=r, column=2).font = Font(italic=True, size=9, color="FF64748B")
                        r += 1
    ws.freeze_panes = "A2"
    for col, w in zip("ABCDEFGHI", [16, 22, 18, 22, 18, 18, 20, 12, 16]):
        ws.column_dimensions[col].width = w
    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title="Stock Turn — Value / Weight", subtitle=period, span_cols=len(HEAD))
    except Exception:
        pass
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out,
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="stock-turn-value_{data["from"]}_to_{data["to"]}.xlsx"'})


@router.get("/stock-turn/daily-stock/list")
async def list_daily_current_stock(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """List uploaded daily snapshots (branch + date), grouped, so admins can see
    what's been uploaded — how many files, which branch/date, and Gold vs
    Diamond — and delete a wrong file."""
    # pt.127 — cross-branch upload-history monitors (HO finance/inventory staff)
    # see EVERY branch's uploads even though they aren't branch directors; only
    # this list is unscoped (their main report stays branch-scoped).
    if str(employee_id) in STOCK_UPLOAD_HISTORY_ALL_IDS:
        if branch:
            final = {normalize_branch(b) for b in branch.split(",") if b.strip()}
        else:
            final = None
    else:
        final, _ = await _stock_scope(employee_id, branch)
    q: Dict = {}
    if final is not None:
        q["branch"] = {"$in": [normalize_branch(x) for x in final]}
    if from_date and to_date:
        d_from, d_to, _ = _parse_range(from_date, to_date)
        q["date"] = {"$gte": d_from, "$lte": d_to}
    _GOLD = {"GJW", "GCGB"}

    def _code_type(code):
        return "GOLD" if code in _GOLD else "DIAMOND"

    out: Dict[tuple, dict] = {}
    # pt.183 — project ONLY the fields the list needs; the heavy per-item
    # `products` array (unused here) was making this scan ~23s for 899 docs.
    _list_proj = {
        "_id": 0, "branch": 1, "date": 1, "article_type": 1, "category": 1,
        "purchase_amount": 1, "gross_wt": 1, "uploaded_by": 1, "source_file": 1,
        "uploaded_at": 1,
    }
    async for d in db[DAILY_STOCK_COL].find(q, _list_proj).sort("date", -1):
        k = (d["branch"], d["date"])
        g = out.setdefault(k, {
            "branch": d["branch"], "date": d["date"], "date_display": _iso_to_ddmmyyyy(d["date"]),
            "categories": [], "total_value": 0.0, "total_gross_wt": 0.0,
            "uploaded_by": d.get("uploaded_by"), "source_file": d.get("source_file"),
            "uploaded_at": d.get("uploaded_at"), "_files": {},
        })
        code = d["article_type"]
        g["categories"].append({"code": code, "category": d.get("category"),
                                "purchase_amount": d.get("purchase_amount"), "gross_wt": d.get("gross_wt")})
        g["total_value"] += float(d.get("purchase_amount") or 0)
        g["total_gross_wt"] += float(d.get("gross_wt") or 0)
        # pt.126.16 — per-source-file breakdown so we can show each uploaded FILE
        # and whether it was a Gold or Diamond/studded file.
        fname = d.get("source_file") or "(unnamed file)"
        fe = g["_files"].setdefault(fname, {"name": fname, "codes": set(), "uploaded_by": d.get("uploaded_by"), "uploaded_at": d.get("uploaded_at")})
        fe["codes"].add(code)
    rows = sorted(out.values(), key=lambda x: x["date"], reverse=True)
    total_files = 0
    for r in rows:
        r["total_value"] = round(r["total_value"], 2)
        r["total_gross_wt"] = round(r["total_gross_wt"], 3)
        r["categories"].sort(key=lambda x: _DAILY_CAT_ORDER.get(x["code"], 99))
        files = []
        types = set()
        for fe in r.pop("_files").values():
            ftypes = sorted({_code_type(c) for c in fe["codes"]})
            types.update(ftypes)
            files.append({
                "name": fe["name"],
                "type": " + ".join("Gold" if t == "GOLD" else "Diamond" for t in ftypes),
                "category_count": len(fe["codes"]),
                "uploaded_by": fe.get("uploaded_by"),
                "uploaded_at": fe.get("uploaded_at"),
            })
        files.sort(key=lambda x: x["name"])
        r["files"] = files
        r["file_count"] = len(files)
        r["types"] = sorted(types)
        r["type_label"] = " + ".join("Gold" if t == "GOLD" else "Diamond" for t in sorted(types)) or "—"
        total_files += len(files)
    # pt.128 — attribute each upload to the staff who did it (name + UAE time).
    from helpers.date_fmt import fmt_ddmmyyyy_hhmm
    _ids = {f.get("uploaded_by") for r in rows for f in r.get("files", [])}
    _ids |= {r.get("uploaded_by") for r in rows}
    _names = await _emp_name_map(_ids)
    for r in rows:
        r["uploaded_by_name"] = _names.get(str(r.get("uploaded_by")), r.get("uploaded_by") or "—")
        r["uploaded_at_display"] = fmt_ddmmyyyy_hhmm(r.get("uploaded_at"))
        for f in r.get("files", []):
            f["uploaded_by_name"] = _names.get(str(f.get("uploaded_by")), f.get("uploaded_by") or "—")
            f["uploaded_at_display"] = fmt_ddmmyyyy_hhmm(f.get("uploaded_at"))
    return {"snapshots": rows, "total": len(rows), "total_files": total_files,
            "can_delete": await _can_delete_stock_upload(employee_id)}


@router.delete("/stock-turn/daily-stock")
async def delete_daily_current_stock(
    employee_id: str = Query(...),
    branch: str = Query(...),
    date: str = Query(...),
):
    """Remove all snapshot rows for a branch + date (e.g. a wrong upload)."""
    from datetime import date as _date
    # pt.127 — delete is destructive → restricted to named deleters + admins,
    # NOT anyone with the upload ("add") capability.
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to delete stock uploads.")
    b = normalize_branch(branch)
    final, _ = await _stock_scope(employee_id, None)
    if final is not None and b not in final:
        raise HTTPException(status_code=403, detail="Branch outside your scope.")
    try:
        iso = _date.fromisoformat(str(date)[:10]).isoformat()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date. Expected YYYY-MM-DD.")
    # pt.128 — capture what's being removed for the Audit Trail BEFORE deleting.
    _victims = await db[DAILY_STOCK_COL].find(
        {"branch": b, "date": iso}, {"_id": 0, "source_file": 1, "article_type": 1}
    ).to_list(None)
    _files = sorted({v.get("source_file") for v in _victims if v.get("source_file")})
    _codes = sorted({v.get("article_type") for v in _victims if v.get("article_type")})
    res = await db[DAILY_STOCK_COL].delete_many({"branch": b, "date": iso})
    # pt.183 — cascade: remove the branch+date Scrap/Dust snapshot too, so an
    # old-gold holding never lingers after its stock upload is deleted.
    await db[STOCK_SCRAP_COL].delete_many({"branch": b, "date": iso})
    if res.deleted_count:
        await _log_stock_delete(b, iso, employee_id, _files, _codes, res.deleted_count)
    _clear_stock_turn_cache()
    return {"success": True, "deleted": res.deleted_count}


@router.delete("/stock-turn/daily-stock/bulk")
async def bulk_delete_daily_current_stock(
    employee_id: str = Query(...),
    branch: Optional[str] = Query(None, description="CSV of branches; omit = all in scope"),
    date: Optional[str] = Query(None, description="Single YYYY-MM-DD; omit = all dates"),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    confirm_all: bool = Query(False, description="Required true to wipe when NO branch AND NO date filter is set"),
):
    """pt.172 — bulk-remove daily-stock snapshots matching an optional branch and/or
    date filter (mirrors the Upload History 'Find a day' bar). Admin / named-deleter
    only, branch-scoped, and each (branch,date) removed is written to the Audit
    Trail. A FULL wipe (no branch AND no date) requires confirm_all=true."""
    from datetime import date as _date
    if not await _can_delete_stock_upload(employee_id):
        raise HTTPException(status_code=403, detail="You don't have permission to delete stock uploads.")
    final, _ = await _stock_scope(employee_id, None)  # caller's allowed branches (None = all)
    # requested branches ∩ scope
    req_branches: Optional[List[str]] = None
    if branch:
        req_branches = [normalize_branch(x) for x in branch.split(",") if x.strip()]
        if final is not None:
            req_branches = [b for b in req_branches if b in final]
        if not req_branches:
            raise HTTPException(status_code=403, detail="Branch outside your scope.")
    # date filter (single date OR range)
    d_single = None
    d_from = d_to = None
    if date:
        try:
            d_single = _date.fromisoformat(str(date)[:10]).isoformat()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date. Expected YYYY-MM-DD.")
    elif from_date and to_date:
        try:
            d_from = _date.fromisoformat(str(from_date)[:10]).isoformat()
            d_to = _date.fromisoformat(str(to_date)[:10]).isoformat()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date range.")
    no_branch_filter = not req_branches
    no_date_filter = not (d_single or (d_from and d_to))
    if no_branch_filter and no_date_filter and not confirm_all:
        raise HTTPException(status_code=400, detail="Deleting the entire upload history requires confirm_all=true.")
    q: Dict = {}
    if req_branches is not None:
        q["branch"] = {"$in": req_branches}
    elif final is not None:
        q["branch"] = {"$in": [normalize_branch(x) for x in final]}
    if d_single:
        q["date"] = d_single
    elif d_from and d_to:
        q["date"] = {"$gte": d_from, "$lte": d_to}
    # capture victims (grouped per branch+date) for the audit BEFORE deleting
    victims = await db[DAILY_STOCK_COL].find(
        q, {"_id": 0, "branch": 1, "date": 1, "source_file": 1, "article_type": 1}
    ).to_list(None)
    if not victims:
        return {"success": True, "deleted": 0, "day_entries": 0, "files": 0, "branches": 0}
    groups: Dict[tuple, dict] = {}
    for v in victims:
        key = (v.get("branch"), v.get("date"))
        g = groups.setdefault(key, {"files": set(), "codes": set(), "count": 0})
        if v.get("source_file"):
            g["files"].add(v["source_file"])
        if v.get("article_type"):
            g["codes"].add(v["article_type"])
        g["count"] += 1
    res = await db[DAILY_STOCK_COL].delete_many(q)
    # pt.183 — cascade the SAME filter to Scrap/Dust snapshots (they share the
    # branch+date fields) so a bulk delete never leaves orphaned old-gold rows.
    await db[STOCK_SCRAP_COL].delete_many(q)
    for (b, iso), g in groups.items():
        await _log_stock_delete(b, iso, employee_id, sorted(g["files"]), sorted(g["codes"]), g["count"])
    _clear_stock_turn_cache()
    all_files = {v.get("source_file") for v in victims if v.get("source_file")}
    all_branches = {v.get("branch") for v in victims if v.get("branch")}
    return {"success": True, "deleted": res.deleted_count, "day_entries": len(groups),
            "files": len(all_files), "branches": len(all_branches)}


@router.get("/stock-turn/daily-stock/audit")
async def stock_upload_audit_trail(
    employee_id: str = Query(...),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=1000),
):
    """Unified change log for the Stock Turn Upload History: UPLOAD events derived
    live from the current snapshots + DELETE events from `stock_upload_audit`,
    newest first, each attributed to the staff who did it. Branch-scoped exactly
    like the upload list (cross-branch monitors see all)."""
    from helpers.date_fmt import fmt_ddmmyyyy_hhmm
    if str(employee_id) in STOCK_UPLOAD_HISTORY_ALL_IDS:
        final = ({normalize_branch(b) for b in branch.split(",") if b.strip()} if branch else None)
    else:
        final, _ = await _stock_scope(employee_id, branch)
    scope_branches = ([normalize_branch(x) for x in final] if final is not None else None)

    d_from = d_to = None
    if from_date and to_date:
        d_from, d_to, _ = _parse_range(from_date, to_date)

    def _iso(v):
        if v is None:
            return ""
        return v.isoformat() if hasattr(v, "isoformat") else str(v)

    _GOLD = {"GJW", "GCGB"}
    events: List[dict] = []

    # UPLOAD events — one per (branch, date, source_file) from the live snapshots.
    up_q: Dict = {}
    if scope_branches is not None:
        up_q["branch"] = {"$in": scope_branches}
    if d_from:
        up_q["date"] = {"$gte": d_from, "$lte": d_to}
    up_groups: Dict[tuple, dict] = {}
    async for d in db[DAILY_STOCK_COL].find(
        up_q, {"_id": 0, "branch": 1, "date": 1, "article_type": 1, "source_file": 1, "uploaded_by": 1, "uploaded_at": 1}
    ):
        key = (d.get("branch"), d.get("date"), d.get("source_file") or "(unnamed file)")
        g = up_groups.setdefault(key, {"codes": set(), "uploaded_by": d.get("uploaded_by"), "at": ""})
        if d.get("article_type"):
            g["codes"].add(d["article_type"])
        _a = _iso(d.get("uploaded_at"))
        if _a > g["at"]:
            g["at"] = _a
        if not g.get("uploaded_by") and d.get("uploaded_by"):
            g["uploaded_by"] = d.get("uploaded_by")
    for (br, dt, fname), g in up_groups.items():
        types = sorted({("GOLD" if c in _GOLD else "DIAMOND") for c in g["codes"]})
        events.append({
            "action": "upload", "branch": br, "date": dt, "date_display": _iso_to_ddmmyyyy(dt),
            "files": [fname], "codes": sorted(g["codes"]),
            "type_label": " + ".join("Gold" if t == "GOLD" else "Diamond" for t in types) or "—",
            "employee_id": g["uploaded_by"], "_at": g["at"],
        })

    # DELETE events — from the audit collection.
    del_q: Dict = {"action": "delete"}
    if scope_branches is not None:
        del_q["branch"] = {"$in": scope_branches}
    if d_from:
        del_q["date"] = {"$gte": d_from, "$lte": d_to}
    async for d in db[STOCK_AUDIT_COL].find(del_q, {"_id": 0}).sort("at", -1).limit(limit):
        events.append({
            "action": "delete", "branch": d.get("branch"), "date": d.get("date"),
            "date_display": _iso_to_ddmmyyyy(d.get("date")),
            "files": d.get("files") or [], "codes": d.get("codes") or [],
            "type_label": d.get("type_label") or "—",
            "employee_id": d.get("employee_id"), "_at": d.get("at") or "",
        })

    events.sort(key=lambda e: e.get("_at") or "", reverse=True)
    events = events[:limit]
    names = await _emp_name_map({e.get("employee_id") for e in events})
    for e in events:
        e["by_name"] = names.get(str(e.get("employee_id")), e.get("employee_id") or "—")
        e["at_display"] = fmt_ddmmyyyy_hhmm(e.get("_at"))
        e["at_iso"] = e.pop("_at")
    return {
        "events": events,
        "total": len(events),
        "upload_count": sum(1 for e in events if e["action"] == "upload"),
        "delete_count": sum(1 for e in events if e["action"] == "delete"),
    }
