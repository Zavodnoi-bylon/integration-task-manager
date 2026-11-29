from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Callable, Protocol


@dataclass(frozen=True)
class SessionRecord:
    session_hash: str
    csrf_hash: str
    telegram_user_id: int
    profile_key: str
    expires_at: datetime


@dataclass(frozen=True)
class IssuedSession:
    session_id: str
    csrf_token: str
    expires_at: datetime


class SessionStore(Protocol):
    async def restore(self, session_id: str, *, profile_key: str) -> IssuedSession | None: ...

    async def rotate(self, *, telegram_user_id: int, profile_key: str,
                     ttl_seconds: int) -> IssuedSession: ...

    async def get(self, session_id: str) -> SessionRecord | None: ...

    async def invalidate(self, session_id: str) -> None: ...


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def session_csrf(session_id: str, profile_key: str) -> str:
    # Reconstruct only from the HttpOnly cookie; no token/plaintext secrets in the DB.
    return hmac.new(session_id.encode(), ("miniapp-csrf:"+profile_key).encode(), hashlib.sha256).hexdigest()


def csrf_matches(record: SessionRecord, candidate: str | None) -> bool:
    return bool(candidate) and hmac.compare_digest(
        record.csrf_hash, token_hash(candidate)
    )


class MemorySessionStore:
    """Test/development store. Production must inject a shared store."""

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        self._records: dict[str, SessionRecord] = {}
        self._lock = asyncio.Lock()
        self._clock = clock or (lambda: datetime.now(UTC))

    async def rotate(self, *, telegram_user_id: int, profile_key: str,
                     ttl_seconds: int) -> IssuedSession:
        async with self._lock:
            for key, record in list(self._records.items()):
                if record.expires_at <= self._clock():
                    self._records.pop(key, None)
            session_id = secrets.token_urlsafe(48)
            csrf_token = session_csrf(session_id, profile_key)
            session_hash = token_hash(session_id)
            expires_at = self._clock() + timedelta(seconds=ttl_seconds)
            self._records[session_hash] = SessionRecord(
                session_hash=session_hash,
                csrf_hash=token_hash(csrf_token),
                telegram_user_id=telegram_user_id,
                profile_key=profile_key,
                expires_at=expires_at,
            )
            return IssuedSession(session_id, csrf_token, expires_at)

    async def get(self, session_id: str) -> SessionRecord | None:
        session_hash = token_hash(session_id)
        async with self._lock:
            record = self._records.get(session_hash)
            if record is None:
                return None
            if record.expires_at <= self._clock():
                self._records.pop(session_hash, None)
                return None
            return record

    async def invalidate(self, session_id: str) -> None:
        session_hash = token_hash(session_id)
        async with self._lock:
            self._records.pop(session_hash, None)

    async def restore(self, session_id: str, *, profile_key: str) -> IssuedSession | None:
        async with self._lock:
            key = token_hash(session_id)
            record = self._records.get(key)
            if record is None or record.profile_key != profile_key or record.expires_at <= self._clock():
                return None
            csrf = session_csrf(session_id, profile_key)
            self._records[key] = replace(record, csrf_hash=token_hash(csrf))
            return IssuedSession(session_id, csrf, record.expires_at)
