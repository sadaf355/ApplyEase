"""Smoke test for a deployed API. Read-only apart from signing in as the demo candidate.

    python backend/scripts/smoke.py https://your-api.onrender.com

Allows a long first request, because a free-tier server may be asleep.
"""
import json
import sys
import time
import urllib.error
import urllib.request

DEMO = {"email": "asha.verma@example.com", "password": "ApplyEase123!"}


def call(base: str, method: str, path: str, token: str | None = None, body: dict | None = None, timeout: int = 120):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
            return response.status, (json.loads(payload) if payload else None), time.time() - started, dict(response.headers)
    except urllib.error.HTTPError as error:
        payload = error.read()
        try:
            return error.code, json.loads(payload), time.time() - started, dict(error.headers)
        except ValueError:
            return error.code, payload.decode(errors="replace"), time.time() - started, dict(error.headers)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    base = sys.argv[1].rstrip("/")
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = ""):
        print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")
        if not ok:
            failures.append(name)

    status, body, seconds, headers = call(base, "GET", "/health", timeout=180)
    check("health responds", status == 200 and body.get("ok") is True, f"{seconds:.1f}s (long means the server was asleep)")
    check("security headers present", headers.get("X-Content-Type-Options") == "nosniff" and "X-Request-ID" in headers)
    status, body, seconds, _ = call(base, "GET", "/ready")
    check("ready (database reachable)", status == 200 and body.get("ready") is True, json.dumps(body))
    status, body, seconds, _ = call(base, "POST", "/auth/login", body={"email": DEMO["email"], "password": "wrong-password"})
    check("wrong password is rejected, not an error", status == 401)
    status, body, seconds, _ = call(base, "POST", "/auth/login", body=DEMO)
    token = body.get("access_token") if status == 200 else None
    check("demo candidate can sign in", bool(token), f"{seconds:.1f}s")
    if token:
        status, body, _, _ = call(base, "GET", "/jobs/search?q=data", token)
        check("job search returns results", status == 200 and body["total"] >= 1, f"{body.get('total') if status == 200 else status} found")
        status, body, _, _ = call(base, "GET", "/auth/sessions", token)
        check("this device is listed", status == 200 and any(s["current"] for s in body))
        status, body, _, _ = call(base, "GET", "/files", token)
        check("demo resume is listed", status == 200 and any(f["id"] == "demo-resume" for f in body))
        status, _, _, _ = call(base, "GET", "/files/demo-resume/download", token)
        check("demo resume downloads", status == 200)
        status, _, _, _ = call(base, "GET", "/jobs/search?q=data")
        check("search without a token is refused", status == 401)
        status, _, _, _ = call(base, "POST", "/auth/logout", token)
        check("sign-out works", status == 200)
    status, _, _, _ = call(base, "POST", "/__admin__/reset-demo")
    check("admin reset is hidden without its token", status == 404)
    print(f"\n{len(failures)} failed" if failures else "\nAll checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
