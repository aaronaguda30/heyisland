"""Text REPL: try HeyIsland phrases without a microphone."""
import commands
import sys
from triggers import trigger


def dry_run():
    """Swap the real actions for ones that only print what they would do."""
    commands.run = lambda *cmd, wait=True: print("   (dry run: run", " ".join(cmd) + ")") or ""
    commands.key = lambda *keys: print("   (dry run: press", "+".join(keys) + ")")
    commands.browser = lambda url: print("   (dry run: browser", url + ")")


def main():
    live = "--live" in sys.argv
    if not live:
        dry_run()
    else:
        print("LIVE mode: commands really run.")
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
                reply = commands.handle(cmd)
            except commands.Failed as e:
                reply = f"failed: {e}"
            print("→ commands:", reply)


if __name__ == "__main__":
    main()