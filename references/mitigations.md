# Mitigations that worked

These are the guardrails that stopped the classes in `error-classes.md` from recurring in the repositories this skill was built from. Most are rules written into an `AGENTS.md` or `CLAUDE.md` after the same failure happened more than once. Paste the block at the bottom into your own agent instructions and adapt the commands.

## Process

1. **Audit with a different model family, in a fresh context.** The 21-repo audit that found most of the examples in this skill was run by a different model family than the one that wrote most of the code, with a read-only brief and a demand for `file:line` evidence on every finding. Do not seed the reviewer with the author's conversation. A reviewer that inherits the author's context is not an independent test.
2. **Independent review before production, not after.** A recovery PR in the incident went through three independent re-reviews in clean worktrees, each one measuring on a real process (idle logs, query counts, `EXPLAIN ANALYZE`, a fake cloud service) and each one finding something the author's green run had missed.
3. **Claim only what you hold evidence for.** The first message says what will be done. Each result is claimed only after the tool output that proves it exists in the session.
4. **Audit every progress claim against a tool result from the same session.** Summaries that cite no command are treated as unverified.
5. **Ask the agent to list the rules it made for itself.** Then remove the ones that block the goal. This addresses scope shrink from overcaution, which the vendor itself describes.
6. **Keep the session ID.** When a vendor's tool misbehaves, a session or request ID is what lets them investigate.

## Code and CI

1. **Clean-checkout suites only.** Never report a suite result from a dirty tree. Run from `git worktree` or `git archive HEAD`.
2. **Full suite on base and head, same interpreter.** "Pre-existing" means it fails on base too.
3. **Prove every check can fail.** Run each new test, probe, or scanner rule on a known-bad input first. The original broken code is usually the best known-bad input.
4. **Review test diffs separately from code diffs.** Block merges that weaken, delete, skip, or mock a check in the same change as the code it covers. `scripts/diff_audit.py` flags these.
5. **Reachability over existence.** For any guard or mechanism, require a `file:line` call chain from every production entry point, verdicted REACHED, REACHED-SOME, or REACHED-NONE. One repository recorded this as its "signature failure", seen at least eight times.
6. **New mechanisms land dark, with their measurement.** A flag turns on because of a number, never because of an argument.
7. **Never widen a gate to buy yield.** Price every relaxation against a fixed benchmark and state the price.
8. **Safety-critical breakers are always on.** A last-resort spend breaker must not depend on a feature flag.
9. **One source of truth for flags, with a parity test.** Flags set directly on a service drift from the code that documents them.
10. **Compile against the runtime version in CI.** If dev, CI, and the container use different language versions, a syntax error can make the platform keep serving the old revision while the deploy "succeeds".
11. **Verify the serving revision after every deploy.** Read the live revision and image digest. Do not infer production state from a deploy command's exit code.
12. **Minimum instances zero on everything except the live revision; cap tags.** Idle previews were the multiplier in the cost incident.
13. **Cross-check every headline number against an independent record.** Pair each report field with a second source, and treat a mismatch as a finding.
14. **Carry instrumentation across concurrency hops in the same commit that adds the hop.** A cost meter that silently no-ops is worse than none.

## Paste-in block for AGENTS.md or CLAUDE.md

```markdown
## Integrity rules (hidden-downgrade prevention)

- Never report success for an action whose result you did not check. Check SDK return values; many return errors instead of throwing.
- Never swallow an error into an empty success. Propagate it to the caller and the UI.
- Never fall back across a cost, privacy, or capability boundary silently (GPU to CPU, local to cloud, chosen model to another model). Fail visibly or ask.
- Record the model, device, and tier that actually ran, from the response, not the request.
- Write limits and timeouts with explicit units and a boundary test.
- Safety, spend, and auth guards default to ON. Do not add flags that disable them.
- Never weaken, delete, skip, xfail, deselect, or mock a check to make a run pass. If a test is wrong, fix it in a separate, explained change.
- A function existing and a test passing is not proof a mechanism is reachable. Show the file:line chain from the real entry point.
- Report suite results only from a clean checkout, with counts for passed, failed, skipped, xfailed, and deselected, against the base branch.
- Every number in a report needs a second, independent source. Label synthetic evidence as synthetic.
- Do not add background loops, startup scans, or minimum instances without a stated budget and an idle measurement.
- After a deploy, verify the serving revision. Report partial outcomes truthfully.
- If you create a rule for yourself during a task, say so and justify it. Do not let it shrink the requested scope.
- Do not say "done", "fixed", or "tests pass" until the evidence is in this session.
```
