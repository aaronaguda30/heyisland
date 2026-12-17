"""Find and open your files by voice.

    "open my resume"              opens the best match
    "open my resume pdf"          only PDFs
    "find my invoice"             lists the matches in the island
    "open the second one"         opens one from that list
    "where is my resume"          says which folder it is in
    "show my resume in the folder" opens the folder
    "open the latest download"    newest file in Downloads (also: last screenshot, latest pdf)
    "open my downloads"           opens a standard folder

Nothing is indexed or stored and nothing leaves the laptop: the folders in [files] roots are
scanned when you ask, with a time limit. Programs and scripts are never launched by voice;
for those HeyIsland opens the folder instead.
"""
import os
import re
import time
import unicodedata
import urllib.parse
from difflib import SequenceMatcher
from pathlib import Path

DEFAULT_ROOTS = ["~/Desktop", "~/Documents", "~/Downloads", "~/Pictures", "~/Videos", "~/Music", "~"]
SKIP = {"node_modules", "__pycache__", "site-packages", "venv", "env", "target", "build", "dist",
        "snap", "go", "Trash", "vendor", "bower_components"}
PARTIAL = (".part", ".crdownload", ".tmp", ".download")

TYPES = {
    "pdf": {".pdf"},
    "document": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md"},
    "word": {".doc", ".docx", ".odt"},
    "spreadsheet": {".xls", ".xlsx", ".ods", ".csv"},
    "presentation": {".ppt", ".pptx", ".odp", ".key"},
    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".svg", ".bmp"},
    "video": {".mp4", ".mkv", ".webm", ".mov", ".avi"},
    "audio": {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus"},
    "archive": {".zip", ".tar", ".gz", ".7z", ".rar", ".xz"},
    "text": {".txt", ".md"},
}
TYPE_WORDS = {
    "pdf": "pdf", "pdfs": "pdf", "document": "document", "documents": "document", "doc": "word",
    "docx": "word", "word": "word", "spreadsheet": "spreadsheet", "sheet": "spreadsheet",
    "excel": "spreadsheet", "csv": "spreadsheet", "presentation": "presentation", "slides": "presentation",
    "ppt": "presentation", "powerpoint": "presentation", "image": "image", "photo": "image",
    "picture": "image", "pic": "image", "screenshot": "image", "png": "image", "jpg": "image",
    "video": "video", "movie": "video", "song": "audio", "audio": "audio", "recording": "audio",
    "zip": "archive", "archive": "archive", "text": "text", "folder": "folder", "directory": "folder",
}
STOP = {"my", "the", "a", "an", "file", "files", "called", "named", "that", "i", "saved", "downloaded",
        "of", "for", "on", "in", "laptop", "computer", "one", "this", "latest", "last", "newest", "recent"}
FOLDERS = {"downloads": "Downloads", "download": "Downloads", "documents": "Documents",
           "pictures": "Pictures", "photos": "Pictures", "desktop": "Desktop", "videos": "Videos",
           "music": "Music", "home": ""}
RISKY = {".desktop", ".sh", ".appimage", ".run", ".bin", ".exe", ".bat", ".py", ".deb", ".jar", ".msi"}
TYPE_END = r"(?:files?|folder|pdf|document|spreadsheet|sheet|presentation|slides|photo|picture|video|song)"
ORDINALS = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3,
            "three": 3, "fourth": 4, "4th": 4, "four": 4, "fifth": 5, "5th": 5, "five": 5}


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return re.sub(r"[\W_]+", " ", s).strip()


def parse_query(words):
    """'my resume pdf' -> (['resume'], 'pdf'). Spoken 'p d f' becomes 'pdf'."""
    words = re.sub(r"\bp d f\b", "pdf", words)
    tokens, kind = [], None
    for w in norm(words).split():
        if w in TYPE_WORDS and (kind is None or tokens):
            kind = TYPE_WORDS[w]
            if w == "screenshot":
                tokens.append(w)
        elif w not in STOP:
            tokens.append(w)
    return tokens, kind


def walk(roots, max_depth=5, budget=2.5):
    """Yield (path, rank, is_dir, mtime) under roots, skipping hidden and build folders.
    rank is the position of the root in the list, so earlier roots win ties."""
    seen, stop_at = set(), time.monotonic() + budget
    for rank, root in enumerate(roots):
        root = Path(os.path.expanduser(root))
        stack = [(root, 0)]
        while stack:
            if time.monotonic() > stop_at:
                return
            d, depth = stack.pop()
            try:
                real = d.resolve()
                if real in seen:
                    continue
                seen.add(real)
                entries = list(os.scandir(d))
            except OSError:
                continue
            for e in entries:
                if e.name.startswith(".") or e.name in SKIP:
                    continue
                try:
                    is_dir = e.is_dir(follow_symlinks=False)
                    if is_dir and depth < max_depth:
                        stack.append((Path(e.path), depth + 1))
                    if not is_dir and not e.is_file():
                        continue
                    yield Path(e.path), rank, is_dir, e.stat(follow_symlinks=False).st_mtime
                except OSError:
                    continue


def search(tokens, kind=None, roots=None, max_depth=5, budget=2.5, limit=8):
    """Best matches first: your usual folders before deep project folders, then exact name,
    then all words as whole words, then newest."""
    roots = roots or DEFAULT_ROOTS
    want_dirs = kind == "folder"
    exts = TYPES.get(kind, set())
    query = " ".join(tokens)
    found = {}
    home = os.path.expanduser("~").rstrip("/")
    root_rank = [0 if os.path.expanduser(r).rstrip("/") != home else 1 for r in roots]
    for path, rank, is_dir, mtime in walk(roots, max_depth, budget):
        place = root_rank[rank]
        if want_dirs and not is_dir:
            continue
        if is_dir and not (want_dirs or (tokens and not kind)):     # "open my resumes" may be a folder
            continue
        if exts and path.suffix.lower() not in exts:
            continue
        if path.name.endswith(PARTIAL):
            continue
        name = norm(path.stem if not is_dir else path.name)
        words = name.split()
        compact = name.replace(" ", "")
        if tokens:
            whole = sum(t in words or t + "s" in words or t.rstrip("s") in words for t in tokens)
            if all(t in name or t in compact for t in tokens):
                fuzzy = 0
            elif all(any(SequenceMatcher(None, t, w).ratio() >= 0.8 for w in words) for t in tokens):
                fuzzy = 1
            else:
                continue
            exact = name == query or compact == query.replace(" ", "")
            score = (fuzzy, place, not exact, -whole, is_dir, -mtime)
        else:
            score = (0, place, True, 0, is_dir, -mtime)
        key = path.resolve()
        if key not in found or score < found[key][0]:
            found[key] = (score, path)
    return [p for _, p in sorted(found.values())[:limit]]


def latest(folder, exts=None, name_has=None):
    best = None
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return None
    for e in entries:
        if e.name.startswith(".") or e.name.endswith(PARTIAL):
            continue
        try:
            if not e.is_file():
                continue
            if exts and Path(e.name).suffix.lower() not in exts:
                continue
            if name_has and name_has not in e.name.lower():
                continue
            m = e.stat().st_mtime
        except OSError:
            continue
        if best is None or m > best[0]:
            best = (m, Path(e.path))
    return best[1] if best else None


def where(path):
    home = Path.home()
    parent = path.parent
    try:
        rel = parent.relative_to(home)
        return "your home folder" if str(rel) == "." else str(rel)
    except ValueError:
        return str(parent)


def is_risky(path):
    if path.is_dir():
        return False
    try:
        return path.suffix.lower() in RISKY or os.access(path, os.X_OK)
    except OSError:
        return True


class Files:
    """Voice commands for files. handle() returns a reply, an ("answer", title, text) tuple, or None."""

    def __init__(self, run, failed):
        self.run = run
        self.Failed = failed
        self.cfg = {}
        self.known = {"settings", "config", "notes"}
        self.last = []

    def configure(self, cfg, known_names=()):
        self.cfg = cfg.get("files", {})
        self.known = {k.lower() for k in known_names} | {"settings", "config", "notes"}

    @property
    def roots(self):
        return self.cfg.get("roots", DEFAULT_ROOTS)

    def _search(self, tokens, kind):
        return search(tokens, kind, self.roots, self.cfg.get("max_depth", 5), self.cfg.get("time_limit_seconds", 2.5))

    def open(self, path):
        if is_risky(path):
            self.run("xdg-open", str(path.parent), wait=False)
            return f"{path.name} is a program, so I opened its folder instead."
        self.run("xdg-open", str(path), wait=False)
        return f"Opening {path.name}."

    def _missing(self, tokens, kind):
        what = " ".join(tokens) or (kind or "file")
        return self.Failed(f"Couldn't find a file called \"{what}\".")

    def handle(self, t):
        # "open the second one" after "find ..."
        m = re.fullmatch(r"open (?:the )?(?:number )?(\w+)(?: one| file| result)?", t)
        if m and m.group(1) in ORDINALS:
            if not self.last:
                raise self.Failed("Say \"find my ...\" first.")
            n = ORDINALS[m.group(1)]
            if n > len(self.last):
                raise self.Failed(f"There are only {len(self.last)} matches.")
            return self.open(self.last[n - 1])

        # "open my downloads", "open the documents folder"
        m = re.fullmatch(r"open (?:my |the )?(\w+)(?: folder)?", t)
        if m and m.group(1) in FOLDERS:
            path = Path.home() / FOLDERS[m.group(1)]
            self.run("xdg-open", str(path), wait=False)
            return f"Opening {FOLDERS[m.group(1)] or 'your home folder'}."

        # "open the latest download", "open my last screenshot", "open the newest pdf"
        m = re.fullmatch(r"open (?:the |my )?(?:latest|last|newest|most recent|recent) (?P<w>.+)", t)
        if m:
            w = m.group("w")
            home = Path.home()
            if re.fullmatch(r"(downloads?|downloaded file|file i downloaded|file)", w):
                path = latest(home / "Downloads")
            elif re.fullmatch(r"screenshots?", w):
                path = (latest(home / "Pictures" / "Screenshots", TYPES["image"])
                        or latest(home / "Pictures", TYPES["image"], "screenshot")
                        or latest(home / "Pictures", TYPES["image"]))
            else:
                tokens, kind = parse_query(w)
                if not kind:
                    return None
                found = self._search([x for x in tokens if x != "screenshot"], kind)
                found.sort(key=lambda p: -p.stat().st_mtime if p.exists() else 0)
                path = found[0] if found else None
            if not path:
                raise self.Failed("Nothing found there yet.")
            return self.open(path)

        # "find my invoice", "look for the budget spreadsheet", "search my files for resume"
        # Needs "my", "the file" or a type word, so "find the capital of France" stays a question.
        m = (re.fullmatch(r"(?:find|look for|locate) (?P<q>my .+?|(?:the )?files? .+?|.+? " + TYPE_END + r")"
                          r"(?: on my (?:laptop|computer))?", t)
             or re.fullmatch(r"search (?:my |the )?(?:files|laptop|computer) for (?P<q>.+)", t))
        if m:
            tokens, kind = parse_query(m.group("q"))
            if not tokens and not kind:
                return None
            found = self._search(tokens, kind)
            if not found:
                raise self._missing(tokens, kind)
            self.last = found[:5]
            lines = [f"{i}. {p.name}  ({where(p)})" for i, p in enumerate(self.last, 1)]
            hint = "\nSay \"open the first one\"." if len(self.last) > 1 else ""
            return ("answer", f"Found {len(found)}" + ("+" if len(found) >= 8 else ""), "\n".join(lines) + hint)

        # "where is my resume", "where did i save the invoice"
        m = re.fullmatch(r"(?:where(?: is|'s| are)|where did i (?:save|put|keep)) (?:my |the )(?P<q>.+?)", t)
        if m:
            tokens, kind = parse_query(m.group("q"))
            found = self._search(tokens, kind)
            if not found:
                raise self._missing(tokens, kind)
            self.last = found[:5]
            return ("answer", found[0].name, f"In {where(found[0])}.")

        # "show my resume in the folder"
        m = re.fullmatch(r"show (?:me )?(?:my |the )?(?P<q>.+?) in (?:the |its )?(?:folder|file manager|files)", t)
        if m:
            tokens, kind = parse_query(m.group("q"))
            found = self._search(tokens, kind)
            if not found:
                raise self._missing(tokens, kind)
            self.run("xdg-open", str(found[0].parent), wait=False)
            return f"Showing the folder with {found[0].name}."

        # "open my resume", "open the file called budget", "open the budget spreadsheet"
        m = (re.fullmatch(r"open (?:the )?file (?:called |named )?(?P<q>.+)", t)
             or re.fullmatch(r"open my (?P<q>.+)", t)
             or re.fullmatch(r"open (?:the |a )?(?P<q>.+? " + TYPE_END + ")", t))
        if m:
            q = m.group("q")
            if q in self.known:                         # "open my gmail" is a website, not a file
                return None
            tokens, kind = parse_query(q)
            if not tokens and not kind:
                return None
            found = self._search(tokens, kind)
            if not found:
                raise self._missing(tokens, kind)
            self.last = found[:5]
            reply = self.open(found[0])
            others = len(found) - 1
            if others:
                reply += f" {others} other match{'es' if others > 1 else ''}: say \"find my {q}\"."
            return reply
        return None


def copied_paths(text):
    """Files from what a file manager puts on the clipboard: a URI list, GNOME's "copy\nfile://..." or plain paths."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("file://"):
            path = Path(urllib.parse.unquote(urllib.parse.urlparse(line).path))
        elif line.startswith("/"):
            path = Path(line)
        else:
            continue                              # "copy", "cut", comments
        if path.exists() and path not in out:
            out.append(path)
    return out
