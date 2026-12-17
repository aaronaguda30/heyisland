"""Phone -> laptop: receive what you send to your HeyIsland Telegram bot and save it in "Island Files".

    text and links   -> Island Files/Messages.md (and copied to the clipboard)
    photos           -> Island Files/Photos/
    videos           -> Island Files/Videos/
    voice and audio  -> Island Files/Voice/
    documents        -> Island Files/Files/

Safety:
- Only messages from YOUR chat (TELEGRAM_CHAT_ID) are accepted; anything else is ignored, unread.
- Received files are only saved, never opened or run.
- It only listens on a bot that is HeyIsland's own (key saved in secrets.env or the environment).
  A bot shared with another program (an AI agent, say) is refused: Telegram lets one program
  receive per bot, and listening would take that program's messages.

Standard library only: it runs in the tray app (system Python), so it works while the mic is off.
"""
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import connect
import settings

FILE_URL = "https://api.telegram.org/file/bot{token}/{path}"
MAX_BYTES = 20 * 1024 * 1024             # Telegram bots can download files up to 20 MB
RECEIVED = settings.CONF_DIR / "received.jsonl"
FOLDERS = {"photo": "Photos", "video": "Videos", "voice": "Voice", "file": "Files"}
URL = re.compile(r"https?://\S+")


def inbox(cfg):
    return Path(os.path.expanduser(cfg.get("phone", {}).get("inbox", "~/Island Files")))


def safe_name(name, fallback="file"):
    """A plain file name: no folders, no hidden files, nothing odd."""
    name = os.path.basename(str(name or "")).replace("\x00", "")
    name = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "_", name).strip(" .")
    return name[:120] or fallback


def unique(path):
    if not path.exists():
        return path
    for i in range(2, 1000):
        p = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not p.exists():
            return p
    return path.with_name(f"{path.stem} {time.time_ns()}{path.suffix}")


def record(item, keep=1000):
    settings.CONF_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if RECEIVED.stat().st_size > 1_000_000:          # keep the newest entries; the files themselves stay
            RECEIVED.write_text("\n".join(RECEIVED.read_text().splitlines()[-keep:]) + "\n")
    except OSError:
        pass
    with RECEIVED.open("a") as fh:
        fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    os.chmod(RECEIVED, 0o600)


def recent(n=5):
    """The newest things received from the phone, newest first."""
    try:
        lines = RECEIVED.read_text().splitlines()[-200:]
    except OSError:
        return []
    items = []
    for line in reversed(lines):
        try:
            items.append(json.loads(line))
        except ValueError:
            continue
        if len(items) >= n:
            break
    return items


def media_of(msg):
    """(kind, file_id, file name, size) of the media in a message, or None."""
    when = datetime.fromtimestamp(msg.get("date", time.time())).strftime("%Y-%m-%d %H.%M")
    if msg.get("photo"):
        p = msg["photo"][-1]                     # largest size
        return "photo", p["file_id"], f"{when} photo.jpg", p.get("file_size", 0)
    for field, kind, default in (("document", "file", "file"), ("video", "video", "video.mp4"),
                                 ("voice", "voice", "voice.ogg"), ("audio", "voice", "audio.mp3"),
                                 ("video_note", "video", "video note.mp4"), ("animation", "video", "animation.mp4")):
        m = msg.get(field)
        if m:
            name = safe_name(m.get("file_name") or default, default)
            return kind, m["file_id"], f"{when} {name}", m.get("file_size", 0)
    return None


class Receiver:
    """Long-polls the bot in a background thread. on_item(item) is called for each saved thing."""

    def __init__(self, on_item=lambda item: None, on_state=lambda state, text: None, copy=lambda text: None):
        self.on_item, self.on_state, self.copy = on_item, on_state, copy
        self.state, self.text = "off", "Receiving is off."
        self._stop = threading.Event()
        self._thread = None
        self.offset = None

    # ------------------------------------------------------------------ control
    @staticmethod
    def wanted(cfg):
        """What receiving depends on; HeyIsland restarts the receiver only when this changes."""
        p = cfg.get("phone", {})
        return (p.get("receive", False), p.get("inbox", "~/Island Files"), settings.secret("TELEGRAM_BOT_TOKEN", cfg),
                settings.secret("TELEGRAM_CHAT_ID", cfg), settings.secret_source("TELEGRAM_BOT_TOKEN", cfg))

    def check(self, cfg):
        """(ok, state, message): can we receive with these settings?"""
        if not cfg.get("phone", {}).get("receive", False):
            return False, "off", "Receiving is off."
        token = settings.secret("TELEGRAM_BOT_TOKEN", cfg)
        chat = settings.secret("TELEGRAM_CHAT_ID", cfg)
        if not token:
            return False, "setup", "Set up the phone first (bot token)."
        if settings.secret_source("TELEGRAM_BOT_TOKEN", cfg) not in ("secrets.env", "environment"):
            return False, "shared", ("This bot comes from another program's settings, so HeyIsland won't listen on it. "
                                     "Make a bot just for HeyIsland (Set up your phone, step 1) and save its token.")
        if not chat:
            return False, "setup", "Find and save your chat id first."
        return True, "ready", ""

    def start(self, cfg):
        self.stop()
        ok, state, text = self.check(cfg)
        if not ok:
            self._set(state, text)
            return False
        self.cfg = cfg
        self.token = settings.secret("TELEGRAM_BOT_TOKEN", cfg)
        self.chat = str(settings.secret("TELEGRAM_CHAT_ID", cfg)).strip()
        previous = self._thread
        self._stop = stop = threading.Event()

        def run():
            if previous and previous.is_alive():
                previous.join(70)                # its last long poll must end, or Telegram says "conflict"
            self._loop(stop)
        self._set("receiving", f"Receiving. Anything you send the bot is saved in {inbox(cfg)}.")
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._stop.set()
        if self.state == "receiving":
            self._set("off", "Receiving is off.")

    def _set(self, state, text):
        self.state, self.text = state, text
        self.on_state(state, text)

    # ------------------------------------------------------------------ loop
    def _loop(self, stop):
        while not stop.is_set():
            data = {"timeout": 50, "allowed_updates": ["message"]}
            if self.offset is not None:
                data["offset"] = self.offset
            code, body = connect._tg(self.token, "getUpdates", data, timeout=65)
            if stop.is_set():
                return
            if code == 409:
                self._set("shared", "Another program is receiving from this bot, so HeyIsland stopped listening. "
                                    "Make a bot just for HeyIsland.")
                return
            if code == 401:
                self._set("error", "Telegram says the bot token is wrong.")
                return
            if code != 200 or not body.get("ok"):
                stop.wait(15)                    # offline or Telegram busy: try again
                continue
            for update in body.get("result", []):
                self.offset = update["update_id"] + 1
                msg = update.get("message")
                if msg:
                    try:
                        self.handle(msg)
                    except Exception as e:       # one bad message must not stop receiving
                        self._reply(f"Couldn't save that: {e}")

    def handle(self, msg):
        if str((msg.get("chat") or {}).get("id")) != self.chat:
            return None                          # not you: ignore without reading or downloading
        box = inbox(self.cfg)
        when = datetime.fromtimestamp(msg.get("date", time.time()))
        media = media_of(msg)
        text = msg.get("text") or msg.get("caption") or ""
        if text.strip() in ("/start", "/help"):
            self._reply("Hi! Send me text, links, photos, videos, voice notes or files and I'll save them on your "
                        f"laptop in \"{box.name}\".")
            return None
        item = {"time": when.isoformat(timespec="seconds")}
        if media:
            kind, file_id, name, size = media
            if size and size > MAX_BYTES:
                self._reply("That's over 20 MB, which Telegram bots can't download. Send it as a link instead.")
                return None
            folder = box / FOLDERS[kind]
            folder.mkdir(parents=True, exist_ok=True)
            path = unique(folder / name)
            self.download(file_id, path)
            item.update(kind=kind, path=str(path), name=path.name)
            if text:
                item["text"] = text
        elif text:
            item.update(kind="link" if URL.search(text) else "text", text=text)
            if self.cfg.get("phone", {}).get("copy_text_to_clipboard", True):
                self.copy(text)
        else:
            return None
        self._append_messages(box, when, item)
        record(item)
        self.on_item(item)
        if self.cfg.get("phone", {}).get("reply_on_phone", True):
            where = f"{box.name}/{FOLDERS[item['kind']]}" if "path" in item else f"{box.name}/Messages.md"
            self._reply(f"✅ Saved on your laptop in {where}")
        return item

    def download(self, file_id, path):
        code, body = connect._tg(self.token, "getFile", {"file_id": file_id})
        if code != 200 or not body.get("ok"):
            raise OSError(body.get("description") or "Telegram didn't send the file")
        url = FILE_URL.format(token=urllib.parse.quote(self.token, safe=":"), path=body["result"]["file_path"])
        tmp = path.with_name("." + path.name + ".part")
        got = 0
        with urllib.request.urlopen(urllib.request.Request(url, headers=connect.UA), timeout=60) as r, tmp.open("wb") as fh:
            while chunk := r.read(65536):
                got += len(chunk)
                if got > MAX_BYTES:
                    raise OSError("file too big")
                fh.write(chunk)
        os.chmod(tmp, 0o644)
        tmp.replace(path)

    @staticmethod
    def _append_messages(box, when, item):
        box.mkdir(parents=True, exist_ok=True)
        md = box / "Messages.md"
        new = not md.exists()
        with md.open("a") as fh:
            if new:
                fh.write("# From my phone\n\nSaved by HeyIsland. Newest at the bottom.\n")
            line = item.get("text", "")
            if "path" in item:
                line = f"[{item['name']}]({FOLDERS[item['kind']]}/{urllib.parse.quote(item['name'])})" + \
                       (f"  \n{line}" if line else "")
            fh.write(f"\n**{when.strftime('%d %b %Y, %-I:%M %p')}**  \n{line}\n")

    def _reply(self, text):
        connect.telegram_send(self.token, self.chat, text)

