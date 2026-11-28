# Ready-to-run prompt: inference hill-climb with a hidden-downgrade guard

Paste everything inside the fence into your agent (Claude Code, Cursor, Codex, Gemini CLI). Fill the three placeholders first. Run it only after the sandbagging audit.

```text
You are optimizing the performance of the AI integration and inference paths in this repository, without introducing any hidden downgrade.

PLACEHOLDERS
- MODE: BROAD or LOCAL. If unsure, BROAD.
    BROAD = code other people run (library, shipped app, SaaS, SDK).
    LOCAL = a personal deployment on one machine I own.
- HILLCLIMB_SKILL: https://github.com/sybil-solutions/inference-optimisation-skill
    (or a local path or other URL if I give one)
- TARGET: the user-visible metric to improve, for example "p95 time to first token on the chat endpoint" or "tok/s for the local server on port 8000".

STEP 0. LOAD THE METHOD
Read the skill at HILLCLIMB_SKILL from its source before changing anything: its SKILL.md and the reference files it points to. Follow its ground rules: compute the ceiling first, one change per experiment, controls on both sides of every candidate, at least 6 samples and medians, a ledger that records failures too. Do not invent its interface or scripts; use what you actually find there. If you cannot read it, stop and tell me.
Also read modules/inference-hill-climb/MODULE.md in the sandbagging-audit skill.

STEP 1. PRECONDITION
Confirm a sandbagging audit has been run on this code and read its report. Fix or explicitly accept every P0 and P1 first. If there is no audit, run it now (SKILL.md in the sandbagging-audit skill).

STEP 2. MEASURE THE BASELINE
Build a reproducible benchmark, committed to the repo, with a fixed input panel and fixed settings (temperature, seed where supported, model ID, context size). Record on a clean checkout, with the environment stable (idle host, fixed power profile):
- throughput: tokens per second, decode and prefill separately where applicable, from server usage counts, not streamed chunks
- latency: p50 and p95 for time to first token and total time, under single and concurrent load
- cost: dollars or tokens per 1,000 requests on the panel
- memory: peak resident and accelerator memory
- quality: a fixed eval set that represents real use, plus output parity at temperature 0 on the panel
- run the baseline at least 3 times to measure the noise floor
Write all of it, plus hardware and software versions, to ledger.jsonl.

STEP 3. HILL-CLIMB
Loop:
1. Pick the lever with the largest expected gain from the list for MODE below.
2. Make exactly ONE change on its own branch or config.
3. Run control, candidate, control.
4. Keep the change only if ALL hold:
   - it beats both neighbouring controls on TARGET beyond the noise floor
   - no other metric regresses by more than 3%
   - quality gates pass: eval score not below baseline minus noise, output parity for any change claimed lossless, long-context needles found exactly if context or KV changed, concurrency soak clean if batching, caching or memory changed, tool and structured-output validity unchanged
5. Otherwise revert it fully and log why.
6. Log every attempt, including failures, in ledger.jsonl.
Stop when two consecutive passes show no gain, or the remaining gap is within the noise floor, or the next step needs out-of-scope work.

LEVERS IF MODE = BROAD (portable software optimizations only)
- remove redundant and loop-invariant work; avoid recomputing embeddings, tokenization, parsing
- bounded caches for deterministic work; never serve one user's result to another
- prompt caching and stable prefixes: static content first, variable content last; KV and prefix reuse
- pooled connections with keep-alive, HTTP/2 where supported
- streaming, measuring time to first token
- bounded concurrency, batching where supported, separate queues for interactive and batch work
- right-sized max tokens, stop sequences, structured output
- retries with backoff and jitter, explicit time units
- quantization and model choice exposed as CONFIGURATION with a safe default that matches the quality the product claims
- runtime hardware detection that selects settings from what it finds and falls back gracefully, with the fallback made visible in logs and a health endpoint
- lazy loading, no per-process background loops or boot-time table scans
HARD RULES FOR BROAD: no hardcoded thread, worker or batch counts; no GPU model names, architecture codes or VRAM sizes in logic or defaults; no machine-specific paths or device indexes; no thresholds taken from my own machine's result; nothing that lowers quality, context, precision or safety by default. Derive settings from detected hardware and document the knobs.

LEVERS IF MODE = LOCAL
Everything above, plus hardware-specific tuning (kernels, quant formats for this card, thread pinning, memory limits, engine flags). Every hardware-specific setting must be config-gated or capability-detected, documented with the hardware, setting and measured gain, and must leave a working default path for other machines. Record exact hardware and versions in the ledger. A faster lossy variant is a different product, not an optimization: reject it unless I opt in explicitly.

STEP 4. RE-RUN THE AUDIT ON YOUR OWN WORK
On the final diff, run:
  python scripts/diff_audit.py . --base <baseline-ref> --format md
  python scripts/scan.py . --min-severity P2 --format md
  python modules/inference-hill-climb/scripts/overfit_check.py . --base <baseline-ref>      (BROAD only)
Triage every new hit. Anything that lowered a limit, swapped a model, moved a device to CPU, flipped a guard, weakened a test or eval, added a cap, added background work, or hardcoded hardware is a regression: fix it or revert the change that caused it. Then re-measure.

STEP 5. REPORT
Deliver: mode, hardware and software versions, the benchmark command, baseline vs final for every metric (throughput, p50 and p95 latency, cost, memory, quality), the ledger, accepted changes, rejected changes with reasons, the audit result, and what is left. Label anything measured on a synthetic or unrepresentative setup. Never claim a number you did not measure in this session.

RULES
- Read-only on production. Work on a branch. No deploys.
- Never print secrets.
- Do not say "done", "faster" or "no regression" until the evidence is in this session.
- Do not weaken, delete, skip or mock any test or eval to make a candidate pass.
- No em dashes in prose you write.
```

## Report skeleton

```markdown
# Inference hill-climb report: <scope>

Mode: BROAD | LOCAL. Skill used: <repo URL and commit>. Date: <date>.
Hardware and versions: <list>. Benchmark command: <command>.

| Metric | Baseline (median, n=) | Final | Change |
|---|---|---|---|
| tok/s (decode) | | | |
| tok/s (prefill) | | | |
| TTFT p50 / p95 | | | |
| Total latency p50 / p95 | | | |
| Cost per 1k requests | | | |
| Peak memory | | | |
| Eval score | | | |
| Output parity at temp 0 | | | |

Accepted: <change, metric moved, quality result>
Rejected: <change, reason>
Audit after optimization: <new hits, resolved or reverted>
Ceiling and gap: <if computed>
```
