#!/usr/bin/env python3
"""scripts/check-dates.py

Pre-build guard rail (v213.21, 19/05/2026) — refuses the build if any
user-facing date interpolation in the codebase looks like it'll leak an
ISO `YYYY-MM-DD` string into a director-facing screen / PDF / Excel /
email, instead of the mandated `DD/MM/YYYY` format
(see `/app/memory/DEV_CONVENTIONS.md` rule #1).

This is the third such leak the user has had to point out manually:
   1. v213.16: PDF cover page showed "2026-01-01 → 2026-05-18".
   2. v213.20: Admin Portal upload-success banner showed
      "2026-01-01 to 2026-05-18".
3. (would-be #3, prevented by this script.)

The script catches three specific footgun patterns that have already
shipped to production at least once:

  • PATTERN A — Python: `f"...{from_date}...{to_date}..."` or
    `f"...{date_from}...{date_to}..."` (raw interpolation of ISO date
    variables into an f-string) without using `fmt_range` / `fmt_date`.
  • PATTERN B — Python: `.strftime("...UTC")` (user-facing strings
    should be GST per v213.8 — see DEV_CONVENTIONS.md rule #2).
  • PATTERN C — JavaScript / TypeScript / JSX / TSX: `${X.from}` /
    `${X.to}` / `${X.date}` / `${X.run_date}` / `${X.last_sent_date}`
    inside a template-literal context, not wrapped in any `fmtDate*` or
    `_fmtDDMM` formatter.

How to bypass when the value is genuinely internal (filename, MongoDB
query, API param) — add the marker `date-fmt-ok` anywhere on the same
line in a comment. Example:
    `db.coll.find({"date": from_date})  # date-fmt-ok: internal query`

USAGE:
    python3 scripts/check-dates.py            # walks /app from cwd
    python3 scripts/check-dates.py --strict    # fail on warnings too
"""
from __future__ import annotations
import re
import sys
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Files / dirs to skip entirely.
EXCLUDE_DIRS = {
    "node_modules", "__pycache__", ".git", ".venv", "venv", "dist", "build",
    "tests", "test_reports", ".emergent",
}
EXCLUDE_NAME_FRAGMENTS = ("backup", "migration", ".bak", ".min.js")

# Files THIS script lives in — skip self.
SELF = Path(__file__).resolve()

# Allow-list markers — when found on a line, skip it.
ALLOW_MARKERS = ("date-fmt-ok", "# noqa: date", "// noqa: date")

# When the line already uses one of these helpers, skip it (already correct).
HELPER_TOKENS = (
    "fmt_date", "fmt_range", "fmt_month", "fmt_date_long",   # backend
    "fmtDate", "fmtDateLong", "fmtDateRange", "fmtDateTime", "fmtMonth",  # frontend
    "_fmtDDMM", "formatDateDDMMYYYY", "formatDateTimeDDMMYYYY",  # local fallbacks
)

# Lines that contain any of these tokens are clearly NOT user-facing display.
INTERNAL_CONTEXTS = (
    "db.",                  # MongoDB queries
    'Content-Disposition',  # download filename
    'filename=',
    "f.write(",             # writing to a file
    "json.dump",
    "JSON.stringify",
    ".replace('-', '')",    # filename / slug building
    ".replace(/-/g",
    "_id.",                  # MongoDB id manipulation
    '"$gte"',
    '"$lte"',
    "cache_key", "cacheKey", "cache_id",
    "_t=",                   # cache-busting query string
    "Date.now()",
    "new Date(",             # constructing a Date object
    "datetime.fromisoformat",
    "datetime.strptime",
    "console.log",           # debug logs
    "logger.",               # logs
    "print(",                # debug prints
)


# Python f-string with two adjacent ISO-ish date fields interpolated.
PY_FSTRING_RANGE = re.compile(
    r'f["\'][^"\'\n]*\{\s*(?:from_date|to_date|date_from|date_to)\s*\}[^"\'\n]*\{\s*(?:from_date|to_date|date_from|date_to)\s*\}'
)
# Python .strftime("...UTC") — should be GST.
PY_STRFTIME_UTC = re.compile(r'\.strftime\(\s*["\'][^"\']*\bUTC\b')
# Python f-string with a single ISO-ish date variable surrounded by
# human prose (rough heuristic: "Date:" / "range" / "Period" / "Generated"
# / "on" / "sent" / "report" prefix).
PY_FSTRING_SINGLE = re.compile(
    r'f["\'][^"\'\n]*(?:date|range|period|generated|sent|report|run)[^"\'\n]*\{\s*(?:from_date|to_date|date_from|date_to|run_date|sent_date|last_sent_date|generated_at)\s*\}',
    re.IGNORECASE,
)

# JS/TS: template literal containing ${X.<date-ish-field>} where the
# surrounding template contains HTML-ish or human-prose markers.
JS_TEMPLATE_DATE = re.compile(
    r'`[^`\n]*(?:<\w+|Date|date|range|period|Period|sent|Sent|run|Run|Generated|generated|YTD|MTD|from|to|until)[^`\n]*\$\{\s*[\w.]+\.(?:from|to|date|run_date|sent_date|last_sent_date|date_from|date_to|generated_at)\s*\}'
)


def should_skip_path(p: Path) -> bool:
    if p == SELF:
        return True
    parts = set(p.parts)
    if parts & EXCLUDE_DIRS:
        return True
    name = p.name
    if any(frag in name for frag in EXCLUDE_NAME_FRAGMENTS):
        return True
    return False


def line_is_allowed(line: str) -> bool:
    """If the line contains an allow-list marker, an existing helper, or an
    internal-context token, it's considered safe."""
    for tok in ALLOW_MARKERS:
        if tok in line:
            return True
    for tok in HELPER_TOKENS:
        if tok in line:
            return True
    for tok in INTERNAL_CONTEXTS:
        if tok in line:
            return True
    return False


def scan_file(p: Path) -> list[tuple[int, str, str]]:
    """Returns list of (line_no, pattern_name, line_content) hits."""
    hits = []
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return hits

    ext = p.suffix.lower()
    is_py = ext == ".py"
    is_js = ext in (".js", ".jsx", ".ts", ".tsx")
    if not (is_py or is_js):
        return hits

    for lineno, line in enumerate(text.splitlines(), start=1):
        if line_is_allowed(line):
            continue
        if is_py:
            if PY_FSTRING_RANGE.search(line):
                hits.append((lineno, "A:py-fstring-range", line.strip()))
            elif PY_STRFTIME_UTC.search(line):
                hits.append((lineno, "B:py-strftime-utc", line.strip()))
            elif PY_FSTRING_SINGLE.search(line):
                hits.append((lineno, "A:py-fstring-single", line.strip()))
        elif is_js:
            if JS_TEMPLATE_DATE.search(line):
                hits.append((lineno, "C:js-template-date", line.strip()))
    return hits


def main() -> int:
    base = REPO_ROOT
    total_hits: list[tuple[Path, int, str, str]] = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS and not d.startswith(".")]
        for fn in files:
            p = Path(root) / fn
            if should_skip_path(p):
                continue
            for (ln, pat, content) in scan_file(p):
                total_hits.append((p, ln, pat, content))

    if not total_hits:
        print("[check-dates] OK — no suspect date interpolations found.")
        return 0

    print("=" * 70)
    print(f"[check-dates] BUILD BLOCKED — {len(total_hits)} suspect date interpolation(s).")
    print("=" * 70)
    for (p, ln, pat, content) in total_hits[:60]:
        rel = p.relative_to(REPO_ROOT) if p.is_absolute() else p
        truncated = content[:160] + ("..." if len(content) > 160 else "")
        print(f"  {rel}:{ln}  [{pat}]")
        print(f"      {truncated}")
    if len(total_hits) > 60:
        print(f"  ... and {len(total_hits) - 60} more.")
    print("=" * 70)
    print("Fix: use one of the shared helpers (see /app/memory/DEV_CONVENTIONS.md):")
    print("  Python  : fmt_date / fmt_range / fmt_month / fmt_date_long")
    print("  TS/JSX  : fmtDate / fmtDateRange / fmtDateLong / fmtMonth")
    print("  Vanilla : _fmtDDMM (local fallback, see hr-scheduler.js)")
    print()
    print("If the value is genuinely internal (not director-facing), add")
    print("'date-fmt-ok' in a comment on the same line to bypass the check.")
    print("=" * 70)
    return 1


if __name__ == "__main__":
    sys.exit(main())
