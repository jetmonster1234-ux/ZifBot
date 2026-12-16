import json

from zifbot.settings import Settings, load_settings, save_settings, settings_path


def test_missing_file_gives_defaults():
    assert load_settings() == Settings()


def test_round_trip():
    settings = Settings(activity="joue", auto_start=False, appearance="dark", ui_scaling=125, always_on_top=True)
    save_settings(settings)
    assert load_settings() == settings


def test_wrong_types_and_values_fall_back_to_defaults():
    settings_path().write_text(
        json.dumps({"activity": 3, "auto_start": "yes", "appearance": "pink", "ui_scaling": 33, "unknown": 1}),
        encoding="utf-8",
    )
    assert load_settings() == Settings()


def test_corrupt_file_gives_defaults():
    settings_path().write_text("{not json", encoding="utf-8")
    assert load_settings() == Settings()


def test_save_leaves_no_temporary_file():
    save_settings(Settings())
    assert [path.name for path in settings_path().parent.iterdir()] == ["settings.json"]
