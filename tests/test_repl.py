"""Tests for the text REPL."""
import runpy
import subprocess
from types import SimpleNamespace

import pytest

import commands
import features
import repl
import settings


@pytest.fixture(autouse=True)
def restore(monkeypatch):
    """dry_run() swaps real functions; put them back after each test."""
    for owner, name in [
        (subprocess, "run"), (subprocess, "Popen"),
        (commands, "run"), (commands, "key"), (commands, "browser"),
        (features, "run"), (features, "key"),
        (features, "REMINDERS"), (features, "NOTES"), (features, "LAST_RUN"),
        (features.Features, "_reminder_loop"),
        (features.clipboard.ClipboardHistory, "start"),
    ]:
        monkeypatch.setattr(owner, name, getattr(owner, name))


def type_lines(monkeypatch, lines, *args):
    """Pretend the user typed these lines, then reached EOF."""
    answers = iter(lines)

    def fake_input(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr("sys.argv", ["repl.py", *args])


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


@pytest.fixture
def popen_calls(monkeypatch):
    """Trap the launch boundary so even a broken dry run cannot start a program."""
    calls = []

    def fake_popen(args, **kwargs):
        calls.append((args, kwargs.get("cwd")))
        return SimpleNamespace(returncode=0, communicate=lambda timeout: ("", None))

    def unexpected_run(*args, **kwargs):
        pytest.fail("Unintercepted subprocess.run")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(subprocess, "run", unexpected_run)
    return calls


@pytest.mark.parametrize("live", [False, True])
def test_dev_command_at_cli(monkeypatch, capsys, tmp_path, popen_calls, live):
    project = tmp_path / "probe-project"
    project.mkdir()
    config = tmp_path / "config.toml"
    config.write_text(settings.dump_toml({
        "dev": {
            "project": project.name,
            "project_roots": [str(tmp_path)],
            "commands": {"run the tests": "echo repl-probe"},
        },
    }), encoding="utf-8")
    monkeypatch.setattr(settings, "CONF_DIR", tmp_path)
    monkeypatch.setattr(settings, "CONFIG", config)
    monkeypatch.setattr(settings, "SECRETS", tmp_path / "secrets.env")
    monkeypatch.setattr(features, "CONFIG", config)
    monkeypatch.setattr(features, "STATE_DIR", tmp_path)
    monkeypatch.setattr(features, "LAST_RUN", tmp_path / "last_run.log")
    monkeypatch.setattr(features.clipboard.ClipboardHistory, "start", lambda self: None)
    monkeypatch.setattr(features.Features, "_reminder_loop", lambda self: None)

    class InlineThread:
        # Run the real job before assertions, without racing the REPL's exit.
        def __init__(self, target, args=(), *, daemon=None):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)

    monkeypatch.setattr(features, "threading", SimpleNamespace(Lock=features.threading.Lock, Thread=InlineThread))
    type_lines(monkeypatch, ["hey, run the tests"], *(["--live"] if live else []))
    runpy.run_path(repl.__file__, run_name="__main__")

    out = capsys.readouterr().out
    assert "features: running in the background" in out
    if live:
        assert popen_calls == [(["bash", "-lc", "echo repl-probe"], project)]
        assert "LIVE mode" in out
        assert "dry run: subprocess" not in out
    else:
        assert popen_calls == []
        assert "dry run: subprocess ['bash', '-lc', 'echo repl-probe']" in out
        assert not (tmp_path / "last_run.log").exists()


def test_dry_run_subprocess_results(popen_calls):
    repl.dry_run()
    cmd = ["echo", "repl-probe"]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert (result.args, result.returncode, result.stdout, result.stderr) == (cmd, 0, "", "")
    result = subprocess.run(cmd, capture_output=True)
    assert (result.stdout, result.stderr) == (b"", b"")
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL)
    assert (result.stdout, result.stderr) == (None, None)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.communicate(b"probe") == (None, None)
    assert proc.poll() == 0
    assert popen_calls == []
