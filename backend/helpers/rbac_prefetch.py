"""pt.402 — request-scoped prefetch so bulk RBAC computations (Module Audit) reuse users / role matrix / overrides
instead of re-querying Mongo per employee. Set by the caller, read by routes.permissions.get_my_modules."""
from contextvars import ContextVar
from typing import Dict, Optional

PREFETCH: ContextVar[Optional[Dict]] = ContextVar("rbac_prefetch", default=None)
