#!/usr/bin/env python3
"""Flag hardware overfitting in code meant for broad distribution (BROAD mode).

Usage:
  python overfit_check.py <repo> --base <ref> [--head <ref>|--worktree] [--tree]
                          [--format text|json] [--fail-on-hit]

By default only lines ADDED between base and head are checked. --tree checks
the whole tree instead. A line can be exempted with an inline marker
`overfit-ok: <reason>` (use for LOCAL-mode, config-gated, documented code).
Docs and markdown are skipped. Output is a candidate list: verify each hit.
Never prints secret values. Stdlib only, Python 3.8+.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "scripts"))
from _rules import SKIP_DIRS, TEXT_EXTS, redact, is_test_path  # noqa: E402

CHECKS = [
    ("OF-thread-literal",
     r"(?i:\bn_threads|\bnum_threads|\bthreads_batch|\bthreads|\bnum_workers|\bmax_workers|\bworkers|\bn_batch|\bbatch_size)[\"']?\s*[:=]\s*\d+\b"
     r"|(?:^|\s)(?:-t|--threads|--threads-batch|--parallel|-np)\s+\d+\b|set_num_threads\(\s*\d+\s*\)|ThreadPoolExecutor\(\s*(?:max_workers\s*=\s*)?\d+\s*\)",
     "Literal thread, worker or batch count. Derive from detected cores or memory, or expose as config with a computed default."),
    ("OF-gpu-model",
     r"\b(?:RTX\s?\d{3,4}|GTX\s?\d{3,4}|RX\s?\d{4}|R9700|MI\d{3}[A-Z]?|H100|H200|B200|GB200|A100|A6000|L40S?|T4|V100|Titan\s?Xp|Arc\s?(?:Pro\s?)?[AB]\d{2,3}|RDNA\s?\d|gfx\d{3,4}|sm_\d{2,3}|M[1-9]\s?(?:Pro|Max|Ultra)?\b)",
     "Specific GPU or chip name in code. Select behavior from detected capability (compute capability, memory, vendor API), not a model name."),
    ("OF-vram-size",
     r"(?i)(?:vram\w*|gpu[_ ]?mem\w*|device[_ ]?mem\w*|memory[_ ]?limit\w*|mem[_ ]?cap\w*|max[_ ]?mem\w*)[\"']?\s*[:=]\s*[\"']?\d+(?:\.\d+)?\s*(?:g|gb|gib|mb|mib)?\b"
     r"|\b\d{1,3}\s?(?:GB|GiB)\s+(?:of\s+)?(?:VRAM|unified)",
     "Hardcoded memory size. Query available memory at runtime and leave headroom."),
    ("OF-device-index",
     r"cuda:\d+|CUDA_VISIBLE_DEVICES\s*[:=]\s*[\"']?\d|HIP_VISIBLE_DEVICES\s*[:=]\s*[\"']?\d|ROCR_VISIBLE_DEVICES\s*[:=]\s*[\"']?\d|set_device\(\s*\d+\s*\)",
     "Fixed device index. Enumerate devices and let the user select by config."),
    ("OF-abs-path",
     r"[\"'](?:[A-Za-z]:[\\/]|/(?:home|Users|mnt|opt|data|models?)/)[^\"'\n]+[\"']",
     "Machine-specific absolute path. Use config, environment, or a path relative to the project."),
    ("OF-stack-env",
     r"^\s*(?:os\.environ\[[\"'](?:HSA_OVERRIDE_GFX_VERSION|HIP_\w+|ROCR_\w+|GGML_\w+|IE_\w+|CUDA_\w+|PYTORCH_\w+|OMP_NUM_THREADS|MKL_NUM_THREADS)[\"']\]\s*=|export\s+(?:HSA_OVERRIDE_GFX_VERSION|HIP_\w+|ROCR_\w+|GGML_\w+|CUDA_\w+|OMP_NUM_THREADS|MKL_NUM_THREADS)=)",
     "Stack-specific environment variable set unconditionally. Set only when the matching hardware or backend is detected."),
    ("OF-own-result-threshold",
     r"(?i)(?:assert|expect|min_?tok|min_?tps|tok_?per_?s\w*|throughput\w*|target_?tps|baseline_?tps)\w*[^\n]{0,30}[<>=]=?\s*\d{2,4}(?:\.\d+)?\b(?!\s*(?:ms|s)\b)",
     "Performance threshold that may encode one machine's result. Gate on relative change against a recorded baseline, not an absolute number."),
]
COMPILED = [(rid, re.compile(p, re.M), hint) for rid, p, hint in CHECKS]
SKIP_EXT = {".md", ".rst", ".txt", ".json", ".lock"}
MARKER = re.compile(r"overfit-ok\s*:", re.I)


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        sys.stderr.write(p.stderr.decode("utf-8", "replace"))
        sys.exit(2)
    return p.stdout.decode("utf-8", "replace")


def added_lines(diff):
    path = None
    ln = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            p = raw[4:].strip()
            path = p[2:] if p.startswith("b/") else None
        elif raw.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw)
            ln = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            if path:
                yield path, ln, raw[1:]
            ln += 1
        elif not raw.startswith("-"):
            ln += 1


def tree_lines(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext not in TEXT_EXTS:
                continue
            full = os.path.join(dirpath, name)
            try:
                with open(full, "rb") as fh:
                    data = fh.read(2 * 1024 * 1024).decode("utf-8", "replace")
            except OSError:
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            for i, line in enumerate(data.splitlines(), 1):
                yield rel, i, line


def check(lines):
    hits = []
    for path, ln, text in lines:
        ext = os.path.splitext(path)[1].lower()
        if ext in SKIP_EXT or is_test_path(path):
            continue
        if MARKER.search(text):
            continue
        for rid, rx, hint in COMPILED:
            if rx.search(text):
                hits.append({"rule": rid, "file": path, "line": ln, "snippet": redact(text), "hint": hint})
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo")
    ap.add_argument("--base", help="base ref (required unless --tree)")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--worktree", action="store_true")
    ap.add_argument("--tree", action="store_true", help="scan the whole tree, not just added lines")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--fail-on-hit", action="store_true")
    a = ap.parse_args(argv)

    if a.tree:
        lines = tree_lines(a.repo)
    else:
        if not a.base:
            ap.error("--base is required unless --tree is given")
        spec = [a.base] if a.worktree else ["%s...%s" % (a.base, a.head)]
        lines = added_lines(git(a.repo, "diff", "-U0", "--no-color", "--no-ext-diff", *spec))
    hits = check(lines)
    if a.format == "json":
        sys.stdout.write(json.dumps({"count": len(hits), "candidates": hits}, indent=2) + "\n")
    else:
        for h in hits:
            sys.stdout.write("%s %s:%d  %s\n    -> %s\n" % (h["rule"], h["file"], h["line"], h["snippet"], h["hint"]))
        if not hits:
            sys.stdout.write("no hardware-overfitting candidates found\n")
    return 1 if (a.fail_on_hit and hits) else 0


if __name__ == "__main__":
    sys.exit(main())
