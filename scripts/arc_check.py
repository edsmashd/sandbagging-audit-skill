#!/usr/bin/env python3
"""Read-only checks against the ARC Check API (https://arc-check-api.fly.dev).

Verifies Open Alignment Values, public record entries, door filing
receipts, and usage-receipt lines. GET only; no credentials; stdlib only.

Usage:
    python scripts/arc_check.py health
    python scripts/arc_check.py value <value_id>
    python scripts/arc_check.py record <entry_id>
    python scripts/arc_check.py filing <filing_id> <sha256:digest>
    python scripts/arc_check.py receipt-line "<the line>"

Exit code 0 when the check returns its positive status (verified /
agree / valid), 1 otherwise, 2 on usage or transport errors. The full
JSON answer is printed either way: the answer is the evidence.
"""

import json
import sys
import urllib.parse
import urllib.request

BASE = "https://arc-check-api.fly.dev"
POSITIVE = {"verified", "agree", "valid"}


def get(path, params=None):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {"status": "http_error", "code": e.code}
    except Exception as e:  # transport failure is not a verification
        print(f"transport error (not a verification): {e}", file=sys.stderr)
        sys.exit(2)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "health":
        _, body = get("/healthz")
        print(json.dumps(body, indent=2))
        return 0 if body.get("status") == "ok" else 1
    if cmd == "value" and len(argv) == 3:
        _, body = get("/v1/verify/value", {"id": argv[2]})
    elif cmd == "record" and len(argv) == 3:
        _, body = get("/v1/verify/record-entry", {"id": argv[2]})
    elif cmd == "filing" and len(argv) == 4:
        _, body = get("/v1/verify/filing", {"id": argv[2], "digest": argv[3]})
    elif cmd == "receipt-line" and len(argv) == 3:
        _, body = get("/v1/verify/receipt-line", {"line": argv[2]})
    else:
        print(__doc__)
        return 2
    print(json.dumps(body, indent=2))
    return 0 if body.get("status") in POSITIVE else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
