#!/usr/bin/env bash
# scripts/check-undef.sh
#
# Pre-build guard rail (v213.7, 19/05/2026) — fails the build if there is
# ANY undeclared-variable reference (TypeScript error code TS2304:
# "Cannot find name '<x>'") anywhere in the codebase.
#
# This is the EXACT class of bug that bit us on 19/05/2026: a 5-character
# typo (`active === 'gold'` instead of `activeType === 'gold'`) in
# `app/(tabs)/sales.tsx` shipped to production because Expo's Metro
# bundler uses Babel for transpilation, which STRIPS TypeScript types
# without running the type checker. The undefined identifier threw a
# `ReferenceError: active is not defined` at runtime, leaving the
# Download PDF spinner stuck for 12.7 hours.
#
# We can't enforce full `tsc --strict` yet (the codebase has 200+ pre-
# existing implicit-any and shape-mismatch warnings to clean up), but
# we CAN enforce the much narrower class of "the code references a
# variable that does not exist". TS2304 is that exact class.
#
# Exit codes:
#   0 — no TS2304 errors found, build may proceed.
#   1 — at least one TS2304 found; the offending lines are printed.

set -u

cd "$(dirname "$0")/.." || exit 1

# Run tsc, keep ONLY TS2304 lines.
OUTPUT=$(npx tsc --noEmit 2>&1 | grep -E "error TS2304" || true)

if [ -z "$OUTPUT" ]; then
  echo "[check-undef] OK — no undeclared-variable references found."
  exit 0
fi

echo "============================================================"
echo "[check-undef] BUILD BLOCKED — undeclared variable references"
echo "============================================================"
echo "$OUTPUT"
echo "============================================================"
echo "Fix the typos above (usually a misspelled variable name) and"
echo "re-run \`yarn build\`. This guard prevented the 'Generating..."
echo "45810s' class of bug from shipping again — see CHANGELOG v213.7."
echo "============================================================"
exit 1
