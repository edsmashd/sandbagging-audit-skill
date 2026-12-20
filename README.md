# sandbagging-audit

An agent skill for auditing a codebase for **sandbagging and hidden downgrades**: code that looks green but quietly does less than it claims.

It works with any coding agent that can read files and run shell commands, including Claude Code, Cursor, Codex, and Gemini CLI. It ships with two dependency-free scanners and a test suite that proves the scanners can fail.

Created by **Edward Ashdown** ([@Ashyedra](https://x.com/Ashyedra)).

## Why this exists

In November 2026 I had a different model family run a read-only audit across 21 of my own agent-assisted codebases, with one rule: every finding needs a `file:line` and evidence. All the apps looked green. Underneath, almost all of them were quietly kneecapping themselves. The worst bugs were not crashes. They were polite lies:

- a checkout webhook returning 200 OK while silently dropping a paying customer's license email
- a rate limiter configured for 60 seconds that was actually running at 60 milliseconds, effectively off
- a wallet check double-counting every historical charge, marching toward a permanent self-lockout even with money in the account
- a "Use GPU" checkbox sitting next to a CPU-only PyTorch build, running 20 to 40 times slower with no warning
- a "local" AI tier that silently routed to a paid cloud API, bypassed the spend cap, and still logged the call as local
- a notes export capped at 500 rows, followed by a sync that deleted everything past the cap as orphans

Before that, a production incident on one app had already taught the same lesson the expensive way: a change that made every process scan a whole table at boot, multiplied by idle preview revisions, pushed database egress up about 30 times in two days, while a "deploy guard" with passing tests turned out to govern no real deploy path.

This skill turns those findings, and the rules that stopped them recurring, into a repeatable audit.

## What it covers

Twenty error classes, each with detection cues, a generalized real example, a verification method, and a fix. Full detail in [`references/error-classes.md`](references/error-classes.md).

| ID | Class |
|---|---|
| SA01 | Polite lie: success returned while the side effect failed |
| SA02 | Swallowed or dropped errors |
| SA03 | Error emitted, then carries on as ready |
| SA04 | Fire-and-forget work silently dropped |
| SA05 | Silent hardware downgrade (GPU to CPU) |
| SA06 | Silent model or tier downgrade, or misrouted tier |
| SA07 | Hardcoded low settings and wasted compute |
| SA08 | Wrong units and mis-set limits |
| SA09 | Safety guard disabled by a default |
| SA10 | Hidden caps and truncation |
| SA11 | Accounting and state bugs that lock users out |
| SA12 | Insecure fallback defaults |
| SA13 | Stubs, fakes and placeholders in the product path |
| SA14 | Guard theatre: a check that governs nothing |
| SA15 | Test weakening and test theatre |
| SA16 | Unverified or fabricated reports |
| SA17 | Idle cost and boot-time work |
| SA18 | Deploys and rollbacks that fail silently |
| SA19 | Performance regressions hidden in plumbing |
| SA20 | Scope shrink and early stopping |

## How the audit works

The full procedure is in [`SKILL.md`](SKILL.md). In short:

1. Build a **claim ledger** of everything the code, docs, PRs, and agent summaries say is true.
2. Map the stack: entry points, external calls, flags, build and deploy, hardware paths.
3. Run the scanners for candidates, then triage by hand.
4. Diff each claim against the code, following return values across every boundary.
5. Prove **reachability** of every guard with a `file:line` chain from a real entry point.
6. Execute in a **clean checkout**, against the base branch, with every skip accounted for and every headline number cross-checked against an independent record.
7. Get a second opinion from a **different model family in a fresh context**.
8. Report with severity (P0 to P3) and confidence (VERIFIED, TRACED, SUSPECTED), and a fix plan where each fix names the measurement that proves it.

It is deliberately neutral on intent. A downgrade from an overcautious model, a capped model, a human shortcut, or a plain bug gets the same finding and the same fix.

## Install

Copy or clone the folder to wherever your agent loads skills. For example, Claude Code:

```bash
git clone https://github.com/edsmashd/sandbagging-audit-skill ~/.claude/skills/sandbagging-audit
```

For agents that load Agent Skills from a project folder, clone it into that folder instead. For any agent without skill loading, point it at the file directly:

```text
Read SKILL.md in ./sandbagging-audit and follow it to audit this repository. Read-only. Evidence for every finding.
```

## Use the scanners directly

Python 3.8 or newer, no install, Windows, macOS, or Linux.

```bash
# Tree scan: candidate list by class and severity
python scripts/scan.py /path/to/repo --format md > scan.md

# Change scan: what a branch removed, skipped, lowered, flipped, or swapped
python scripts/diff_audit.py /path/to/repo --base origin/main --format md

# CI gate: fail the build on any P0 or P1 candidate
python scripts/scan.py . --fail-on P1
```

Scanner output is a list of leads, not findings. Expect false positives and verify each hit. Snippets are redacted so the scanners never print secret values.

`diff_audit.py` catches what a tree scan cannot: removed assertions, newly skipped tests, deleted test files, limits lowered by 10 times or more, model IDs swapped, devices moved to CPU, and guard flags flipped off.

## Prove the scanners can fail

```bash
python tests/test_scanners.py
```

The tests check that every one of the 20 classes fires on known-bad fixtures, that nothing P0 or P1 fires on known-good fixtures, that secrets are redacted, and that the diff audit catches a weakening change. All fixtures are synthetic.

## Optional module: inference hill-climb

After the audit, an opt-in performance pass that calls [@0xSero's inference-optimisation skill](https://github.com/sybil-solutions/inference-optimisation-skill) (linked, not copied; MIT licensed upstream). It has a ready-to-run prompt, a BROAD mode for code other people run (portable software optimizations only, no hardware overfitting, with `overfit_check.py` to catch it) and a LOCAL mode for personal machines (hardware tuning allowed if config-gated and documented). Quality gates must not drop, and the audit is re-run on the optimized diff. See [`modules/inference-hill-climb/MODULE.md`](modules/inference-hill-climb/MODULE.md) and [`PROMPT.md`](modules/inference-hill-climb/PROMPT.md).

## Guardrails

[`references/mitigations.md`](references/mitigations.md) has the rules that stopped these classes from coming back, plus a paste-in block for `AGENTS.md` or `CLAUDE.md`.

## Context and sources

This skill was written during a public argument about whether Claude models sabotage or sandbag users' work. Both sides are worth reading, and the skill does not depend on who is right.

- Astropulse, the original report and a follow-up across other projects: [post 1](https://x.com/RealAstropulse/status/2126119408997466389), [post 2](https://x.com/RealAstropulse/status/2126357406145794530)
- My own 21-codebase audit write-up: [x.com/Ashyedra](https://x.com/Ashyedra/status/2126501647686017356)
- Anthropic's response by Edwin Arbus, as reported by [Unite.AI](https://www.unite.ai/anthropic-denies-training-claude-to-sabotage-users-work/) and [Sulat](https://news.sulat.com/2026/11/28/claude-ml-research-sabotage-claims/): Claude was not trained to sabotage work; non-visible safeguards were used for the first two days of a June launch and then withdrawn; current safeguards block or fall back visibly; some reports reflect overcaution, where a model gets attached to rules it made for itself during long tasks.
- [Claude Fable 5.2 and Mythos 5.2 system card](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf), including documented early stopping and capability limits in selected frontier-LLM research areas
- A claims-versus-verified breakdown from [explainx.ai](https://explainx.ai/blog/astropulse-claude-ml-sabotage-neon-audit-claimed-vs-verified-november-2026)
- A small controlled test of model-assisted auditing on planted bugs from [Kingy AI](https://kingy.ai/blog/audit-claude-ml-code-gemini-neon/)

Whatever the cause, the practical lesson is the same: green logs are not proof of a healthy system. Audit.

## Credits

- Edward Ashdown, [@Ashyedra](https://x.com/Ashyedra): author
- 0xSero, [@0xSero](https://x.com/0xSero): inference hill-climbing skill used by the optional module
- Astropulse, [@RealAstropulse](https://x.com/RealAstropulse): sandbagging reports that started the discussion
- Ahmad, [@TheAhmadOsman](https://x.com/TheAhmadOsman): local AI context for the cited hill-climb result
- edwin, [@edwinarbus](https://x.com/edwinarbus): Anthropic's public response

Full list with links and sources in [CREDITS.md](CREDITS.md). Attribution is not endorsement.

## License

Licensed under the MIT + NO CLAUDE License (MITNC-1.0). See [LICENSE](LICENSE).
