import tomllib

import pytest

import settings as S


def test_example_round_trips():
    data = tomllib.loads(S.EXAMPLE.read_text())
    assert tomllib.loads(S.dump_toml(data)) == data


def test_dump_quotes_odd_keys_and_values():
    data = {"dev": {"project": 'my "app"', "commands": {"run the tests": "{tests}", "git status": "git status -sb"}},
            "routines": {"work": {"say": ["work mode", "start my day"], "volume": 30, "do_not_disturb": True}},
            "island": {"clock_offset_from_right": 78, "scale": 1.5}}
    text = S.dump_toml(data)
    assert '"run the tests" = "{tests}"' in text and "[routines.work]" in text
    assert tomllib.loads(text) == data


def test_save_keeps_backup_and_is_private(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    monkeypatch.setattr(S, "CONFIG", tmp_path / "config.toml")
    (tmp_path / "config.toml").write_text('[assistant]\nuser_name = "old"\n')
    S.save_config({"assistant": {"user_name": "new"}})
    assert tomllib.loads((tmp_path / "config.toml").read_text()) == {"assistant": {"user_name": "new"}}
    assert 'user_name = "old"' in (tmp_path / "config.toml.bak").read_text()
    assert (tmp_path / "config.toml").stat().st_mode & 0o777 == 0o600


def test_save_refuses_what_it_cannot_write(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    monkeypatch.setattr(S, "CONFIG", tmp_path / "config.toml")
    with pytest.raises(TypeError):
        S.save_config({"assistant": {"when": object()}})
    assert not (tmp_path / "config.toml").exists()


def test_example_notes():
    notes, about = S.example_notes()
    assert "gitmoji" in notes[("git", "commit_style")]
    assert about["files"].startswith('"hey, open my resume"')
