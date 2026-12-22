"""Tests for the text REPL."""
import pytest

import commands
import features
import repl


@pytest.fixture(autouse=True)
def restore(monkeypatch):
    """dry_run() swaps real functions; put them back after each test."""
    for owner, name in [
        (commands, "run"), (commands, "key"), (commands, "browser"),
        (features, "run"), (features, "key"),
        (features, "REMINDERS"), (features, "NOTES"),
        (features.Features, "_reminder_loop"),
        (features.clipboard.ClipboardHistory, "start"),
    ]:
        monkeypatch.setattr(owner, name, getattr(owner, name))


def type_lines(monkeypatch, lines):
    """Pretend the user typed these lines, then pressed Ctrl+Z."""
    answers = iter(lines)

    def fake_input(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr("sys.argv", ["repl.py"])


def test_text_without_trigger_is_ignored(monkeypatch, capsys):
    type_lines(monkeypatch, ["hey guys welcome back"])
    repl.main()
    assert "ignored" in capsys.readouterr().out


def test_open_youtube_only_pretends(monkeypatch, capsys):
    type_lines(monkeypatch, ["hey, open youtube"])
    repl.main()
    out = capsys.readouterr().out
    assert "dry run: browser" in out
    assert "Opening youtube." in out
