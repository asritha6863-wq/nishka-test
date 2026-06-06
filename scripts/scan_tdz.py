"""
Scan RN/TS source for the Temporal Dead Zone (TDZ) bug class that blanked the
Walk-In Tracker: a React hook dependency array (`}, [ ... ]`) that references a
`const`/`let` binding declared LATER in the same file (functions declared with
`const fn = ...` / `useCallback` / `useMemo` are NOT hoisted -> ReferenceError
"Cannot access 'X' before initialization" thrown during render).

Heuristic, file-scoped. Flags: dep identifier whose const/let declaration line
is greater than the dependency-array line.
"""
import re
import sys
from pathlib import Path

ROOTS = [Path("/app/frontend/app"), Path("/app/frontend/components"), Path("/app/frontend/hooks")]
DECL_RE = re.compile(r'^\s*(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=', re.M)
DESTRUCT_RE = re.compile(r'^\s*(?:const|let)\s*\{([^}]*)\}\s*=', re.M)
# dependency array = `}, [ ... ]` (end of a hook body) -- covers useEffect/useCallback/useMemo
DEPS_RE = re.compile(r'\},\s*\[([^\]]*)\]')


def line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def base_ident(dep):
    dep = dep.strip()
    m = re.match(r'[A-Za-z_$][\w$]*', dep)
    return m.group(0) if m else None


def scan_file(p: Path):
    text = p.read_text(encoding="utf-8", errors="ignore")
    # declaration line for each simple const/let name (FIRST occurrence)
    decl = {}
    for m in DECL_RE.finditer(text):
        decl.setdefault(m.group(1), line_of(text, m.start()))
    for m in DESTRUCT_RE.finditer(text):
        ln = line_of(text, m.start())
        for raw in m.group(1).split(","):
            name = raw.split(":")[-1].split("=")[0].strip().lstrip(".")
            name = base_ident(name) if name else None
            if name:
                decl.setdefault(name, ln)

    findings = []
    for m in DEPS_RE.finditer(text):
        usage_line = line_of(text, m.start())
        for dep in m.group(1).split(","):
            name = base_ident(dep)
            if not name:
                continue
            d = decl.get(name)
            if d is not None and d > usage_line:
                findings.append((usage_line, name, d))
    return findings


def main():
    total = 0
    for root in ROOTS:
        if not root.exists():
            continue
        for p in sorted(root.rglob("*.ts*")):
            if p.suffix not in (".ts", ".tsx"):
                continue
            f = scan_file(p)
            if f:
                total += len(f)
                rel = str(p).replace("/app/frontend/", "")
                for usage_line, name, decl_line in f:
                    print(f"{rel}: deps@L{usage_line} reference '{name}' declared later @L{decl_line}  <<< TDZ RISK")
    print(f"\nTOTAL TDZ-risk findings: {total}")
    return 1 if total else 0


sys.exit(main())
