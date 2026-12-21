"""Text REPL: try HeyIsland phrases without a microphone."""
from triggers import trigger


def main():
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
            print("→ command:", cmd)


if __name__ == "__main__":
    main()