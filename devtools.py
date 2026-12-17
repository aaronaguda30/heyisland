"""App helper and git helper for the current project ("hey, project <name>").

App:
    "is port 8080 free" / "what's on port 3000" / "which ports are in use"
    "free port 8080"                     stops the program on that port (your own programs only)
    "start the app" / "stop the app" / "restart the app" / "is my app running" / "open the app"
    "show the last exception" / "explain the last error"

Git (never commits on its own, never pushes):
    "write a commit message"             from the staged changes (or all changes), copied to the clipboard
    "review my changes"                  likely bugs in the diff
    "write a pr description"             copied to the clipboard
    "which branch" / "last commit" / "what did i do today"
    "commit it"                          only if [git] allow_commit = true; staged changes only
"""
import os
import re
import signal
import subprocess
import time
from pathlib import Path

ASYNC = "ASYNC"          # the job runs in the background and updates the island itself

DEFAULTS = {
    "app": {"start_command": "", "port": 0, "health_path": "", "allow_stop_port": True},
    "git": {
        "commit_style": "conventional",
        "commit_instructions": "One short subject line under 65 characters in the imperative mood. "
                               "Add a short body only if the change needs explaining.",
        "review_instructions": "List only real problems: bugs, missing error handling, security issues, "
                               "leftover debug code. Max 5 points, most important first. Say 'Looks good' if none.",
        "pr_instructions": "A short title line, then 'What' and 'Why' in 2-4 plain sentences, then how it was tested.",
        "max_diff_chars": 12000,
        "allow_commit": False,
    },
}
STYLES = {
    "conventional": "Use the Conventional Commits format: type(scope): subject, with type one of feat, fix, docs, "
                    "refactor, test, chore, perf, build, ci.",
    "simple": "Plain sentence-case subject, no prefix.",
    "gitmoji": "Start the subject with one fitting gitmoji.",
}
EXC_LINE = re.compile(r"(\b[\w.$]+(Exception|Error)\b[:\s].*|^Traceback \(most recent call last\):|"
                      r"^\w*Error: .*|^\s*ERROR\b.*|FATAL.*|panic:.*)", re.M)


def sh(args, cwd=None, timeout=20):
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


# ---------------------------------------------------------------------- ports
def listening(ss_output=None):
    """{port: [(process, pid), ...]} for TCP ports in LISTEN state. pid is None for other users' programs."""
    if ss_output is None:
        _, ss_output = sh(["ss", "-ltnpH"])
    ports = {}
    for line in ss_output.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        m = re.search(r":(\d+)$", parts[3])
        if not m:
            continue
        procs = re.findall(r'\("([^"]+)",pid=(\d+)', line) or [("another user's program", None)]
        port = int(m.group(1))
        for name, pid in procs:
            entry = (name, int(pid) if pid else None)
            if entry not in ports.setdefault(port, []):
                ports[port].append(entry)
    return ports


def describe(procs):
    return ", ".join(f"{n} (pid {p})" if p else n for n, p in procs)


def _continues(line):
    return line.startswith(("\tat ", "    at ", "\t... ", "  File ", "    ", "Caused by"))


def last_exception(text, lines_after=12):
    """The last error or exception block in a log, or ''."""
    lines = text.splitlines()
    hits = [i for i, line in enumerate(lines) if EXC_LINE.search(line)]
    if not hits:
        return ""
    i = hits[-1]
    # walk back to the start of the block (Java "at"/"Caused by" chains, Python tracebacks)
    while i > 0 and (_continues(lines[i]) or _continues(lines[i - 1])):
        i -= 1
    block = lines[i: i + lines_after]
    causes = [line for line in lines[i:] if line.startswith("Caused by")]
    if causes and causes[-1] not in block:
        block += ["...", causes[-1]]
    return "\n".join(block).strip()


def detect_port(path):
    """Best guess at the port the project serves on."""
    for f in ("src/main/resources/application.properties", "src/main/resources/application.yml",
              "src/main/resources/application.yaml"):
        p = path / f
        if p.exists():
            m = re.search(r"server\.port\s*[=:]\s*(\d+)|^\s*port:\s*(\d+)", p.read_text(errors="ignore"), re.M)
            if m:
                return int(m.group(1) or m.group(2))
            return 8080
    if (path / "pom.xml").exists() or (path / "build.gradle").exists() or (path / "build.gradle.kts").exists():
        return 8080
    pkg = path / "package.json"
    if pkg.exists():
        text = pkg.read_text(errors="ignore")
        m = re.search(r"--port[ =](\d+)|PORT=(\d+)", text)
        if m:
            return int(m.group(1) or m.group(2))
        if "vite" in text:
            return 5173
        if "next" in text:
            return 3000
        return 3000
    if (path / "manage.py").exists():
        return 8000
    return 0


def detect_start(path):
    if (path / "mvnw").exists():
        return "./mvnw -q spring-boot:run"
    if (path / "pom.xml").exists():
        return "mvn -q spring-boot:run"
    if (path / "gradlew").exists():
        return "./gradlew bootRun --console=plain"
    pkg = path / "package.json"
    if pkg.exists():
        return "npm run dev" if '"dev"' in pkg.read_text(errors="ignore") else "npm start"
    if (path / "manage.py").exists():
        return "python manage.py runserver"
    return ""


class DevTools:
    def __init__(self, island, sound, groq, copy, project_path, log_file, failed):
        self.island, self.sound, self.groq, self.copy = island, sound, groq, copy
        self.project_path = project_path        # () -> Path or None
        self.log_file = Path(log_file)
        self.Failed = failed
        self.cfg = DEFAULTS
        self.proc = None
        self.started = 0.0

    def configure(self, cfg):
        self.cfg = {k: {**v, **cfg.get(k, {})} for k, v in DEFAULTS.items()}

    def _path(self):
        path = self.project_path()
        if not path:
            raise self.Failed("No project set. Say \"hey, project <name>\".")
        return path

    def port(self, path=None):
        p = int(self.cfg["app"].get("port") or 0)
        return p or detect_port(path or self._path())

    # ------------------------------------------------------------------ voice
    def handle(self, t, key, start_thread):
        """Return a reply, ASYNC, ("answer", title, text), ("browser", url), or None if not a dev-tools phrase."""
        num = r"(\d{2,5})"
        if m := re.fullmatch(rf"is (?:the )?port {num} (?:free|available|open|in use|busy|taken|used)"
                             rf"|is {num} (?:free|available|in use|busy|taken)"
                             rf"|what(?:'s| is) (?:running )?on (?:port )?{num}|who(?:'s| is) (?:using|on) (?:port )?{num}"
                             rf"|check (?:the )?port {num}", t):
            port = int(next(g for g in m.groups() if g))
            procs = listening().get(port)
            return f"Port {port} is used by {describe(procs)}." if procs else f"Port {port} is free."

        if re.fullmatch(r"(which|what) ports are (in use|busy|open|taken|used)|(list|show) (the |my )?(open |used )?ports"
                        r"|what('s| is) running on my (laptop|machine|computer)", t):
            ports = listening()
            mine = {p: v for p, v in ports.items() if any(pid for _, pid in v)}
            if not mine:
                return "None of your programs is listening on a port."
            lines = [f"{p}  {describe(v)}" for p, v in sorted(mine.items())]
            return ("answer", "Ports in use", "\n".join(lines[:12]))

        if m := re.fullmatch(rf"(?:free|clear|release) (?:up )?(?:the )?port {num}"
                             rf"|(?:kill|stop) (?:whatever is |the (?:app|thing|process|program) )?(?:running )?on port {num}", t):
            if not self.cfg["app"].get("allow_stop_port", True):
                raise self.Failed("Stopping programs by port is off in settings.")
            port = int(next(g for g in m.groups() if g))
            procs = listening().get(port)
            if not procs:
                return f"Port {port} is already free."
            pids = [pid for _, pid in procs if pid]
            if not pids:
                raise self.Failed(f"Port {port} belongs to another user's program; HeyIsland can't stop it.")
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            return f"Stopped {describe(procs)} on port {port}."

        if re.fullmatch(r"(start|run|launch|boot) (the |my )?(app|application|server|backend|project)", t):
            return self.start_app(start_thread)
        if re.fullmatch(r"(stop|kill|shut down) (the |my )?(app|application|server|backend)", t):
            return self.stop_app()
        if re.fullmatch(r"restart (the |my )?(app|application|server|backend)", t):
            self.stop_app()
            time.sleep(1)
            return self.start_app(start_thread)
        if re.fullmatch(r"is (the |my )?(app|application|server|backend) (running|up|alive|working|on)", t):
            path = self._path()
            port = self.port(path)
            procs = listening().get(port) if port else None
            if procs:
                return f"{path.name} is up on port {port} ({describe(procs)})."
            if self.proc and self.proc.poll() is None:
                return f"{path.name} is starting (port {port} not open yet)."
            return f"{path.name} isn't running" + (f" (nothing on port {port})." if port else ".")
        if re.fullmatch(r"open (the |my )?(app|application) in (the )?browser|open (the |my )?(app|application)", t):
            port = self.port()
            if not port:
                raise self.Failed("Set the app port in settings.")
            return ("browser", f"http://localhost:{port}")

        if m := re.fullmatch(r"(?P<explain>explain |why did |what caused )?(?:show |what(?:'s| is| was) |read )?(?:me )?"
                             r"(?:the )?(?:last|latest|recent) (?:exception|error|crash|stack ?trace)"
                             r"|why did (?:the |my )?(?:app|build|tests?) (?:crash|fail)", t):
            text = self._log_text()
            block = last_exception(text)
            if not block:
                return "No exception in the last app or dev-command output."
            if t.startswith(("explain", "why", "what caused")) and key:
                start_thread(self._groq_job, "Explaining the error", "Last error",
                             "Explain this error for a software developer: the most likely cause and the fix, "
                             "in 3-5 short sentences.", block, False)
                return ASYNC
            return ("answer", "Last exception", block[-1500:])

        # ---------------------------------------------------------------- git
        if re.fullmatch(r"(write|make|create|suggest|generate|give me) (a |the )?commit message( for (this|these|my) changes?)?"
                        r"|commit message", t):
            diff = self._diff()
            g = self.cfg["git"]
            style = STYLES.get(g.get("commit_style", "conventional"), g.get("commit_style", ""))
            start_thread(self._groq_job, "Writing a commit message", "Commit message",
                         f"Write a git commit message for this diff. {style} {g.get('commit_instructions', '')} "
                         "Return only the message.", diff, True)
            return ASYNC
        if re.fullmatch(r"review (my |the |these |this )?(changes|diff|code|work)", t):
            diff = self._diff()
            start_thread(self._groq_job, "Reviewing your changes", "Review",
                         "Review this git diff. " + self.cfg["git"].get("review_instructions", ""), diff, False)
            return ASYNC
        if re.fullmatch(r"(write|make|create|generate) (a |the )?(pr|pull request) description|pr description", t):
            diff = self._diff(against_main=True)
            start_thread(self._groq_job, "Writing a PR description", "PR description",
                         "Write a pull request description for this diff. " + self.cfg["git"].get("pr_instructions", "")
                         + " Plain text.", diff, True)
            return ASYNC
        if re.fullmatch(r"(which|what) branch( am i on| is (this|it))?|current branch", t):
            _, out = sh(["git", "status", "-sb"], cwd=self._path())
            first = out.splitlines()[0] if out else ""
            m = re.match(r"## (\S+?)(?:\.\.\.\S+)?(?: \[(.+)\])?$", first)
            if not m:
                raise self.Failed("Not a git repository.")
            return f"On {m.group(1)}" + (f" ({m.group(2)})." if m.group(2) else ".")
        if re.fullmatch(r"(what was |show )?(my |the )?last commit", t):
            code, out = sh(["git", "log", "-1", "--format=%s%n%an, %ar"], cwd=self._path())
            if code:
                raise self.Failed("No commits yet.")
            return ("answer", "Last commit", out)
        if re.fullmatch(r"what did i (do|commit|work on) today|(show )?today's commits|my commits today", t):
            _, out = sh(["git", "log", "--since=midnight", "--format=%h %s"], cwd=self._path())
            return ("answer", "Today's commits", out or "No commits today.")
        if re.fullmatch(r"commit (it|this|that|these changes)( with (that|this|the) message)?", t):
            return self.commit()
        return None

    # ------------------------------------------------------------------ app
    def start_app(self, start_thread):
        path = self._path()
        if self.proc and self.proc.poll() is None:
            return f"{path.name} is already running."
        cmd = self.cfg["app"].get("start_command") or detect_start(path)
        if not cmd:
            raise self.Failed("Don't know how to start this project. Set [app] start_command in settings.")
        port = self.port(path)
        if port and listening().get(port):
            raise self.Failed(f"Port {port} is already in use by {describe(listening()[port])}.")
        self.log_file.write_text(f"$ cd {path}\n$ {cmd}\n\n")
        with self.log_file.open("a") as log:          # the app keeps its own copy of the file
            self.proc = subprocess.Popen(["bash", "-lc", cmd], cwd=path, stdout=log, stderr=subprocess.STDOUT,
                                         start_new_session=True)
        self.started = time.time()
        start_thread(self._watch_start, path, port)
        return ASYNC

    def _watch_start(self, path, port):
        self.island("thinking", text=f"Starting {path.name}")
        limit = time.time() + 240
        while time.time() < limit:
            if self.proc.poll() is not None:
                block = last_exception(self._log_text())
                self.sound("fail")
                self.island("answer", title=f"{path.name} stopped", text=block or self._tail())
                return
            if port and listening().get(port):
                self.sound("done")
                self.island("done", text=f"{path.name} is up on port {port} ({time.time() - self.started:.0f}s)")
                return
            time.sleep(1)
        self.island("done", text=f"{path.name} is still starting. Say \"is my app running\".")

    def stop_app(self):
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except OSError:
                pass
            self.proc = None
            return "Stopped the app."
        port = self.port()
        procs = listening().get(port) if port else None
        if procs and self.cfg["app"].get("allow_stop_port", True):
            for _, pid in procs:
                if pid:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
            return f"Stopped {describe(procs)} on port {port}."
        return "The app isn't running."

    def _tail(self, n=15):
        return "\n".join(self._log_text().strip().splitlines()[-n:])

    def _log_text(self):
        texts = []
        for f in (self.log_file, self.log_file.parent / "last_run.log"):
            if f.exists():
                texts.append((f.stat().st_mtime, f.read_text(errors="ignore")))
        return max(texts)[1] if texts else ""

    # ------------------------------------------------------------------ git
    def _diff(self, against_main=False):
        path = self._path()
        code, _ = sh(["git", "rev-parse", "--is-inside-work-tree"], cwd=path)
        if code:
            raise self.Failed(f"{path.name} isn't a git repository.")
        if against_main:
            base = next((b for b in ("origin/main", "origin/master", "main", "master")
                         if sh(["git", "rev-parse", "--verify", "-q", b], cwd=path)[0] == 0), None)
            _, diff = sh(["git", "diff", f"{base}...HEAD"], cwd=path) if base else (0, "")
            if not diff:
                _, diff = sh(["git", "diff", "HEAD"], cwd=path)
        else:
            _, diff = sh(["git", "diff", "--cached"], cwd=path)
            if not diff:
                _, diff = sh(["git", "diff"], cwd=path)
        if not diff.strip():
            raise self.Failed("No changes to look at.")
        limit = int(self.cfg["git"].get("max_diff_chars", 12000))
        return diff[:limit] + ("\n[diff cut short]" if len(diff) > limit else "")

    def commit(self):
        if not self.cfg["git"].get("allow_commit"):
            raise self.Failed("Committing by voice is off. Turn on [git] allow_commit in settings.")
        msg = getattr(self, "last_commit_message", "")
        if not msg:
            raise self.Failed("Say \"write a commit message\" first.")
        path = self._path()
        if sh(["git", "diff", "--cached", "--quiet"], cwd=path)[0] == 0:
            raise self.Failed("Nothing is staged. Stage your changes first.")
        code, out = sh(["git", "commit", "-m", msg], cwd=path)
        if code:
            raise self.Failed(out.splitlines()[-1][:120] if out else "git commit failed.")
        return f"Committed: {msg.splitlines()[0][:60]}"

    def _groq_job(self, busy, title, instr, content, copy):
        self.island("thinking", text=busy)
        out = self.groq([{"role": "system", "content": instr + " Plain text, no markdown."},
                         {"role": "user", "content": content}])
        if not out:
            self.sound("fail")
            self.island("fail", text="Couldn't reach Groq")
            return
        if title == "Commit message":
            self.last_commit_message = out.strip()
        if copy:
            self.copy(out)
        self.sound("done")
        self.island("answer", title=title + ("  ·  copied" if copy else ""), text=out)
