# Optional module: inference hill-climb

An opt-in step to run **after** the sandbagging audit. It improves the speed, latency, cost, and memory of AI integrations and inference paths, and it uses the audit as a safety net so that no optimization ships a hidden downgrade.

Do not run this module unless the user asked for performance work. The audit stands alone.

## Why it is paired with the audit

Speed is the easiest thing to fake. A change that makes a number go up by quietly lowering quality, truncating context, shrinking a model, dropping a safety check, or caching a wrong answer is a hidden downgrade with a benchmark attached. This module treats every optimization as a suspect until the quality gates and the audit clear it. A public example of the right attitude: a reported local-inference run tried a smaller 3-bit quant that was faster, threw it away, and kept the 4-bit one, because "speed by lobotomy is a smokescreen" (Edward Ashdown, [post](https://x.com/Ashyedra/status/2126324602943279399)).

## The external skill this module calls

The hill-climbing method comes from **@0xSero's inference-optimisation skill**:

- Repo: https://github.com/sybil-solutions/inference-optimisation-skill (MIT licensed, `main`)
- Skill file: `skills/inference-optimisation/SKILL.md`, with `references/` and a small standard-library harness in `scripts/` (`bench.py`, `ceiling.py`, `queue.sh`, `mem.sh`)
- Task prompt for agents that do not load skills: `PROMPT.md` at the repo root
- Announcement: https://x.com/0xSero/status/2124238286457917649

This repository does not copy that skill. It links to it, and tells the agent to read it from its source so you always get the current version. Its own install notes, from its README:

```bash
# Claude Code, user level
git clone https://github.com/sybil-solutions/inference-optimisation-skill
mkdir -p ~/.claude/skills
cp -r inference-optimisation-skill/skills/inference-optimisation ~/.claude/skills/

# Any other agent: point it at skills/inference-optimisation/SKILL.md,
# or paste PROMPT.md from that repo as the task prompt.
```

**Scope note.** That skill targets hill-climbing a local model *server* (decode and prefill speed, speculative decoding, KV cache, startup, time to first token) on any hardware. For code that calls hosted model APIs, or for general application plumbing, use the software-level levers in this module and borrow the skill's discipline (ceilings, one change at a time, interleaved controls, a ledger, stability gates). Its `bench.py` benchmarks any OpenAI-compatible server, which covers many integrations.

**If you cannot reach the repo**, set `HILLCLIMB_SKILL=<path or URL>` in the prompt below and the agent will read from there. Do not invent its interface from memory.

## Step 0: choose the mode

Decide this first and write it at the top of the ledger. When unsure, choose BROAD.

| Mode | Use when | Rule |
|---|---|---|
| **BROAD** | The code is a library, a shipped app, a SaaS, an SDK, or anything other people run on hardware you do not control | Portable software optimizations only. Never tune to the auditor's own machine. |
| **LOCAL** | A personal or single-machine deployment the user owns and named | Hardware-specific tuning is allowed, but every such setting must be config-gated, documented, and keep a safe default path. |

## BROAD mode: what to optimize

Make it as fast as it can be without assuming anything about the machine. Levers, roughly in order of payoff:

1. **Remove redundant work.** Loop-invariant computation inside a loop, repeated tokenization, repeated embeddings of the same text, re-reading files, re-parsing config per request.
2. **Cache what is deterministic.** Embedding and result caches with a size bound and a clear key. Cache loop-invariant model inputs.
3. **Prompt caching and stable prefixes.** Put static content (system prompt, few-shot examples, tool schemas) first and variable content last, so prefix caches and KV reuse hit. Use the provider's prompt-caching features where they exist.
4. **KV and prefix reuse** across turns and across requests that share a prefix.
5. **Connection keep-alive and pooling.** One pooled HTTP client, HTTP/2 where supported, no new TCP and TLS handshake per call.
6. **Streaming.** Stream tokens to the user and start downstream work on partial output where it is safe. Measure time to first token, not only total time.
7. **Concurrency.** Run independent calls in parallel with a bounded semaphore. Separate queues for interactive and batch work so long jobs do not block live requests. Batch where an API supports batching.
8. **Right-size output.** Sensible `max_tokens`, early stop sequences, structured output so less text is generated.
9. **Retries and timeouts with backoff and jitter**, with units written explicitly.
10. **Quantization and model choice exposed as configuration**, with a documented safe default that matches the quality the product claims. Never silently swap the default to a smaller model or lower precision.
11. **Runtime hardware detection with graceful fallback.** Detect accelerators and memory at startup, choose settings from what is found, and when the best path is unavailable, say so in logs and a health endpoint instead of silently running slower. Derive thread and worker counts from available cores.
12. **Startup and cold start.** Lazy-load what is not needed at boot, warm what is, and never start background loops or table scans per process.

### BROAD mode prohibitions

Do not commit any of these. The overfit checker in `scripts/overfit_check.py` flags them:

- Literal thread, worker, or batch counts tuned to one machine.
- GPU model names, architecture codes, or VRAM sizes in logic or defaults (for example branching on a specific card).
- Absolute paths, drive letters, or device indexes from the auditor's machine.
- Environment variables that only make sense on one stack, set unconditionally.
- Benchmarks whose pass threshold is the auditor's own result.
- Any speed gained by lowering quality, context, precision, or safety checks without an explicit, documented, opt-in config switch and unchanged defaults.

## LOCAL mode: what changes

Hardware-specific tuning is allowed: kernels, quant formats chosen for the card, thread pinning, memory limits, engine flags. Rules:

- Gate it in config or an environment variable, off by default or detected by capability, never by a hardcoded machine assumption in shared code paths.
- Document the hardware, the setting, and the measured gain next to it.
- Keep a working default path for any other machine.
- Record the hardware and software versions in the ledger so results are reproducible.
- Apply the same quality gates. A faster lossy variant is a different product, not an optimization.

## The loop

1. Read the audit report. Fix or consciously accept every P0 and P1 first. Do not optimize on top of a broken guard or a swallowed error, because it hides regressions.
2. Read the external skill (path or URL above) and follow its ground rules: ceilings first, one change per experiment, controls on both sides, medians, a ledger that includes failures.
3. Build a reproducible benchmark and a quality eval, then record the **baseline** (see the prompt for the exact metrics).
4. Hill-climb one change at a time. Keep a change only if it beats both neighbouring controls on its target metric, regresses no other metric by more than 3%, and passes the quality gate. Revert everything else and log why.
5. Stop when two passes in a row show no gain, or the remaining gap is below the noise floor, or the next lever needs out-of-scope work.
6. Re-run the sandbagging audit on the final diff (see below). Fix anything it finds, then re-measure.
7. Report with before and after numbers, the ledger, the quality results, and what was rejected.

## Quality gates (must not drop)

A change is only an improvement if all of these hold against the baseline, using the same inputs:

- **Output parity** for changes that claim to be lossless: identical output at temperature 0 on a fixed panel, or a stated, justified tolerance.
- **Eval score** on a fixed task set that represents the real use (accuracy, pass rate, rubric score). No drop beyond the noise floor measured by running the baseline several times.
- **Long-context retrieval**, if context handling or KV changed: exact-match needles found at about half and full context.
- **Concurrency soak**, if batching, caching, or memory settings changed: concurrent full-size requests with no errors, no out-of-memory, and no cross-request leakage (a cache must never serve one user's answer to another).
- **Tool and structured-output validity** rate unchanged.
- **Refusal, truncation, and fallback rates** unchanged. Log the model ID, stop reason, and device that actually ran.

## Local GPU and serving truth probes

When hill-climbing a local inference server (LOCAL mode), add these five runtime checks before accepting a ceiling claim or a config trade-off:

1. **Wire-truth inspection.** Capture the actual HTTP JSON body arriving at the server (`reasoning_effort`, `max_tokens`, `temperature`, `top_p`, `cache_salt`). Agent clients and YAML profiles frequently override or omit fields silently before the server sees them.
2. **First-principles roofline.** Before claiming a theoretical tok/s ceiling, count effective looped passes, active MoE parameters, and full-precision layers (attention and `lm_head`) against real memory bandwidth. Wrong roofline math hides real bottlenecks.
3. **Sub-second GPU telemetry (`<= 200 ms`) plus throttle flags.** Do not assume low wattage means power or thermal throttling. Inspect SM boost clocks, P-state, and NVML throttle reasons to separate throttling from memory-bandwidth or PCIe collective stalls.
4. **Non-aligned prefix-cache residue probe.** Test prefix-cache hits on prompt lengths that are not multiples of the KV page or block size. Boundary bugs can pass aligned smoke tests while silently missing almost every real request.
5. **Compaction-budget check when shrinking context.** Never claim that lowering `max_model_len` for concurrency is free without checking the client's auto-compaction trigger against real session token growth. Extra compactions can erase raw decode speed gains.

## Re-run the audit afterwards

Run these on the optimized branch and treat every new hit as a regression to explain or revert:

```bash
python scripts/diff_audit.py <repo> --base <baseline-ref> --format md
python scripts/scan.py <repo> --min-severity P2 --format md
python modules/inference-hill-climb/scripts/overfit_check.py <repo> --base <baseline-ref>   # BROAD mode only
```

Pay particular attention to: SA05 and SA06 (device or model silently changed), SA07 (settings hardcoded), SA10 (new caps or truncation), SA15 (tests or evals weakened to pass), SA16 (benchmark numbers without an independent record), SA17 (new background work), SA19 (new plumbing regressions).

## Reporting the result

Use the template in `PROMPT.md`. Include hardware and versions, the benchmark command, the ledger, accepted and rejected changes, quality results, and the audit result. Label anything measured on a synthetic or non-representative setup as such.

## Example of a public result

Edward Ashdown reported taking Inkling 2 Mini from about 7 to 40 tok/s on a 24 GB M5 MacBook Air within 30 minutes, using Gemini 4 Neon with @0xSero's skill ([post](https://x.com/Ashyedra/status/2125818663458816092)), and later a fuller write-up with quality gates ([thread](https://x.com/Ashyedra/status/2126324602943279399)). That was a LOCAL-mode result on one named machine. Treat it as an illustration of the method, not a number your code will reproduce. These figures come from public X posts, were self-reported, and have not been independently verified here.
