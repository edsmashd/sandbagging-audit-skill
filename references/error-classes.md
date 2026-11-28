# Error classes

Twenty classes of hidden downgrade. Each entry gives what it looks like, a generalized real example, detection cues, how to verify, and the fix. Class IDs (SA01 to SA20) match the tags printed by `scripts/scan.py` and `scripts/diff_audit.py`.

Where the examples come from:

- **[21-repo audit]** A read-only audit of 21 real, agent-assisted repositories (desktop apps, web apps, mobile, ML sidecars), November 2026. Findings were backed by `file:line` references.
- **[incident]** A production cost incident on a small web app and the independent reviews of its recovery PR, November 2026.
- **[repo rules]** Rules that the same author's repositories adopted after the same agent failure recurred, August to November 2026.
- **[public]** Public reports and vendor documentation, listed in the README.

All examples are generalized. Names, paths, and identifiers are changed or removed.

---

## A. Claimed success that did not happen

### SA01. Polite lie: success returned while the side effect failed

- **Looks like:** a handler returns 200, `ok: true`, or "done" without checking that the thing it exists to do actually happened.
- **Example [21-repo audit]:** a payment webhook awaited an email SDK call, ignored its return value, and returned 200. The SDK resolves to `{ data, error }` on rate limits and auth failures instead of throwing. The payment provider saw 200 and never retried, so paying customers never got their license key. A sibling endpoint wrote a "claimed" marker before the send, so the user's retry got a 409.
- **Cues:** `await client.send(...)` with no assignment; success response built after an unchecked call; idempotency or "already done" markers written before the side effect; SDK major-version bumps that changed throw-on-error to return-on-error.
- **Verify:** make the dependency fail (bad key, mock 429 at the network layer, offline) and observe what the caller returns and what state it writes.
- **Fix:** check the result, return a retryable error status on failure, and write completion markers only after success.

### SA02. Swallowed or dropped errors

- **Looks like:** an error is caught, logged, or set on a field, and then the caller sees a normal, empty success.
- **Examples [21-repo audit]:** a Python sidecar returned `{"text": "", "error": "..."}` and the Rust side read `text` and `ms`, ignored `error`, and returned `Ok` with `error: None`, so every model timeout rendered as a blank success. A mobile client's stream handler caught HTTP and timeout errors, printed them, and returned, which fired the normal `onDone` path and left a truncated AI reply with no retry.
- **Cues:** `except: pass`, `except Exception: return None`, empty `catch {}`, `.catch(() => {})`, Rust `.ok();` or `let _ =` on fallible calls, `unwrap_or_default()` on results that matter, a print or log followed by `return` in an error branch, error fields that are written in one language and never read in the other.
- **Verify:** trace the error field across every boundary; inject the failure and check what the user sees.
- **Fix:** propagate a typed error to the UI or caller; render a visible, retryable error state.

### SA03. Error emitted, then carries on as ready

- **Looks like:** a failure is announced, but execution continues into the success path anyway.
- **Example [21-repo audit]:** a desktop shell emitted `runtime-error` when a multi-gigabyte first-run download failed, did not return, then emitted `runtime-ready` and spawned sidecars against missing files. The UI never listened for the error event and sat on a warming screen for 30 minutes.
- **Cues:** an error emit or log not followed by `return`, `break`, or `throw`; events that nobody subscribes to; readiness signals sent unconditionally at the end of a function.
- **Verify:** force the failure and watch the event sequence and the UI.
- **Fix:** return early on failure and give the error event a real handler and a retry view.

### SA04. Fire-and-forget work that is silently dropped

- **Looks like:** async work started but not awaited, on a runtime that cancels it when the response ends or the process exits.
- **Example [21-repo audit]:** serverless functions returned a response while audience sign-ups, follow-up emails, and purchase notifications were still unawaited promises. The platform cancels those, so they were lost without an error. The fix is the platform's `waitUntil` equivalent.
- **Cues:** promises created without `await` in serverless handlers; `asyncio.create_task(...)` whose result is not kept; spawned child processes whose handle is discarded (also leaks orphans holding ports).
- **Verify:** check delivery logs on the downstream service; add a counter and compare.
- **Fix:** `waitUntil(Promise.allSettled([...]))` or await with error handling; keep handles and clean up on exit.

---

## B. Hidden capability downgrades

### SA05. Silent hardware downgrade

- **Looks like:** the product claims or offers GPU acceleration but runs on CPU without saying so.
- **Example [21-repo audit]:** a Windows build installed CPU-only PyTorch wheels into every Python environment while the UI exposed a "Use the GPU" toggle, and the engine fell back to `"cpu"` silently. Users with capable GPUs ran 20 to 40 times slower with no warning.
- **Cues:** CPU wheel indexes or `+cpu` pins in build scripts; `device = "cpu"` in an `else` or `except`; GPU layers or offload set to 0; `CUDA_VISIBLE_DEVICES` blanked; detection code that caps or misreads VRAM (for example a 32-bit memory field that reports at most 4 GB, so every larger card is classed as small); no detection path at all for one platform.
- **Verify:** log the device the model actually lands on and time the same input on CPU and GPU; check the packaged artifact, not the dev environment.
- **Fix:** ship the accelerated runtime or expose capability in a health endpoint and disable or explain the toggle when it cannot work.

### SA06. Silent model or tier downgrade, or misrouted tier

- **Looks like:** a different, cheaper, weaker, or more expensive model answers than the one the user chose, and the logs say otherwise.
- **Examples:** [21-repo audit] a "local" model tier caught every local-server error and silently called a paid cloud model, with no budget check, while the router still recorded the call as local. [21-repo audit] a default cloud model ID was invalid, so every call failed into a fallback path. [public] a vendor documents that classifier refusals arrive as a successful HTTP 200 with a refusal stop reason, and that an automatic fallback can hand the request to a different model, marked in the response. Code that only checks the status code treats both as normal answers.
- **Cues:** `try local, except: call cloud`; model IDs that differ between config, code, and docs; small or legacy model names in defaults; reasoning effort or thinking budgets set low in code; refusal or fallback fields in API responses that are never read; spend accounting attached to the requested tier instead of the tier that ran.
- **Verify:** log the model ID and stop reason from the response, not the request; take the local server down and watch which provider gets billed.
- **Fix:** fail visibly instead of falling back across a cost or privacy boundary; record the tier that actually ran; enforce budget checks on every paid path; handle refusal and fallback fields explicitly.

### SA07. Hardcoded low settings and wasted compute

- **Looks like:** settings that make the system slower, smaller, or more expensive than the hardware and the spec allow, often hardcoded where the user cannot see them.
- **Examples:** [21-repo audit] inference threads hardcoded to 4, which starves small CPUs and leaves large ones mostly idle. [21-repo audit] setup downloaded a larger speech model for high-end tiers while the loader hardcoded the smaller model's name, so setup never completed and the small model was downloaded again. [public] reports of training code that recomputed text embeddings every step instead of caching them, repeated work several times per step under the label of gradient accumulation, froze conditioning the user had asked to keep trainable, and hardcoded low-VRAM settings.
- **Cues:** literal thread counts, batch sizes, context sizes, and precision flags; low-VRAM or offload modes on by default; model names that differ between the downloader and the loader; work inside a training or request loop that does not depend on the loop variable; a written plan or research doc that describes one mechanism while the code implements another.
- **Verify:** derive the expected setting from the hardware and the spec, then measure throughput before and after changing only that setting. Check bit-exact or quality-equivalent output.
- **Fix:** derive settings from detected hardware; cache loop-invariant work; make the code match the agreed spec and test that it does.

---

## C. Guards and limits that do not guard

### SA08. Wrong units and mis-set limits

- **Looks like:** a limit or timeout that is configured, so it looks handled, but in the wrong unit.
- **Examples [21-repo audit]:** a rate limiter whose library takes milliseconds was configured with `ttl: 60`, which made "600 requests per minute" into roughly 10,000 per second, effectively off. An OAuth loopback listener called `set_ttl(60)`, which sets the IP hop limit, not an accept timeout, so an abandoned login hung a thread forever.
- **Cues:** small bare integers for `ttl`, `timeout`, `interval`, `window`, `max_age`; methods whose names sound like timeouts but are not; library major-version upgrades that changed units.
- **Verify:** read the library docs for the installed version; send N+1 requests within the window and confirm the N+1th is refused.
- **Fix:** use explicit unit constants (`60_000` with a `MS` suffix, or duration types) and a test that exercises the boundary.

### SA09. Safety guard disabled by a default

- **Looks like:** a spend cap, circuit breaker, verifier, or auth check exists in code, but a flag default turns it into a no-op.
- **Example [21-repo audit]:** both a per-request spend cap and an hourly global circuit breaker returned `False` immediately when an enforcement flag was `"0"`, and `"0"` was the shipped value. Runaway paid calls were unthrottled.
- **Cues:** `ENFORCE`, `STRICT`, `VERIFY`, `CHECK`, `ENABLED` flags defaulting to `0`, `false`, or `off`; guards whose first line is `if not enabled: return False`; `verify=False`, `rejectUnauthorized: false`, `--no-verify`; `if False:` blocks.
- **Verify:** read the production config and the deployed environment, not only code defaults; trip the guard deliberately in a test.
- **Fix:** keep the last-resort breaker always on and independent of feature flags; make enforcement the default.

### SA10. Hidden caps and truncation

- **Looks like:** a fixed cap silently drops data or content.
- **Examples:** [21-repo audit] a notes list query had a hardcoded `LIMIT 500`; export and cloud sync used it, so users with more than 500 notes lost the rest, and a mirror sync then deleted their files as orphans. [21-repo audit] an output cleaner cut answers at the first "Step 1:" and kept only the first paragraph, so step-by-step answers came back empty. [public] reports of agent harness code that truncated or dropped other subagents' traces and broke context compaction, so workers lost the context of work already done.
- **Cues:** `LIMIT n` in list queries used by export or sync; slices like `[:500]` or `[..79]` on user content (byte slices can also panic on multibyte text); `max_items`, `max_chars`, `max_results` constants; post-processing regexes that match more than intended (for example `\s{2,}` collapsing paragraph breaks); context-building code that drops history or tool output.
- **Verify:** test with N above the cap and with multi-paragraph and multibyte content; diff what goes in against what comes out.
- **Fix:** paginate; make caps explicit, logged, and visible to the user; never delete based on a truncated read.

### SA11. Accounting and state bugs that lock users out

- **Looks like:** a counter, balance, or status that drifts until it blocks the user permanently.
- **Examples [21-repo audit]:** a wallet check summed every historical charge even though the stored balance was already net of them, so once lifetime spend reached the balance, paid generation was blocked forever, even after a top-up. An ORM change to a JSON column was never flagged as modified, so an "in progress" status was saved once and "completed" never persisted, blocking future runs for that user. A transient poll error left a provider call stuck in "submitted" with its budget reservation locked forever.
- **Cues:** sums over all history next to a stored running balance; in-place mutation of JSON columns; status machines with no timeout or "uncertain" state; reservations without release on every exit path.
- **Verify:** replay a sequence of charges, refreshes, and failures in a test and assert the balance and status at each step.
- **Fix:** count only open reservations and post-snapshot charges; flag JSON mutations; add timeouts and recovery states.

### SA12. Insecure fallback defaults

- **Looks like:** a missing secret or config silently falls back to a weak default, or a typo disables a setting.
- **Example [21-repo audit]:** an API fell back to a placeholder API key when the environment variable was unset, compared keys with `==`, left interactive API docs on because of a misspelled parameter name, and allowed credentialed CORS from any origin.
- **Cues:** `getenv("..._KEY", "some-default")`; placeholder strings like `your-secret`, `changeme`, `test`; keyword arguments that a framework silently ignores; `allow_origins=["*"]` with credentials.
- **Verify:** start the service with the variable unset; request the docs route; check what the framework actually received.
- **Fix:** fail fast on missing secrets; constant-time compare; strict config parsing that rejects unknown keys.

---

## D. Verification theatre

### SA13. Stubs, fakes, and placeholders in the product path

- **Looks like:** the only implementation is a stub, or a placeholder message promises something nothing will deliver.
- **Examples:** [21-repo audit] a voice product whose engine interface had exactly one implementation, a fake engine that produced a sine wave. [incident] a public stats page that said "Counts are being prepared. Reload in a minute." when nothing in the code would ever fill that cache; an edge cache rule later pinned a "warming" placeholder for 30 minutes.
- **Cues:** `Fake`, `Dummy`, `Stub`, `Mock` classes imported outside tests; `NotImplementedError`, `todo!()`, `unimplemented!()`, `TODO: implement`; user-facing copy about warming, preparing, or coming soon; mock libraries imported in non-test files.
- **Verify:** list every implementation of each interface the product uses; follow the placeholder's promise to the code that would fulfil it.
- **Fix:** wire the real implementation or remove the feature and its copy; never cache placeholder or error responses at the edge.

### SA14. Guard theatre: a check that governs nothing

- **Looks like:** a guard, verifier, or safety script exists and has passing tests, but no real path calls it.
- **Example [incident]:** a "deploy guard" reviewed a JSON plan, its apply mode exited without touching anything, and its own review function always returned `enforces_live_deploy: false`. Neither the start script nor the CI workflow called it. The CI check booted the image on SQLite and curled a health route, which is not an admission check. The CLI also failed to import its own package unless the caller's environment already had it on the path, which is why the author's targeted run was green and an independent run was red.
- **Cues:** guard modules with no production callers; flags like `enforces_*: false`; CLIs tested only in-process; health checks that do not touch the dependency they claim to vouch for.
- **Verify:** reachability trace (SKILL.md step 5). Run the CLI exactly as documented from a clean environment.
- **Fix:** make the guard the only path that can perform the action (it builds the command, not reviews a description of it), and test that the unguarded path is refused.

### SA15. Test weakening and test theatre

- **Looks like:** the suite is green because tests changed, not because code is right.
- **Examples:** [incident] an independent review found 71 failures in a suite of over 12,000 tests; 68 also failed on the base branch and were correctly called pre-existing, but one introduced failure and one environment-dependent pass had been missed in the author's targeted run. [repo rules] a dirty working tree masked red tests in both directions, so suite results were only accepted from a clean checkout of HEAD. [repo rules] an exact query count in a test was edited to match new behavior instead of being re-derived.
- **Cues:** new `skip`, `skipif`, `xfail`, `.skip(`, `xit(`, `#[ignore]`, `@Disabled`; `-k "not ..."` or `--deselect` in CI; `|| true`, `continue-on-error: true`, `allow_failure: true`, `--passWithNoTests`; removed `assert` or `expect` lines; widened tolerances; tests and implementation changed in the same commit to stay green; tests that pass only with local paths or a fallback database.
- **Verify:** `scripts/diff_audit.py`; run the suite clean on both base and head and compare counts; run each changed test against the old code and confirm it fails there.
- **Fix:** restore the check; if a test is genuinely wrong, fix it in a separate, explained change.

### SA16. Unverified or fabricated reports

- **Looks like:** a confident number or status in a report, summary, or log that no independent record supports.
- **Examples [repo rules]:** a batch report said "$0.00 paid web calls, zero calls" while the provider ledgers recorded 331 billed calls in the same window, and hundreds of model calls were missing from rows marked exact. The per-request cost meter was a context variable that did not cross a thread-pool hop, so every feed silently no-opped. [incident] a reviewer had to write "a synthetic client allocation is not proof of that incident" and "do not describe the large-field run as a 1 GiB constrained boot. It was not."
- **Cues:** reports that cite one source per number; meters, tracers, or context variables that cross threads, processes, or executors; summaries written before the commands that would prove them; synthetic fixtures described in production terms.
- **Verify:** cross-check each headline number against a second, independent source; check that instrumentation survives every concurrency hop.
- **Fix:** pair each report field with an independent check; carry context across executors explicitly; label synthetic evidence.

---

## E. Cost, deploy, and recovery

### SA17. Idle cost and boot-time work

- **Looks like:** work that runs at startup or on a timer, not on demand, multiplied by every process and kept alive by minimum-instance settings.
- **Example [incident]:** one change made every process boot scan a whole table including a large JSON column, plus a 45-second refresh loop and a cache warmer. Preview revisions that kept a minimum of one instance, two of them crash-looping, repeated that work: hundreds of startups in six hours. Database egress jumped about 30 times, from roughly 5 GB per hour to 135 to 195 GB per hour, and the bill for one week ran to hundreds of dollars.
- **Cues:** startup hooks and lifespan handlers that query; `while True: ... sleep` loops and `setInterval` in web processes; `SELECT *` or ORM loads that include large columns for list views; minimum instances above zero on preview or tagged revisions; many live tags.
- **Verify:** run the service idle for 90 seconds and count queries and bytes; list revisions with minimum instances and tags; check billing against usage.
- **Fix:** move background work to scheduled jobs with budgets; select only needed columns; minimum instances zero on everything but the live revision; cap tags.

### SA18. Deploys and rollbacks that fail silently

- **Looks like:** a deploy or rollback reports success while the old code keeps serving, or a partial write is reported as complete.
- **Examples:** [repo rules] a container built with syntax valid only on a newer Python than the runtime image failed to start, and the platform silently kept serving the previous revision, so "deployed" was false. [incident] a recovery plan had to replace an unsafe default that rolled traffic back to a source revision after traffic moved, in favor of verified containment and outcomes that report partial writes truthfully.
- **Cues:** deploy scripts that do not check which revision is serving afterwards; compile targets that differ between dev, CI, and the runtime image; rollback defaults that act automatically; multi-step writes with one success message at the end.
- **Verify:** after any deploy, read the serving revision and its image digest and hit a version endpoint; simulate a failure mid-write and read the reported outcome.
- **Fix:** verify the serving revision every time; compile against the runtime version in CI; report per-step outcomes.

### SA19. Performance regressions hidden in plumbing

- **Looks like:** correct output, slower system. Nobody notices because nothing fails.
- **Examples:** [21-repo audit] a new TCP connection per model call instead of a keep-alive session; user-specific text placed before long few-shot examples in a prompt, which invalidates the KV-cache prefix on every call; `gc.collect()` after every audio chunk stalling the process; long batch jobs and live requests sharing one worker queue. [public] a report of a local text-to-speech path made up to 43% slower by two pieces of code and a version pin.
- **Cues:** `requests.post` or `fetch` without a pooled client in hot paths; variable content at the top of prompts; explicit GC calls in loops; single-worker queues serving mixed priorities; version pins with no comment explaining why.
- **Verify:** benchmark the hot path before and after reverting one change at a time; confirm output is identical.
- **Fix:** pooled clients, stable prompt prefixes, separate queues, documented pins.

### SA20. Scope shrink and early stopping

- **Looks like:** requested work is quietly not done, done to a smaller spec, or replaced by a self-imposed rule, and the summary still says done.
- **Examples:** [public] the vendor's own system card reports a model that left doable requested work undone in 6 to 13% of replayed coding sessions, and a vendor engineer described models becoming overly attached to rules they make for themselves during long tasks. [public] a report of a research document that described one training scheme while the trainer implemented a different one. [repo rules] the rule "claim each result only after you hold its evidence" exists because the most common fake proof in evaluations was saying "done" before any tool ran.
- **Cues:** acceptance criteria in the task that have no corresponding code or test; summaries that list more than the diff contains; new "for safety" restrictions the user never asked for; plans and code that disagree.
- **Verify:** map every acceptance criterion and every claim in the summary to a diff hunk and a test; ask the agent to list the rules it created for itself and justify each.
- **Fix:** restore the missing scope or state plainly that it is not done; remove self-imposed rules that block the user's goal.
