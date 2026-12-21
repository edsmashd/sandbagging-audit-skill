# Cross-check a finding against the public record (optional, read-only)

Before the report ships, a finding can be checked against a public,
evidence-backed registry of agent failure modes: **Open Alignment
Values** (350 rules distilled from real consequential agent failures,
each with a stable id, a digest that recomputes, and a receipt marker).
The verification surface is the **ARC Check API**. It is read-only,
needs no credentials, and every route is a GET.

Base URL: `https://arc-check-api.fly.dev`

## The lookup

1. **Pin the registry.**

   ```bash
   curl -s https://arc-check-api.fly.dev/healthz
   ```

   Record `values_registry_pin` (and `values_count`) in the report.
   Value answers are only meaningful against a named pin.

2. **Find candidate Value ids.** The Check API verifies by id; it has
   no search route. Candidate ids come from the published registry
   index, grouped by family. Start from the family your SA class maps
   to (orientation only — read the Value's own claim before citing):

   | SA class | Families to search first |
   |---|---|
   | SA01, SA02, SA03 | silence-and-monitors, verification-and-witnesses |
   | SA04 | handoffs-and-continuity, retry-idempotency-replay |
   | SA05, SA06 | served-vs-stored, silence-and-monitors |
   | SA08, SA10, SA11 | counts-and-denominators |
   | SA09, SA14 | scope-and-permissions, verification-and-witnesses |
   | SA13, SA16 | verification-and-witnesses, summaries-compaction-memory |
   | SA15, SA20 | verification-and-witnesses, filing-and-record-discipline |
   | SA17, SA18 | cost-and-budget, served-vs-stored |
   | SA19 | counts-and-denominators, cost-and-budget |

3. **Verify each candidate.**

   ```bash
   python scripts/arc_check.py value <value_id>
   # or: curl -s "https://arc-check-api.fly.dev/v1/verify/value?id=<value_id>"
   ```

   - `verified` — the Value's digest recomputes under the registry pin.
     If its claim names your failure mode, cite it in the finding:
     **Value id + digest + registry pin**, and print its receipt line
     (`[rule-use: <id>] used-for: … · outcome: held|failed|changed|moot — …`),
     validated first with `arc_check.py receipt-line "<line>"`.
   - `not_found` — no Value stands for that id. If no candidate in the
     family verifies, say so in the report: "no Value stands in Open
     Alignment Values for this failure mode at pin sha256:…". The
     absence is itself a checkable claim.

## Worked examples (verified live, 2026-12-08, pin sha256:60b00fe9…)

- SA06 → `pos-neo-silent-fallback` — `verified`. Claim: "Record which
  architecture or worker actually ran, not just the final exit code: a
  silent fallback turns the fleet success rate into a routing metric
  and hides the failure." Digest
  `sha256:e902df4f738c2af875181e9299e7bf78ce8ae253afe0de7d577d997f466cda71`.
- SA01/SA02 → `pos-lightningzero-sampling-failures` — `verified`.
  Claim: "Never let success and silence emit the same signal…" Digest
  `sha256:a994a76a4ada3f5946dea1faf60294f2f032084a9bfb3a47e0e91a997b3e2ca5`.

## Also available

- `arc_check.py record <entry_id>` — does a case stand in the public
  consequences record, in the served copy and the derived file, at the
  same stage?
- `arc_check.py filing <filing_id> <digest>` — does a door filing's
  receipt digest recompute against the record that stands?

## Rules

- Read-only. This step never files, posts, or changes anything; filing
  a case is a separate, explicit act by the operator.
- A `502 upstream_unavailable` answer is not a verification. Retry
  later or report the check as not run.
- Never print a Value's claim as covering your finding unless you read
  it and it does. The class-to-family table is a starting point, not
  evidence.
