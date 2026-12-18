#!/usr/bin/env python3
"""Production preflight checklist for ApplyEase backend."""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from urllib.parse import urlparse


DEV_JWT_DEFAULT = "dev-secret-change-in-production"


@dataclass
class CheckResult:
    name: str
    status: str  # "PASS", "WARN", "FAIL"
    message: str
    fix: str = ""


def run_checks(env: dict[str, str], python_version: tuple[int, int] | None = None) -> list[CheckResult]:
    results: list[CheckResult] = []
    py = python_version or (sys.version_info.major, sys.version_info.minor)

    if py < (3, 13):
        results.append(CheckResult("PYTHON_VERSION", "PASS", f"Python {py[0]}.{py[1]} is below 3.13."))
    else:
        results.append(
            CheckResult(
                "PYTHON_VERSION",
                "WARN",
                f"Python {py[0]}.{py[1]} is 3.13+.",
                "Set PYTHON_VERSION=3.12.7 in Render or keep .python-version at the repo root.",
            )
        )

    environment = env.get("ENVIRONMENT", "").strip().lower()
    if environment == "production":
        results.append(CheckResult("ENVIRONMENT", "PASS", "ENVIRONMENT is production."))
    else:
        results.append(
            CheckResult(
                "ENVIRONMENT",
                "FAIL",
                f"ENVIRONMENT is '{environment or 'unset'}'.",
                "Set ENVIRONMENT=production.",
            )
        )

    db_url = env.get("DATABASE_URL", "").strip()
    if db_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        host = urlparse(db_url).hostname or ""
        if "-pooler" in host:
            results.append(CheckResult("DATABASE_URL", "PASS", "DATABASE_URL is PostgreSQL with a -pooler host."))
        else:
            results.append(
                CheckResult(
                    "DATABASE_URL",
                    "WARN",
                    "DATABASE_URL is PostgreSQL, but host does not contain '-pooler'.",
                    "Use Neon's pooled connection string (-pooler) for DATABASE_URL.",
                )
            )
    else:
        results.append(
            CheckResult(
                "DATABASE_URL",
                "FAIL",
                "DATABASE_URL is not a PostgreSQL URL.",
                "Set DATABASE_URL to your Neon PostgreSQL pooled connection string.",
            )
        )

    db_direct = env.get("DATABASE_URL_DIRECT", "").strip()
    if not db_direct:
        results.append(
            CheckResult(
                "DATABASE_URL_DIRECT",
                "FAIL",
                "DATABASE_URL_DIRECT is not set.",
                "Set DATABASE_URL_DIRECT to your Neon direct (non-pooler) connection string.",
            )
        )
    else:
        direct_host = urlparse(db_direct).hostname or ""
        if "-pooler" in direct_host:
            results.append(
                CheckResult(
                    "DATABASE_URL_DIRECT",
                    "FAIL",
                    "DATABASE_URL_DIRECT host contains '-pooler'.",
                    "Use the direct (non-pooler) Neon connection string for DATABASE_URL_DIRECT.",
                )
            )
        else:
            results.append(CheckResult("DATABASE_URL_DIRECT", "PASS", "DATABASE_URL_DIRECT is set without '-pooler'."))

    jwt_secret = env.get("JWT_SECRET", "")
    if len(jwt_secret) >= 32 and jwt_secret != DEV_JWT_DEFAULT:
        results.append(CheckResult("JWT_SECRET", "PASS", "JWT_SECRET is 32+ characters and non-default."))
    else:
        results.append(
            CheckResult(
                "JWT_SECRET",
                "FAIL",
                "JWT_SECRET is missing, too short, or uses the dev default.",
                "Set JWT_SECRET to a random 32+ character string.",
            )
        )

    for key in ("DISCLOSURE_ENCRYPTION_KEY", "DEMO_RESET_TOKEN"):
        if env.get(key, "").strip():
            results.append(CheckResult(key, "PASS", f"{key} is set."))
        else:
            results.append(
                CheckResult(
                    key,
                    "FAIL",
                    f"{key} is not set.",
                    f"Generate and set {key} in your environment.",
                )
            )

    cors = env.get("CORS_ORIGINS", "").strip()
    origins = [o.strip() for o in cors.split(",") if o.strip()]
    if origins and all(o.startswith("https://") and not o.endswith("/") for o in origins):
        results.append(CheckResult("CORS_ORIGINS", "PASS", "CORS_ORIGINS uses https:// with no trailing slash."))
    else:
        results.append(
            CheckResult(
                "CORS_ORIGINS",
                "FAIL",
                "CORS_ORIGINS is missing, not https://, or has a trailing slash.",
                "Set CORS_ORIGINS to your Vercel URL, e.g. https://applyease.vercel.app (no trailing slash).",
            )
        )

    storage = env.get("STORAGE_BACKEND", "").strip().lower()
    if storage == "db":
        results.append(CheckResult("STORAGE_BACKEND", "PASS", "STORAGE_BACKEND is db."))
    else:
        results.append(
            CheckResult(
                "STORAGE_BACKEND",
                "FAIL",
                f"STORAGE_BACKEND is '{storage or 'unset'}'.",
                "Set STORAGE_BACKEND=db on Render free tier (no persistent disk).",
            )
        )

    return results


def test_connections(env: dict[str, str]) -> list[CheckResult]:
    import psycopg

    out: list[CheckResult] = []
    for key in ("DATABASE_URL", "DATABASE_URL_DIRECT"):
        url = env.get(key, "").strip()
        if not url:
            out.append(CheckResult(f"{key} connect", "FAIL", "URL not set.", f"Set {key} first."))
            continue
        conn_url = url.replace("postgresql+psycopg://", "postgresql://", 1)
        try:
            with psycopg.connect(conn_url, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
            out.append(CheckResult(f"{key} connect", "PASS", "Connected successfully."))
        except Exception as exc:
            out.append(CheckResult(f"{key} connect", "FAIL", f"Connection failed: {exc}", f"Verify {key} credentials and network."))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="ApplyEase production preflight checklist")
    parser.add_argument("--connect", action="store_true", help="Attempt to connect to DATABASE_URL and DATABASE_URL_DIRECT")
    args = parser.parse_args()

    results = run_checks(dict(os.environ))
    if args.connect:
        results.extend(test_connections(dict(os.environ)))

    failed = 0
    for r in results:
        print(f"[{r.status}] {r.name}: {r.message}")
        if r.fix and r.status != "PASS":
            print(f"       Fix: {r.fix}")
        if r.status == "FAIL":
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
