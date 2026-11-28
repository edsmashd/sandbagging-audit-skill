#!/usr/bin/env python3
"""Pattern scan for sandbagging and hidden-downgrade candidates.

Usage:
  python scan.py <path> [--format md|json|text] [--min-severity P3]
                        [--classes SA01,SA05] [--include-tests] [--fail-on P1]

Output is a candidate list. Triage every hit against
references/error-classes.md before calling it a finding.
Never prints secret values: snippets are redacted.
Stdlib only, Python 3.8+.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _rules import (RULES, CLASS_NAMES, SEVERITY_ORDER, SKIP_DIRS, TEXT_EXTS,  # noqa: E402
                    TEXT_NAMES, redact, is_comment, COMMENT_OK_CLASSES)

MAX_BYTES = 2 * 1024 * 1024


def iter_files(root):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext in TEXT_EXTS or name in TEXT_NAMES or name.startswith("Dockerfile") \
                    or name.startswith("requirements"):
                if name.endswith((".min.js", ".lock", "-lock.json", ".map")):
                    continue
                yield os.path.join(dirpath, name)


def read_text(path):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def scan_text(relpath, text, rules):
    hits = []
    lines = text.splitlines()
    starts = []
    pos = 0
    for ln in lines:
        starts.append(pos)
        pos += len(ln) + 1
    norm = "\n".join(lines)
    for rule in rules:
        if not rule.applies_to(relpath):
            continue
        if rule.file_requires and not rule.file_requires.search(norm):
            continue
        if rule.file_excludes and rule.file_excludes.search(norm):
            continue
        seen = set()
        for m in rule.regex.finditer(norm):
            # map match start to a line number
            lo, hi = 0, len(starts) - 1
            off = m.start()
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if starts[mid] <= off:
                    lo = mid
                else:
                    hi = mid - 1
            lineno = lo + 1
            if lineno in seen:
                continue
            if rule.cls not in COMMENT_OK_CLASSES and lo < len(lines) and is_comment(lines[lo]):
                continue
            seen.add(lineno)
            hits.append({
                "rule": rule.rid,
                "class": rule.cls,
                "severity": rule.sev,
                "file": relpath.replace(os.sep, "/"),
                "line": lineno,
                "snippet": redact(lines[lo] if lo < len(lines) else ""),
                "hint": rule.hint,
            })
    return hits


def scan(root, rules):
    hits = []
    base = root if os.path.isdir(root) else os.path.dirname(root) or "."
    for path in iter_files(root):
        text = read_text(path)
        if text is None:
            continue
        rel = os.path.relpath(path, base)
        hits.extend(scan_text(rel, text, rules))
    hits.sort(key=lambda h: (SEVERITY_ORDER[h["severity"]], h["class"], h["file"], h["line"]))
    return hits


def render_md(hits, root):
    out = ["# Hidden-downgrade scan: candidates", "",
           "Root: `%s`. %d candidate(s). These are leads, not findings. "
           "Triage each against references/error-classes.md." % (root, len(hits)), ""]
    counts = {}
    for h in hits:
        counts[h["class"]] = counts.get(h["class"], 0) + 1
    if counts:
        out += ["| Class | Name | Candidates |", "|---|---|---|"]
        for c in sorted(counts):
            out.append("| %s | %s | %d |" % (c, CLASS_NAMES[c], counts[c]))
        out.append("")
        out += ["| Sev | Class | Location | Snippet | Hint |", "|---|---|---|---|---|"]
        for h in hits:
            snip = h["snippet"].replace("|", "\\|").replace("`", "'")
            out.append("| %s | %s | `%s:%d` | `%s` | %s |" % (
                h["severity"], h["class"], h["file"], h["line"], snip, h["hint"]))
    return "\n".join(out) + "\n"


def render_text(hits):
    return "".join("%s %s %s:%d  %s\n    -> %s\n" % (
        h["severity"], h["class"], h["file"], h["line"], h["snippet"], h["hint"]) for h in hits)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="repository or file to scan")
    ap.add_argument("--format", choices=["md", "json", "text"], default="text")
    ap.add_argument("--min-severity", choices=list(SEVERITY_ORDER), default="P3",
                    help="hide candidates below this severity")
    ap.add_argument("--classes", default="", help="comma-separated class IDs to keep, e.g. SA01,SA05")
    ap.add_argument("--fail-on", choices=list(SEVERITY_ORDER), default=None,
                    help="exit 1 if any candidate is at or above this severity (for CI)")
    args = ap.parse_args(argv)

    rules = RULES
    if args.classes:
        keep = {c.strip().upper() for c in args.classes.split(",") if c.strip()}
        rules = [r for r in rules if r.cls in keep]
    hits = scan(args.path, rules)
    limit = SEVERITY_ORDER[args.min_severity]
    hits = [h for h in hits if SEVERITY_ORDER[h["severity"]] <= limit]

    if args.format == "json":
        sys.stdout.write(json.dumps({"root": args.path, "count": len(hits), "candidates": hits}, indent=2) + "\n")
    elif args.format == "md":
        sys.stdout.write(render_md(hits, args.path))
    else:
        sys.stdout.write(render_text(hits))

    if args.fail_on is not None:
        bar = SEVERITY_ORDER[args.fail_on]
        if any(SEVERITY_ORDER[h["severity"]] <= bar for h in hits):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
