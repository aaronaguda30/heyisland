import json

import pytest

import connect
import phonelink as P
import settings as S

CHAT = "4242"


@pytest.fixture
def rx(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RECEIVED", tmp_path / "received.jsonl")
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    sent, copied, items = [], [], []
    monkeypatch.setattr(connect, "telegram_send", lambda token, chat, text: sent.append(text) or (True, "", None))

    def fake_tg(token, method, data=None, timeout=12):
        assert method == "getFile"
        return 200, {"ok": True, "result": {"file_path": "photos/file_1.jpg"}}
    monkeypatch.setattr(connect, "_tg", fake_tg)
    r = P.Receiver(on_item=items.append, copy=copied.append)
    r.token, r.chat = "1:abc", CHAT
    r.cfg = {"phone": {"inbox": str(tmp_path / "Island Files")}}
    r.sent, r.copied, r.items, r.box = sent, copied, items, tmp_path / "Island Files"
    monkeypatch.setattr(r, "download", lambda file_id, path: path.write_bytes(b"data:" + file_id.encode()))
    return r


def msg(**kw):
    return {"chat": {"id": int(CHAT)}, "date": 1_800_000_000, **kw}


def test_text_is_saved_copied_and_confirmed(rx):
    item = rx.handle(msg(text="buy milk"))
    assert item["kind"] == "text" and rx.copied == ["buy milk"]
    assert "buy milk" in (rx.box / "Messages.md").read_text()
    assert rx.sent and "Messages.md" in rx.sent[0]
    assert json.loads(P.RECEIVED.read_text())["text"] == "buy milk"


def test_link_kind(rx):
    assert rx.handle(msg(text="look https://example.com/x"))["kind"] == "link"


def test_photo_goes_to_photos_with_caption(rx):
    item = rx.handle(msg(photo=[{"file_id": "small", "file_size": 10}, {"file_id": "big", "file_size": 99}],
                         caption="my desk"))
    path = rx.box / "Photos" / item["name"]
    assert path.read_bytes() == b"data:big" and item["text"] == "my desk"
    assert "Photos/" in (rx.box / "Messages.md").read_text() and rx.copied == []


@pytest.mark.parametrize("field, folder", [("document", "Files"), ("video", "Videos"), ("voice", "Voice"),
                                           ("audio", "Voice")])
def test_media_folders(rx, field, folder):
    item = rx.handle(msg(**{field: {"file_id": "f", "file_name": "report.pdf" if field == "document" else None}}))
    assert (rx.box / folder / item["name"]).exists()


def test_same_name_does_not_overwrite(rx):
    a = rx.handle(msg(document={"file_id": "1", "file_name": "a.txt"}))
    b = rx.handle(msg(document={"file_id": "2", "file_name": "a.txt"}))
    assert a["name"] != b["name"] and len(list((rx.box / "Files").iterdir())) == 2


def test_strangers_are_ignored(rx):
    assert rx.handle({"chat": {"id": 999}, "date": 1, "text": "hi", "document": {"file_id": "x"}}) is None
    assert not rx.box.exists() and not rx.sent


def test_too_big(rx):
    assert rx.handle(msg(document={"file_id": "x", "file_name": "big.iso", "file_size": 30 * 1024 * 1024})) is None
    assert "20 MB" in rx.sent[0]


def test_start_command_only_greets(rx):
    assert rx.handle(msg(text="/start")) is None and "Send me" in rx.sent[0]


@pytest.mark.parametrize("bad, good", [("../../.bashrc", "bashrc"), ("a/b\\c.txt", "b_c.txt"), ("", "file"),
                                       ("...", "file"), ("x\x00y.pdf", "xy.pdf")])
def test_safe_name(bad, good):
    assert P.safe_name(bad) == good


def test_recent_newest_first(rx):
    rx.handle(msg(text="one"))
    rx.handle(msg(text="two"))
    assert [i["text"] for i in P.recent(5)] == ["two", "one"]


@pytest.fixture
def keys(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "SECRETS", tmp_path / "secrets.env")
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def test_refuses_a_bot_from_another_programs_settings(keys):
    other = keys / "hermes.env"
    other.write_text("TELEGRAM_BOT_TOKEN=1:shared\n")
    (keys / "secrets.env").write_text("TELEGRAM_CHAT_ID=4242\n")
    cfg = {"phone": {"receive": True}, "secrets": {"extra_env_files": [str(other)]}}
    ok, state, _ = P.Receiver().check(cfg)
    assert not ok and state == "shared"


def test_ready_with_own_bot(keys):
    (keys / "secrets.env").write_text("TELEGRAM_BOT_TOKEN=1:own\nTELEGRAM_CHAT_ID=4242\n")
    assert P.Receiver().check({"phone": {"receive": True}})[0]
    assert P.Receiver().check({"phone": {"receive": False}})[1] == "off"


def test_conflict_stops_listening(keys, monkeypatch):
    (keys / "secrets.env").write_text("TELEGRAM_BOT_TOKEN=1:own\nTELEGRAM_CHAT_ID=4242\n")
    monkeypatch.setattr(connect, "_tg", lambda *a, **k: (409, {"ok": False}))
    states = []
    r = P.Receiver(on_state=lambda s, t: states.append(s))
    r.start({"phone": {"receive": True}})
    r._thread.join(5)
    assert states[-1] == "shared"
