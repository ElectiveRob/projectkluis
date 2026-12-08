"""Wachtwoorden, tokens en de afhankelijkheid die de huidige gebruiker bepaalt."""
import hashlib
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import ApiToken, User

TOKEN_PREFIX = "pk_"
bearer = HTTPBearer(
    auto_error=False,
    description="Persoonlijk API-token (Instellingen > API-tokens) of sessietoken uit `/api/v1/auth/login`.",
)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User, name: str, kind: str) -> tuple[ApiToken, str]:
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    expires = None
    if kind == "session":
        expires = datetime.now(timezone.utc) + timedelta(days=config.SESSION_DAYS)
    tok = ApiToken(
        user_id=user.id, name=name, kind=kind, token_hash=hash_token(raw), prefix=raw[:10], expires_at=expires
    )
    db.add(tok)
    db.commit()
    db.refresh(tok)
    return tok, raw


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def current_token(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> ApiToken:
    if creds is None or not creds.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Niet ingelogd", headers={"WWW-Authenticate": "Bearer"})
    tok = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(creds.credentials)))
    now = datetime.now(timezone.utc)
    if tok is None or (tok.expires_at is not None and _aware(tok.expires_at) < now):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Ongeldig of verlopen token", headers={"WWW-Authenticate": "Bearer"})
    # Niet bij elke request schrijven: één keer per minuut is genoeg.
    last = _aware(tok.last_used_at)
    if last is None or now - last > timedelta(minutes=1):
        tok.last_used_at = now
        db.commit()
    return tok


def current_user(tok: ApiToken = Depends(current_token)) -> User:
    return tok.user


# Eenvoudige bescherming tegen wachtwoord raden: max 10 mislukte pogingen per 15 min per IP.
_failed: dict[str, list[float]] = defaultdict(list)
WINDOW = 15 * 60
MAX_FAILS = 10


def check_rate_limit(request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    _failed[ip] = [t for t in _failed[ip] if now - t < WINDOW]
    if len(_failed[ip]) >= MAX_FAILS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Te veel mislukte pogingen, probeer het later opnieuw")
    return ip


def register_failure(ip: str) -> None:
    _failed[ip].append(time.monotonic())
