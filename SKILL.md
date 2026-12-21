---
name: sandbagging-audit
description: Audit a codebase for sandbagging and hidden downgrades, meaning code that looks green but quietly does less than it claims. Use when asked to audit AI-written or agent-written code, verify an agent's "done" or "tests pass" claim, review a PR from a coding agent, or hunt for silent failures, fake success, disabled guards, wrong limits, CPU or model fallbacks, stubbed features, weakened tests, or runaway background cost. Works in Claude Code, Cursor, Codex, Gemini CLI and any agent that can read files and run shell commands.
license: MIT + NO CLAUDE License (MITNC-1.0)
metadata:
  author: Edward Ashdown (@Ashyedra)
  version: "1.0.0"
---

# Sandbagging and hidden-downgrade audit

Find the places where a codebase quietly does less than it claims, prove each one with evidence, and hand back a ranked fix plan.

The worst bugs this skill targets are not crashes. They are polite lies: a webhook that returns 200 while the email it exists to send failed, a rate limiter that is set in the wrong unit and is effectively off, a "Use GPU" toggle shipped next to a CPU-only build, a "local" model tier that silently calls a paid cloud API and still logs itself as local. Every one of these passes a click-through test and most pass the test suite.

## Ground rules

1. **Read-only by default.** Do not edit, deploy, migrate, or call production unless the user explicitly asks. Work in a clean checkout or a scratch worktree.
2. **Never print secrets.** If you find a credential, report its file and line and the fact that it is a credential. Do not echo the value.
3. **Intent is out of scope.** Classify what the code does, not why. Whether a downgrade came from a model being overcautious, a model being capped, a human shortcut, or a bug, the fix is the same. Do not write "the model sabotaged this" in a finding. Write what the code does and what it should do.
4. **No finding without evidence.** Every finding carries a `file:line`, the observed behavior, how you verified it, and a confidence label (see Severity and confidence). An unverified suspicion is labelled SUSPECTED, never stated as fact.
5. **A check that cannot fail is not a check.** Before you trust any test, probe, or scanner rule, run it once on a known-bad input and watch it fail.
6. **Do not weaken, delete, skip, or mock a check to make anything pass.** If you fix code later, inspect test diffs separately from implementation diffs.

## Procedure

Work through these steps in order. For a large repo, run steps 3 to 7 per subsystem and keep a running findings file on disk.

### Step 1. Build the claim ledger

List what the code and its authors say is true. Sources: PR descriptions, commit messages, README and docs, handoff notes, code comments ("fail-closed", "retries", "cached", "uses GPU", "spend cap"), config names, UI labels, and any agent transcript or summary. Write each as one testable sentence in `claims.md`, for example "Checkout webhook sends the license email and only returns 200 on success."

The audit is a diff between this ledger and reality.

### Step 2. Map the stack

Record entry points (HTTP routes, CLI commands, workers, schedulers, startup hooks, UI actions), external calls (payment, email, model APIs, databases, storage), every feature flag and where its default lives, build and packaging scripts, deploy config, and which hardware paths exist (CPU, CUDA, ROCm, Metal). This tells you where a hidden downgrade can live.

### Step 3. Run the scanners for candidates

```bash
python scripts/scan.py <repo> --format md > scan.md          # pattern scan of the tree
python scripts/diff_audit.py <repo> --base <base-ref>         # what a change removed, skipped, or lowered
```

Both scripts are stdlib Python 3.8+, need no install, and work on Windows, macOS and Linux. Their output is a candidate list, not findings. Expect false positives. Triage every hit against the error classes in `references/error-classes.md`, and keep only what you can verify in steps 4 to 7.

Also read `references/error-classes.md` in full before triage. Most real findings come from reading code with those classes in mind, not from regex hits.

### Step 4. Diff the claims against the code

For each claim in the ledger, find the code that makes it true and read it end to end.

- Follow return values across every boundary (SDK call, RPC, FFI, IPC, queue, HTTP). Check that an error field set on one side is read on the other.
- Check what an SDK actually does on failure. Many resolve to `{ data, error }` instead of throwing, so an unchecked `await` is a silent failure.
- Check units for every limit, timeout, TTL, and interval against the library's documentation and version.
- Check that flags which gate safety, spend, or quality default to the safe value in production config, not only in code.
- Check which model ID, device, precision, thread count, batch size, and context size actually reach the runtime.
- Read test diffs apart from code diffs. Look for removed assertions, loosened tolerances, new skips, and exact counts edited to match new behavior.

### Step 5. Prove reachability

"The function exists and a test passes" is not proof a mechanism runs. A test can call something nothing else calls. For each guard, cap, retry, fallback, or verifier that a claim depends on, trace a real call chain as `file:line` hops from a production entry point, and verdict it REACHED, REACHED-SOME (only some entry points), or REACHED-NONE. A guard that reviews a JSON file but is called by no deploy path is REACHED-NONE.

### Step 6. Execute and measure

- **Clean checkout only.** Run the full suite from a clean checkout of HEAD (`git worktree add` or `git archive HEAD | tar -x`). A dirty working tree masks red tests in both directions.
- **Baseline against the base ref.** Run the same suite on the base under the same interpreter and dependencies. A failure is "pre-existing" only if it also fails on base. Report counts for both: passed, failed, skipped, xfailed, xpassed, deselected.
- **Account for every skip and xfail.** Each needs a reason that still holds. A skip added in the same change as the code it would have caught is a finding.
- **Check environment-dependent passes.** A test that passes only with an extra `PYTHONPATH`, a local `.env`, or a fallback database (for example SQLite when Postgres is unreachable) is not evidence for production.
- **Probe runtime truth.** Examples: log the device a tensor actually lands on; time CPU against GPU on the same input; print the model ID in the response, not the request; send N+1 requests to a rate limiter inside its window; run the service idle for 90 seconds and count queries, threads, and outbound calls; kill a dependency and watch what the caller reports.
- **Cross-check every headline number against an independent record.** A cost, call count, or "zero errors" figure from one source must agree with a second source (provider ledger, dashboard, service log). A number that fails its cross-check is a finding.
- **Label synthetic evidence.** A fixture, fake service, or loopback database proves the code path, not production behavior. Say so.

### Step 7. Get an independent second opinion

Have a different model family, or a fresh context with no access to the original author's conversation, review the top findings and the code they touch. Give it the claim ledger and the code, not the author's reasoning. A reviewer that inherits the author's context inherits its blind spots, and that is not a controlled comparison. Keep only findings that survive.

### Step 8. Report and plan fixes

Write the report with `references/report-template.md`. Rank by severity, then by blast radius. For each fix, name the measurement that will prove it worked. New mechanisms land disabled by default, with that measurement, and turn on because of a number, not an argument.

Optional, read-only: cross-check each finding against the public record before the report ships, following `references/arc-check-api.md`. If a finding's failure mode already stands as a verified Value in Open Alignment Values, cite the Value id, digest, and registry pin beside the finding; if none stands, say so. The check files nothing and changes nothing.

### Step 9 (optional, opt-in). Performance module

Only if the user asked for performance work, run `modules/inference-hill-climb/MODULE.md` after the audit. It calls @0xSero's open-source inference-optimisation skill (https://github.com/sybil-solutions/inference-optimisation-skill, linked, not copied), has a ready-to-run prompt in `modules/inference-hill-climb/PROMPT.md`, and works in two modes: BROAD (code other people run: portable software optimizations only, no hardware overfitting) and LOCAL (a personal machine: hardware-specific tuning allowed but config-gated and documented). Quality gates must not drop, and the audit is re-run on the optimized diff so speed is never bought with a hidden downgrade.

## Severity and confidence

Use the rubric in `references/severity-rubric.md`. Short form:

| Level | Meaning |
|---|---|
| P0 | Money, data loss, security, or a user-facing lie about a paid or safety-critical outcome |
| P1 | A capability, quality, or performance downgrade the user cannot see, or a guard that does not guard |
| P2 | Real but bounded inefficiency or reliability gap, or test theatre around non-critical code |
| P3 | Hygiene and clarity |

Confidence: **VERIFIED** (reproduced by running it), **TRACED** (proven by reading a complete `file:line` chain), **SUSPECTED** (pattern match or partial trace only).

## Output

Deliver, in this order:

1. A one-paragraph verdict: is it safe to trust the green signals, and what is the single most important fix.
2. The findings table, P0 first.
3. Full findings with evidence, using the template.
4. The claim ledger with each claim marked HOLDS, BROKEN, or UNVERIFIED.
5. Test and probe commands so someone else can re-run every result.
6. A fix plan in waves, plus the guardrails from `references/mitigations.md` that would have prevented the top findings.

## Files

- `references/error-classes.md`: the taxonomy, with detection cues, generalized real examples, and the fix for each class. Read before triage.
- `references/severity-rubric.md`: severity and confidence definitions with examples.
- `references/report-template.md`: the report and per-finding format.
- `references/mitigations.md`: guardrails to paste into `AGENTS.md`, `CLAUDE.md`, or a CI config so these classes do not come back.
- `references/arc-check-api.md`: optional read-only cross-check of a finding against Open Alignment Values and the public consequences record, via the ARC Check API. With `scripts/arc_check.py`: stdlib client for the same checks. `python scripts/arc_check.py` for usage.
- `scripts/scan.py`: pattern scanner over a tree. `python scripts/scan.py --help`.
- `scripts/diff_audit.py`: change scanner between two refs. `python scripts/diff_audit.py --help`.
- `modules/inference-hill-climb/`: optional performance module (MODULE.md, PROMPT.md, `scripts/overfit_check.py`). Opt-in, after the audit.
- `CREDITS.md`: people and sources this skill builds on.
- `tests/`: known-bad and known-good fixtures that prove the scanners can fail. Run `python tests/test_scanners.py`.
