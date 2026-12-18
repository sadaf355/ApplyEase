from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from .config import get_settings

ph = PasswordHasher()

def hash_password(password: str) -> str:
    return ph.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    try:
        return ph.verify(hashed, password)
    except VerifyMismatchError:
        return False

def _token(subject: str, token_type: str, expires: timedelta, sid: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": subject, "type": token_type, "jti": secrets.token_hex(8), "iat": now, "exp": now + expires}
    if sid:
        payload["sid"] = sid
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")

def access_token(user_id: int, sid: str | None = None) -> str:
    return _token(str(user_id), "access", timedelta(minutes=get_settings().access_token_minutes), sid)

def refresh_token(user_id: int, sid: str | None = None) -> str:
    return _token(str(user_id), "refresh", timedelta(days=get_settings().refresh_token_days), sid)

def decode_claims(token: str, expected_type: str) -> dict:
    """Verify signature, expiry and type. Returns {"uid": int, "sid": str | None}."""
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    if payload.get("type") != expected_type:
        raise ValueError("Wrong token type")
    return {"uid": int(payload["sub"]), "sid": payload.get("sid")}

def decode_token(token: str, expected_type: str) -> int:
    return decode_claims(token, expected_type)["uid"]

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def new_reference() -> str:
    now = datetime.now(timezone.utc)
    return f"AE-{now.year}-{secrets.token_hex(3).upper()}"
