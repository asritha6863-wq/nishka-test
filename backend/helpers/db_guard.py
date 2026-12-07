"""pt.586 — owner: "never allow all tickets / travel requests / procurement requests to be deleted — one at a time, never all together".
A safety net under every route (installed from database.py):
  • delete_many with an EMPTY filter is refused on every collection (caches / snapshots / tmp_ excepted);
  • on the core business collections delete_many may remove at most PROTECTED_MAX documents in one call;
  • dropping a collection / database is refused (caches excepted).
Plus test tickets (is_test) are kept out of every count / report / dashboard: reads of `tickets` made while serving an
HTTP request skip them unless the query names a ticket (ticket_id / ticket_number) or mentions is_test; counts and
aggregations skip them everywhere (background digests too). Escalation / reminder sweeps (background finds) still see them."""
import contextvars
import logging
import time

from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase

logger = logging.getLogger(__name__)
IN_REQUEST = contextvars.ContextVar("nishka_in_request", default=False)
VIEW_ONLY = contextvars.ContextVar("nishka_view_only", default=None)   # pt.617 — set while a request is answered for someone who only VIEWS AS another person
VIEW_ONLY_SECONDS = 180   # a job such a request leaves running writes nothing for this long — and is an ordinary job after it
PROTECTED_MAX = 10
PROTECTED = {"tickets", "ticket_categories", "travel_requests", "travel_claims", "proc_requisitions", "proc_purchase_orders", "proc_invoices",
             "proc_payment_requests", "proc_grns", "proc_suppliers", "proc_quotations", "proc_categories", "users", "branches", "departments"}
NOT_TEST = {"is_test": {"$ne": True}}
NAMES_A_TICKET = {"is_test", "ticket_id", "ticket_number", "_id"}


def _empty_ok(name: str) -> bool:
    return name.endswith("_cache") or "snapshot" in name or name.startswith(("tmp_", "temp_"))


def _mentions(f, keys: set) -> bool:
    if not isinstance(f, dict):
        return False
    for k, v in f.items():
        if k in keys:
            return True
        if k in ("$and", "$or", "$nor") and isinstance(v, list) and any(_mentions(x, keys) for x in v):
            return True
    return False


def _hide_tests(coll, f, always: bool = False):
    if coll.name != "tickets" or not (always or IN_REQUEST.get()) or _mentions(f or {}, NAMES_A_TICKET):
        return f
    return {"$and": [f, NOT_TEST]} if f else dict(NOT_TEST)


def _blocked(msg: str):
    logger.error("[db-guard] BLOCKED: %s", msg)
    raise HTTPException(status_code=409, detail=f"Safety lock: {msg}. Records can be edited, or deleted one at a time — never all together.")


class _Unchanged:
    """pt.617 — what every write answers while a person only views as someone else: nothing was written."""
    acknowledged = True
    inserted_id = upserted_id = None
    inserted_ids: list = []
    matched_count = modified_count = deleted_count = inserted_count = upserted_count = 0
    raw_result: dict = {}
    upserted_ids: dict = {}


def view_only():
    """The view this code runs under (None = ordinary code)."""
    v = VIEW_ONLY.get()
    return v if v and time.monotonic() < v.get("until", 0) else None


def _view_only(name: str, claim: bool = False):
    orig = getattr(AsyncIOMotorCollection, name)

    async def call(self, *args, **kwargs):
        if view_only():
            return None if claim else _Unchanged()   # a claim (find-and-change) finds nothing, so nothing is acted on either
        return await orig(self, *args, **kwargs)
    return call


_orig = {n: getattr(AsyncIOMotorCollection, n) for n in ("find", "find_one", "count_documents", "aggregate", "distinct", "delete_many", "drop")}
_orig_drop_coll = AsyncIOMotorDatabase.drop_collection
_orig_drop_db = AsyncIOMotorClient.drop_database


def _find(self, *args, **kwargs):
    if args:
        args = (_hide_tests(self, args[0]),) + args[1:]
    else:
        kwargs["filter"] = _hide_tests(self, kwargs.get("filter"))
    return _orig["find"](self, *args, **kwargs)


async def _find_one(self, *args, **kwargs):
    if args:
        args = (_hide_tests(self, args[0]),) + args[1:]
    elif "filter" in kwargs:
        kwargs["filter"] = _hide_tests(self, kwargs["filter"])
    else:
        args = (_hide_tests(self, None),)
    return await _orig["find_one"](self, *args, **kwargs)


async def _count_documents(self, filter, *args, **kwargs):
    return await _orig["count_documents"](self, _hide_tests(self, filter, always=True), *args, **kwargs)


def _aggregate(self, pipeline, *args, **kwargs):
    if self.name == "tickets" and not (pipeline and _mentions((pipeline[0] or {}).get("$match"), NAMES_A_TICKET)):
        pipeline = [{"$match": dict(NOT_TEST)}] + list(pipeline or [])
    return _orig["aggregate"](self, pipeline, *args, **kwargs)


async def _distinct(self, key, filter=None, *args, **kwargs):
    return await _orig["distinct"](self, key, _hide_tests(self, filter, always=True), *args, **kwargs)


async def _delete_many(self, filter, *args, **kwargs):
    if view_only():
        return _Unchanged()
    if not filter and not _empty_ok(self.name):
        _blocked(f"deleting every record of '{self.name}' is switched off")
    if self.name in PROTECTED:
        n = await _orig["count_documents"](self, filter)
        if n > PROTECTED_MAX:
            _blocked(f"{n} records of '{self.name}' in one go (the limit is {PROTECTED_MAX})")
    return await _orig["delete_many"](self, filter, *args, **kwargs)


async def _drop(self, *args, **kwargs):
    if view_only():
        return None
    if not _empty_ok(self.name):
        _blocked(f"dropping the collection '{self.name}' is switched off")
    return await _orig["drop"](self, *args, **kwargs)


async def _drop_collection(self, name_or_collection, *args, **kwargs):
    name = getattr(name_or_collection, "name", name_or_collection)
    if not _empty_ok(str(name)):
        _blocked(f"dropping the collection '{name}' is switched off")
    return await _orig_drop_coll(self, name_or_collection, *args, **kwargs)


async def _drop_database(self, *args, **kwargs):
    _blocked("dropping a database is switched off")


def install() -> None:
    if getattr(AsyncIOMotorCollection, "_nishka_guard", False):
        return
    AsyncIOMotorCollection.find = _find
    AsyncIOMotorCollection.find_one = _find_one
    AsyncIOMotorCollection.count_documents = _count_documents
    AsyncIOMotorCollection.aggregate = _aggregate
    AsyncIOMotorCollection.distinct = _distinct
    AsyncIOMotorCollection.delete_many = _delete_many
    AsyncIOMotorCollection.drop = _drop
    for n in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "bulk_write"):   # pt.617 — view only
        setattr(AsyncIOMotorCollection, n, _view_only(n))
    for n in ("find_one_and_update", "find_one_and_replace", "find_one_and_delete"):
        setattr(AsyncIOMotorCollection, n, _view_only(n, claim=True))
    AsyncIOMotorDatabase.drop_collection = _drop_collection
    AsyncIOMotorClient.drop_database = _drop_database
    AsyncIOMotorCollection._nishka_guard = True


class InRequestMiddleware:
    """Marks the code that serves an HTTP request (test tickets are hidden from what it reads)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        tok = IN_REQUEST.set(True)
        try:
            await self.app(scope, receive, send)
        finally:
            IN_REQUEST.reset(tok)
