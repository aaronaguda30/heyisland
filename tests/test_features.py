import time
import tomllib

import pytest

import features as F


@pytest.fixture
def feat(calls, monkeypatch, tmp_path):
    monkeypatch.setattr(F, "REMINDERS", tmp_path / "reminders.json")
    monkeypatch.setattr(F, "NOTES", tmp_path / "notes.md")
    monkeypatch.setattr(F.Features, "_reminder_loop", lambda self: None)
    monkeypatch.setattr(F.clipboard.ClipboardHistory, "start", lambda self: None)
    monkeypatch.setattr(F.Features, "_selected_text", staticmethod(lambda: "some selected text"))
    started = []

    class FakeThread:
        def __init__(self, target, args=(), daemon=True):
            started.append((target.__name__, args))

        def start(self):
            pass

    monkeypatch.setattr(F.threading, "Thread", FakeThread)
    f = F.Features(lambda *a, **k: None, lambda kind: None)
    f.started = started
    f.sent = []
    monkeypatch.setattr(f, "send_phone", lambda text: f.sent.append(text) or True)
    return f


def test_routine_runs_configured_steps(feat, calls):
    reply = feat.handle("work mode", "KEY")
    assert reply.startswith("Work mode:")
    assert any(c[0] == "pactl" for c in calls)


@pytest.mark.parametrize("said, kind", [
    ("explain this error", "explain"),
    ("summarize this", "summary"),
    ("fix the grammar", "grammar"),
    ("make this shorter", "shorter"),
    ("translate this to spanish", "translate"),
    ("reply to this", "reply"),
])
def test_selection_actions_run_in_background(feat, said, kind):
    assert feat.handle(said, "KEY") is F.ASYNC
    assert feat.started[-1] == ("_selection_job", (kind, feat.started[-1][1][1], "some selected text"))


def test_selection_needs_a_key(feat):
    with pytest.raises(F.Failed):
        feat.handle("explain this", None)


def test_relative_reminder(feat):
    before = time.time()
    reply = feat.handle("remind me in 10 minutes to check the build", "KEY")
    assert reply.endswith("check the build")
    (item,) = feat._load()
    assert 590 <= item["at"] - before <= 610


@pytest.mark.parametrize("words, value", [("5", 5), ("five", 5), ("an", 1), ("two and a half", 2.5)])
def test_number_words(words, value):
    assert F.Features._number(words) == value


def test_clock_time_is_in_the_future():
    assert F.Features._clock("5:30 pm") > time.time()


def test_notes_round_trip(feat):
    assert feat.handle("note: ask about the deadline", "KEY") == "Noted."
    assert "ask about the deadline" in F.NOTES.read_text()


def test_send_spoken_text_to_phone(feat):
    assert feat.handle("send buy milk to my phone", "KEY") == "Sent to your phone."
    assert feat.sent == ["📎 buy milk"]


@pytest.mark.parametrize("out, code, summary", [
    ("Tests run: 42, Failures: 2, Errors: 1, Skipped: 3\nBUILD FAILURE", 1, "36 passed, 3 failed, 3 skipped"),
    ("BUILD SUCCESSFUL in 12s", 0, "build successful"),
    ("error: cannot find symbol", 1, "failed: error: cannot find symbol"),
])
def test_build_summaries(out, code, summary):
    assert F.Features._summarise(out, code) == summary


def test_dev_commands_only_run_when_listed(feat):
    assert feat.handle("rm -rf everything", "KEY") is None


def test_settings_saved_elsewhere_are_picked_up(feat, monkeypatch, tmp_path):
    conf = tmp_path / "config.toml"
    conf.write_text('[sites]\nmysite = "https://example.org"\n')
    monkeypatch.setattr(F, "CONFIG", conf)
    monkeypatch.setattr(F.settings, "load_config", lambda: tomllib.loads(conf.read_text()))
    feat.handle("what time is it", "KEY")
    assert F.commands.SITES["mysite"] == "https://example.org"
    conf.write_text('[sites]\nmysite = "https://example.net"\n')
    import os
    os.utime(conf, (1, 1))
    feat.handle("what time is it", "KEY")
    assert F.commands.SITES["mysite"] == "https://example.net"


def test_open_settings_opens_the_window(feat, calls):
    assert feat.handle("open git settings", "KEY") == "Opening HeyIsland settings."
    assert calls[-1][0] == "/usr/bin/python3" and calls[-1][1].endswith("app.py") and calls[-1][2:] == ("--settings", "git")


def test_keys_saved_in_the_app_are_picked_up(feat, monkeypatch, tmp_path):
    secrets = tmp_path / "secrets.env"
    monkeypatch.setattr(F.settings, "SECRETS", secrets)
    feat.handle("what time is it", "KEY")
    secrets.write_text("TELEGRAM_BOT_TOKEN=1:abc\nTELEGRAM_CHAT_ID=42\n")
    monkeypatch.setattr(F.settings, "secret", lambda name, cfg=None: {"TELEGRAM_BOT_TOKEN": "1:abc",
                                                                       "TELEGRAM_CHAT_ID": "42"}.get(name))
    feat.handle("what time is it", "KEY")
    assert (feat.tg_token, feat.tg_chat) == ("1:abc", "42")


@pytest.fixture
def phone(feat, monkeypatch):
    feat.tg_token, feat.tg_chat = "1:abc", "42"
    feat.files_sent = []
    monkeypatch.setattr(feat, "send_phone_file",
                        lambda name, data, caption="", photo=False: feat.files_sent.append((name, photo)) or True)
    monkeypatch.setattr(F.look, "screenshot", lambda whole=False: b"\xff\xd8jpeg")
    return feat


def test_send_screenshot_to_phone(phone):
    assert phone.handle("send a screenshot to my phone", "KEY") is F.ASYNC
    assert phone.started[-1] == ("_send_screenshot", (True,))
    assert phone.handle("send this window to my phone", "KEY") is F.ASYNC
    assert phone.started[-1] == ("_send_screenshot", (False,))
    phone._send_screenshot(True)
    assert phone.files_sent == [("screenshot.jpg", True)]


def test_send_file_to_phone(phone, monkeypatch, tmp_path):
    doc = tmp_path / "Resume_Sam.pdf"
    doc.write_bytes(b"%PDF")
    monkeypatch.setattr(phone.files, "_search", lambda tokens, kind: [doc] if tokens == ["resume"] else [])
    assert phone.handle("send my resume to my phone", "KEY") is F.ASYNC
    assert phone.started[-1] == ("_send_file", (doc,))
    phone._send_file(doc)
    assert phone.files_sent == [("Resume_Sam.pdf", False)]
    with pytest.raises(F.Failed):
        phone.handle("send the file xyzzy to my phone", "KEY")


def test_words_that_are_not_files_are_sent_as_text(phone, monkeypatch):
    monkeypatch.setattr(phone.files, "_search", lambda tokens, kind: [])
    assert phone.handle("send my love to my phone", "KEY") == "Sent to your phone."
    assert phone.sent[-1].endswith("my love")
    assert phone.handle("send buy milk to my phone", "KEY") == "Sent to your phone."


def test_phone_media_needs_setup(feat):
    feat.tg_token = None
    with pytest.raises(F.Failed, match="Connections"):
        feat.handle("send a screenshot to my phone", "KEY")


def test_island_files_commands(feat, calls, monkeypatch, tmp_path):
    monkeypatch.setattr(F.phonelink, "recent", lambda n=5: [
        {"time": "2026-12-17T08:15:00", "kind": "photo", "name": "p.jpg", "path": str(tmp_path / "p.jpg")},
        {"time": "2026-12-17T08:10:00", "kind": "link", "text": "https://example.com"}])
    (tmp_path / "p.jpg").write_bytes(b"x")
    feat.cfg["phone"] = {"inbox": str(tmp_path / "Island Files")}
    assert feat.handle("open island files", "KEY") == "Opening Island Files."
    assert feat.handle("what did i get from my phone", "KEY") is F.ASYNC
    assert feat.handle("open the last photo from my phone", "KEY") == "Opening p.jpg."
    put = []
    monkeypatch.setattr(feat.clipboard, "put", put.append)
    assert feat.handle("copy the last link from my phone", "KEY") == "Copied."
    assert put == ["https://example.com"]
