import json
import os

import pytest

from zifbot.panel import auth
from zifbot.panel.auth import AuthFileError, PasswordStore, password_problem


class Clock:
    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(clock, monkeypatch):
    monkeypatch.setattr(auth, "ITERATIONS", 1_000)  # keep tests fast
    monkeypatch.setattr(auth, "LEGACY_MINIMUM_ITERATIONS", 500)
    created = PasswordStore(clock=clock)
    created.create("motdepasse1")
    return created


def test_right_password_unlocks(store):
    assert store.verify("motdepasse1").unlocked


def test_wrong_passwords_count_down_then_lock(store, clock):
    for remaining in range(auth.FREE_ATTEMPTS - 1, 0, -1):
        assert store.verify("faux").attempts_before_lockout == remaining
    result = store.verify("faux")
    assert result.locked_for_seconds == auth.FIRST_LOCKOUT_SECONDS
    assert not store.verify("motdepasse1").unlocked  # still locked, even with the right password
    clock.now += auth.FIRST_LOCKOUT_SECONDS + 1
    assert store.verify("motdepasse1").unlocked


def test_lockout_doubles_and_is_capped(store, clock):
    lockouts = []
    for _ in range(auth.FREE_ATTEMPTS + 6):
        result = store.verify("faux")
        if result.locked_for_seconds:
            lockouts.append(result.locked_for_seconds)
            clock.now += result.locked_for_seconds + 1
    assert lockouts[:3] == [30, 60, 120]
    assert max(lockouts) == auth.MAXIMUM_LOCKOUT_SECONDS


def test_lockout_survives_a_restart(store, clock):
    for _ in range(auth.FREE_ATTEMPTS):
        store.verify("faux")
    reopened = PasswordStore(clock=clock)
    assert reopened.verify("motdepasse1").locked_for_seconds > 0


def test_success_resets_the_failure_count(store):
    store.verify("faux")
    store.verify("motdepasse1")
    assert json.loads(store.path.read_text())["failed_attempts"] == 0


def test_older_hash_is_upgraded(store):
    data = json.loads(store.path.read_text())
    salt = bytes.fromhex(data["salt"])
    data["iterations"] = 600
    data["hash"] = auth.hash_password("motdepasse1", salt, 600).hex()
    store.path.write_text(json.dumps(data))
    assert store.verify("motdepasse1").unlocked
    assert json.loads(store.path.read_text())["iterations"] == auth.ITERATIONS


def test_iterations_below_the_floor_are_refused(store):
    data = json.loads(store.path.read_text())
    data["iterations"] = 1
    store.path.write_text(json.dumps(data))
    with pytest.raises(AuthFileError):
        store.verify("motdepasse1")


def test_corrupt_file_is_refused(store):
    store.path.write_text("{")
    with pytest.raises(AuthFileError):
        store.verify("motdepasse1")


def test_short_password_is_refused(clock):
    with pytest.raises(ValueError, match="8"):
        PasswordStore(clock=clock).create("court")


@pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX only")
def test_file_is_private(store):
    assert store.path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    ("password", "confirmation", "problem"),
    [("court", "court", "8"), ("motdepasse1", "motdepasse2", "différentes"), ("motdepasse1", "motdepasse1", None)],
)
def test_password_problem(password, confirmation, problem):
    result = password_problem(password, confirmation)
    assert (result is None) if problem is None else (problem in result)


def test_clock_set_back_does_not_lock_for_days(store, clock):
    for _ in range(auth.FREE_ATTEMPTS):
        store.verify("faux")
    clock.now -= 5 * 86400  # someone sets the clock back five days
    assert store.verify("motdepasse1").locked_for_seconds <= auth.MAXIMUM_LOCKOUT_SECONDS
