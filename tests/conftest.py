"""Test setup: keep every test away from the real desktop, network and your own settings."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="heyisland-test-")
for name in ("GROQ_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
    os.environ.pop(name, None)

import pytest  # noqa: E402


@pytest.fixture
def calls(monkeypatch):
    """Record desktop actions instead of running them."""
    import commands
    import features

    log = []
    fake_run = lambda *a, wait=True: log.append(a) or ""  # noqa: E731
    for mod in (commands, features):
        monkeypatch.setattr(mod, "run", fake_run)
        monkeypatch.setattr(mod, "key", lambda *k: log.append(("key",) + k))
    monkeypatch.setattr(commands, "browser", lambda url: log.append(("browser", url)))
    return log
