"""Database index management — single source of truth for index creation.

v213.22 (19/05/2026): Adds a hard unique index on
`employee_sales_targets({employee_name, branch, month, year})` so that
duplicate rows for the same employee+month+year are physically rejected
by MongoDB instead of silently surviving and breaking the salesperson
performance join. Six previous bugs (v206, v207, v208, …) all traced
back to the same root cause: the collection had only `_id_`, so two
independent code paths (manual editor + Excel upload) each created
their own document, and the aggregations summed both, returning
nonsense.

Strategy:
  1. Pre-flight: detect duplicate groups by the canonical key.
  2. For each group, KEEP the row with the LARGEST
     `gp_target_amount + target_amount` (real upload wins over zero
     stub); break ties by newest `updated_at`. Delete the rest.
  3. `create_index(..., unique=True)` — failure beyond this point is
     a genuine config error, surface it as a warning (don't crash
     startup; the rest of the app still works).
"""
from __future__ import annotations
import logging

logger = logging.getLogger(__name__)


async def ensure_employee_sales_targets_unique_index(db) -> dict:
    """Create the unique index, dedup-on-the-fly if needed.

    Returns a small dict summarising what happened so the startup log
    line is informative.
    """
    coll = db.employee_sales_targets

    summary = {
        "duplicates_found": 0,
        "rows_deleted": 0,
        "index_created": False,
        "index_name": "uniq_emp_branch_month_year",
    }

    # ── 1. Detect duplicate groups ──────────────────────────────
    pipeline = [
        {"$group": {
            "_id": {
                "employee_name": "$employee_name",
                "branch": "$branch",
                "month": "$month",
                "year": "$year",
            },
            "count": {"$sum": 1},
            "docs": {"$push": {
                "id": "$_id",
                "gp": {"$ifNull": ["$gp_target_amount", 0]},
                "tgt": {"$ifNull": ["$target_amount", 0]},
                "updated_at": "$updated_at",
            }},
        }},
        {"$match": {"count": {"$gt": 1}}},
    ]
    dup_groups = [d async for d in coll.aggregate(pipeline)]
    summary["duplicates_found"] = len(dup_groups)

    # ── 2. Collapse each group → keep the "richest" doc ─────────
    to_delete: list = []
    for group in dup_groups:
        docs = group["docs"]
        # Sort: largest (gp + tgt) first, then newest updated_at.
        # `updated_at` may be missing — push those to the end.
        def _rank(d):
            ua = d.get("updated_at")
            ua_ts = ua.timestamp() if hasattr(ua, "timestamp") else 0
            return (-(float(d["gp"] or 0) + float(d["tgt"] or 0)), -ua_ts)
        docs_sorted = sorted(docs, key=_rank)
        keep_id = docs_sorted[0]["id"]
        for d in docs_sorted[1:]:
            to_delete.append(d["id"])

    if to_delete:
        res = await coll.delete_many({"_id": {"$in": to_delete}})
        summary["rows_deleted"] = res.deleted_count

    # ── 3. Create the unique index ──────────────────────────────
    try:
        await coll.create_index(
            [("employee_name", 1), ("branch", 1), ("month", 1), ("year", 1)],
            unique=True,
            name=summary["index_name"],
        )
        summary["index_created"] = True
    except Exception as exc:
        # If the index already exists with a different spec we'll land
        # here. The 5-field unique key is so stable that we don't try
        # to repair — just surface.
        logger.warning(
            "[ensure-index] Could not create unique index on "
            "employee_sales_targets: %s", exc,
        )

    return summary


async def ensure_ticket_indexes(db) -> None:
    """Non-unique indexes that back the Helpdesk list/dashboard/tab-count queries.
    Idempotent — create_index is a no-op if the index already exists."""
    coll = db.tickets
    specs = [
        [("created_by", 1)],
        [("assigned_to", 1)],
        [("pending_approval_by", 1)],
        [("store_id", 1)],
        [("status", 1)],
        [("priority", 1)],
        [("created_at", -1)],
        [("status", 1), ("priority", 1)],
        [("store_id", 1), ("status", 1)],
    ]
    for keys in specs:
        try:
            await coll.create_index(keys)
        except Exception as exc:
            logger.warning("[ensure-index] tickets %s failed: %s", keys, exc)
    # pt.316 — ticket numbers must be unique: a count-based generator once re-issued an existing number and a QA
    # cleanup deleted the real ticket with it. The unique index makes any duplicate insert fail loudly.
    try:
        await coll.create_index([("ticket_id", 1)], unique=True, name="uniq_ticket_id")
    except Exception as exc:
        logger.warning("[ensure-index] tickets uniq_ticket_id failed (duplicates present?): %s", exc)


SPEED_INDEXES = {   # pt.571 — the lookups behind the slowest screens (home tick board, procurement, sales checklist)
    "whatsapp_delivery_receipts": [[("phone", 1), ("received_at", 1)]],
    "email_send_log": [[("scheduler_key", 1), ("sent_at", -1)]],
    "branch_monthly_targets": [[("year", 1), ("metric", 1), ("month", 1)], [("year", 1), ("month", 1)]],
    "stock_daily_snapshots": [[("date", 1)]],
    "proc_requisitions": [[("status", 1)], [("requested_by.employee_id", 1)], [("pr_id", 1)]],
    "proc_purchase_orders": [[("status", 1)], [("po_id", 1)], [("pr_id", 1)]],
    "proc_invoices": [[("status", 1)]],
    "proc_payment_requests": [[("status", 1)]],
    "proc_audit": [[("at", -1)]],
    "employee_sales_targets": [[("year", 1), ("month", 1)]],
}


async def ensure_speed_indexes(db) -> None:
    for coll, specs in SPEED_INDEXES.items():
        for keys in specs:
            try:
                await db[coll].create_index(keys)
            except Exception as exc:
                logger.warning("[ensure-index] %s %s failed: %s", coll, keys, exc)


async def ensure_all_indexes(db) -> None:
    """Idempotent — call on every backend startup."""
    await ensure_speed_indexes(db)
    try:
        s = await ensure_employee_sales_targets_unique_index(db)
        if s["duplicates_found"]:
            logger.info(
                "[ensure-index] employee_sales_targets: collapsed %d duplicate "
                "group(s), deleted %d row(s).",
                s["duplicates_found"], s["rows_deleted"],
            )
        if s["index_created"]:
            logger.info(
                "[ensure-index] employee_sales_targets: unique index '%s' active.",
                s["index_name"],
            )
    except Exception as exc:
        logger.warning("[ensure-index] employee_sales_targets failed: %s", exc)

    try:
        await ensure_ticket_indexes(db)
        logger.info("[ensure-index] tickets: helpdesk indexes active.")
    except Exception as exc:
        logger.warning("[ensure-index] tickets failed: %s", exc)
