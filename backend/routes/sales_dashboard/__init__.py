"""Sales Dashboard package.

This package was split out of the former single ~9.8k-line module
routes/sales_dashboard.py (v213.117). It re-exports the same public API so
every existing `from routes.sales_dashboard import X` keeps working unchanged,
and importing the package registers all endpoints on the shared `router`.
"""
from .core import *  # noqa: F401,F403

# Explicit re-exports of the public + underscore names external modules import.
from .core import (  # noqa: F401
    router,
    ARTICLE_LABELS,
    BRANCH_CANONICAL_MAP,
    _INACTIVE_CACHE,
    normalize_branch,
    get_all_variants,
    active_canonical_branches,
    get_inactive_branch_aliases,
    refresh_branch_aliases,
    learn_branch_alias,
    _DYN_BRANCH_ALIASES,
    DEFAULT_TARGET_SLABS,
    calc_incentive,
    get_incentive_slabs,
    get_incentive_setting,
)

# Import submodules so their @router routes register on the shared router.
# Order is topological (deps before dependents) to avoid circular imports.
from . import periodicity  # noqa: F401,E402
from . import dashboard  # noqa: F401,E402
from . import purity_pivot  # noqa: F401,E402
from . import targets  # noqa: F401,E402
from . import sales_split  # noqa: F401,E402  pt.576 — one-tap store sales-target split
from . import roster_add  # noqa: F401,E402  pt.646 — 'Add someone from my store' on Set Targets
from . import stock_turn  # noqa: F401,E402
from . import incentive  # noqa: F401,E402
from . import velocity  # noqa: F401,E402
from . import exports  # noqa: F401,E402

# Re-export commonly imported domain symbols.
from .dashboard import get_dashboard_v2  # noqa: F401,E402
from .periodicity import (  # noqa: F401,E402
    _salesperson_periodicity_breakdown,
    _category_periodicity_breakdown,
    _salesperson_slow_pace_bottom5,
    _gmd_making_pct_4w_trend,
)
from .exports import _generate_pdf, _fmt, _generate_excel  # noqa: F401,E402
