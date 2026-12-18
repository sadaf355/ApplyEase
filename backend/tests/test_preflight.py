from scripts.preflight import run_checks


def _valid_env() -> dict[str, str]:
    return {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://user:pass@ep-cool-123-pooler.us-east-2.aws.neon.tech/neondb",
        "DATABASE_URL_DIRECT": "postgresql://user:pass@ep-cool-123.us-east-2.aws.neon.tech/neondb",
        "JWT_SECRET": "a" * 32,
        "DISCLOSURE_ENCRYPTION_KEY": "some-fernet-key",
        "DEMO_RESET_TOKEN": "some-reset-token",
        "CORS_ORIGINS": "https://applyease.vercel.app",
        "STORAGE_BACKEND": "db",
    }


def test_preflight_passes_with_valid_prod_env():
    results = run_checks(_valid_env(), python_version=(3, 12))
    assert all(r.status == "PASS" for r in results)


def test_preflight_warns_on_python_313_and_non_pooler_primary():
    env = _valid_env()
    env["DATABASE_URL"] = "postgresql://user:pass@ep-cool-123.us-east-2.aws.neon.tech/neondb"
    results = {r.name: r for r in run_checks(env, python_version=(3, 14))}
    assert results["PYTHON_VERSION"].status == "WARN"
    assert results["DATABASE_URL"].status == "WARN"


def test_preflight_fails_on_missing_secrets_and_bad_cors():
    results = {r.name: r for r in run_checks({"ENVIRONMENT": "development", "CORS_ORIGINS": "http://localhost:5173/"}, python_version=(3, 12))}
    assert results["ENVIRONMENT"].status == "FAIL"
    assert results["JWT_SECRET"].status == "FAIL"
    assert results["CORS_ORIGINS"].status == "FAIL"
    assert results["STORAGE_BACKEND"].status == "FAIL"
