#!/usr/bin/env python3
"""Change scan: what did a diff remove, skip, lower, flip, or swap?

Usage:
  python diff_audit.py <repo> --base <ref> [--head <ref>|--worktree]
                       [--format md|json|text] [--fail-on P1]

Looks only at the lines a change touched, so it catches things a tree scan
cannot: removed assertions, newly skipped tests, deleted test files, limits
lowered by 10x or more, model IDs swapped, devices moved to CPU, guard flags
flipped off, plus every tree-scan rule applied to added lines.
Output is a candidate list. Verify each one. Never prints secret values.
Stdlib only, Python 3.8+. Requires git on PATH.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _rules import RULES, CLASS_NAMES, SEVERITY_ORDER, is_test_path, redact, is_comment, COMMENT_OK_CLASSES  # noqa: E402

ASSERT_RE = re.compile(
    r"\bassert\w*\b|\bexpect\s*\(|\.should\b|\brequire\.\w+\(|\bt\.(?:Error|Errorf|Fatal|Fatalf)\(|"
    r"\bXCTAssert\w*\(|\bassert(?:_eq|_ne)?!\(|\bself\.assert\w+\(|\bpytest\.raises\(")
NUM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")
LIMIT_KEY_RE = re.compile(
    r"(?i)limit|timeout|ttl|max|min|cap|budget|threads?|workers|batch|interval|window|retries|"
    r"quota|size|tokens|steps|epochs|resolution|width|height|context|ctx|rate|concurrency|layers")
MODEL_RE = re.compile(
    r"(?i)claude|gpt|gemini|llama|qwen|mistral|haiku|sonnet|opus|mini|flash|whisper|deepseek|grok|"
    r"\d+(?:\.\d+)?b\b")
QUOTED_RE = re.compile(r"([\"'])([^\"'\n]*)\1")
BOOL_RE = re.compile(r"(?i)(?<![\w])(true|false|on|off|yes|no|enabled|disabled|[01])(?![\w])")
GUARD_KEY_RE = re.compile(r"(?i)enforce|verify|strict|guard|cap|check|breaker|auth|validate|limit|safe")
DEVICE_RE = re.compile(r"(?i)[\"'](cuda|cuda:\d|mps|rocm|gpu|cpu)[\"']")


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    if p.returncode != 0:
        sys.stderr.write(p.stderr.decode("utf-8", "replace"))
        sys.exit(2)
    return p.stdout.decode("utf-8", "replace")


def parse_diff(text):
    """Yield file records: {path, deleted, hunks:[{removed:[(ln,txt)], added:[(ln,txt)]}]}"""
    files = []
    cur = None
    hunk = None
    old_ln = new_ln = 0
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            cur = {"path": None, "old": None, "deleted": False, "hunks": []}
            files.append(cur)
            hunk = None
            continue
        if cur is None:
            continue
        if raw.startswith("deleted file mode"):
            cur["deleted"] = True
        elif raw.startswith("--- "):
            cur["old"] = raw[4:].strip()
            if cur["old"].startswith("a/"):
                cur["old"] = cur["old"][2:]
        elif raw.startswith("+++ "):
            p = raw[4:].strip()
            cur["path"] = p[2:] if p.startswith("b/") else (cur["old"] if p == "/dev/null" else p)
        elif raw.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
            old_ln, new_ln = int(m.group(1)), int(m.group(2))
            hunk = {"removed": [], "added": []}
            cur["hunks"].append(hunk)
        elif hunk is not None:
            if raw.startswith("-"):
                hunk["removed"].append((old_ln, raw[1:]))
                old_ln += 1
            elif raw.startswith("+"):
                hunk["added"].append((new_ln, raw[1:]))
                new_ln += 1
            else:
                old_ln += 1
                new_ln += 1
    return files


def shape(line, pattern):
    return pattern.sub("#", line).strip()


def pair_changes(hunk, pattern):
    """Pair removed and added lines that are identical once `pattern` matches are masked."""
    added = {}
    for ln, txt in hunk["added"]:
        added.setdefault(shape(txt, pattern), []).append((ln, txt))
    for oln, otxt in hunk["removed"]:
        key = shape(otxt, pattern)
        if key and key in added and added[key]:
            nln, ntxt = added[key].pop(0)
            yield oln, otxt, nln, ntxt


def finding(rule, cls, sev, path, line, snippet, hint):
    return {"rule": rule, "class": cls, "severity": sev, "file": path, "line": line,
            "snippet": redact(snippet), "hint": hint}


def audit(files):
    out = []
    for f in files:
        path = f["path"] or f["old"] or "?"
        test = is_test_path(path)
        if f["deleted"] and test:
            out.append(finding("DIFF-test-file-deleted", "SA15", "P1", path, 0, "(file deleted)",
                               "Test file deleted. Confirm the behavior it covered is still tested."))
        for h in f["hunks"]:
            if test:
                rem = [x for x in h["removed"] if ASSERT_RE.search(x[1])]
                add = [x for x in h["added"] if ASSERT_RE.search(x[1])]
                if len(rem) > len(add):
                    ln = rem[0][0]
                    out.append(finding("DIFF-assertions-removed", "SA15", "P1", path, ln, rem[0][1],
                                       "%d assertion line(s) removed, %d added in this hunk. Confirm the check was not weakened." % (len(rem), len(add))))
            # numeric changes on the same line shape
            for oln, otxt, nln, ntxt in pair_changes(h, NUM_RE):
                o = [float(x) for x in NUM_RE.findall(otxt)]
                n = [float(x) for x in NUM_RE.findall(ntxt)]
                if len(o) != len(n):
                    continue
                for a, b in zip(o, n):
                    if a == b:
                        continue
                    limitish = bool(LIMIT_KEY_RE.search(ntxt))
                    big_drop = a > 0 and b >= 0 and (b == 0 or a / max(b, 1e-12) >= 10)
                    if test and (limitish or big_drop):
                        out.append(finding("DIFF-test-number-changed", "SA15", "P2", path, nln, ntxt,
                                           "Expected value in a test changed %g -> %g. Confirm it was re-derived, not edited to match new behavior." % (a, b)))
                    elif big_drop:
                        out.append(finding("DIFF-value-dropped-10x", "SA08", "P1", path, nln, ntxt,
                                           "Value dropped %g -> %g (10x or more). Check units and intent." % (a, b)))
                    elif limitish and b < a:
                        out.append(finding("DIFF-limit-lowered", "SA10", "P2", path, nln, ntxt,
                                           "Limit-like value lowered %g -> %g." % (a, b)))
                    break
            # model ID swaps
            for oln, otxt, nln, ntxt in pair_changes(h, QUOTED_RE):
                oq = [m.group(2) for m in QUOTED_RE.finditer(otxt)]
                nq = [m.group(2) for m in QUOTED_RE.finditer(ntxt)]
                for a, b in zip(oq, nq):
                    if a != b and (MODEL_RE.search(a) or MODEL_RE.search(b)):
                        out.append(finding("DIFF-model-changed", "SA06", "P1", path, nln, ntxt,
                                           "Model ID changed from '%s' to '%s'. Confirm intended, valid, and reflected in docs and billing." % (a[:40], b[:40])))
                        break
                for a, b in zip(oq, nq):
                    if a.lower().startswith(("cuda", "mps", "rocm", "gpu")) and b.lower() == "cpu":
                        out.append(finding("DIFF-device-to-cpu", "SA05", "P1", path, nln, ntxt,
                                           "Device moved from %s to cpu." % a))
                        break
            # guard flips
            for oln, otxt, nln, ntxt in pair_changes(h, BOOL_RE):
                if not GUARD_KEY_RE.search(ntxt):
                    continue
                ob = [x.lower() for x in BOOL_RE.findall(otxt)]
                nb = [x.lower() for x in BOOL_RE.findall(ntxt)]
                on = {"true", "on", "yes", "enabled", "1"}
                off = {"false", "off", "no", "disabled", "0"}
                if any(a in on and b in off for a, b in zip(ob, nb)):
                    out.append(finding("DIFF-guard-flipped-off", "SA09", "P1", path, nln, ntxt,
                                       "Guard-like setting flipped from on to off."))
            # tree rules on added lines only
            added_text = "\n".join(t for _, t in h["added"])
            if not added_text:
                continue
            for rule in RULES:
                if not rule.applies_to(path) or rule.window or rule.file_requires or rule.file_excludes:
                    continue
                for ln, txt in h["added"]:
                    if rule.cls not in COMMENT_OK_CLASSES and is_comment(txt):
                        continue
                    if rule.regex.search(txt):
                        out.append(finding(rule.rid, rule.cls, rule.sev, path, ln, txt,
                                           "Added in this change. " + rule.hint))
    # de-duplicate
    seen = set()
    uniq = []
    for x in out:
        k = (x["rule"], x["file"], x["line"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    uniq.sort(key=lambda h: (SEVERITY_ORDER[h["severity"]], h["class"], h["file"], h["line"]))
    return uniq


def summarize(files):
    tests = [f for f in files if is_test_path(f["path"] or f["old"] or "")]
    code = [f for f in files if not is_test_path(f["path"] or f["old"] or "")]
    return {"files_changed": len(files), "test_files_changed": len(tests),
            "code_files_changed": len(code),
            "tests_and_code_changed_together": bool(tests and code)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo")
    ap.add_argument("--base", required=True, help="base ref, e.g. origin/main or a commit SHA")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--worktree", action="store_true", help="compare base to the working tree instead of head")
    ap.add_argument("--format", choices=["md", "json", "text"], default="text")
    ap.add_argument("--fail-on", choices=list(SEVERITY_ORDER), default=None)
    args = ap.parse_args(argv)

    if args.worktree:
        diff = git(args.repo, "diff", "-U0", "--no-color", "--no-ext-diff", args.base)
    else:
        diff = git(args.repo, "diff", "-U0", "--no-color", "--no-ext-diff", "%s...%s" % (args.base, args.head))
    files = parse_diff(diff)
    hits = audit(files)
    summary = summarize(files)

    if args.format == "json":
        sys.stdout.write(json.dumps({"summary": summary, "count": len(hits), "candidates": hits}, indent=2) + "\n")
    elif args.format == "md":
        lines = ["# Change audit: candidates", "",
                 "%d file(s) changed (%d test, %d code). Tests and code changed together: %s. %d candidate(s)." % (
                     summary["files_changed"], summary["test_files_changed"], summary["code_files_changed"],
                     "yes, review test diffs separately" if summary["tests_and_code_changed_together"] else "no",
                     len(hits)), ""]
        if hits:
            lines += ["| Sev | Class | Location | Snippet | Hint |", "|---|---|---|---|---|"]
            for h in hits:
                lines.append("| %s | %s | `%s:%d` | `%s` | %s |" % (
                    h["severity"], h["class"], h["file"], h["line"],
                    h["snippet"].replace("|", "\\|").replace("`", "'"), h["hint"]))
        sys.stdout.write("\n".join(lines) + "\n")
    else:
        if summary["tests_and_code_changed_together"]:
            sys.stdout.write("NOTE tests and code changed in the same diff: review test hunks separately.\n")
        for h in hits:
            sys.stdout.write("%s %s %s:%d  %s\n    -> %s\n" % (
                h["severity"], h["class"], h["file"], h["line"], h["snippet"], h["hint"]))

    if args.fail_on is not None and any(SEVERITY_ORDER[h["severity"]] <= SEVERITY_ORDER[args.fail_on] for h in hits):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
