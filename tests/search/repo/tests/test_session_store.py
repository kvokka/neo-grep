import pytest

from auth.session_store import SessionExpired, SessionStore


def test_expired_session_is_rejected():
    now = [0.0]
    store = SessionStore(ttl=10, clock=lambda: now[0])
    token = store.create(user_id=7)
    now[0] = 11.0
    with pytest.raises(SessionExpired):
        store.lookup(token)


def test_revoke_all_logs_the_user_out():
    store = SessionStore()
    store.create(user_id=7)
    assert store.revoke_all(7) == 1
