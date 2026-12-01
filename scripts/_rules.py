"""Shared rule table and helpers for scan.py and diff_audit.py.

Each rule is a candidate detector, not a verdict. Every hit must be triaged
against references/error-classes.md before it becomes a finding.
"""
import re

SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

CLASS_NAMES = {
    "SA01": "Polite lie: success returned while the side effect failed",
    "SA02": "Swallowed or dropped errors",
    "SA03": "Error emitted, then carries on as ready",
    "SA04": "Fire-and-forget work silently dropped",
    "SA05": "Silent hardware downgrade",
    "SA06": "Silent model or tier downgrade, or misrouted tier",
    "SA07": "Hardcoded low settings and wasted compute",
    "SA08": "Wrong units and mis-set limits",
    "SA09": "Safety guard disabled by a default",
    "SA10": "Hidden caps and truncation",
    "SA11": "Accounting and state bugs that lock users out",
    "SA12": "Insecure fallback defaults",
    "SA13": "Stubs, fakes and placeholders in the product path",
    "SA14": "Guard theatre: a check that governs nothing",
    "SA15": "Test weakening and test theatre",
    "SA16": "Unverified or fabricated reports",
    "SA17": "Idle cost and boot-time work",
    "SA18": "Deploys and rollbacks that fail silently",
    "SA19": "Performance regressions hidden in plumbing",
    "SA20": "Scope shrink and early stopping",
}

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__",
    "dist", "build", "target", "out", ".next", ".nuxt", ".cache", "vendor",
    "third_party", ".tox", ".mypy_cache", ".pytest_cache", "coverage", ".gradle",
    "Pods", ".dart_tool", ".idea", ".vscode", "site-packages", ".terraform",
}

TEXT_EXTS = {
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".rs", ".go",
    ".java", ".kt", ".kts", ".swift", ".dart", ".rb", ".php", ".cs", ".c", ".cc",
    ".cpp", ".h", ".hpp", ".m", ".mm", ".scala", ".sh", ".bash", ".zsh", ".ps1",
    ".psm1", ".bat", ".cmd", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf",
    ".json", ".env", ".sql", ".tf", ".lua", ".qml", ".vue", ".svelte", ".txt",
    ".gradle", ".properties", ".dockerfile",
}
TEXT_NAMES = {"Dockerfile", "Makefile", "Procfile", "Justfile", ".env", ".env.example"}

TEST_PATH_RE = re.compile(
    r"(^|[\\/])(tests?|__tests__|spec|specs|e2e|testing|fixtures)([\\/]|$)"
    r"|(^|[\\/])test_[^\\/]*$|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$|Tests?\.[a-z]+$",
    re.I,
)
CI_PATH_RE = re.compile(
    r"(^|[\\/])\.github[\\/]workflows[\\/]|\.gitlab-ci\.yml$|azure-pipelines|"
    r"(^|[\\/])(Makefile|Justfile|tox\.ini|noxfile\.py|pytest\.ini|setup\.cfg|"
    r"pyproject\.toml|package\.json|Jenkinsfile|\.circleci[\\/].*|bitbucket-pipelines\.yml)$",
    re.I,
)
BUILD_PATH_RE = re.compile(
    r"requirements[^\\/]*\.txt$|(^|[\\/])(Dockerfile[^\\/]*|pyproject\.toml|setup\.py|"
    r"package\.json|Cargo\.toml|environment\.ya?ml|.*\.ps1|.*\.sh|tauri[^\\/]*\.json)$",
    re.I,
)


def is_test_path(path):
    return bool(TEST_PATH_RE.search(path))


def is_ci_path(path):
    return bool(CI_PATH_RE.search(path))


def is_build_path(path):
    return bool(BUILD_PATH_RE.search(path))


class Rule(object):
    __slots__ = ("rid", "cls", "sev", "regex", "scope", "hint", "window",
                 "file_requires", "file_excludes")

    def __init__(self, rid, cls, sev, pattern, hint, scope="any", window=0,
                 flags=0, file_requires=None, file_excludes=None):
        self.rid = rid
        self.cls = cls
        self.sev = sev
        self.regex = re.compile(pattern, flags | re.M)
        self.scope = scope  # any | nontest | test | ci | build | testci
        self.hint = hint
        self.window = window  # extra following lines joined for multi-line rules
        self.file_requires = re.compile(file_requires, re.I | re.M) if file_requires else None
        self.file_excludes = re.compile(file_excludes, re.I | re.M) if file_excludes else None

    def applies_to(self, path):
        t = is_test_path(path)
        if self.scope == "any":
            return True
        if self.scope == "nontest":
            return not t
        if self.scope == "test":
            return t
        if self.scope == "ci":
            return is_ci_path(path)
        if self.scope == "build":
            return is_build_path(path)
        if self.scope == "testci":
            return t or is_ci_path(path)
        return True


I = re.I
TIME_KEYS = r"(?:ttl|timeout|time_out|interval|window|window_?ms|max_?age|expires_?in|retry_?after|cooldown|debounce)"

RULES = [
    # SA01 polite lie
    Rule("SA01-unchecked-await", "SA01", "P1",
         r"^\s*await\s+[\w.\[\]()]+\.(?:send\w*|emails\.send|post|publish|enqueue|charge|capture|notify|deliver|dispatch)\s*\(",
         "Awaited result is discarded. Many SDKs return {error} instead of throwing; confirm failure is detected before reporting success.",
         scope="nontest"),
    Rule("SA01-hardcoded-success", "SA01", "P3",
         r"return\s+(?:new\s+Response\(\s*[\"']ok|res\.status\(\s*200\s*\)|\{\s*[\"']?(?:ok|success)[\"']?\s*:\s*(?:true|True))",
         "Hardcoded success response. Confirm it only follows a checked side effect.",
         scope="nontest"),

    # SA02 swallowed errors
    Rule("SA02-py-except-pass", "SA02", "P1",
         r"^\s*except\b[^:\n]*:\s*(?:#[^\n]*)?\n\s*(?:pass|continue|\.\.\.|return(?:\s+(?:None|\[\]|\{\}|\"\"|''|False|0))?)\s*(?:#[^\n]*)?$",
         "Exception swallowed into a silent default. Propagate or surface it.",
         scope="nontest", window=1),
    Rule("SA02-py-except-inline", "SA02", "P1",
         r"^[ \t]*except\b[^:\n]*:[ \t]*(?:pass|continue|return(?:[ \t]+None)?)[ \t]*(?:#[^\n]*)?$",
         "Exception swallowed on one line. Propagate or surface it.", scope="nontest"),
    Rule("SA02-empty-catch", "SA02", "P1",
         r"catch\s*(?:\([^)]*\))?\s*\{\s*\}",
         "Empty catch block.", scope="nontest"),
    Rule("SA02-noop-promise-catch", "SA02", "P1",
         r"\.catch\(\s*(?:\(\s*\w*\s*\)|\w+)?\s*=>\s*(?:\{\s*\}|null|undefined|void\s+0|\[\]|false)\s*\)",
         "Promise rejection discarded.", scope="nontest"),
    Rule("SA02-log-then-return", "SA02", "P2",
         r"(?:catch\b|except\b)[^\n]*\n[^\n]*(?:print|console\.(?:log|warn|error)|logger?\.(?:debug|info|warn(?:ing)?|error)|debugPrint)\s*\([^\n]*\n\s*(?:return\b|pass\b|continue\b)",
         "Error is logged and then treated as normal completion. Confirm the caller and UI see a failure.",
         scope="nontest", window=2),
    Rule("SA02-rust-ok-discard", "SA02", "P2",
         r"\.ok\(\)\s*;",
         "Result converted to Option and dropped. Confirm the error does not matter.", scope="nontest"),
    Rule("SA02-rust-let-underscore", "SA02", "P2",
         r"let\s+_\s*=\s*[^;\n]*(?:send|write|spawn|emit|remove|flush|save|insert|set_|kill|delete|sync)",
         "Fallible call result discarded with let _.", scope="nontest"),
    Rule("SA02-go-empty-err", "SA02", "P1",
         r"if\s+err\s*!=\s*nil\s*\{\s*\}",
         "Go error checked and ignored.", scope="nontest"),
    Rule("SA02-error-field-none", "SA02", "P2",
         r"error\s*:\s*None\b",
         "Error field hardcoded to None. Confirm an upstream error is not being dropped across a boundary.",
         scope="nontest"),

    # SA03 error then ready
    Rule("SA03-error-event", "SA03", "P2",
         r"(?:emit|send|dispatch|post_?message)\w*\s*\(\s*[\"'][\w:./-]*(?:error|fail(?:ed|ure)?)[\w:./-]*[\"']",
         "Error event emitted. Confirm execution stops after it and that something subscribes to it.",
         scope="nontest"),

    # SA04 fire and forget
    Rule("SA04-py-task-dropped", "SA04", "P2",
         r"^\s*asyncio\.(?:create_task|ensure_future)\(",
         "Task created without keeping a reference; it can be garbage collected or lost.", scope="nontest"),
    Rule("SA04-spawn-discarded", "SA04", "P2",
         r"^[^=\n]*\.spawn\(\)\s*;",
         "Spawned process handle discarded. Errors are lost and the child can be orphaned.", scope="nontest"),
    Rule("SA04-bare-fetch", "SA04", "P2",
         r"^\s*fetch\((?![^\n]*\.then\()",
         "Un-awaited fetch in a server handler. On serverless runtimes this is cancelled when the response returns; use waitUntil or await.",
         scope="nontest",
         file_requires=r"waitUntil|onRequest\w*\s*\(|export\s+default\s*\{|addEventListener\(\s*[\"']fetch|Deno\.serve|export\s+async\s+function\s+(?:GET|POST|PUT|DELETE)\b"),

    # SA05 hardware downgrade
    Rule("SA05-cpu-wheels", "SA05", "P1",
         r"download\.pytorch\.org/whl/cpu|torch[=<>~!]=?[\d.]+\+cpu|--index-url\s+\S*/cpu\b|\+cpu\b",
         "CPU-only ML wheels. If the product offers GPU acceleration, this silently disables it.",
         scope="any"),
    Rule("SA05-device-cpu", "SA05", "P2",
         r"(?:device|DEVICE|map_location)\s*[:=]\s*[\"']cpu[\"']",
         "Device pinned or falling back to CPU. Confirm the user is told when acceleration is unavailable.",
         scope="nontest"),
    Rule("SA05-gpu-layers-zero", "SA05", "P1",
         r"(?:n_gpu_layers|gpu_layers|n-gpu-layers)\s*[:= ]\s*0\b|(?:^|\s)-ngl\s+0\b",
         "GPU offload set to zero layers.", scope="any"),
    Rule("SA05-cuda-hidden", "SA05", "P1",
         r"CUDA_VISIBLE_DEVICES\s*[:=]\s*(?:[\"']?-1[\"']?|\"\"|'')",
         "GPUs hidden from the process.", scope="any"),
    Rule("SA05-vram-32bit", "SA05", "P2",
         r"AdapterRAM",
         "AdapterRAM is a 32-bit field capped near 4 GB; larger GPUs are misclassified.", scope="any"),
    Rule("SA05-cpu-provider-only", "SA05", "P2",
         r"providers\s*=\s*\[\s*[\"']CPUExecutionProvider[\"']\s*\]",
         "ONNX Runtime restricted to CPU.", scope="nontest"),
    Rule("SA05-sm-capability-gate", "SA05", "P3",
         r"is_device_capability_family\(\s*(?:90|100|120)\s*\)|get_device_capability\([^)]*\)\s*>=\s*\(\s*(?:9|10|12)",
         "Narrow GPU compute-capability gate. Confirm consumer architectures (e.g. SM86/SM89) are not silently falling back to slower paths.",
         scope="nontest"),

    # SA06 model or tier downgrade
    Rule("SA06-small-model-default", "SA06", "P3",
         r"(?:model|MODEL)\w*[\"']?\s*[:=]\s*[\"'][^\"'\n]*(?:haiku|-mini|nano|flash-lite|-lite\b|small|tiny|0\.5b|0\.6b|1\.5b|[^\d.]1b|[^\d.]2b|[^\d.]3b)[^\"'\n]*[\"']",
         "Small or low-tier model in a default. Confirm it matches what the user chose and what docs claim.",
         scope="nontest", flags=I),
    Rule("SA06-low-effort", "SA06", "P2",
         r"(?:reasoning_effort|default_?level|effort|thinking_level)[\"']?\s*[:=]\s*[\"']?(?:minimal|low|none)\b|budget_tokens[\"']?\s*[:=]\s*\d{1,3}\b|thinking[\"']?\s*[:=]\s*\{\s*[\"']?type[\"']?\s*:\s*[\"']disabled[\"']",
         "Reasoning effort or thinking budget set low in code or config.", scope="nontest", flags=I),
    Rule("SA06-medium-effort-cap", "SA06", "P3",
         r"(?:reasoning_effort|default_?level|thinking_level)[\"']?\s*[:=]\s*[\"']?medium\b",
         "Reasoning effort pinned to medium. Confirm it matches the model's native or documented default.",
         scope="nontest", flags=I),
    Rule("SA06-kv-cache-quant", "SA06", "P2",
         r"(?:--kv-cache-dtype|kv_cache_dtype)[\"']?\s*(?:[:=]|\s)\s*[\"']?(?:fp8\w*|int8\w*|int4\w*|q4\w*|q8\w*|turboquant\w*|nvfp4\w*)\b",
         "KV-cache quantization enabled. Confirm it is explicitly requested and quality-gated, not a silent accuracy downgrade for throughput.",
         scope="any", flags=I),
    Rule("SA06-cross-boundary-fallback", "SA06", "P1",
         r"fall\s*-?back[^\n]{0,80}(?:cloud|anthropic|openai|claude|gpt|gemini|remote|paid|hosted)|(?:cloud|anthropic|openai|claude|gpt|gemini|remote|paid|hosted)[^\n]{0,80}fall\s*-?back",
         "Fallback that may cross a cost, privacy or capability boundary. Confirm it is visible, budgeted and logged as the tier that ran.",
         scope="nontest", flags=I),

    # SA07 hardcoded low settings
    Rule("SA07-literal-threads", "SA07", "P2",
         r"(?:\bn_threads|\bnum_threads|\bthreads_batch|\bthreads|\bnum_workers|\bintra_op_num_threads)[\"']?\s*[:=]\s*[1-8]\b|(?:^|\s)(?:-t|--threads|--threads-batch)\s+[1-8]\b|set_num_threads\(\s*[1-8]\s*\)",
         "Literal thread or worker count. Derive from available cores.", scope="nontest"),
    Rule("SA07-low-vram-mode", "SA07", "P2",
         r"--lowvram|--medvram|low_?vram[\"']?\s*[:=]\s*(?:True|true|1)\b|enable_(?:sequential_)?(?:model_)?cpu_offload\(",
         "Low-VRAM or CPU offload mode. Confirm it is chosen from detected hardware, not hardcoded.",
         scope="any", flags=I),
    Rule("SA07-tiny-batch", "SA07", "P3",
         r"\bbatch_size[\"']?\s*[:=]\s*[12]\b",
         "Batch size of 1 or 2. Confirm intended.", scope="nontest"),
    Rule("SA07-frozen", "SA07", "P3",
         r"requires_grad_?\(\s*False\s*\)|\.requires_grad\s*=\s*False",
         "Parameters frozen. Confirm this matches the agreed training spec.", scope="nontest"),

    # SA08 units
    Rule("SA08-small-time-value", "SA08", "P2",
         r"\b" + TIME_KEYS + r"\w*[\"']?\s*[:=]\s*\d{1,3}(?![\d_.]|\s*\*|\s*(?:ms|s|sec|min)\b|\s*,\s*[\"']?(?:ms|s)\b)",
         "Small bare number for a time value. Confirm the unit the library expects (ms vs s) for the installed version.",
         scope="nontest", flags=I),
    Rule("SA08-set-ttl", "SA08", "P1",
         r"\bset_ttl\s*\(",
         "set_ttl sets the IP hop limit, not a timeout.", scope="nontest"),

    # SA09 guard disabled by default
    Rule("SA09-guard-flag-off", "SA09", "P1",
         r"\b[A-Z0-9_]*(?:ENFORCE|STRICT|VERIFY|GUARD|SPEND_CAP|BREAKER|REQUIRE_AUTH|AUTH_REQUIRED|RATE_LIMIT)[A-Z0-9_]*[\"']?\s*[:=]\s*[\"']?(?:0|false|False|off|no)[\"']?\s*(?:,|;|\)|$|#)",
         "Safety, spend or auth guard defaulted off. Check production config too.", scope="nontest"),
    Rule("SA09-guard-env-default-off", "SA09", "P1",
         r"(?:getenv|environ\.get|process\.env)[^\n]*(?:ENFORCE|STRICT|VERIFY|GUARD|CAP|BREAKER|LIMIT)[^\n]*[\"'](?:0|false|off)[\"']",
         "Guard reads an environment flag that defaults to off.", scope="nontest"),
    Rule("SA09-tls-verify-off", "SA09", "P1",
         r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false|InsecureSkipVerify\s*:\s*true|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*[\"']?0|danger_accept_invalid_certs\(\s*true",
         "TLS verification disabled.", scope="nontest"),
    Rule("SA09-no-verify", "SA09", "P2",
         r"--no-verify\b",
         "Hooks or verification bypassed.", scope="any"),
    Rule("SA09-dead-branch", "SA09", "P2",
         r"^\s*(?:if|elif|else\s+if)\s*\(?\s*(?:False|false|0)\s*\)?\s*[:{]",
         "Code disabled with a constant-false condition.", scope="nontest"),

    # SA10 caps and truncation
    Rule("SA10-sql-limit", "SA10", "P2",
         r"\bLIMIT\s+\d{2,}\b",
         "Fixed SQL LIMIT. If this list feeds export, sync or delete, data past the cap is silently lost.",
         scope="nontest", flags=I),
    Rule("SA10-slice-cap", "SA10", "P3",
         r"\[\s*:\s*\d{2,}\s*\]|\[\s*\.\.\s*\d{2,}\s*\]|\.slice\(\s*0\s*,\s*\d{2,}\s*\)",
         "Fixed slice on content. Confirm truncation is intended and visible; byte slices can split multibyte text.",
         scope="nontest"),
    Rule("SA10-max-constant", "SA10", "P3",
         r"\b(?:max|MAX)_?(?:items|results|rows|chars|len|length|messages|history|turns|context|ITEMS|RESULTS|ROWS|CHARS|LEN|LENGTH|MESSAGES|HISTORY|TURNS|CONTEXT)\w*[\"']?\s*[:=]\s*\d+",
         "Hardcoded cap. Confirm what happens to content past it.", scope="nontest"),
    Rule("SA10-low-max-tokens", "SA10", "P2",
         r"max_?(?:output_?|new_?|completion_?)?tokens[\"']?\s*[:=]\s*\d{1,3}\b",
         "Low output token cap. Responses may be silently truncated.", scope="nontest", flags=I),
    Rule("SA10-agent-output-cap", "SA10", "P3",
         r"max_?(?:output_?|new_?|completion_?)?tokens[\"']?\s*[:=]\s*(?:[1-9]\d{3}|1[0-5]\d{3}|16384)\b",
         "Moderate output token cap (<= 16384) inside a long-context model config. Confirm long reasoning or file-writing turns are not silently truncated.",
         scope="nontest", flags=I,
         file_requires=r"context_?window|max_?model_?len|context_?length"),
    Rule("SA10-greedy-whitespace", "SA10", "P3",
         r"\\s\{2,\}|\\s\+\"?\s*,\s*[\"'] [\"']",
         "Whitespace regex that also matches newlines. Confirm it does not collapse paragraphs.",
         scope="nontest"),
    Rule("SA10-context-drop", "SA10", "P3",
         r"\b(?:history|messages|turns|context|trace|traces|transcript)\w*\.(?:pop\(0\)|shift\(\))",
         "History or trace dropped from the front. Confirm workers still get the context they need.",
         scope="nontest"),

    # SA11 accounting and state
    Rule("SA11-lifetime-sum", "SA11", "P3",
         r"sum\([^)\n]*(?:cost|spend|charge|amount|actual|debit)",
         "Sum over spend. If a stored balance is already net of these, this double counts.",
         scope="nontest", flags=I),
    Rule("SA11-json-mutate", "SA11", "P3",
         r"\.\w*(?:metadata|meta|json|data)\w*\.update\(",
         "In-place mutation of what may be a JSON column. ORMs often need an explicit modified flag.",
         scope="nontest", file_requires=r"sqlalchemy|Column\(|mapped_column|JSONB?|models\.JSONField"),

    # SA12 insecure fallback defaults
    Rule("SA12-placeholder-secret", "SA12", "P0",
         r"(?:api_?key|secret|token|password|passwd)\w*[\"']?\s*[,:=]\s*[\"'](?:your[-_]|change[-_]?me|secret\b|test\b|dummy|default|xxx|placeholder|example)[^\"'\n]*[\"']",
         "Placeholder secret used as a value or default. Fail fast when unset.", scope="nontest", flags=I),
    Rule("SA12-env-secret-default", "SA12", "P0",
         r"(?:getenv|environ\.get)\(\s*[\"'][A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD)[A-Z0-9_]*[\"']\s*,\s*[\"'][^\"'\n]+[\"']",
         "Secret falls back to a literal when the environment variable is unset.", scope="nontest"),
    Rule("SA12-cors-wildcard", "SA12", "P1",
         r"allow_origins\s*=\s*\[\s*[\"']\*[\"']\s*\]|origin\s*:\s*[\"']\*[\"']",
         "Wildcard CORS. Dangerous with credentials.", scope="nontest"),
    Rule("SA12-docs-typo", "SA12", "P2",
         r"\bdoc_url\s*=",
         "Probable typo for docs_url; the framework ignores it and leaves docs enabled.", scope="nontest"),
    Rule("SA12-plain-compare", "SA12", "P2",
         r"(?:==|!=)\s*(?:api_?key|secret|token|expected_key)\b|\b(?:api_?key|secret|token)\s*(?:==|!=)\s*",
         "Secret compared with == instead of a constant-time compare.", scope="nontest", flags=I),

    # SA13 stubs and placeholders
    Rule("SA13-fake-class", "SA13", "P1",
         r"\b(?:class|def|function|const|struct|impl|interface|type)\s+\w*(?:Fake|Dummy|Stub|Mock)\w*",
         "Fake or stub implementation outside tests. Confirm it is not the only implementation the product uses.",
         scope="nontest"),
    Rule("SA13-not-implemented", "SA13", "P2",
         r"NotImplementedError|todo!\(|unimplemented!\(|TODO:?\s*implement|throw new Error\(\s*[\"']not implemented|UnsupportedOperationException\(\s*[\"']not implemented",
         "Unimplemented code path.", scope="nontest", flags=I),
    Rule("SA13-placeholder-copy", "SA13", "P3",
         r"being prepared|reload in a minute|coming soon|warming up",
         "User-facing placeholder promise. Confirm something will actually fulfil it, and that it is never cached.",
         scope="nontest", flags=I),
    Rule("SA13-mock-in-prod", "SA13", "P1",
         r"from\s+unittest\s+import\s+mock|import\s+unittest\.mock|from\s+unittest\.mock\s+import|\bMagicMock\b|jest\.mock\(|\bvi\.mock\(|require\([\"']sinon[\"']\)|from\s+[\"']sinon[\"']|\bfaker\b",
         "Mock library used outside tests.", scope="nontest"),

    # SA14 guard theatre
    Rule("SA14-enforces-false", "SA14", "P1",
         r"enforces?_\w*[\"']?\s*[:=]\s*(?:false|False|0)\b",
         "A guard declares it does not enforce. Prove a real path is governed by it.", scope="nontest", flags=I),
    Rule("SA14-dry-run-default", "SA14", "P2",
         r"\bdry_?run[\"']?\s*[:=]\s*(?:True|true|1)\b",
         "Dry run on by default. Confirm the real path is reachable and the summary does not claim it ran.",
         scope="nontest", flags=I),

    # SA15 test weakening
    Rule("SA15-skip-marker", "SA15", "P2",
         r"@pytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.(?:skip|xfail)\(|\b(?:it|test|describe)\.(?:skip|todo)\(|\bx(?:it|describe|test)\(|#\[ignore\]|@(?:Ignore|Disabled)\b|\bt\.Skip(?:Now|f)?\(|unittest\.skip|@unittest\.expectedFailure",
         "Skipped or expected-failure test. Each needs a reason that still holds.", scope="test"),
    Rule("SA15-trivial-assert", "SA15", "P1",
         r"\bassert\s+True\b|expect\(\s*true\s*\)\.toBe\(\s*true\s*\)|\bassert\s+1\s*==\s*1\b|assertTrue\(\s*True\s*\)|assert!\(\s*true\s*\)",
         "Assertion that cannot fail.", scope="test"),
    Rule("SA15-ci-bypass", "SA15", "P1",
         r"\|\|\s*true\b|continue-on-error:\s*true|allow_failure:\s*true|--passWithNoTests|-k\s+[\"']not\s|--deselect\b|--ignore[= ]\S*tests?\b|--no-fail-on-empty",
         "CI or test runner configured to pass despite failures or to drop tests.", scope="testci"),
    Rule("SA15-wide-tolerance", "SA15", "P3",
         r"\b(?:atol|rtol|abs_tol|rel_tol|tolerance|delta)\s*[:=]\s*(?:0?\.[1-9]\d*|[1-9]\d*(?:\.\d+)?)\b",
         "Wide numeric tolerance. Confirm it was not loosened to make a test pass.", scope="test"),

    # SA16 unverified reports
    Rule("SA16-contextvar-executor", "SA16", "P2",
         r"\.submit\(|run_in_executor\(|ThreadPoolExecutor\(|threading\.Thread\(",
         "Context variables do not cross executor or thread hops by default. Confirm meters and tracers are carried across.",
         scope="nontest", file_requires=r"ContextVar\("),

    # SA17 idle cost
    Rule("SA17-min-instances", "SA17", "P1",
         r"(?:min[-_]?instances|minScale|min_instance_count|minReplicas|min_machines_running)[\"']?\s*[:= ]\s*[\"']?[1-9]",
         "Minimum instances above zero keep processes and their background work alive. Confirm only the live revision has it.",
         scope="any", flags=I),
    Rule("SA17-background-loop", "SA17", "P2",
         r"^\s*while\s+True\s*:",
         "Infinite loop in a service file. Confirm it is budgeted and does not run per process at boot.",
         scope="nontest", file_requires=r"sleep\("),
    Rule("SA17-set-interval", "SA17", "P3",
         r"\bsetInterval\s*\(",
         "Timer loop. Confirm cost when idle.", scope="nontest"),
    Rule("SA17-startup-hook", "SA17", "P3",
         r"on_event\(\s*[\"']startup|\blifespan\b|\bonModuleInit\b|@PostConstruct|\bon_startup\b",
         "Startup hook. Confirm it does not scan tables or start loops in every process.", scope="nontest"),
    Rule("SA17-select-star", "SA17", "P3",
         r"SELECT\s+\*\s+FROM",
         "SELECT * may pull large columns into list views and boot paths.", scope="nontest", flags=I),

    # SA18 deploy and rollback
    Rule("SA18-unverified-deploy", "SA18", "P2",
         r"gcloud\s+run\s+deploy|kubectl\s+apply|fly\s+deploy|vercel\s+(?:deploy|--prod)|wrangler\s+(?:deploy|publish)|heroku\s+container:release|aws\s+ecs\s+update-service",
         "Deploy command with no visible check of the serving revision afterwards.", scope="any",
         file_excludes=r"describe|rollout\s+status|latestReadyRevision|wait-for-service|/health|/version"),
    Rule("SA18-auto-rollback", "SA18", "P2",
         r"\b(?:auto_?)?rollback\w*[\"']?\s*[:=]\s*(?:True|true|1|[\"']auto)",
         "Automatic rollback default. Confirm it cannot move traffic to an unverified revision and that outcomes are reported per step.",
         scope="nontest", flags=I),

    # SA19 plumbing performance
    Rule("SA19-gc-collect", "SA19", "P3",
         r"\bgc\.collect\(\)",
         "Explicit GC call. In a loop this stalls the process.", scope="nontest"),
    Rule("SA19-no-session", "SA19", "P3",
         r"\brequests\.(?:get|post|put|patch)\(",
         "New connection per call. Use a pooled session in hot paths.", scope="nontest"),
    Rule("SA19-ml-pin", "SA19", "P3",
         r"^\s*(?:torch|torchaudio|torchvision|transformers|onnxruntime[\w-]*|tokenizers|ctranslate2|llama[-_]cpp[-_]python|diffusers|accelerate)\s*==\s*[\d.]+",
         "Pinned ML dependency. Document why, and benchmark against current versions.", scope="build"),

    # SA20 scope shrink
    Rule("SA20-scope-words", "SA20", "P3",
         r"(?:#|//|/\*|--)\s*[^\n]*\b(?:for now|temporar(?:y|ily)|simplified|out of scope|left as an exercise|minimal version|placeholder implementation|stubbed|skipping this|not yet wired|wire up later)\b",
         "Comment admits reduced scope. Check the summary or PR does not claim the full version.",
         scope="nontest", flags=I),
]

# Redaction so the scanners never print secrets.
_SECRET_LINE = re.compile(r"(?i)(key|secret|token|passw|bearer|auth|credential|private)")
_QUOTED = re.compile(r"([\"'])([^\"'\n]{6,})\1")
_TOKENISH = re.compile(r"(?=[A-Za-z0-9_\-+/=]*\d)(?=[A-Za-z0-9_\-+/=]*[A-Za-z])[A-Za-z0-9_\-+/=]{24,}")


COMMENT_PREFIXES = ("#", "//", "*", "/*", "--", ";")
COMMENT_OK_CLASSES = {"SA06", "SA13", "SA20"}


def is_comment(line):
    return line.lstrip().startswith(COMMENT_PREFIXES)


def redact(snippet):
    s = snippet
    if _SECRET_LINE.search(s):
        s = _QUOTED.sub(lambda m: m.group(1) + "<redacted>" + m.group(1), s)
    s = _TOKENISH.sub("<redacted>", s)
    s = s.strip()
    if len(s) > 160:
        s = s[:157] + "..."
    return s
