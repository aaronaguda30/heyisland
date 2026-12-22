"""Text REPL: try HeyIsland phrases without a microphone."""
import commands
import features
import sys
from brain import Brain                  
from triggers import trigger


def dry_run():
    """Swap the real actions for ones that only print what they would do."""
    commands.run = lambda *cmd, wait=True: print("   (dry run: run", " ".join(cmd) + ")") or ""
    commands.key = lambda *keys: print("   (dry run: press", "+".join(keys) + ")")
    commands.browser = lambda url: print("   (dry run: browser", url + ")")
    features.run = commands.run
    features.key = commands.key
    features.clipboard.ClipboardHistory.start = lambda self: None
    features.Features._reminder_loop = lambda self: None

def main():
    brain = Brain()
    live = "--live" in sys.argv
    if not live:
        dry_run()
    else:
        print("LIVE mode: commands really run.")
    island = lambda state, **kw: print(f"   (island: {state} {kw.get('text', '')})")  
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