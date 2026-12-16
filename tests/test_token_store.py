import pytest
from keyring.errors import KeyringError

from zifbot import token_store

VALID_LOOKING_TOKEN = "a" * 24 + "." + "b" * 6 + "." + "c" * 27


def test_set_get_and_clear():
    assert token_store.get_token() is None
    token_store.set_token(f"  {VALID_LOOKING_TOKEN}  ")
    assert token_store.get_token() == VALID_LOOKING_TOKEN
    token_store.set_token("")
    assert token_store.get_token() is None


def test_clearing_when_nothing_stored_is_fine():
    token_store.set_token("")


def test_environment_wins(monkeypatch):
    token_store.set_token(VALID_LOOKING_TOKEN)
    monkeypatch.setenv("DISCORD_TOKEN", "from-environment")
    assert token_store.get_token() == "from-environment"


def test_keyring_failure_becomes_token_store_error(memory_keyring, monkeypatch):
    def broken(*_arguments):
        raise KeyringError("locked")

    monkeypatch.setattr(memory_keyring, "get_password", broken)
    with pytest.raises(token_store.TokenStoreError):
        token_store.get_token()


@pytest.mark.parametrize(
    ("text", "expected"),
    [(VALID_LOOKING_TOKEN, True), ("hello", False), ("a.b.c", False), ("a" * 30 + ".." + "c" * 30, False)],
)
def test_looks_like_token(text, expected):
    assert token_store.looks_like_token(text) is expected


def test_a_keyring_that_drops_the_token_is_reported(memory_keyring, monkeypatch):
    monkeypatch.setattr(memory_keyring, "set_password", lambda *_arguments: None)  # like the null backend
    with pytest.raises(token_store.TokenStoreError):
        token_store.set_token(VALID_LOOKING_TOKEN)
