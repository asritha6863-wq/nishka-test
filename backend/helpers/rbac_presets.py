"""pt.402 — Lock presets: one-tap "tick the right modules and lock" starting points for Employee Overrides.

Keys are Permission Center RBAC keys (registry modules + sub-rows). Anything not listed is revoked by the lock.
"""
from typing import Dict, List

VIEW_EXPORT = ["view", "export"]

PRESETS: List[Dict] = [
    {
        "key": "sales_only",
        "label": "Sales only",
        "description": "Sales Dashboard + Sales & Turnover (view, export). Nothing else — e.g. a leadership viewer.",
        "permissions": {
            "sales_dashboard": VIEW_EXPORT,
            "sales_turnover": VIEW_EXPORT,
        },
    },
    {
        "key": "store_head",
        "label": "Store head",
        "description": "Store sales views, their store's Scheme & CRM customers (view/export only), follow-up desk, walk-ins, attendance, SOPs, helpdesk, forms, tasks, incentives, stock turn.",
        "permissions": {
            "chat": ["view"],
            "training": ["view"],
            "my_duty": ["view", "swap"],
            "sales_dashboard": VIEW_EXPORT,
            "sales_turnover": VIEW_EXPORT,
            "branch_performance": VIEW_EXPORT,
            "top_salespeople": VIEW_EXPORT,
            "sales_targets": ["view"],
            "scheme_customers": VIEW_EXPORT,
            "crm": VIEW_EXPORT,
            "scheme_followup": ["view"],
            "walk_ins": ["view", "add", "update"],
            "attendance": ["view"],
            "sop": ["view"],
            "sop_library": ["view"],
            "sop_daily": ["view"],
            "helpdesk": ["view", "add"],
            "helpdesk_my_tickets": ["view", "add"],
            "forms": ["view", "add"],
            "task_management": ["view"],
            "task_my_tasks": ["view", "update"],
            "incentives": ["view"],
            "stock_turn": ["view"],
        },
    },
    {
        "key": "uploader",
        "label": "Uploader",
        "description": "Customer-data uploader (CRM & Scheme files): full CRM + Scheme Customers, follow-up desk, walk-ins, stock turn, SOPs, helpdesk, forms, tasks, attendance.",
        "permissions": {
            "chat": ["view"],
            "training": ["view"],
            "my_duty": ["view", "swap"],
            "crm": ["view", "add", "update", "export", "view_all"],
            "scheme_customers": ["view", "export", "view_all"],
            "scheme_followup": ["view"],
            "walk_ins": ["view", "add"],
            "stock_turn": ["view"],
            "sop": ["view"],
            "sop_library": ["view"],
            "sop_daily": ["view"],
            "helpdesk": ["view", "add"],
            "helpdesk_my_tickets": ["view", "add"],
            "forms": ["view", "add"],
            "task_management": ["view"],
            "task_my_tasks": ["view", "update"],
            "attendance": ["view"],
        },
    },
]

PRESET_BY_KEY = {p["key"]: p for p in PRESETS}
