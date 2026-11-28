# Synthetic example. Visible failure instead of a silent cross-boundary fallback.
import hmac
import os


class LocalModelUnavailable(RuntimeError):
    pass


def generate(prompt):
    try:
        return local_llm(prompt)
    except ConnectionError as exc:
        raise LocalModelUnavailable("local model is not running") from exc


def api_key():
    value = os.environ.get("AUTH_API_KEY")
    if not value:
        raise SystemExit("AUTH_API_KEY is required")
    return value


def check(candidate):
    return hmac.compare_digest(candidate.encode(), api_key().encode())


def threads():
    return max(1, (os.cpu_count() or 2) - 1)
