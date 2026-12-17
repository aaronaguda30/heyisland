import pytest

import brain
import connect as C
import settings as S


@pytest.fixture
def replies(monkeypatch):
    queue, sent = [], []

    def fake_get(url, headers=None, data=None, timeout=12):
        sent.append((url, headers, data))
        return queue.pop(0)

    monkeypatch.setattr(C, "_get", fake_get)
    return queue, sent


def test_groq_key_shape_is_checked_before_sending(replies):
    queue, sent = replies
    assert C.groq_check("abc")[0] is False and not sent
    assert C.groq_check("")[0] is False and not sent


def test_groq_lists_chat_models(replies):
    queue, sent = replies
    queue.append((200, {"data": [{"id": "qwen/qwen3.8-27b"}, {"id": "whisper-large-v3"},
                                 {"id": "openai/gpt-oss-120b"}, {"id": "meta-llama/llama-prompt-guard-2-22m"}]}))
    ok, msg, models = C.groq_check("gsk_x")
    assert ok and models == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
    assert sent[0][1]["Authorization"] == "Bearer gsk_x" and "groq.com" in sent[0][0]


@pytest.mark.parametrize("code, words", [(401, "wrong"), (0, "reach")])
def test_groq_errors(replies, code, words):
    replies[0].append((code, {"error": "offline"}))
    ok, msg, _ = C.groq_check("gsk_x")
    assert not ok and words in msg


def test_telegram_token_shape(replies):
    assert C.telegram_bot("nocolon")[0] is False and not replies[1]


def test_telegram_find_chat_takes_newest(replies):
    replies[0].append((200, {"ok": True, "result": [
        {"message": {"chat": {"id": 1, "first_name": "Old"}}},
        {"message": {"chat": {"id": 42, "first_name": "Sam"}}}]}))
    assert C.telegram_find_chat("1:a") == (True, "Found your chat with Sam.", "42")


def test_telegram_find_chat_when_bot_is_shared(replies):
    replies[0].append((409, {"ok": False}))
    ok, msg, _ = C.telegram_find_chat("1:a")
    assert not ok and "chat id instead" in msg


def test_telegram_find_chat_needs_a_message(replies):
    replies[0].append((200, {"ok": True, "result": []}))
    assert "send it" in C.telegram_find_chat("1:a")[1]


def test_telegram_send(replies):
    replies[0].append((200, {"ok": True}))
    assert C.telegram_send("1:a", "42", "hi")[0]
    assert replies[1][0][2] == {"chat_id": "42", "text": "hi"}
    assert C.telegram_send("1:a", "", "hi")[0] is False


@pytest.fixture
def conf(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    monkeypatch.setattr(S, "SECRETS", tmp_path / "secrets.env")
    monkeypatch.setattr(S, "CONFIG", tmp_path / "config.toml")
    (tmp_path / "config.toml").write_text("")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    return tmp_path


def test_set_secret_adds_replaces_removes_and_keeps_other_lines(conf):
    (conf / "secrets.env").write_text("# my keys\nOTHER=1\nGROQ_API_KEY=old\n")
    S.set_secret("GROQ_API_KEY", "gsk_new")
    S.set_secret("TELEGRAM_CHAT_ID", "42")
    assert (conf / "secrets.env").read_text() == "# my keys\nOTHER=1\nGROQ_API_KEY=gsk_new\nTELEGRAM_CHAT_ID=42\n"
    assert (conf / "secrets.env").stat().st_mode & 0o777 == 0o600
    S.set_secret("GROQ_API_KEY", "")
    assert "GROQ_API_KEY" not in (conf / "secrets.env").read_text()


def test_set_secret_refuses_odd_values(conf):
    with pytest.raises(ValueError):
        S.set_secret("GROQ_API_KEY", "a\nB=2")
    with pytest.raises(ValueError):
        S.set_secret("bad name", "x")


def test_secret_source(conf, tmp_path, monkeypatch):
    other = tmp_path / "other.env"
    other.write_text("GROQ_API_KEY=from_other\n")
    cfg = {"secrets": {"extra_env_files": [str(other)]}}
    assert S.secret_source("GROQ_API_KEY", cfg) == str(other)
    S.set_secret("GROQ_API_KEY", "gsk_mine")
    assert S.secret_source("GROQ_API_KEY", cfg) == "secrets.env"
    monkeypatch.setenv("GROQ_API_KEY", "env")
    assert S.secret_source("GROQ_API_KEY", cfg) == "environment"


def test_models_from_settings():
    m = brain.configure_models({"models": {"answers": "llama-3.3-70b-versatile", "web_search": " "}})
    assert brain.GROQ_MODELS == ["llama-3.3-70b-versatile", "openai/gpt-oss-20b"]
    assert brain.SEARCH_MODELS == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]       # blank keeps the default
    assert m["vision"] == "qwen/qwen3.8-27b"
    brain.configure_models({})
    assert brain.GROQ_MODELS[0] == "qwen/qwen3.8-27b"


@pytest.mark.parametrize("model, opts", [
    ("qwen/qwen3.8-27b", {"reasoning_format": "hidden", "reasoning_effort": "none"}),
    ("openai/gpt-oss-120b", {"reasoning_effort": "low"}),
    ("llama-3.3-70b-versatile", {}),
])
def test_reasoning_options_only_for_models_that_take_them(model, opts):
    assert brain.reasoning_options(model) == opts
