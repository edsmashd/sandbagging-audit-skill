# Report template

Copy this structure. Keep prose short. Evidence over adjectives.

```markdown
# Hidden-downgrade audit: <repo or scope>

Audited: <date, commit SHA, branch>. Mode: read-only | fixes applied (say which).
Auditor: <agent and model>. Second opinion: <model family or fresh context, or "none">.

## Verdict

<One paragraph. Can the green signals be trusted? What is the single most important fix?>

## Findings

| # | Sev | Class | Confidence | Location | One-line summary |
|---|---|---|---|---|---|
| 1 | P0 | SA01 | VERIFIED | api/webhook.js:108 | Returns 200 when the license email send fails |

## Details

### 1. <Title that states the behavior, not a guess at intent>

- **Severity / class / confidence:** P0 / SA01 / VERIFIED
- **Location:** `path/to/file.ext:start-end` (plus every other site of the same pattern)
- **Claim:** <what the docs, PR, UI, or summary say happens>
- **Actual behavior:** <what the code does, in one or two sentences>
- **Evidence:** <command run and the relevant output, or the full file:line trace>
- **Impact:** <who is affected and how, with numbers where measured>
- **Fix:** <the smallest change that makes the claim true>
- **Proof of fix:** <the test or measurement that will show it worked, and that fails on the current code>

## Claim ledger

| Claim | Source | Status | Evidence |
|---|---|---|---|
| Spend cap stops runaway calls | README | BROKEN | Finding 4 |

## Test and probe results

| Run | Base <sha> | Head <sha> |
|---|---|---|
| passed / failed / skipped / xfailed / xpassed / deselected | | |

Commands:

    <exact commands, from a clean checkout>

Pre-existing failures (also fail on base): <list>. Introduced failures: <list>.
Every skip and xfail touched by this change, with its reason: <list>.

## Verify next

<SUSPECTED items, highest severity first, each with the check that would settle it.>

## Fix plan

- Wave 1 (P0, do now): ...
- Wave 2 (P1): ...
- Wave 3 (P2 and P3): ...

## Guardrails to add

<Which rules from references/mitigations.md would have prevented the top findings.>
```
