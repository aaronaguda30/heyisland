"""Questions about your screen and the page open in the browser.

    "what's this error on my screen"         screenshot of the window in front -> Groq (qwen reads images)
    "explain what's on my whole screen"      the whole screen instead
    "summarise this page"                    the page in the browser -> short summary
    "what does this page say about pricing"  a question about that page

These are the only features that send what you see to Groq, and only when you ask.
The screenshot is deleted as soon as it has been sent.
"""
import base64
import html.parser
import os
import re
import subprocess
import tempfile
from pathlib import Path

import httpx

VISION_MODEL = "qwen/qwen3.8-27b"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36"
MAX_IMAGE = 3_500_000            # Groq takes base64 images up to about 4 MB

SCREEN_Q = re.compile(r"\b(on|at|in) (my |the |this )?(whole |entire |full )?screen\b|\bmy screen\b|\bthis screen\b")
NOT_SCREEN = re.compile(r"\b(full ?screen|screenshot|screen ?saver|lock (the )?screen|split screen)\b")
SUMMARY = re.compile(r"(summari[sz]e|tldr|tl dr|give me (a |the )?summary of|read) (this|the) "
                     r"(page|article|website|site|tab|post|blog|doc|documentation)( for me)?"
                     r"|what('s| is) (this|the) (page|article|website|site|tab|post) about"
                     r"|summary of (this|the) (page|article|tab)")
PAGE_Q = re.compile(r".*\b(this|the) (page|article|website|site|tab|post|doc|documentation)\b.*")

DEFAULTS = {
    "screen": {"capture": "window",
               "instructions": "Answer briefly and practically. If it is an error, give the likely cause and the fix."},
    "page": {"max_chars": 14000,
             "summary_instructions": "Summarise the page in 3-5 short bullet-free sentences. Lead with the main point."},
}


def is_screen_question(t):
    return bool(SCREEN_Q.search(t)) and not NOT_SCREEN.search(t)


def page_intent(t):
    """'summary', 'question' or None."""
    if SUMMARY.fullmatch(t):
        return "summary"
    if PAGE_Q.fullmatch(t) and re.match(r"(what|does|is|are|how|why|when|who|which|explain|find|tell|give|list|where)\b", t):
        return "question"
    return None


class _Text(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "button", "iframe"}
    BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "tr", "section", "article", "pre", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.title, self._in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)


def html_text(page):
    p = _Text()
    p.feed(page)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.out))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return p.title.strip(), text


def fetch_page(url, timeout=15):
    r = httpx.get(url, headers={"User-Agent": UA, "Accept-Language": "en"}, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    if "html" not in r.headers.get("content-type", "html"):
        return "", r.text[:200000] if r.headers.get("content-type", "").startswith("text/") else ""
    return html_text(r.text)


def screenshot(whole=False):
    """Capture to a private temp file; returns the JPEG bytes. The file is removed right away."""
    fd, path = tempfile.mkstemp(suffix=".jpg", dir=os.environ.get("XDG_RUNTIME_DIR") or None)
    os.close(fd)
    try:
        for quality in (75, 50, 30):
            cmd = ["scrot", "-o", "-q", str(quality)] + ([] if whole else ["-u"]) + [path]
            subprocess.run(cmd, capture_output=True, timeout=10)
            data = Path(path).read_bytes() if os.path.exists(path) else b""
            if data and len(data) * 4 / 3 < MAX_IMAGE:
                return data
        return b""
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def ask_image(question, jpeg, key, instructions, max_tokens=700, model=None):
    from brain import reasoning_options
    model = model or VISION_MODEL
    img = base64.b64encode(jpeg).decode()
    body = {"model": model, "max_tokens": max_tokens, "temperature": 0.3, **reasoning_options(model),
            "messages": [
                {"role": "system", "content": "You look at a screenshot of the user's Linux laptop screen and answer "
                                              "their question about it. " + instructions +
                                              " Plain text, no markdown. Never repeat passwords or keys you see."},
                {"role": "user", "content": [{"type": "text", "text": question},
                                             {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + img}}]}]}
    try:
        r = httpx.post(GROQ_URL, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=60)
        if r.status_code != 200:
            return None
        text = r.json()["choices"][0]["message"]["content"] or ""
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        return re.sub(r"[*_#`>|]", "", text).strip() or None
    except (httpx.HTTPError, KeyError, ValueError):
        return None
