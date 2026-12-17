"""Answers questions. Free sources only; the only key is a free Groq API key.

- exchange rates: open.er-api.com
- weather:        wttr.in
- live questions: Groq's built-in browser search (gpt-oss-120b, falls back to 20b)
- everything else: Groq qwen; if it says it lacks live data, retry with search
"""
import re
from datetime import datetime

import httpx

import settings

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_DEFAULTS = settings.MODEL_DEFAULTS
GROQ_MODELS = [MODEL_DEFAULTS["answers"], MODEL_DEFAULTS["answers_backup"]]
SEARCH_MODELS = [MODEL_DEFAULTS["web_search"], MODEL_DEFAULTS["web_search_backup"]]


def configure_models(cfg):
    """Use the models from [models] in config.toml (e.g. bigger ones on a paid Groq plan)."""
    global GROQ_MODELS, SEARCH_MODELS
    m = {**MODEL_DEFAULTS, **{k: v.strip() for k, v in cfg.get("models", {}).items() if isinstance(v, str) and v.strip()}}
    GROQ_MODELS = list(dict.fromkeys([m["answers"], m["answers_backup"]]))
    SEARCH_MODELS = list(dict.fromkeys([m["web_search"], m["web_search_backup"]]))
    return m


def reasoning_options(model):
    """Extra options only the reasoning models understand; other models would reject them."""
    if model.startswith("qwen/qwen3"):
        return {"reasoning_format": "hidden", "reasoning_effort": "none"}
    if "gpt-oss" in model:
        return {"reasoning_effort": "low"}
    return {}
NO_LIVE = re.compile(r"(don't|do not|cannot|can't) (have )?(access|browse|check)|real-time|live (data|updates|scores)|"
                     r"knowledge cutoff|as of my|check a (live|reliable)|i'm not able to", re.I)
SYSTEM = ("You are HeyIsland, a concise assistant on {who} Linux laptop{where}. Your answer is shown "
          "in a small pop-up, so reply in one to three short sentences of plain text: no lists, "
          "no markdown, no emoji.{local} Today is {now}.")
SEARCH_RULES = (" Search the web, give exact numbers with the date or time of the data, and never guess "
                "a score or price.{local_prices} For live sports give the match, the latest score and the overs.")

CURRENCIES = {
    "dollar": "USD", "usd": "USD", "euro": "EUR", "eur": "EUR", "pound": "GBP", "gbp": "GBP",
    "yen": "JPY", "dirham": "AED", "riyal": "SAR", "ringgit": "MYR", "yuan": "CNY",
    "singapore dollar": "SGD", "australian dollar": "AUD", "canadian dollar": "CAD",
    "rupee": "INR", "inr": "INR", "bitcoin": None,
}
SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}
LIVE_WORDS = re.compile(
    r"\b(today|tonight|now|current|currently|latest|live|score|scores|match|ipl|cricket|football|news|"
    r"gold|silver|petrol|diesel|gas|price|prices|rate|stock|share|sensex|nifty|nasdaq|who won|winner|"
    r"result|results|release|launched|"
    r"election|update|trending|this week|yesterday|tomorrow|202\d)\b")


def groq_key():
    return settings.secret("GROQ_API_KEY")


def groq(messages, key, max_tokens=300):
    for model in GROQ_MODELS:
        body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0.4,
                **reasoning_options(model)}
        try:
            r = httpx.post(GROQ_URL, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=20)
            if r.status_code != 200:
                continue
            text = r.json()["choices"][0]["message"]["content"] or ""
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
            text = re.sub(r"[*_#`>|]", "", text).strip()
            if text:
                return text
        except (httpx.HTTPError, KeyError, ValueError):
            continue
    return None


def search_answer(messages, key):
    """Ask a gpt-oss model that browses the web itself (Groq browser_search tool)."""
    for model in SEARCH_MODELS:
        body = {"model": model, "messages": messages, "tools": [{"type": "browser_search"}],
                "tool_choice": "required", "max_tokens": 900, **reasoning_options(model)}
        try:
            r = httpx.post(GROQ_URL, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=45)
            if r.status_code != 200:
                continue
            text = r.json()["choices"][0]["message"]["content"] or ""
            text = re.sub(r"【[^】]*】", "", text)                 # citation marks
            text = re.sub(r"[*_#`>|]", "", text).strip()
            if text:
                return text
        except (httpx.HTTPError, KeyError, ValueError):
            continue
    return None


def currency(q, home="USD"):
    found = []
    for name, code in sorted(CURRENCIES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{name}s?\b", q) and code and code not in found:
            found.append(code)
    if not found or not re.search(r"\b(rate|price|value|worth|convert|in|to)\b", q):
        return None
    base = next((c for c in found if c != home), None)
    if not base:
        return None
    target = next((c for c in found if c != base), home)
    m = re.search(r"\b(\d+(?:\.\d+)?)\b", q)
    amount = float(m.group(1)) if m else 1.0
    try:
        d = httpx.get(f"https://open.er-api.com/v6/latest/{base}", timeout=8).json()
        value = d["rates"][target] * amount
    except (httpx.HTTPError, KeyError, ValueError):
        return None
    sym = SYMBOLS.get(target, target + " ")
    return f"{amount:g} {base} = {sym}{value:,.2f} right now (open.er-api.com)."


def weather(q):
    if "weather" not in q and "temperature" not in q and "rain" not in q:
        return None
    m = re.search(r"\bin ([a-z][a-z .]+?)(?: today| now| tomorrow)?$", q)
    place = m.group(1).strip().replace(" ", "+") if m else ""
    try:
        r = httpx.get(f"https://wttr.in/{place}", params={"format": "%l: %C, %t (feels %f), humidity %h, wind %w"},
                      timeout=8, headers={"User-Agent": "curl"})
        text = r.text.strip()
        return text if r.status_code == 200 and text and "Unknown" not in text else None
    except httpx.HTTPError:
        return None


class Brain:
    def __init__(self):
        self.key = groq_key()
        self.history = []
        try:
            cfg = settings.load_config()
        except Exception:          # a broken config must not stop answers
            cfg = {}
        configure_models(cfg)
        a = cfg.get("assistant", {})
        name, country = a.get("user_name", "").strip(), a.get("country", "").strip()
        self.home = a.get("currency", "USD").upper()
        self.fill = {
            "who": f"{name}'s" if name else "the user's",
            "where": f" in {country}" if country else "",
            "local": (f" Prefer {country}'s units, prices in {self.home} and local context." if country else ""),
            "local_prices": (f" For gold, silver or fuel give today's {country} rates in {self.home}." if country else ""),
        }

    def answer(self, question, status=lambda s: None):
        """Return (answer_text, source_label)."""
        q = question.lower().strip(" ?.!")
        ans = currency(q, self.home)
        if ans:
            return ans, "Exchange rate"
        ans = weather(q)
        if ans:
            return ans, "Weather"
        if not self.key:
            return "Questions need GROQ_API_KEY (see README).", "HeyIsland"
        now = datetime.now().strftime("%A %d %B %Y, %I:%M %p")
        system = SYSTEM.format(now=now, **self.fill)
        msgs = [{"role": "system", "content": system}] + self.history[-6:]
        msgs.append({"role": "user", "content": question})
        source, ans = "HeyIsland", None
        if not LIVE_WORDS.search(q):
            status("Thinking")
            ans = groq(msgs, self.key)
        if ans is None or NO_LIVE.search(ans):
            status("Searching the web")
            web = search_answer([{"role": "system", "content": system + SEARCH_RULES.format(**self.fill)}]
                                + msgs[1:], self.key)
            if web:
                ans, source = web, "Web"
        if not ans:
            return "I couldn't reach Groq just now.", "HeyIsland"
        self.history += [{"role": "user", "content": question}, {"role": "assistant", "content": ans}]
        return ans, source
