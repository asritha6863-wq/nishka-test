"""pt.571 — short-lived answer cache for heavy READ-ONLY endpoints (the shared Atlas tier costs 150–500 ms per query, and screens
fire the same call 2–4 times at once). Same person + same URL within the TTL → the stored answer; identical calls running at
the same time share ONE computation. Any successful write in the same area clears that area at once (see `invalidate_path`)."""
import asyncio
import contextvars
import copy
import inspect
import time
from functools import wraps
from typing import Optional

from fastapi import Request

CURRENT_REQUEST: contextvars.ContextVar = contextvars.ContextVar("resp_cache_request", default=None)
_store: dict = {}      # key -> (expires_at, value)
_inflight: dict = {}   # key -> asyncio.Future
_gen: dict = {}        # group -> generation (bumped by invalidate, so a slow computation started before a write is not stored)

# writes under these paths clear the group (procurement approvals done through e-mail / WhatsApp links land on /api/approve)
_PATH_GROUPS = (
    ("/api/procurement", ("proc",)), ("/api/approve", ("proc", "tickets")), ("/api/tickets", ("tickets", "proc")),
    ("/api/excel-upload", ("sales",)), ("/api/branch-targets", ("sales",)), ("/api/sales", ("sales", "delivery")),
    ("/api/scheme", ("sales",)), ("/api/incentive", ("sales",)), ("/api/target", ("sales",)), ("/api/employee-sales-targets", ("sales",)),
    ("/api/stock", ("sales",)), ("/api/upload", ("sales",)), ("/api/staff-target", ("sales",)), ("/api/whatsapp", ("delivery",)),
    ("/api/reports", ("sales",)), ("/api/promotion", ("sales",)), ("/api/sales-report", ("delivery",)), ("/api/users", ("proc", "tickets", "sales")),
    ("/api/permission", ("proc", "tickets", "sales")), ("/api/user-rbac", ("proc", "tickets", "sales")), ("/api/branches", ("proc", "tickets", "sales")),
)


def invalidate(*groups: str) -> None:
    for g in groups:
        _gen[g] = _gen.get(g, 0) + 1
        for k in [k for k in _store if k[0] == g]:
            _store.pop(k, None)


def invalidate_path(path: str) -> None:
    for prefix, groups in _PATH_GROUPS:
        if path.startswith(prefix):
            invalidate(*groups)


async def _shared(key: tuple, group: str, ttl: float, compute):
    """Stored answer → in-flight answer → compute once (stored only if no write happened meanwhile)."""
    hit = _store.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    fut = _inflight.get(key)
    if fut is not None:
        return await asyncio.shield(fut)
    gen = _gen.get(group, 0)
    fut = asyncio.get_running_loop().create_future()
    _inflight[key] = fut
    try:
        val = await compute()
    except BaseException as e:
        _inflight.pop(key, None)
        fut.set_exception(e)
        fut.exception()   # retrieved — no "never retrieved" warning when nobody else was waiting
        raise
    _inflight.pop(key, None)
    if _gen.get(group, 0) == gen:
        if len(_store) > 3000:
            _store.clear()
        _store[key] = (time.monotonic() + ttl, val)
    fut.set_result(val)
    return val


def _own_args(args: tuple, kwargs: dict) -> str:
    return repr([a for a in args if not isinstance(a, Request)]) + repr(sorted((k, repr(v)) for k, v in kwargs.items() if not isinstance(v, Request)))


def _reading() -> bool:
    rq = CURRENT_REQUEST.get()
    return rq is not None and rq.method == "GET"


def cached(group: str, ttl: float):
    """Decorate a GET endpoint returning plain JSON data (dict / list)."""
    def deco(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            request: Optional[Request] = kwargs.get("request") or next((a for a in args if isinstance(a, Request)), None) or CURRENT_REQUEST.get()
            if request is None or request.method != "GET":
                return await fn(*args, **kwargs)
            from helpers.session_auth import current_actor
            eid = str((current_actor(request) or {}).get("employee_id") or "")
            q = tuple(sorted((k, v) for k, v in request.query_params.multi_items() if k != "_t"))
            # function + its own arguments are part of the key, so an endpoint calling another cached endpoint never waits on itself
            key = (group, fn.__module__ + "." + fn.__qualname__, request.url.path, q, eid, _own_args(args, kwargs))
            val = await _shared(key, group, ttl, lambda: fn(*args, **kwargs))
            # called by another endpoint (not the route itself) → hand out a copy so the caller can't change the stored answer
            return val if request.scope.get("endpoint") is wrapper else copy.deepcopy(val)
        return wrapper
    return deco


def memo(group: str, ttl: float):
    """Decorate a heavy internal read helper shared by several screens (only while serving a GET; writes / jobs always compute fresh)."""
    def deco(fn):
        sig = inspect.signature(fn)

        @wraps(fn)
        async def wrapper(*args, **kwargs):
            if not _reading():
                return await fn(*args, **kwargs)
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()   # f(2026, 11) and f(2026, 11, branch=None) share one answer
            key = (group, fn.__module__ + "." + fn.__qualname__, repr(sorted((k, repr(v)) for k, v in bound.arguments.items())))
            return copy.deepcopy(await _shared(key, group, ttl, lambda: fn(*args, **kwargs)))
        return wrapper
    return deco
