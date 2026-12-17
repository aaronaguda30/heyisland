"""Nothing that looks like a real key may be committed. Runs in CI and locally."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "Groq key": re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    "Telegram bot token": re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}\b"),
    "OpenAI-style key": re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        return [ROOT / f for f in out.splitlines()]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and ".venv" not in p.parts]


def test_no_keys_in_the_repo():
    found = []
    for path in tracked_files():
        if path.suffix in (".png", ".jpg", ".onnx") or not path.is_file():
            continue
        text = path.read_text(errors="ignore")
        for name, pat in PATTERNS.items():
            if pat.search(text):
                found.append(f"{path.relative_to(ROOT)}: {name}")
    assert not found, "Remove these before committing:\n" + "\n".join(found)


def test_private_files_are_ignored():
    names = ["secrets.env", ".env", "config.toml", "notes.md", "reminders.json", "received.jsonl", "app-errors.log"]
    try:
        out = subprocess.run(["git", "check-ignore", *names], cwd=ROOT, capture_output=True, text=True).stdout.split()
    except OSError:
        return
    assert sorted(out) == sorted(names), f"not ignored: {set(names) - set(out)}"
