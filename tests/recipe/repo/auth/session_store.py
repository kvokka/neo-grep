"""Server side sessions, kept in memory and dropped when they expire."""

import secrets
import time


class SessionExpired(Exception):
    """The session is known but too old."""


class SessionStore:
    """Maps opaque tokens to user ids.

    A token is valid for `ttl` seconds after its last use. Expired sessions are removed lazily, on the next lookup.
    """

    def __init__(self, ttl: float = 3600.0, clock=time.monotonic) -> None:
        self.ttl = ttl
        self._clock = clock
        self._sessions: dict[str, tuple[int, float]] = {}

    def create(self, user_id: int) -> str:
        """Start a session for the user and return its token."""
        token = secrets.token_urlsafe(32)
        self._sessions[token] = (user_id, self._clock())
        return token

    def lookup(self, token: str) -> int:
        """Return the user of a valid session and extend its lifetime."""
        user_id, last_used = self._sessions[token]
        now = self._clock()
        if now - last_used > self.ttl:
            del self._sessions[token]
            raise SessionExpired(token)
        self._sessions[token] = (user_id, now)
        return user_id

    def revoke_all(self, user_id: int) -> int:
        """Log the user out everywhere. Returns the number of removed sessions."""
        tokens = [t for t, (owner, _) in self._sessions.items() if owner == user_id]
        for token in tokens:
            del self._sessions[token]
        return len(tokens)


def hash_password(password: str, salt: bytes, rounds: int = 600_000) -> bytes:
    """Derive the stored key of a password."""
    import hashlib

    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
