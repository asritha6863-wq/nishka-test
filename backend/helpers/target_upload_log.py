"""pt.540 — Target uploads: preview before save (run on a throw-away copy) + change log with old/new figures + restore."""
import calendar
import logging
import uuid
import zlib
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from typing import Awaitable, Callable, Optional

import bson
from bson import Binary, ObjectId

from database import db

logger = logging.getLogger(__name__)

KINDS = {
    "branch": {"label": "Store targets (Target Branch Wise file)",
               "colls": ("branch_annual_targets", "branch_monthly_targets"), "fig": "branch_monthly_targets",
               "fields": ("year", "month", "branch", "product", "metric", "category", "amount")},
    "staff_gp": {"label": "Staff GP targets (Upload Targets)", "colls": ("employee_sales_targets",), "fig": "employee_sales_targets"},
    "staff": {"label": "Salesperson Sales + GP targets", "colls": ("employee_sales_targets",), "fig": "employee_sales_targets"},
}
_STAFF_FIELDS = ("year", "month", "branch", "employee_name", "employee_id", "target_amount", "gp_target_amount")
KINDS["staff_gp"]["fields"] = KINDS["staff"]["fields"] = _STAFF_FIELDS
LOG_VIEWER_IDS = {"007", "107", "192", "081"}  # Javeed, Tharique, Akhil, Bimal (+ every Super Admin)
ALERT_IDS = ("107", "081")  # pt.543 — Tharique + Bimal get an in-app note (+ phone push) whenever live targets change
METRICS = ("sales", "gp")


def can_view_log(user: Optional[dict]) -> bool:
    return bool(user) and ((user.get("role") or "").lower() == "superadmin" or str(user.get("employee_id") or "") in LOG_VIEWER_IDS)


def _today():
    return (datetime.now(timezone.utc) + timedelta(hours=4)).date()


def _years(scope: dict) -> list:
    return sorted({int(p[0]) for p in scope["pairs"]}) if "pairs" in scope else sorted(int(y) for y in scope["years"])


def scope_query(scope: dict) -> dict:
    if "pairs" in scope:
        return {"$or": [{"year": int(y), "month": int(m)} for y, m in scope["pairs"]]} if scope["pairs"] else {"_id": None}
    return {"year": {"$in": _years(scope)}, "product": {"$in": list(scope["products"])}}


def _in_scope(d: dict, scope: dict) -> bool:
    if "pairs" in scope:
        return [d.get("year"), d.get("month")] in [[int(y), int(m)] for y, m in scope["pairs"]]
    return d.get("year") in _years(scope) and d.get("product") in scope["products"]


def _fig_query(scope: dict) -> dict:
    q = {"year": {"$in": _years(scope)}}
    if "products" in scope:
        q["product"] = {"$in": list(scope["products"])}
    return q


def _fig_match(d: dict, scope: dict) -> bool:
    return d.get("year") in _years(scope) and ("products" not in scope or d.get("product") in scope["products"])


def _blank(year: int) -> dict:
    t = _today()
    return {mt: {"year": 0.0, "ytd": 0.0 if year <= t.year else None, "mtd": 0.0 if year == t.year else None} for mt in METRICS}


def store_figures(kind: str, docs: list) -> dict:
    """(year, STORE) → {sales|gp: {year, ytd, mtd}} — YTD = Jan..this month, MTD = this month (UAE date)."""
    t = _today()
    out: dict = {}
    for d in docs:
        if kind == "branch":
            if d.get("category") == "__rollup__":
                continue
            vals = {d.get("metric"): float(d.get("amount") or 0)}
        else:
            vals = {"sales": float(d.get("target_amount") or 0), "gp": float(d.get("gp_target_amount") or 0)}
        y, m = int(d.get("year") or 0), int(d.get("month") or 0)
        row = out.setdefault((y, str(d.get("branch") or "").strip().upper() or "—"), _blank(y))
        for mt, v in vals.items():
            if mt not in row:
                continue
            row[mt]["year"] += v
            if y < t.year or (y == t.year and m <= t.month):
                row[mt]["ytd"] += v
            if y == t.year and m == t.month:
                row[mt]["mtd"] += v
    for row in out.values():
        for mt in METRICS:
            for w, v in row[mt].items():
                row[mt][w] = None if v is None else round(v, 2)
    return out


def compare(kind: str, before_docs: list, after_docs: list) -> list:
    b, a = store_figures(kind, before_docs), store_figures(kind, after_docs)
    rows = []
    for key in sorted(set(b) | set(a)):
        old, new = b.get(key) or _blank(key[0]), a.get(key) or _blank(key[0])
        changed = any(abs((old[mt][w] or 0) - (new[mt][w] or 0)) >= 0.5 for mt in METRICS for w in ("year", "ytd", "mtd"))
        rows.append({"year": key[0], "store": key[1], "old": old, "new": new, "changed": changed})
    return rows


def _as_of() -> dict:
    t = _today()
    return {"date": t.strftime("%d/%m/%Y"), "year": t.year, "month": t.month}


def _clear_caches() -> None:
    try:
        from routes.sales_dashboard.dashboard import invalidate_dashboard_cache, clear_targets_vs_actuals_cache
        invalidate_dashboard_cache()
        clear_targets_vs_actuals_cache()
        from helpers.ttl_cache import cache_clear  # cached report PDFs / Excels must pick up the new targets at once
        cache_clear()
    except Exception:  # noqa: BLE001
        pass


async def _find(coll, query: dict, keep_id: bool = False, fields: Optional[tuple] = None) -> list:
    proj = {f: 1 for f in fields} if fields else (None if keep_id else {"_id": 0})
    if fields and not keep_id:
        proj["_id"] = 0
    return [d async for d in coll.find(query, proj)]


# ── in-memory stand-in for the few collection calls the target uploads make (preview = dry run, nothing touches the DB)
def _val(d: dict, x):
    return d.get(x[1:]) if isinstance(x, str) and x.startswith("$") else x


def _match(d: dict, q: dict) -> bool:
    for k, v in (q or {}).items():
        if k == "$or":
            if not any(_match(d, s) for s in v):
                return False
        elif k == "$and":
            if not all(_match(d, s) for s in v):
                return False
        elif k == "$expr":
            (op, (a, b)), = v.items()
            if op == "$ne" and _val(d, a) == _val(d, b) or op == "$eq" and _val(d, a) != _val(d, b):
                return False
            if op not in ("$ne", "$eq"):
                raise ValueError(f"unsupported $expr {op}")
        elif isinstance(v, dict) and v and all(str(x).startswith("$") for x in v):
            cur = d.get(k)
            for op, arg in v.items():
                if op == "$ne":
                    if cur == arg:
                        return False
                elif op == "$in":
                    if cur not in arg:
                        return False
                elif op == "$nin":
                    if cur in arg:
                        return False
                else:
                    raise ValueError(f"unsupported operator {op}")
        elif d.get(k) != v:
            return False
    return True


def _project(d: dict, projection: Optional[dict]) -> dict:
    if not projection:
        return dict(d)
    inc = [k for k, v in projection.items() if v and k != "_id"]
    out = {k: d[k] for k in inc if k in d} if inc else {k: v for k, v in d.items() if projection.get(k, 1)}
    if inc and projection.get("_id", 1) and "_id" in d:
        out["_id"] = d["_id"]
    if not projection.get("_id", 1):
        out.pop("_id", None)
    return out


class _Cursor:
    def __init__(self, docs: list):
        self._docs = docs

    def __aiter__(self):
        self._it = iter(self._docs)
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration

    async def to_list(self, _n=None):
        return list(self._docs)


class MemColl:
    def __init__(self, docs: list):
        self.docs = [dict(d) for d in docs]
        for d in self.docs:
            d.setdefault("_id", ObjectId())

    def _hits(self, q):
        return [d for d in self.docs if _match(d, q)]

    def _new(self, q: dict, upd: dict) -> dict:
        d = {k: v for k, v in q.items() if not k.startswith("$") and not isinstance(v, dict)}
        d.update(upd.get("$setOnInsert") or {})
        d.update(upd.get("$set") or {})
        d["_id"] = ObjectId()
        self.docs.append(d)
        return d

    async def find_one(self, q, projection=None):
        h = self._hits(q)
        return _project(h[0], projection) if h else None

    def find(self, q=None, projection=None):
        return _Cursor([_project(d, projection) for d in self._hits(q or {})])

    async def update_one(self, q, upd, upsert=False):
        h = self._hits(q)
        if h:
            h[0].update(upd.get("$set") or {})
        elif upsert:
            self._new(q, upd)

    async def find_one_and_update(self, q, upd, upsert=False, **_kw):
        h = self._hits(q)
        if h:
            h[0].update(upd.get("$set") or {})
            return dict(h[0])
        return dict(self._new(q, upd)) if upsert else None

    async def delete_many(self, q):
        keep = [d for d in self.docs if not _match(d, q)]
        n, self.docs = len(self.docs) - len(keep), keep
        return SimpleNamespace(deleted_count=n)

    async def insert_many(self, docs):
        for d in docs:
            d.setdefault("_id", ObjectId())
            self.docs.append(dict(d))

    async def bulk_write(self, ops, ordered=False):
        idx: dict = {}
        for op in ops:  # UpdateOne upserts on plain-equality keys (the Target Branch Wise upload) — indexed for speed
            keys = tuple(sorted(op._filter))
            if keys not in idx:
                idx[keys] = {tuple(d.get(k) for k in keys): d for d in self.docs}
            hit = idx[keys].get(tuple(op._filter[k] for k in keys))
            if hit is not None:
                hit.update(op._doc.get("$set") or {})
            elif op._upsert:
                idx[keys][tuple(op._filter[k] for k in keys)] = self._new(op._filter, op._doc)
        return SimpleNamespace(upserted_count=0, modified_count=0, matched_count=len(ops))


def _pack(docs: list) -> Binary:
    return Binary(zlib.compress(bson.encode({"d": docs})))


def _unpack(snap: dict) -> list:
    return bson.decode(zlib.decompress(snap["z"]))["d"] if snap.get("z") else (snap.get("docs") or [])


Apply = Callable[[dict], Awaitable[tuple]]


async def run_upload(kind: str, apply: Apply, *, preview: bool, actor: Optional[dict], file_name: str = "",
                     action: str = "upload", extra: Optional[dict] = None) -> dict:
    """`apply(colls)` writes into the given collections and returns (result, scope).
    preview → dry run in memory, nothing in the database changes. Otherwise → live write + log entry with both snapshots."""
    spec = KINDS[kind]
    names, fig = spec["colls"], spec["fig"]
    r1, scope = await apply({n: MemColl([]) for n in names})  # pass 1: which years / months the file touches
    if not _years(scope):
        result = r1 if preview else (await apply({n: db[n] for n in names}))[0]
        return {**result, "preview": preview, "stores": [], "changed_stores": 0, "as_of": _as_of()}
    figq = _fig_query(scope)
    if preview:
        mem = {n: MemColl(await _find(db[n], figq, keep_id=True, fields=spec["fields"]) if n == fig else []) for n in names}
        before_fig = [dict(d) for d in mem[fig].docs]
        result, _ = await apply(mem)
        stores = compare(kind, before_fig, mem[fig].docs)
        return {**result, "preview": True, "stores": stores, "changed_stores": sum(1 for r in stores if r["changed"]), "as_of": _as_of()}

    pre = {n: await _find(db[n], figq if n == fig else scope_query(scope)) for n in names}
    result, scope = await apply({n: db[n] for n in names})
    before = {n: [d for d in pre[n] if _in_scope(d, scope)] for n in names}
    after = {n: await _find(db[n], scope_query(scope)) for n in names}
    stores = compare(kind, pre[fig], [d for d in pre[fig] if not _in_scope(d, scope)] + after[fig])
    _clear_caches()
    log_id = "TUL-" + uuid.uuid4().hex[:10].upper()
    who = actor or {}
    await db.target_upload_log.insert_one({
        "log_id": log_id, "kind": kind, "kind_label": spec["label"], "action": action, "file_name": file_name or "",
        "by_id": str(who.get("employee_id") or ""), "by_name": who.get("name") or "",
        "at": datetime.now(timezone.utc).isoformat(), "scope": scope, "years": _years(scope),
        "stores": stores, "changed_stores": sum(1 for r in stores if r["changed"]),
        "rows": {n: {"before": len(before[n]), "after": len(after[n])} for n in names}, **(extra or {}),
    })
    for side, data in (("before", before), ("after", after)):
        for n, docs in data.items():
            await db.target_upload_snapshots.insert_one({"log_id": log_id, "side": side, "coll": n, "count": len(docs), "z": _pack(docs)})
    await _alert(action, who, file_name, log_id, stores, (extra or {}).get("restored_from"))
    return {**result, "log_id": log_id, "stores": stores, "changed_stores": sum(1 for r in stores if r["changed"]), "as_of": _as_of()}


def alert_text(action: str, who: dict, file_name: str, log_id: str, stores: list, restored_from: Optional[str] = None) -> Optional[tuple]:
    """(title, message) of the target-change note, or None when no store changed."""
    changed = [r for r in stores if r["changed"]]
    if not changed:
        return None
    t = _today()
    mon = calendar.month_abbr[t.month]

    def pair(r: dict, mt: str, w: str) -> str:
        return f"{(r['old'][mt][w] or 0):,.0f} → {(r['new'][mt][w] or 0):,.0f}"

    def line(r: dict) -> str:
        if r["new"]["sales"]["mtd"] is not None:
            return f"{r['store']}: {mon} sales {pair(r, 'sales', 'mtd')}, GP {pair(r, 'gp', 'mtd')} · year sales {pair(r, 'sales', 'year')}"
        return f"{r['store']} {r['year']}: year sales {pair(r, 'sales', 'year')}, GP {pair(r, 'gp', 'year')}"
    verb = {"upload": "uploaded new targets" + (f" ({file_name})" if file_name else ""),
            "restore": f"restored the targets saved by {restored_from}", "undo": f"undid {restored_from} (put back the figures from before it)"}.get(action, action)
    name = who.get("name") or who.get("employee_id") or "Someone"
    title = f"Targets changed — {changed[0]['store']}" if len(changed) == 1 else f"Targets changed — {len(changed)} stores"
    more = f"; +{len(changed) - 6} more" if len(changed) > 6 else ""
    return title, f"{name} ({who.get('employee_id') or '—'}) {verb}. " + "; ".join(line(r) for r in changed[:6]) + more + f". Details: Target Change Log ({log_id})."


async def _alert(action: str, who: dict, file_name: str, log_id: str, stores: list, restored_from: Optional[str]) -> None:
    """pt.543 — in-app note (+ phone push) to Tharique and Bimal; not to the person who saved it, never for QA test accounts."""
    try:
        txt = alert_text(action, who, file_name, log_id, stores, restored_from)
        me = str(who.get("employee_id") or "")
        if not txt or (me and await db.users.find_one({"employee_id": me, "is_test_account": True}, {"_id": 1})):
            return
        from helpers.notifications import create_notification
        for eid in ALERT_IDS:
            if eid != me:
                await create_notification(title=txt[0], message=txt[1], notification_type="target_change", recipient_employee_id=eid,
                                          reference_type="target_upload_log", reference_id=log_id)
    except Exception as e:  # noqa: BLE001 — a failed note never undoes a saved upload
        logger.warning("[target-log] change alert failed: %s", e)


async def restore(log_id: str, side: str, *, preview: bool, actor: Optional[dict]) -> Optional[dict]:
    """side 'after' = make that upload's figures live again · 'before' = put back the figures from just before it."""
    log = await db.target_upload_log.find_one({"log_id": log_id}, {"_id": 0})
    if not log:
        return None
    scope, kind = log["scope"], log["kind"]
    snaps = {s["coll"]: _unpack(s) async for s in db.target_upload_snapshots.find({"log_id": log_id, "side": side}, {"_id": 0})}

    async def apply(colls: dict) -> tuple:
        for n in KINDS[kind]["colls"]:
            await colls[n].delete_many(scope_query(scope))
            docs = [dict(d) for d in snaps.get(n, [])]
            if docs:
                await colls[n].insert_many(docs)
        return {"restored_from": log_id, "side": side}, scope

    return await run_upload(kind, apply, preview=preview, actor=actor, file_name=log.get("file_name") or "",
                            action="restore" if side == "after" else "undo",
                            extra={"restored_from": log_id, "restored_side": side})
