import asyncio
import logging
import re
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from urllib.parse import quote

from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Text, cast, delete, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .ai import analyze_with_claude
from .config import get_settings
from .crypto import decrypt_json, encrypt_json
from .db import Base, SessionLocal, engine, get_db
from .feeds import FEED_SOURCE_LABEL, FEED_SOURCE_URL, fetch_arbeitnow, map_arbeitnow
from .migrate import run_migrations
from .models import (
    Answer, Application, Disclosure, FileBlob, Job, JobAnalysis, Meta, Profile, StoredFile, Submission, User, UserSession, now_utc,
)
from .schemas import (
    AnalyzeIn,
    ConfirmIn,
    DisclosureIn,
    DraftIn,
    LoginRequest,
    ProfileIn,
    RefreshRequest,
    RegisterRequest,
    SubmitIn,
    TokenResponse,
)
from .security import access_token, decode_claims, hash_password, new_reference, refresh_token, token_hash, verify_password
from .seed import demo_profile_data, seed
from .storage import delete_stored, read_upload, resolve_path, upload_root, write_local
from .throttle import build_throttle

settings = get_settings()
logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("applyease")
throttle = build_throttle(settings.redis_url)

LIST_FIELDS = ("skills", "required", "preferred", "responsibilities", "process")
SCALAR_FIELDS = ("title", "company", "location", "type")


# --------------------------------------------------------------------------- startup


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.environment.lower() == "production" and settings.storage_backend == "local":
        logger.warning("STORAGE_BACKEND=local in production: uploaded files are lost on hosts with an ephemeral disk. Use STORAGE_BACKEND=db.")
    if settings.auto_migrate:
        run_migrations()
    else:
        Base.metadata.create_all(bind=engine)
    if settings.auto_seed:
        with SessionLocal() as db:
            seed(db)
    if settings.feed_enabled:
        asyncio.create_task(_startup_feed_sync())  # never blocks startup; failures are logged
    yield


app = FastAPI(title="ApplyEase API", version="1.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
bearer = HTTPBearer(auto_error=False)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """One line per request: id, method, path, status, time. Never bodies, query strings, tokens or addresses."""
    request_id = request.headers.get("x-request-id") or secrets.token_hex(8)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request id=%s method=%s path=%s failed", request_id, request.method, request.url.path)
        raise
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    logger.info(
        "request id=%s method=%s path=%s status=%s ms=%.1f",
        request_id, request.method, request.url.path, response.status_code, (time.perf_counter() - started) * 1000,
    )
    return response


# --------------------------------------------------------------------------- helpers


def iso(value: datetime | None) -> str | None:
    """ISO-8601 in UTC. SQLite returns naive datetimes; treat those as UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def current_claims(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        claims = decode_claims(credentials.credentials, "access")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")
    if not claims.get("sid"):
        raise HTTPException(status_code=401, detail="Your session has ended. Please sign in again.")
    return claims


def current_user(claims: dict = Depends(current_claims), db: Session = Depends(get_db)) -> User:
    session = db.get(UserSession, claims["sid"])
    if not session or session.user_id != claims["uid"] or _aware(session.expires_at) <= now_utc():
        raise HTTPException(status_code=401, detail="Your session has ended. Please sign in again.")
    user = db.get(User, claims["uid"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def user_payload(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name}


def _device_name(user_agent: str | None) -> str:
    ua = (user_agent or "").lower()
    browser = next((n for k, n in (("edg/", "Edge"), ("opr/", "Opera"), ("firefox", "Firefox"), ("chrome", "Chrome"), ("safari", "Safari")) if k in ua), "Browser")
    system = next((n for k, n in (("iphone", "iPhone"), ("ipad", "iPad"), ("android", "Android"), ("windows", "Windows"), ("mac os", "macOS"), ("linux", "Linux")) if k in ua), "unknown system")
    return f"{browser} on {system}"


def _prune_sessions(db: Session, user_id: int) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id, UserSession.expires_at <= now_utc()))
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user_id).order_by(UserSession.last_used_at.desc())).all()
    for old in rows[max(settings.max_sessions_per_user - 1, 0):]:
        db.delete(old)


def issue_tokens(user: User, db: Session, device: str, session: UserSession | None = None) -> TokenResponse:
    """Create (or rotate) the session for one device and return fresh tokens for it."""
    now = now_utc()
    expires = now + timedelta(days=settings.refresh_token_days)
    if session is None:
        _prune_sessions(db, user.id)
        session = UserSession(id=secrets.token_hex(16), user_id=user.id, refresh_hash="", device=device[:200], created_at=now, last_used_at=now, expires_at=expires)
        db.add(session)
    at = access_token(user.id, session.id)
    rt = refresh_token(user.id, session.id)
    if session.refresh_hash:
        session.prev_refresh_hash = session.refresh_hash
        session.rotated_at = now
    session.refresh_hash = token_hash(rt)
    session.last_used_at = now
    session.expires_at = expires
    db.commit()
    return TokenResponse(access_token=at, refresh_token=rt, user=user_payload(user))


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


LOGIN_WINDOW_SECONDS, LOGIN_MAX_FAILURES = 600, 8
AI_WINDOW_SECONDS, AI_MAX_CALLS = 60, 20


def _check_login_throttle(key: str) -> None:
    if throttle.count(f"login:{key}", LOGIN_WINDOW_SECONDS) >= LOGIN_MAX_FAILURES:
        raise HTTPException(429, "Too many failed sign-in attempts. Please wait a few minutes and try again.")


def _ai_allowed(user_id: int) -> bool:
    if settings.ai_daily_limit and throttle.hit("ai:daily", 86400) > settings.ai_daily_limit:
        return False  # the shared daily budget is spent: fall back to the no-AI path
    return throttle.hit(f"ai:{user_id}", AI_WINDOW_SECONDS) <= AI_MAX_CALLS


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def visible_job(db: Session, user: User, job_id: str) -> Job:
    """Shared demo jobs (owner NULL) plus the user's own imported jobs."""
    job = db.get(Job, job_id)
    if not job or (job.owner_id is not None and job.owner_id != user.id):
        raise HTTPException(404, "Job not found")
    return job


def job_out(j: Job) -> dict:
    return {
        "id": j.id,
        "title": j.title,
        "company": j.company,
        "location": j.location,
        "type": j.type,
        "summary": j.summary,
        "originalText": j.original_text,
        "skills": j.skills,
        "required": j.required,
        "preferred": j.preferred,
        "responsibilities": j.responsibilities,
        "process": j.process,
        "deadline": j.deadline,
        "source": j.source,
        "applyMode": j.apply_mode,
        "form": j.form,
        "sourceSpans": j.source_spans or {},
        "applyUrl": j.apply_url,
    }


def merged_job_out(j: Job, analysis: dict | None) -> dict:
    """Job as shown in Job Lens: validated AI claims override the stored fields.

    Shared demo jobs are never rewritten by one user's analysis; the merge is
    applied only to the response. Empty AI lists never erase stored content.
    """
    out = job_out(j)
    if not analysis or not analysis.get("grounded"):
        return out
    for field in SCALAR_FIELDS:
        if analysis.get(field):
            out[field] = analysis[field]
    if analysis.get("summary"):
        out["summary"] = analysis["summary"]
    for field in LIST_FIELDS:
        if analysis.get(field):
            out[field] = analysis[field]
    if analysis.get("deadline") is not None:
        out["deadline"] = analysis["deadline"]
    out["sourceSpans"] = analysis.get("sourceSpans", {})
    return out


def persist_analysis(j: Job, analysis: dict) -> None:
    """Write validated AI output onto a job. Only called for the owner's own jobs."""
    merged = merged_job_out(j, analysis)
    for field in SCALAR_FIELDS:
        setattr(j, field, merged[field])
    j.summary = merged["summary"]
    for field in LIST_FIELDS:
        setattr(j, field, merged[field])
    j.deadline = merged["deadline"]
    j.source_spans = merged["sourceSpans"]


# --------------------------------------------------------------------------- answer validation

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
URL_RE = re.compile(r"^https?://\S+$", re.I)


def phone_ok(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    return (
        len(digits) == 10
        or (len(digits) == 11 and digits.startswith("0"))
        or (len(digits) == 12 and digits.startswith("91"))
    )


def basic_external_form() -> list[dict]:
    return [
        {"key": "name", "label": "What is your full name?", "hint": "Use your full name.", "type": "text", "required": True, "prefillKey": "name"},
        {"key": "email", "label": "What email should the employer use?", "hint": "Use an address you check regularly.", "type": "email", "required": True, "prefillKey": "email"},
        {"key": "resume", "label": "Which resume should we use?", "hint": "Choose your resume file. This demo build records only the file name; the file itself is not uploaded.", "type": "file", "required": True, "prefillKey": "resume", "accept": ".pdf,.doc,.docx"},
        {"key": "why", "label": "Why are you interested in this role?", "hint": "Explain briefly.", "type": "textarea", "required": False},
    ]


def validate_answers(job: Job, answers: dict[str, str]) -> list[str]:
    """Server-side mirror of the client rules, so the API cannot be bypassed."""
    problems: list[str] = []
    for step in job.form or basic_external_form():
        key, label = step.get("key", ""), step.get("label", step.get("key", "this question"))
        value = (answers.get(key) or "").strip()
        if not value:
            if step.get("required"):
                problems.append(f"{label} Please answer this question.")
            continue
        kind = step.get("type")
        rules = step.get("validation") or {}
        if kind == "email" and not EMAIL_RE.match(value):
            problems.append(f"{label} The email address does not look right.")
        elif kind == "tel" and not phone_ok(value):
            problems.append(f"{label} Enter a 10-digit phone number.")
        elif kind == "choice" and step.get("choices") and value not in step["choices"]:
            problems.append(f"{label} Please choose one of the listed answers.")
        elif rules.get("minLength") and len(value) < int(rules["minLength"]):
            problems.append(f"{label} Please write at least {rules['minLength']} characters.")
        elif rules.get("url") and not URL_RE.match(value):
            problems.append(f"{label} Enter a full link starting with https://.")
    return problems


def file_problems(db: Session, user_id: int, job: Job, answers: dict[str, str]) -> list[str]:
    """A file question is only answered when it points at a file this user actually uploaded."""
    problems: list[str] = []
    for step in job.form or basic_external_form():
        if step.get("type") != "file":
            continue
        key, label = step.get("key", ""), step.get("label", "Resume")
        value = (answers.get(key) or "").strip()
        file_id = (answers.get(f"{key}__file") or "").strip()
        if not value and not step.get("required"):
            continue
        if not file_id:
            problems.append(f"{label} Please upload your resume file.")
            continue
        record = db.get(StoredFile, file_id)
        if not record or record.user_id != user_id:
            problems.append(f"{label} That file is no longer available. Please upload it again.")
    return problems


def require_valid_answers(job: Job, application: Application, db: Session, user_id: int) -> None:
    answers = {x.key: x.value for x in application.answers}
    problems = validate_answers(job, answers) + file_problems(db, user_id, job, answers)
    if problems:
        extra = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        raise HTTPException(400, f"Some answers need attention: {problems[0]}{extra}")


# --------------------------------------------------------------------------- health / test support


@app.get("/health")
def health():
    return {"ok": True, "model": settings.anthropic_model, "ai_configured": bool(settings.anthropic_api_key), "database": engine.dialect.name}


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    """Readiness: can this instance actually serve requests? (Liveness is /health.)"""
    checks: dict[str, str] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    if settings.storage_backend == "db":
        checks["uploads"] = "ok"  # files live in the database, which is checked above
    else:
        try:
            probe = upload_root() / ".ready-check"
            probe.write_text("ok")
            probe.unlink(missing_ok=True)
            checks["uploads"] = "ok"
        except Exception:
            checks["uploads"] = "error"
    if settings.redis_url:
        checks["redis"] = "ok" if throttle.ping() else "error"
    is_ready = all(value == "ok" for value in checks.values())
    return JSONResponse({"ready": is_ready, "checks": checks}, status_code=200 if is_ready else 503)


@app.post("/__admin__/reset-demo")
def reset_demo(x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Daily housekeeping for a public demo: wipe what visitors did as the demo candidate and delete stale accounts.
    The endpoint is invisible (404) unless DEMO_RESET_TOKEN is set and matches."""
    if not settings.demo_reset_token or not x_admin_token or not secrets.compare_digest(x_admin_token, settings.demo_reset_token):
        raise HTTPException(status_code=404, detail="Not found")
    summary = {"demoReset": False, "purgedAccounts": 0}
    demo_email = settings.demo_email.lower()
    demo = db.scalar(select(User).where(User.email == demo_email))
    if demo:
        for application in db.scalars(select(Application).where(Application.user_id == demo.id)).all():
            db.delete(application)
        db.execute(delete(JobAnalysis).where(JobAnalysis.job_id.in_(select(Job.id).where(Job.owner_id == demo.id))))
        db.execute(delete(Job).where(Job.owner_id == demo.id))
        db.execute(delete(Disclosure).where(Disclosure.user_id == demo.id))
        for record in db.scalars(select(StoredFile).where(StoredFile.user_id == demo.id, StoredFile.id != "demo-resume")).all():
            delete_stored(record.storage_key)
            db.execute(delete(FileBlob).where(FileBlob.file_id == record.id))
            db.delete(record)
        profile = db.scalar(select(Profile).where(Profile.user_id == demo.id))
        if profile:
            profile.data = demo_profile_data(demo.email)
        summary["demoReset"] = True
    cutoff = now_utc() - timedelta(days=settings.purge_accounts_after_days)
    for user in db.scalars(select(User).where(User.created_at < cutoff, User.email != demo_email)).all():
        erase_user(db, user)
        summary["purgedAccounts"] += 1
    db.commit()
    return summary


@app.post("/__test__/reset")
def test_reset(x_test_reset_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Reset per-user state for automated tests. Disabled unless a token is configured."""
    if not settings.test_reset_token or x_test_reset_token != settings.test_reset_token:
        raise HTTPException(status_code=404, detail="Not found")
    db.execute(delete(Submission))
    db.execute(delete(Answer))
    db.execute(delete(Application))
    db.execute(delete(JobAnalysis))
    db.execute(delete(Disclosure))
    db.execute(delete(Job).where(Job.owner_id.is_not(None)))
    demo = db.scalar(select(User).where(User.email == settings.demo_email.lower()))
    if demo:
        profile = db.scalar(select(Profile).where(Profile.user_id == demo.id))
        if profile:
            profile.data = demo_profile_data(demo.email)
    db.commit()
    throttle.clear()
    return {"ok": True}


# --------------------------------------------------------------------------- auth


@app.post("/auth/register", response_model=TokenResponse)
def register(req: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if throttle.hit(f"register:{_client_ip(request)}", 3600) > settings.register_per_hour:
        raise HTTPException(429, "Too many sign-ups from this network. Please try again later, or use the demo candidate.")
    if settings.max_users and (db.scalar(select(func.count()).select_from(User)) or 0) >= settings.max_users:
        raise HTTPException(403, "Sign-ups are closed on this demo. Use the demo candidate to try it.")
    email = req.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with that email already exists")
    user = User(email=email, name=(req.name or email.split("@")[0]).strip(), password_hash=hash_password(req.password))
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, data={"name": user.name, "email": user.email}))
    db.commit()
    return issue_tokens(user, db, _device_name(request.headers.get("user-agent")))


@app.post("/auth/login", response_model=TokenResponse)
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = req.email.lower().strip()
    _check_login_throttle(email)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(req.password, user.password_hash):
        throttle.hit(f"login:{email}", LOGIN_WINDOW_SECONDS)
        raise HTTPException(401, "Invalid email or password")
    throttle.reset(f"login:{email}")
    return issue_tokens(user, db, _device_name(request.headers.get("user-agent")))


@app.post("/auth/refresh", response_model=TokenResponse)
def refresh(req: RefreshRequest, db: Session = Depends(get_db)):
    try:
        claims = decode_claims(req.refresh_token, "refresh")
    except Exception:
        raise HTTPException(401, "Invalid refresh token")
    session = db.get(UserSession, claims.get("sid")) if claims.get("sid") else None
    if not session or session.user_id != claims["uid"]:
        raise HTTPException(401, "Refresh token revoked")
    if _aware(session.expires_at) <= now_utc():
        db.delete(session)
        db.commit()
        raise HTTPException(401, "Your session has expired. Please sign in again.")
    presented = token_hash(req.refresh_token)
    recently_rotated = (
        session.prev_refresh_hash is not None
        and presented == session.prev_refresh_hash
        and session.rotated_at is not None
        and (now_utc() - _aware(session.rotated_at)).total_seconds() <= settings.refresh_grace_seconds
    )
    if presented != session.refresh_hash and not recently_rotated:
        # An old token came back after rotation: assume it was copied, and end this device's session.
        db.delete(session)
        db.commit()
        raise HTTPException(401, "Refresh token reuse detected. Please sign in again.")
    user = db.get(User, claims["uid"])
    if not user:
        raise HTTPException(401, "User not found")
    return issue_tokens(user, db, session.device, session)


@app.post("/auth/logout")
def logout(claims: dict = Depends(current_claims), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Sign out this device only."""
    db.execute(delete(UserSession).where(UserSession.id == claims["sid"], UserSession.user_id == user.id))
    db.commit()
    return {"ok": True}


@app.post("/auth/logout-all")
def logout_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Sign out every device, including this one."""
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
    return {"ok": True}


@app.get("/auth/sessions")
def list_sessions(claims: dict = Depends(current_claims), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user.id).order_by(UserSession.last_used_at.desc())).all()
    return [
        {"id": s.id, "device": s.device, "createdAt": iso(s.created_at), "lastUsedAt": iso(s.last_used_at), "current": s.id == claims["sid"]}
        for s in rows
    ]


@app.delete("/auth/sessions/{session_id}")
def revoke_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    session = db.get(UserSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(404, "Session not found")
    db.delete(session)
    db.commit()
    return {"revoked": True}


def erase_user(db: Session, user: User) -> None:
    """Remove a user and everything stored for them. The caller commits."""
    for application in db.scalars(select(Application).where(Application.user_id == user.id)).all():
        db.delete(application)  # cascades to answers and submission
    db.execute(delete(Disclosure).where(Disclosure.user_id == user.id))
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    for record in db.scalars(select(StoredFile).where(StoredFile.user_id == user.id)).all():
        delete_stored(record.storage_key)
        db.execute(delete(FileBlob).where(FileBlob.file_id == record.id))
        db.delete(record)
    db.execute(delete(Profile).where(Profile.user_id == user.id))
    db.execute(delete(JobAnalysis).where(JobAnalysis.job_id.in_(select(Job.id).where(Job.owner_id == user.id))))
    db.execute(delete(Job).where(Job.owner_id == user.id))
    db.delete(user)


@app.delete("/account")
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete the signed-in user and everything stored for them."""
    erase_user(db, user)
    db.commit()
    return {"deleted": True}


# --------------------------------------------------------------------------- profile


@app.get("/profile")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Profile).where(Profile.user_id == user.id))
    return p.data if p else {}


@app.patch("/profile")
def patch_profile(req: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Profile).where(Profile.user_id == user.id))
    if not p:
        p = Profile(user_id=user.id, data={})
        db.add(p)
    p.data = req.data
    db.commit()
    return p.data


# --------------------------------------------------------------------------- files (resume upload)


def file_out(record: StoredFile) -> dict:
    return {
        "id": record.id,
        "name": record.original_name,
        "size": record.size,
        "contentType": record.content_type,
        "uploadedAt": iso(record.created_at),
    }


def owned_file(db: Session, user: User, file_id: str) -> StoredFile:
    record = db.get(StoredFile, file_id)
    if not record or record.user_id != user.id:
        raise HTTPException(404, "File not found")
    return record


@app.post("/files/resume")
async def upload_resume(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(StoredFile).where(StoredFile.user_id == user.id)) or 0
    if count >= settings.max_files_per_user:
        raise HTTPException(400, "You have reached the file limit. Remove an old resume first.")
    if throttle.hit(f"upload:{user.id}", 3600) > settings.upload_per_hour:
        raise HTTPException(429, "Too many uploads. Please try again later.")
    data, content_type, name = await read_upload(file)
    file_id = secrets.token_hex(16)
    key = "db" if settings.storage_backend == "db" else write_local(user.id, data, name)
    record = StoredFile(
        id=file_id, user_id=user.id, kind="resume", original_name=name,
        content_type=content_type, size=len(data), storage_key=key,
    )
    db.add(record)
    if key == "db":
        db.flush()
        db.add(FileBlob(file_id=file_id, data=data))
    db.commit()
    return file_out(record)


@app.get("/files")
def list_files(user: User = Depends(current_user), db: Session = Depends(get_db)):
    records = db.scalars(select(StoredFile).where(StoredFile.user_id == user.id).order_by(StoredFile.created_at.desc())).all()
    return [file_out(r) for r in records]


@app.get("/files/{file_id}/download")
def download_file(file_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    record = owned_file(db, user, file_id)
    if record.storage_key == "db":
        blob = db.get(FileBlob, record.id)
        if not blob:
            raise HTTPException(404, "File not found")
        return Response(
            content=blob.data,
            media_type=record.content_type,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(record.original_name)}"},
        )
    path = resolve_path(record.storage_key)
    if not path.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(path, media_type=record.content_type, filename=record.original_name)


@app.delete("/files/{file_id}")
def delete_file(file_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    record = owned_file(db, user, file_id)
    delete_stored(record.storage_key)
    db.execute(delete(FileBlob).where(FileBlob.file_id == record.id))
    db.delete(record)
    db.commit()
    return {"deleted": True}


# --------------------------------------------------------------------------- jobs / Job Lens


def first_line(value: str) -> str:
    return next((x.strip() for x in value.splitlines() if x.strip()), "")


def simple_summary(value: str) -> str:
    return re.split(r"(?<=[.!?])\s+", value.strip())[0][:400]


def split_title_company(line: str) -> tuple[str, str]:
    # Only split on a spaced separator, so "Full-Stack Developer" stays intact.
    for separator in (" — ", " – ", " - ", " | ", " at "):
        if separator in line:
            title, company = line.split(separator, 1)
            return title.strip()[:120], company.strip()[:120]
    return line.strip()[:120], "User-provided employer"


def heuristic_analysis(source: str) -> dict:
    """Plain keyword extraction used when AI is unavailable. Never claims to be grounded."""
    lines = [x.strip() for x in source.splitlines() if x.strip()]
    title, company = split_title_company(lines[0] if lines else "Imported job")
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", source) if x.strip()]
    req, pref, resp, process = [], [], [], []
    for sentence in sentences:
        low = sentence.lower()
        if "required" in low:
            req.append(sentence)
        if "preferred" in low:
            pref.append(sentence)
        if any(k in low for k in ["responsibil", "will ", "support ", "help ", "build ", "analy"]):
            resp.append(sentence)
        if "application process" in low or "apply" in low:
            process.append(sentence)
    deadline = next((s for s in sentences if "deadline" in s.lower() or "apply by" in s.lower()), None)
    return {
        "title": title,
        "company": company,
        "location": "Not stated",
        "type": "Not stated",
        "summary": simple_summary(source),
        "responsibilities": resp[:6],
        "required": req[:6],
        "preferred": pref[:6],
        "process": process[:4],
        "deadline": deadline,
        "skills": [],
        "grounded": False,
    }


async def run_analysis(source: str, user_id: int) -> tuple[dict, str, str]:
    """Return (analysis, model, status) where status is 'ai' or 'fallback'."""
    if not settings.anthropic_api_key or not _ai_allowed(user_id):
        return heuristic_analysis(source), "fallback", "fallback"
    try:
        analysis, model = await analyze_with_claude(source)
        return analysis, model, "ai"
    except Exception as exc:  # network, API, or malformed model output
        logger.warning("Job Lens AI analysis failed (%s): %s", type(exc).__name__, exc)
        return heuristic_analysis(source), "fallback", "fallback"


@app.get("/jobs")
def list_jobs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    jobs = db.scalars(
        select(Job)
        .where(or_(Job.owner_id.is_(None), Job.owner_id == user.id))
        .order_by(Job.created_at.desc(), Job.id)
    ).all()
    return [job_out(j) for j in jobs]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@app.get("/jobs/search")
def search_jobs(
    q: str = "",
    location: str = "",
    types: str = "",
    page: int = Query(1, ge=1, le=1000),
    page_size: int = Query(20, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Server-side search over the jobs this person may see. `types` is a "|"-separated list."""
    visible = or_(Job.owner_id.is_(None), Job.owner_id == user.id)
    stmt = select(Job).where(visible)
    for term in q.lower().split()[:6]:  # every word must match somewhere
        like = f"%{_escape_like(term)}%"
        stmt = stmt.where(
            or_(
                func.lower(Job.title).like(like, escape="\\"),
                func.lower(Job.company).like(like, escape="\\"),
                func.lower(Job.summary).like(like, escape="\\"),
                func.lower(cast(Job.skills, Text)).like(like, escape="\\"),
            )
        )
    if location.strip():
        stmt = stmt.where(func.lower(Job.location).like(f"%{_escape_like(location.strip().lower())}%", escape="\\"))
    wanted = [t for t in types.split("|") if t.strip()]
    if wanted:
        stmt = stmt.where(Job.type.in_(wanted))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Job.created_at.desc(), Job.id).offset((page - 1) * page_size).limit(page_size)).all()
    all_types = sorted(t for t in db.scalars(select(Job.type).where(visible).distinct()).all() if t)
    return {"items": [job_out(j) for j in rows], "total": total, "page": page, "pageSize": page_size, "types": all_types}


FEED_META_KEY = "feed_last_sync"


def feed_status(db: Session) -> dict:
    last = db.get(Meta, FEED_META_KEY)
    count = db.scalar(select(func.count()).select_from(Job).where(Job.id.like("feed-%"))) or 0
    return {
        "enabled": settings.feed_enabled,
        "source": FEED_SOURCE_LABEL,
        "sourceUrl": FEED_SOURCE_URL,
        "lastSyncedAt": iso(last.updated_at) if last else None,
        "count": count,
    }


async def sync_feed(db: Session) -> dict:
    """Pull listings at most once per refresh window, so we stay a polite client of the source."""
    last = db.get(Meta, FEED_META_KEY)
    if last and (now_utc() - _aware(last.updated_at)).total_seconds() < settings.feed_refresh_hours * 3600:
        return {"refreshed": False, "reason": "recent", **feed_status(db)}
    items = await fetch_arbeitnow(settings.feed_url, settings.feed_max_jobs)
    seen: set[str] = set()
    added = removed = 0
    for raw in items:
        mapped = map_arbeitnow(raw)
        if not mapped or mapped["id"] in seen:
            continue
        seen.add(mapped["id"])
        if db.get(Job, mapped["id"]):
            continue
        analysis = heuristic_analysis(mapped["description"])
        db.add(
            Job(
                id=mapped["id"], title=mapped["title"], company=mapped["company"], location=mapped["location"],
                type=mapped["type"], summary=analysis["summary"] or mapped["title"], original_text=mapped["original_text"],
                skills=mapped["skills"], required=analysis["required"], preferred=analysis["preferred"],
                responsibilities=analysis["responsibilities"], process=analysis["process"], deadline=analysis["deadline"],
                source=FEED_SOURCE_LABEL, apply_mode="external", form=basic_external_form(), source_spans={},
                owner_id=None, apply_url=mapped["apply_url"],
            )
        )
        added += 1
    if seen:  # drop listings that left the feed, unless someone already started an application on them
        used = set(db.scalars(select(Application.job_id).where(Application.job_id.like("feed-%"))).all())
        for job in db.scalars(select(Job).where(Job.id.like("feed-%"))).all():
            if job.id not in seen and job.id not in used:
                db.delete(job)
                removed += 1
    if last:
        last.updated_at = now_utc()
    else:
        db.add(Meta(key=FEED_META_KEY, value="", updated_at=now_utc()))
    db.commit()
    return {"refreshed": True, "added": added, "removed": removed, **feed_status(db)}


async def _startup_feed_sync() -> None:
    try:
        with SessionLocal() as db:
            await sync_feed(db)
    except Exception as exc:
        logger.warning("Startup job-feed sync skipped (%s): %s", type(exc).__name__, exc)


@app.get("/jobs/feed/status")
def get_feed_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return feed_status(db)


@app.post("/jobs/feed/refresh")
async def refresh_feed(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not settings.feed_enabled:
        raise HTTPException(400, "The live job feed is not enabled on this server.")
    try:
        return await sync_feed(db)
    except Exception as exc:
        logger.warning("Job-feed refresh failed (%s): %s", type(exc).__name__, exc)
        raise HTTPException(502, "The job feed could not be reached. The jobs already saved are still available.")


@app.get("/jobs/{job_id}")
def get_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return job_out(visible_job(db, user, job_id))


@app.post("/jobs/import")
async def import_job(req: AnalyzeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if throttle.hit(f"import:{user.id}", 3600) > settings.import_per_hour:
        raise HTTPException(429, "Too many imports. Please try again later.")
    source = req.text.strip()
    if len(source) < 20:
        raise HTTPException(400, "Paste at least a few sentences of the job posting.")
    analysis, model, ai_status = await run_analysis(source, user.id)
    job_id = f"imported-{user.id}-{token_hash(source)[:10]}"
    job = db.get(Job, job_id)
    if not job:
        job = Job(
            id=job_id,
            owner_id=user.id,
            title=analysis.get("title") or first_line(source)[:120] or "Imported job",
            company=analysis.get("company") or "User-provided employer",
            location=analysis.get("location") or "Not stated",
            type=analysis.get("type") or "Not stated",
            summary=analysis.get("summary") or simple_summary(source),
            original_text=source,
            skills=analysis.get("skills", []),
            required=analysis.get("required", []),
            preferred=analysis.get("preferred", []),
            responsibilities=analysis.get("responsibilities", []),
            process=analysis.get("process", []),
            deadline=analysis.get("deadline"),
            source="User-provided job text",
            apply_mode="external",
            form=basic_external_form(),
            source_spans=analysis.get("sourceSpans", {}),
        )
        db.add(job)
    elif ai_status == "ai":
        persist_analysis(job, analysis)
    if ai_status == "ai":
        analysis["sourceHash"] = token_hash(source)
    db.add(JobAnalysis(job_id=job_id, model=model, status=ai_status, payload=analysis))
    db.commit()
    return {"job": merged_job_out(job, analysis if ai_status == "ai" else None), "analysis": analysis, "status": ai_status}


@app.post("/jobs/{job_id}/analyze")
async def analyze_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = visible_job(db, user, job_id)
    source_hash = token_hash(job.original_text)
    # Reuse a stored AI analysis of the same source text instead of paying for a new call on every page view.
    cached = db.scalars(
        select(JobAnalysis).where(JobAnalysis.job_id == job.id, JobAnalysis.status == "ai").order_by(JobAnalysis.id.desc())
    ).first()
    if cached and (cached.payload or {}).get("sourceHash") == source_hash:
        return {"job": merged_job_out(job, cached.payload), "analysis": cached.payload, "status": "ai", "cached": True}
    analysis, model, ai_status = await run_analysis(job.original_text, user.id)
    if ai_status != "ai":
        return {"job": job_out(job), "analysis": analysis, "status": "fallback", "cached": False}
    analysis["sourceHash"] = source_hash
    db.add(JobAnalysis(job_id=job.id, model=model, status="ai", payload=analysis))
    if job.owner_id == user.id:
        persist_analysis(job, analysis)
    db.commit()
    return {"job": merged_job_out(job, analysis), "analysis": analysis, "status": "ai", "cached": False}


@app.get("/jobs/{job_id}/sources")
def job_sources(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = visible_job(db, user, job_id)
    return {"originalText": job.original_text, "source": job.source, "sourceSpans": job.source_spans or {}}


# --------------------------------------------------------------------------- applications


@app.get("/applications")
def applications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    apps = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.updated_at.desc())).all()
    result = []
    for a in apps:
        job = db.get(Job, a.job_id)
        submission = a.submission
        result.append(
            {
                "id": a.id,
                "jobId": a.job_id,
                "status": a.status,
                "lastStep": a.last_step,
                "updatedAt": iso(a.updated_at),
                "submittedAt": iso(submission.submitted_at) if submission else None,
                "reference": submission.reference if submission else None,
                "job": job_out(job) if job else None,
            }
        )
    return result


def find_application(user: User, job_id: str, db: Session) -> Application | None:
    return db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == job_id))


def get_or_create_application(user: User, job_id: str, db: Session) -> Application:
    application = find_application(user, job_id, db)
    if not application:
        visible_job(db, user, job_id)
        application = Application(user_id=user.id, job_id=job_id)
        db.add(application)
        db.flush()
    return application


def draft_out(a: Application, job_id: str) -> dict:
    return {
        "jobId": job_id,
        "step": a.last_step,
        "status": a.status,
        "answers": {x.key: x.value for x in a.answers},
        "savedAt": iso(a.updated_at),
    }


@app.get("/applications/{job_id}/draft")
def get_draft(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = find_application(user, job_id, db)
    if not a:
        return {"jobId": job_id, "step": 1, "status": "none", "answers": {}, "savedAt": None}
    return draft_out(a, job_id)


@app.patch("/applications/{job_id}/draft")
def patch_draft(job_id: str, req: DraftIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_or_create_application(user, job_id, db)
    if a.status == "submitted":
        raise HTTPException(409, "This application was already submitted and can no longer be edited.")
    # Any edit after confirmation invalidates that confirmation.
    a.confirmation_at = None
    a.status = "draft"
    a.last_step = req.step
    a.updated_at = now_utc()  # explicit: an answers-only edit changes no column on this row
    existing = {x.key: x for x in a.answers}
    for key, value in req.answers.items():
        answer = existing.get(key)
        if not answer:
            answer = Answer(application_id=a.id, key=key)
            db.add(answer)
            a.answers.append(answer)
        answer.value = value
    db.commit()
    return draft_out(a, job_id)


def submission_out(job_id: str, s: Submission) -> dict:
    return {"jobId": job_id, "reference": s.reference, "submittedAt": iso(s.submitted_at), "status": "Submitted"}


def _validate_submission(a: Application, j: Job, db: Session) -> None:
    if not a.confirmation_at:
        raise HTTPException(409, "Application has no recorded confirmation")
    if j.apply_mode != "partner":
        raise HTTPException(400, "This job does not support partner submission")
    require_valid_answers(j, a, db, a.user_id)


def _partner_submit(a: Application, j: Job, db: Session) -> dict:
    if a.submission:
        return submission_out(a.job_id, a.submission)
    _validate_submission(a, j, db)
    submission = Submission(application_id=a.id, reference=new_reference(), employer_status="submitted")
    db.add(submission)
    a.status = "submitted"
    try:
        db.commit()
    except IntegrityError:
        # A concurrent request already created the receipt; return that one.
        db.rollback()
        existing = db.scalar(select(Submission).where(Submission.application_id == a.id))
        if existing:
            return submission_out(a.job_id, existing)
        raise
    return submission_out(a.job_id, submission)


@app.post("/applications/{job_id}/confirm")
def confirm(job_id: str, req: ConfirmIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not req.acknowledge:
        raise HTTPException(400, "Explicit confirmation is required")
    job = visible_job(db, user, job_id)
    a = get_or_create_application(user, job_id, db)
    if a.status == "submitted":
        raise HTTPException(409, "Application already submitted")
    if job.apply_mode != "partner":
        raise HTTPException(400, "External jobs use the Application Kit")
    require_valid_answers(job, a, db, user.id)
    a.confirmation_at = now_utc()
    a.status = "confirmed"
    db.commit()
    return {"confirmed": True, "confirmedAt": iso(a.confirmation_at), "jobId": job_id}


@app.post("/partner/employer/applications/{job_id}")
def partner_employer_submit(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Demo employer endpoint. A real integration would be a separately authenticated partner adapter."""
    a = find_application(user, job_id, db)
    if not a:
        raise HTTPException(404, "Application not found")
    return _partner_submit(a, visible_job(db, user, job_id), db)


@app.post("/applications/{job_id}/submit")
def submit(job_id: str, req: SubmitIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = find_application(user, job_id, db)
    if not a:
        raise HTTPException(409, "Application not found")
    return _partner_submit(a, visible_job(db, user, job_id), db)


@app.get("/applications/{job_id}/submission")
def get_submission(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = find_application(user, job_id, db)
    if not a or not a.submission:
        raise HTTPException(404, "Receipt not found")
    return submission_out(job_id, a.submission)


# --------------------------------------------------------------------------- disclosure (optional, off by default)


@app.get("/settings/disclosure")
def disclosure_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.scalar(select(Disclosure).where(Disclosure.user_id == user.id))
    if not d:
        return {"enabled": False, "payload": {}}
    try:
        payload = decrypt_json(d.encrypted_payload)
    except Exception:
        payload = {}
    return {"enabled": bool(d.enabled), "payload": payload}


@app.put("/settings/disclosure")
def update_disclosure(req: DisclosureIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.scalar(select(Disclosure).where(Disclosure.user_id == user.id))
    if not d:
        d = Disclosure(user_id=user.id, encrypted_payload=encrypt_json(req.payload), enabled=req.enabled)
        db.add(d)
    else:
        d.encrypted_payload = encrypt_json(req.payload)
        d.enabled = req.enabled
    db.commit()
    return {"enabled": d.enabled}
