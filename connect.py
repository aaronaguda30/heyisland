"""Check and set up connections: the Groq key and models, and the Telegram bot for "send to my phone".

Standard library only (the app window runs on the system Python). Every function returns
(ok, message, extra) and never raises, so the window can show the message as it is.
Keys are only sent to the service they belong to.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
TELEGRAM = "https://api.telegram.org/bot{token}/{method}"
# Groq answers 403 to Python's default user agent
UA = {"User-Agent": "HeyIsland/0.2 (+https://github.com/kalyanram003/heyisland)"}


def _get(url, headers=None, data=None, timeout=12):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})},
                                 data=json.dumps(data).encode() if data is not None else None)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except ValueError:
            body = {}
        return e.code, body
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return 0, {"error": str(getattr(e, "reason", e))}


# ---------------------------------------------------------------------------- Groq
def groq_check(key):
    """(ok, message, [model ids the key can use])"""
    key = (key or "").strip()
    if not key:
        return False, "Enter a key first.", []
    if not key.startswith("gsk_"):
        return False, "Groq keys start with gsk_. Copy it again from console.groq.com/keys.", []
    code, body = _get(GROQ_MODELS_URL, {"Authorization": f"Bearer {key}"})
    if code == 200:
        models = sorted(m["id"] for m in body.get("data", []) if m.get("active", True))
        chat = [m for m in models if not any(w in m for w in ("whisper", "guard", "orpheus", "tts"))]
        return True, f"Works. {len(chat)} models available.", chat
    if code == 401:
        return False, "Groq says this key is wrong or was deleted.", []
    if code == 0:
        return False, f"Couldn't reach Groq ({body.get('error', 'no internet?')}).", []
    msg = (body.get("error") or {}).get("message") if isinstance(body.get("error"), dict) else None
    return False, f"Groq answered {code}" + (f": {msg}" if msg else "."), []


# ---------------------------------------------------------------------------- Telegram
def _tg(token, method, data=None, timeout=12):
    token = (token or "").strip()
    if not token or ":" not in token:
        return 0, {"description": "That doesn't look like a bot token (it has a colon, like 123456:ABC...)."}
    return _get(TELEGRAM.format(token=urllib.parse.quote(token, safe=":"), method=method), data=data, timeout=timeout)


def telegram_bot(token):
    """(ok, message, bot username)"""
    code, body = _tg(token, "getMe")
    if code == 200 and body.get("ok"):
        name = body["result"].get("username", "")
        return True, f"Bot @{name} is ready.", name
    if code == 401:
        return False, "Telegram says this token is wrong. Copy it again from @BotFather.", ""
    return False, body.get("description") or "Couldn't reach Telegram.", ""


def telegram_find_chat(token):
    """(ok, message, chat id): the chat of the newest message sent to the bot."""
    code, body = _tg(token, "getUpdates", {"timeout": 0, "allowed_updates": ["message"]})
    if code == 409:
        return False, ("Another program is using this bot (Hermes Agent, for example). Type your chat id instead: "
                       "message @userinfobot on Telegram to see it."), ""
    if code != 200 or not body.get("ok"):
        return False, body.get("description") or "Couldn't reach Telegram.", ""
    for update in reversed(body.get("result", [])):
        msg = update.get("message") or update.get("edited_message") or {}
        chat = msg.get("chat") or {}
        if chat.get("id") is not None:
            who = chat.get("first_name") or chat.get("title") or chat.get("username") or "you"
            return True, f"Found your chat with {who}.", str(chat["id"])
    return False, "No message yet. Open your bot in Telegram, send it \"hi\", then try again.", ""


def telegram_send(token, chat_id, text):
    """(ok, message, None)"""
    if not str(chat_id or "").strip():
        return False, "Enter or find your chat id first.", None
    code, body = _tg(token, "sendMessage", {"chat_id": str(chat_id).strip(), "text": text})
    if code == 200 and body.get("ok"):
        return True, "Sent. Check Telegram on your phone.", None
    if code == 400 and "chat not found" in str(body.get("description", "")).lower():
        return False, "Telegram can't find that chat. Send your bot a message first, then find the chat again.", None
    if code == 403:
        return False, "The bot isn't allowed to message you. Open the bot in Telegram and press Start.", None
    return False, body.get("description") or "Couldn't reach Telegram.", None
