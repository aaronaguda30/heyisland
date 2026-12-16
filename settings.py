"""Where HeyIsland keeps things, and how it reads settings and keys.

Nothing personal lives in the code folder. Your settings, notes, reminders and logs
are in ~/.config/heyisland/ (created on first run from config.example.toml).

Keys are read, in order, from:
  1. environment variables (GROQ_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)
  2. ~/.config/heyisland/secrets.env   (KEY=value lines, keep it private: chmod 600)
  3. any extra file listed in config.toml -> [secrets] extra_env_files
     (for example ~/.hermes/.env if you already use Hermes Agent)
"""
import os
import shutil
import tomllib
from pathlib import Path

APP = "heyisland"
HERE = Path(__file__).resolve().parent
MODELS = HERE / "models"
CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP
CONFIG = CONF_DIR / "config.toml"
EXAMPLE = HERE / "config.example.toml"
SECRETS = CONF_DIR / "secrets.env"
NOTES = CONF_DIR / "notes.md"
REMINDERS = CONF_DIR / "reminders.json"
LAST_RUN = CONF_DIR / "last_run.log"
LOG = CONF_DIR / "heyisland.log"
ENABLED = CONF_DIR / "enabled"
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), f"{APP}.sock")


def load_config():
    """Read ~/.config/heyisland/config.toml, creating it from the example the first time."""
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG.exists() and EXAMPLE.exists():
        shutil.copy(EXAMPLE, CONFIG)
    with CONFIG.open("rb") as fh:
        return tomllib.load(fh)


def _read_env_file(path):
    out = {}
    try:
        for line in Path(os.path.expanduser(path)).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip().removeprefix("export ").strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    return out


def secret(name, cfg=None):
    """A key from the environment, secrets.env or an extra env file. None if missing."""
    if os.environ.get(name):
        return os.environ[name]
    files = [SECRETS]
    try:
        cfg = cfg if cfg is not None else load_config()
        files += cfg.get("secrets", {}).get("extra_env_files", [])
    except (OSError, tomllib.TOMLDecodeError):
        pass
    for f in files:
        value = _read_env_file(f).get(name)
        if value:
            return value
    return None


def enabled():
    try:
        return ENABLED.read_text().strip() != "off"
    except OSError:
        return True


def set_enabled(on):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    ENABLED.write_text("on\n" if on else "off\n")
