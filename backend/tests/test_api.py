from conftest import GOOD_ANSWERS


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_short_password_login_is_401_not_422(client):
    r = client.post("/auth/login", json={"email": "asha.verma@example.com", "password": "short"})
    assert r.status_code == 401


def test_register_requires_long_password(client):
    r = client.post("/auth/register", json={"email": "new.user@example.com", "password": "short", "name": "N"})
    assert r.status_code == 422


def test_jobs_require_auth(client):
    assert client.get("/jobs").status_code == 401


def test_submit_requires_confirmation_then_succeeds(client, auth):
    assert client.patch("/applications/acme-data/draft", headers=auth, json={"step": 7, "answers": GOOD_ANSWERS}).status_code == 200
    assert client.post("/applications/acme-data/submit", headers=auth, json={}).status_code == 409
    assert client.post("/applications/acme-data/confirm", headers=auth, json={"acknowledge": True}).status_code == 200
    r = client.post("/applications/acme-data/submit", headers=auth, json={})
    assert r.status_code == 200 and r.json()["reference"].startswith("AE-")
    # Submitting again returns the same receipt instead of creating a second one.
    again = client.post("/applications/acme-data/submit", headers=auth, json={})
    assert again.status_code == 200 and again.json()["reference"] == r.json()["reference"]


def test_editing_after_confirmation_requires_confirming_again(client, auth):
    client.patch("/applications/acme-data/draft", headers=auth, json={"step": 7, "answers": GOOD_ANSWERS})
    client.post("/applications/acme-data/confirm", headers=auth, json={"acknowledge": True})
    client.patch("/applications/acme-data/draft", headers=auth, json={"step": 6, "answers": {"why": "A different and sufficiently long answer."}})
    assert client.post("/applications/acme-data/submit", headers=auth, json={}).status_code == 409


def test_submitted_application_cannot_be_edited(client, auth):
    client.patch("/applications/acme-data/draft", headers=auth, json={"step": 7, "answers": GOOD_ANSWERS})
    client.post("/applications/acme-data/confirm", headers=auth, json={"acknowledge": True})
    assert client.post("/applications/acme-data/submit", headers=auth, json={}).status_code == 200
    edit = client.patch("/applications/acme-data/draft", headers=auth, json={"step": 1, "answers": {"name": "Someone Else"}})
    assert edit.status_code == 409
    apps = client.get("/applications", headers=auth).json()
    assert [a["status"] for a in apps if a["jobId"] == "acme-data"] == ["submitted"]


def test_server_validates_answers(client, auth):
    bad = dict(GOOD_ANSWERS, email="not-an-email")
    client.patch("/applications/acme-data/draft", headers=auth, json={"step": 7, "answers": bad})
    r = client.post("/applications/acme-data/confirm", headers=auth, json={"acknowledge": True})
    assert r.status_code == 400 and "email" in r.json()["detail"].lower()


def test_external_jobs_do_not_use_partner_submit(client, auth):
    r = client.post("/applications/orbit-support/confirm", headers=auth, json={"acknowledge": True})
    assert r.status_code == 400


def test_draft_timestamp_is_utc_iso(client, auth):
    r = client.patch("/applications/acme-data/draft", headers=auth, json={"step": 2, "answers": {"name": "Asha Verma"}})
    saved = r.json()["savedAt"]
    assert saved.endswith("+00:00") or saved.endswith("Z")


def test_imported_jobs_are_private_to_their_owner(client, auth):
    posting = "Support Engineer — Example Corp\nRequired: 2 years of support experience. Deadline: 1 December 2026."
    imported = client.post("/jobs/import", headers=auth, json={"text": posting})
    assert imported.status_code == 200
    job_id = imported.json()["job"]["id"]
    assert job_id in [j["id"] for j in client.get("/jobs", headers=auth).json()]

    other = client.post("/auth/register", json={"email": "someone.else@example.com", "password": "another-long-password-1", "name": "Other"})
    if other.status_code == 409:
        other = client.post("/auth/login", json={"email": "someone.else@example.com", "password": "another-long-password-1"})
    headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert job_id not in [j["id"] for j in client.get("/jobs", headers=headers).json()]
    assert client.get(f"/jobs/{job_id}", headers=headers).status_code == 404


def test_hyphenated_title_survives_import_fallback(client, auth):
    posting = "Full-Stack Developer — Example Corp\nRequired: React and Python experience."
    job = client.post("/jobs/import", headers=auth, json={"text": posting}).json()["job"]
    assert job["title"] == "Full-Stack Developer"


def test_analyze_without_ai_returns_fallback(client, auth):
    r = client.post("/jobs/acme-data/analyze", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "fallback"


def test_disclosure_is_off_by_default_and_round_trips(client, auth):
    assert client.get("/settings/disclosure", headers=auth).json()["enabled"] is False
    client.put("/settings/disclosure", headers=auth, json={"enabled": True, "payload": {"note": "x"}})
    got = client.get("/settings/disclosure", headers=auth).json()
    assert got["enabled"] is True and got["payload"] == {"note": "x"}


def test_search_filters_and_paginates(client, auth):
    everything = client.get("/jobs/search", headers=auth).json()
    assert everything["total"] >= 3 and everything["page"] == 1
    data = client.get("/jobs/search?q=data", headers=auth).json()
    assert data["total"] >= 1 and all("data" in (j["title"] + j["company"] + j["summary"] + " ".join(j["skills"])).lower() for j in data["items"])
    page = client.get("/jobs/search?page=1&page_size=1", headers=auth).json()
    assert len(page["items"]) == 1 and page["total"] == everything["total"]
    assert page["items"][0]["id"] != client.get("/jobs/search?page=2&page_size=1", headers=auth).json()["items"][0]["id"]


def test_search_treats_wildcards_literally_and_validates_paging(client, auth):
    assert client.get("/jobs/search?q=%25", headers=auth).json()["total"] == 0
    assert client.get("/jobs/search?q=_", headers=auth).json()["total"] == 0
    assert client.get("/jobs/search?page=0", headers=auth).status_code == 422
    assert client.get("/jobs/search?page_size=500", headers=auth).status_code == 422


def test_search_respects_job_privacy(client, auth):
    posting = "Quokka Wrangler — Hidden Corp\nRequired: patience with quokkas. Deadline: 1 December 2026."
    client.post("/jobs/import", headers=auth, json={"text": posting})
    assert client.get("/jobs/search?q=quokka", headers=auth).json()["total"] == 1
    other = client.post("/auth/register", json={"email": "search.other@example.com", "password": "another-long-password-1", "name": "S"})
    if other.status_code == 409:
        other = client.post("/auth/login", json={"email": "search.other@example.com", "password": "another-long-password-1"})
    headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get("/jobs/search?q=quokka", headers=headers).json()["total"] == 0


def test_feed_is_off_by_default(client, auth):
    status = client.get("/jobs/feed/status", headers=auth).json()
    assert status["enabled"] is False and status["lastSyncedAt"] is None
    assert client.post("/jobs/feed/refresh", headers=auth).status_code == 400


def _login(client, password="ApplyEase123!"):
    r = client.post("/auth/login", json={"email": "asha.verma@example.com", "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def _bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_two_devices_can_be_signed_in_at_once(client, auth):
    second = _login(client)
    assert client.get("/jobs", headers=auth).status_code == 200
    assert client.get("/jobs", headers=_bearer(second)).status_code == 200
    sessions = client.get("/auth/sessions", headers=auth).json()
    assert len(sessions) >= 2 and sum(1 for s in sessions if s["current"]) == 1


def test_revoking_a_device_ends_only_that_session(client, auth):
    other = _login(client)
    other_id = next(s["id"] for s in client.get("/auth/sessions", headers=_bearer(other)).json() if s["current"])
    assert client.delete(f"/auth/sessions/{other_id}", headers=auth).status_code == 200
    assert client.get("/jobs", headers=_bearer(other)).status_code == 401
    assert client.get("/jobs", headers=auth).status_code == 200
    assert client.delete("/auth/sessions/does-not-exist", headers=auth).status_code == 404


def test_logout_ends_only_this_device(client, auth):
    other = _login(client)
    assert client.post("/auth/logout", headers=auth).status_code == 200
    assert client.get("/jobs", headers=auth).status_code == 401
    assert client.get("/jobs", headers=_bearer(other)).status_code == 200


def test_logout_all_ends_every_device(client, auth):
    other = _login(client)
    assert client.post("/auth/logout-all", headers=auth).status_code == 200
    assert client.get("/jobs", headers=auth).status_code == 401
    assert client.get("/jobs", headers=_bearer(other)).status_code == 401


def test_refresh_rotates_and_a_second_tab_gets_a_short_grace_period(client):
    first = _login(client)
    second = client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200 and second.json()["refresh_token"] != first["refresh_token"]
    # Another tab still holding the previous token, a moment later, is not signed out.
    assert client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token": "garbage"}).status_code == 401


def test_reusing_an_old_refresh_token_later_ends_the_session(client):
    from datetime import timedelta

    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import UserSession, now_utc

    first = _login(client)
    second = client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]}).json()
    with SessionLocal() as db:  # pretend the rotation happened an hour ago, outside the grace window
        for row in db.scalars(select(UserSession)).all():
            if row.rotated_at:
                row.rotated_at = now_utc() - timedelta(hours=1)
        db.commit()
    assert client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401
    # The session is gone, so the newest tokens stop working too.
    assert client.post("/auth/refresh", json={"refresh_token": second["refresh_token"]}).status_code == 401
    assert client.get("/jobs", headers=_bearer(second)).status_code == 401


def test_session_list_never_exposes_token_material(client, auth):
    for session in client.get("/auth/sessions", headers=auth).json():
        assert set(session) == {"id", "device", "createdAt", "lastUsedAt", "current"}


def test_ready_reports_database_and_uploads(client):
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json() == {"ready": True, "checks": {"database": "ok", "uploads": "ok"}}


def test_every_response_carries_a_request_id(client):
    assert client.get("/health").headers.get("x-request-id")
    assert client.get("/health", headers={"X-Request-ID": "abc123"}).headers["x-request-id"] == "abc123"


def test_repeated_failed_logins_are_throttled(client):
    for _ in range(8):
        assert client.post("/auth/login", json={"email": "throttle.me@example.com", "password": "wrong-password"}).status_code == 401
    assert client.post("/auth/login", json={"email": "throttle.me@example.com", "password": "wrong-password"}).status_code == 429


def test_security_headers_are_set(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"


def test_registration_is_rate_limited_per_address(client, monkeypatch):
    from app import main

    main.throttle.clear()
    monkeypatch.setattr(main.settings, "register_per_hour", 2)
    codes = [
        client.post("/auth/register", json={"email": f"ratelimit{i}@example.com", "password": "a-long-password-123", "name": "R"}).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 429]
    main.throttle.clear()


def test_sign_ups_can_be_capped(client, monkeypatch):
    from app import main

    main.throttle.clear()
    monkeypatch.setattr(main.settings, "max_users", 1)
    r = client.post("/auth/register", json={"email": "capped@example.com", "password": "a-long-password-123", "name": "C"})
    assert r.status_code == 403 and "demo candidate" in r.json()["detail"]


def test_admin_reset_is_invisible_without_the_token(client):
    assert client.post("/__admin__/reset-demo").status_code == 404
    assert client.post("/__admin__/reset-demo", headers={"X-Admin-Token": "wrong"}).status_code == 404


def test_admin_reset_clears_the_demo_candidate_but_keeps_the_demo_resume(client, auth):
    from conftest import GOOD_ANSWERS

    client.patch("/applications/acme-data/draft", headers=auth, json={"step": 3, "answers": GOOD_ANSWERS})
    pdf = b"%PDF-1.4\ntrailer<<>>\n%%EOF\n"
    assert client.post("/files/resume", headers=auth, files={"file": ("extra.pdf", pdf, "application/pdf")}).status_code == 200
    r = client.post("/__admin__/reset-demo", headers={"X-Admin-Token": "test-admin"})
    assert r.status_code == 200 and r.json()["demoReset"] is True
    assert client.get("/applications", headers=auth).json() == []
    assert [f["id"] for f in client.get("/files", headers=auth).json()] == ["demo-resume"]


def test_stale_accounts_are_purged(client):
    from datetime import timedelta

    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import User, now_utc

    created = client.post("/auth/register", json={"email": "stale.account@example.com", "password": "a-long-password-123", "name": "S"})
    assert created.status_code == 200
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "stale.account@example.com"))
        user.created_at = now_utc() - timedelta(days=90)
        db.commit()
    r = client.post("/__admin__/reset-demo", headers={"X-Admin-Token": "test-admin"})
    assert r.status_code == 200 and r.json()["purgedAccounts"] >= 1
    assert client.post("/auth/login", json={"email": "stale.account@example.com", "password": "a-long-password-123"}).status_code == 401


def test_resumes_can_live_in_the_database(client, auth, monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "storage_backend", "db")
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    info = client.post("/files/resume", headers=auth, files={"file": ("Db Resume.pdf", pdf, "application/pdf")}).json()
    got = client.get(f"/files/{info['id']}/download", headers=auth)
    assert got.status_code == 200 and got.content == pdf
    assert "Db%20Resume.pdf" in got.headers["content-disposition"]
    assert client.delete(f"/files/{info['id']}", headers=auth).status_code == 200
    assert client.get(f"/files/{info['id']}/download", headers=auth).status_code == 404


def test_ready_reports_ok_with_database_storage(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "storage_backend", "db")
    assert client.get("/ready").json() == {"ready": True, "checks": {"database": "ok", "uploads": "ok"}}
