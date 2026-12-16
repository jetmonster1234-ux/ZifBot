import json

import pytest

from zifbot import migrate, paths, settings, token_store


@pytest.fixture
def legacy_root(tmp_path):
    root = tmp_path / "checkout"
    (root / "scripts" / "Affichage").mkdir(parents=True)
    (root / "scripts" / "bot").mkdir(parents=True)
    return root


def write_legacy_config(root, **values):
    (root / migrate.LEGACY_CONFIG).write_text(json.dumps(values), encoding="utf-8")


def test_config_token_moves_to_keyring_and_file_is_deleted(legacy_root):
    write_legacy_config(legacy_root, token="old-token", prefix="!", activity="joue", auto_start=False)
    migrate.migrate_legacy_files(legacy_root)
    assert token_store.get_token() == "old-token"
    assert settings.load_settings().activity == "joue"
    assert settings.load_settings().auto_start is False
    assert not (legacy_root / migrate.LEGACY_CONFIG).exists()


def test_dotenv_token_moves_but_file_is_kept(legacy_root):
    (legacy_root / migrate.LEGACY_DOTENV).write_text("DISCORD_TOKEN=env-token\n", encoding="utf-8")
    messages = migrate.migrate_legacy_files(legacy_root)
    assert token_store.get_token() == "env-token"
    assert (legacy_root / migrate.LEGACY_DOTENV).exists()
    assert any("supprimer" in message for message in messages)


def test_existing_keyring_token_is_not_overwritten(legacy_root):
    token_store.set_token("current-token")
    write_legacy_config(legacy_root, token="old-token")
    migrate.migrate_legacy_files(legacy_root)
    assert token_store.get_token() == "current-token"


def test_existing_settings_are_not_overwritten(legacy_root):
    settings.save_settings(settings.Settings(activity="actuel"))
    write_legacy_config(legacy_root, activity="ancien")
    migrate.migrate_legacy_files(legacy_root)
    assert settings.load_settings().activity == "actuel"


def test_keyring_failure_keeps_the_old_file(legacy_root, monkeypatch):
    def broken(_token):
        raise token_store.TokenStoreError("no keyring")

    monkeypatch.setattr(token_store, "set_token", broken)
    write_legacy_config(legacy_root, token="old-token")
    messages = migrate.migrate_legacy_files(legacy_root)
    assert (legacy_root / migrate.LEGACY_CONFIG).exists()
    assert "non déplacé" in messages[0]


def test_nothing_to_migrate(legacy_root):
    assert migrate.migrate_legacy_files(legacy_root) == []


def test_password_from_old_folder_is_copied(tmp_path, monkeypatch):
    monkeypatch.delenv("ZIFBOT_HOME")
    monkeypatch.setattr(paths, "_override", lambda subfolder: tmp_path / "new" / subfolder)
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    (old_folder / "auth.json").write_text('{"hash": "x"}', encoding="utf-8")
    assert migrate.migrate_legacy_auth(old_folder)
    assert (tmp_path / "new" / "config" / "auth.json").read_text(encoding="utf-8") == '{"hash": "x"}'
    assert migrate.migrate_legacy_auth(old_folder) == []  # never overwrites a password set since


def test_isolated_home_ignores_the_old_password_folder(tmp_path):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    (old_folder / "auth.json").write_text("{}", encoding="utf-8")
    assert migrate.migrate_legacy_auth(old_folder) == []
