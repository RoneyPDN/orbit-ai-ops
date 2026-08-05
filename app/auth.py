"""Local demo authentication with PBKDF2 password hashing and opaque sessions."""
import base64
import hashlib
import hmac
import secrets
import time

from app.db import rows


ITERATIONS = 310_000
SESSION_TTL_SECONDS = 8 * 60 * 60
_sessions: dict[str, tuple[int, float]] = {}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        _, iterations, salt, expected = encoded.split("$", 3)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(iterations))
        return hmac.compare_digest(actual, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


def login(email: str, password: str) -> tuple[str, dict] | None:
    users = rows("SELECT * FROM users WHERE lower(email)=lower(?)", (email.strip(),))
    if not users or not verify_password(password, users[0]["password_hash"]):
        return None
    token = secrets.token_urlsafe(32)
    _sessions[token] = (users[0]["id"], time.time() + SESSION_TTL_SECONDS)
    user = {key: users[0][key] for key in ("id", "email", "display_name", "role", "company_id")}
    return token, user


def current_user(token: str | None) -> dict | None:
    if not token or token not in _sessions:
        return None
    user_id, expires = _sessions[token]
    if expires < time.time():
        _sessions.pop(token, None)
        return None
    found = rows("SELECT id,email,display_name,role,company_id FROM users WHERE id=?", (user_id,))
    return found[0] if found else None


def logout(token: str | None) -> None:
    if token:
        _sessions.pop(token, None)


def require_roles(*allowed: str):
    """FastAPI dependency factory for explicit route-level authorization."""
    from fastapi import HTTPException, Request

    def dependency(request: Request) -> dict:
        user = getattr(request.state, "user", None)
        if not user:
            raise HTTPException(401, "Authentication required")
        if user["role"] not in allowed:
            raise HTTPException(403, f"Role {user['role']} is not authorized")
        return user
    return dependency
