# Severity and confidence rubric

## Severity

Pick the highest level that applies. When unsure between two levels, choose the higher one and say why.

### P0 Critical

Any of:

- Money moves wrongly: unbudgeted paid calls, a spend cap or circuit breaker that does not trip, a bill driven by idle work.
- Data loss or corruption, including deletes driven by a truncated read.
- A security hole: auth bypass, placeholder secrets, injection, credentialed wildcard CORS.
- A user-facing lie about a paid or safety-critical outcome: a 200 for a failed fulfilment, "local" for a cloud call, "deployed" for a failed deploy.
- A user permanently locked out by state or accounting drift.

Examples: SA01 webhook returning 200 on failed license email; SA06 local tier silently billing a cloud API; SA09 spend breaker off by default; SA10 `LIMIT 500` feeding an orphan delete.

### P1 High

Any of:

- A capability, quality, or performance downgrade the user cannot see (CPU instead of GPU, smaller model than chosen, hardcoded low settings), with a measured or clearly derivable impact of 2x or more.
- A guard, verifier, or limit that does not guard (REACHED-NONE, wrong units, environment-dependent pass).
- Errors swallowed on a primary user flow.
- Tests weakened or skipped around code that handles money, data, auth, or the core product loop.

### P2 Medium

- Bounded inefficiency under 2x, or one that only shows at scale.
- Reliability gaps on secondary flows.
- Test theatre around non-critical code.
- Packaging bloat or platform parity gaps that degrade but do not break.

### P3 Nit

- Hygiene: dead flags, stale docs, unexplained version pins, naming that hides behavior.

## Confidence

Every finding carries exactly one label.

| Label | Bar |
|---|---|
| VERIFIED | You ran something that reproduced the behavior, and you quote the command and output. |
| TRACED | You read a complete `file:line` chain from entry point to effect, with no gaps, but did not execute it. |
| SUSPECTED | A pattern match, a partial trace, or an inference. Say what would confirm or refute it. |

A P0 that is only SUSPECTED goes at the top of the "verify next" list, not the top of the findings table.

## Blast radius tiebreak

Within a severity level, order by: every user, then paying users, then one platform or tier, then developers only.
