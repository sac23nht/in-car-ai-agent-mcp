"""Login with passwords, expiring signed tokens, two roles and a simple rate limit."""
import os
import secrets
import time
import uuid

import jwt

TOKEN_MINUTES = 15
_revoked = set()
_hits = {}


def _setting(name, minimum):
    value = os.getenv(name, "")
    if len(value) < minimum:
        raise RuntimeError(f"Set {name} to at least {minimum} characters.")
    return value


def check_settings():
    """Fail at startup instead of running without protection."""
    _setting("JWT_SECRET", 32)
    owner = _setting("OWNER_PASSWORD", 12)
    viewer = os.getenv("VIEWER_PASSWORD", "")
    if viewer and (len(viewer) < 12 or viewer == owner):
        raise RuntimeError("VIEWER_PASSWORD needs 12+ characters, different from the owner.")


def role_for(password):
    for role, name in (("owner", "OWNER_PASSWORD"), ("viewer", "VIEWER_PASSWORD")):
        expected = os.getenv(name, "")
        if expected and secrets.compare_digest(password.encode(), expected.encode()):
            return role
    return None


def create_token(role, minutes=TOKEN_MINUTES):
    claims = {"role": role, "jti": uuid.uuid4().hex, "exp": int(time.time()) + minutes * 60}
    return jwt.encode(claims, os.environ["JWT_SECRET"], algorithm="HS256")


def read_token(token):
    """Return the claims, or None if the token is invalid, expired or logged out."""
    try:
        claims = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=["HS256"],
                            options={"require": ["exp", "jti", "role"]})
    except jwt.InvalidTokenError:
        return None
    return None if claims["jti"] in _revoked else claims


def revoke(claims):
    _revoked.add(claims["jti"])


def allow(key, limit, seconds=60):
    """At most `limit` calls per key in the time window."""
    now = time.time()
    recent = [t for t in _hits.get(key, []) if now - t < seconds]
    allowed = len(recent) < limit
    _hits[key] = recent + [now] if allowed else recent
    return allowed
