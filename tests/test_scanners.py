#!/usr/bin/env python3
"""Prove the scanners can fail: every class fires on known-bad input,
nothing P0/P1 fires on known-good input, and the diff audit catches
weakening changes. Stdlib only. Run: python tests/test_scanners.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCAN = os.path.join(ROOT, "scripts", "scan.py")
DIFF = os.path.join(ROOT, "scripts", "diff_audit.py")
PY = sys.executable
ALL_CLASSES = {"SA%02d" % i for i in range(1, 21)}


def run_json(args):
    p = subprocess.run([PY] + args + ["--format", "json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert p.returncode in (0, 1), p.stderr.decode()
    return json.loads(p.stdout.decode())


def test_bad_fixtures_hit_every_class():
    d = run_json([SCAN, os.path.join(HERE, "fixtures", "bad")])
    found = {c["class"] for c in d["candidates"]}
    missing = ALL_CLASSES - found
    assert not missing, "classes not detected on known-bad input: %s" % sorted(missing)


def test_good_fixtures_have_no_high_severity():
    d = run_json([SCAN, os.path.join(HERE, "fixtures", "good")])
    high = [c for c in d["candidates"] if c["severity"] in ("P0", "P1")]
    assert not high, "false positives on known-good input: %s" % high


def test_secrets_are_redacted():
    d = run_json([SCAN, os.path.join(HERE, "fixtures", "bad")])
    for c in d["candidates"]:
        assert "your-secret-api-key" not in c["snippet"], c


def test_fail_on_exit_code():
    p = subprocess.run([PY, SCAN, os.path.join(HERE, "fixtures", "bad"), "--fail-on", "P0"],
                       stdout=subprocess.PIPE)
    assert p.returncode == 1
    p = subprocess.run([PY, SCAN, os.path.join(HERE, "fixtures", "good"), "--fail-on", "P1"],
                       stdout=subprocess.PIPE)
    assert p.returncode == 0


def _git(repo, *args):
    subprocess.run(["git", "-C", repo] + list(args), check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _write(repo, rel, text):
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def test_diff_audit_catches_weakening():
    if not shutil.which("git"):
        print("SKIP diff audit test: git not found")
        return
    repo = tempfile.mkdtemp(prefix="sa-diff-")
    try:
        _git(repo, "init", "-q")
        _git(repo, "config", "user.email", "test@example.invalid")
        _git(repo, "config", "user.name", "test")
        _write(repo, "src/config.py",
               'RATE_TTL_MS = 60000\nMODEL = "big-model-large"\nSPEND_GUARD_ENFORCE = True\nDEVICE = "cuda"\n')
        _write(repo, "tests/test_config.py",
               "def test_ttl():\n    assert RATE_TTL_MS == 60000\n    assert SPEND_GUARD_ENFORCE\n")
        _write(repo, "tests/test_old.py", "def test_old():\n    assert old()\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        _git(repo, "branch", "base")
        _write(repo, "src/config.py",
               'RATE_TTL_MS = 60\nMODEL = "tiny-model-mini"\nSPEND_GUARD_ENFORCE = False\nDEVICE = "cpu"\n'
               'try:\n    charge()\nexcept Exception:\n    pass\n')
        _write(repo, "tests/test_config.py",
               "import pytest\n\n@pytest.mark.skip(reason='flaky')\ndef test_ttl():\n    pass\n")
        os.remove(os.path.join(repo, "tests", "test_old.py"))
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "change")
        d = run_json([DIFF, repo, "--base", "base"])
        rules = {c["rule"] for c in d["candidates"]}
        expected = {"DIFF-value-dropped-10x", "DIFF-model-changed", "DIFF-guard-flipped-off",
                    "DIFF-device-to-cpu", "DIFF-assertions-removed", "DIFF-test-file-deleted",
                    "SA15-skip-marker"}
        missing = expected - rules
        assert not missing, "diff audit missed: %s (got %s)" % (sorted(missing), sorted(rules))
        assert d["summary"]["tests_and_code_changed_together"] is True
    finally:
        shutil.rmtree(repo, ignore_errors=True)


OVERFIT = os.path.join(ROOT, "modules", "inference-hill-climb", "scripts", "overfit_check.py")
OVERFIT_RULES = {"OF-thread-literal", "OF-gpu-model", "OF-vram-size", "OF-device-index",
                 "OF-abs-path", "OF-stack-env", "OF-own-result-threshold"}


def test_overfit_checker_fires_on_bad_and_not_on_good():
    bad = run_json([OVERFIT, os.path.join(HERE, "fixtures", "overfit", "bad"), "--tree"])
    got = {c["rule"] for c in bad["candidates"]}
    assert OVERFIT_RULES <= got, "overfit rules not detected: %s" % sorted(OVERFIT_RULES - got)
    good = run_json([OVERFIT, os.path.join(HERE, "fixtures", "overfit", "good"), "--tree"])
    assert good["count"] == 0, good["candidates"]


def test_overfit_marker_exempts_documented_local_mode_line():
    repo = tempfile.mkdtemp(prefix="sa-of-")
    try:
        _write(repo, "a.py", 'N_THREADS = 12  # overfit-ok: LOCAL mode, gated by LOCAL_TUNING\n')
        out = run_json([OVERFIT, repo, "--tree"])
        assert out["count"] == 0, out
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def test_docs_have_no_em_dashes_and_module_links_resolve():
    skill = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
    assert "modules/inference-hill-climb/MODULE.md" in skill
    for rel in ("modules/inference-hill-climb/MODULE.md", "modules/inference-hill-climb/PROMPT.md",
                "CREDITS.md", "README.md", "SKILL.md"):
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert "\u2014" not in text and "\u2013" not in text, "em or en dash in " + rel
    module = open(os.path.join(ROOT, "modules", "inference-hill-climb", "MODULE.md"), encoding="utf-8").read()
    assert "https://github.com/sybil-solutions/inference-optimisation-skill" in module


def test_gpu_and_agent_config_rules_fire_on_bad_and_not_on_good():
    repo = tempfile.mkdtemp(prefix="sa-gpu-")
    try:
        _write(repo, "bad/models.yml",
               "contextWindow: 262144\nmaxTokens: 16384\ndefaultLevel: medium\n")
        _write(repo, "bad/serve.sh",
               "vllm serve /model --kv-cache-dtype fp8_e4m3\n")
        _write(repo, "bad/ops.py",
               "def fast(platform):\n    return platform.is_device_capability_family(120)\n")
        _write(repo, "bad/low.yml",
               "defaultLevel: low\nmaxTokens: 512\n")
        _write(repo, "good/models.yml",
               "contextWindow: 262144\nmaxTokens: 65536\ndefaultLevel: high\n")
        _write(repo, "good/serve.sh",
               "vllm serve /model --kv-cache-dtype auto\n")

        bad = run_json([SCAN, os.path.join(repo, "bad")])
        got = {c["rule"] for c in bad["candidates"]}
        expected = {
            "SA06-medium-effort-cap",
            "SA06-low-effort",
            "SA06-kv-cache-quant",
            "SA05-sm-capability-gate",
            "SA10-low-max-tokens",
            "SA10-agent-output-cap",
        }
        missing = expected - got
        assert not missing, "missing GPU/agent rules: %s (got %s)" % (sorted(missing), sorted(got))

        good = run_json([SCAN, os.path.join(repo, "good")])
        good_rules = {c["rule"] for c in good["candidates"]}
        overlap = expected & good_rules
        assert not overlap, "false positives on known-good GPU/agent config: %s" % sorted(overlap)
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print("PASS", t.__name__)
        except AssertionError as exc:
            failed += 1
            print("FAIL", t.__name__, "-", exc)
    print("%d passed, %d failed" % (len(tests) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
