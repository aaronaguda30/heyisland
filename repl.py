"""Text REPL: try HeyIsland phrases without a microphone."""
import subprocess
import sys
import tempfile
from pathlib import Path

import commands
import features
from brain import Brain
from triggers import trigger


class _DryRunProcess:
    """A process that has already finished, without starting anything."""

    returncode = 0

    def __init__(self, args, *, stdout=None, stderr=None, text=None, encoding=None, errors=None,
                 universal_newlines=None, **kwargs):
        print(f"   (dry run: subprocess {args!r})")
        empty = "" if text or encoding or errors or universal_newlines else b""
        self._output = (empty if stdout == subprocess.PIPE else None,
                        empty if stderr == subprocess.PIPE else None)

    def communicate(self, input=None, timeout=None):
        return self._output

    def poll(self):
        return self.returncode


def _dry_run_subprocess(args, *, capture_output=False, **kwargs):
    if capture_output:
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc = _DryRunProcess(args, **kwargs)
    stdout, stderr = proc.communicate()
    return subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)


def dry_run():
    """Replace actions with previews for the lifetime of the REPL process."""
    # Some action paths use subprocess directly instead of commands.run.
    subprocess.run = _dry_run_subprocess
    subprocess.Popen = _DryRunProcess
    commands.run = lambda *cmd, wait=True: print("   (dry run: run", " ".join(cmd) + ")") or ""
    commands.key = lambda *keys: print("   (dry run: press", "+".join(keys) + ")")
    commands.browser = lambda url: print("   (dry run: browser", url + ")")
    features.run = commands.run
    features.key = commands.key
    features.clipboard.ClipboardHistory.start = lambda self: None
    features.Features._reminder_loop = lambda self: None
    tmp = Path(tempfile.mkdtemp(prefix="heyisland-repl-"))
    features.REMINDERS = tmp / "reminders.json"
    features.NOTES = tmp / "notes.md"
    features.LAST_RUN = tmp / "last_run.log"


def main():
    brain = Brain()
    live = "--live" in sys.argv
    if not live:
        dry_run()
    else:
        print("LIVE mode: commands really run.")

    def island(state, **kw):
        print(f"   (island: {state} {kw.get('text', '')})")

    feats = features.Features(island, lambda kind: None)
    while True:
        try:
            text = input("hey> ")
        except EOFError:
            break
        if text.strip() in ("exit", "quit"):
            break
        cmd = trigger(text, False)
        if cmd is None:
            print("→ ignored (no trigger)")
        else:
            try:
                reply = feats.handle(cmd, brain.key, raw=text)
                if reply is features.ASYNC:
                    print("→ features: running in the background")
                    continue
                if reply is None:
                    reply = commands.handle(cmd)
            except commands.Failed as e:
                reply = f"failed: {e}"
            print("→ result:", reply)
            if reply is None:
                if brain.key:
                    answer, source = brain.answer(cmd)
                    print(f"→ brain ({source}): {answer}")
                else:
                    print("→ brain: no GROQ_API_KEY, would ask:", cmd)


if __name__ == "__main__":
    main()
