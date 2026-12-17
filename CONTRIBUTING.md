# Contributing to HeyIsland

Thanks for helping! HeyIsland is a small project with one big promise: **a voice assistant that respects privacy.** Every contribution has to keep that promise, so please read the rules below before you start.

## Ways to help

- **Pick an issue** labelled [`good first issue`](https://github.com/kalyanram003/heyisland/labels/good%20first%20issue) or [`help wanted`](https://github.com/kalyanram003/heyisland/labels/help%20wanted). Comment "I'd like to work on this" and wait to be assigned, so two people don't do the same work.
- **Report a bug** or **ask for a feature** using the issue forms.
- **Test on your desktop.** GNOME, KDE, Wayland and other distributions need testers; see the [`platform`](https://github.com/kalyanram003/heyisland/labels/platform) label.
- **Improve the docs.** If something confused you, it will confuse others.

For bigger changes (a new dependency, a new service, a new file), **open an issue first** and agree on the approach before writing code.

## The rules

### 1. Privacy (non-negotiable)

- **Audio never leaves the computer** and is never written to disk.
- **Sentences without the trigger are dropped and never logged.**
- Anything new that sends data off the computer must be **opt-in or clearly necessary**, use a **free service without an account where possible**, and be added to the *What leaves your computer* table in the README.
- **Screenshots, page text, diffs and selected text are sent only for a request that is clearly about them**, and screenshots are deleted right after sending.
- **Clipboard history and file searches stay in memory.** Never write them to disk or logs.
- **No telemetry, analytics or crash reporting**, ever.
- **No keys, tokens, personal paths or personal data** in code, tests, screenshots, logs you paste, or commit messages. Personal settings belong in `~/.config/heyisland/`, never in the repo.

### 2. Safety

- Voice must never run arbitrary shell commands. New actions are either fixed commands in code, or listed by the user in `config.toml` (like `[dev.commands]`).
- Actions that delete, send or pay for something need an explicit phrase. They must never come from a guessed or partial match.
- Files that are programs or scripts are never opened by voice (their folder opens instead). Git actions never push, and committing stays off unless the user turns on `[git] allow_commit`. Stopping programs (`free port 8080`) only touches the user's own processes.
- Things received from the phone are only accepted from the user's own chat, are saved and never opened or run, and receiving never uses a bot that another program (like Hermes Agent) reads from.

### 3. Lightweight

- HeyIsland must keep running on an ordinary laptop **without a GPU**. Please measure RAM and idle CPU before and after your change and put the numbers in the PR if they move.
- Prefer the standard library and tools that are already used. Every new dependency needs a reason in the PR and an **exact version pin** in `requirements.txt`.

### 4. Code style

- Python 3.12+, formatted and linted with **ruff** (`ruff check .`; configured in `pyproject.toml`).
- Small functions with a docstring that says *why* when it isn't obvious.
- User-facing text is short, plain and friendly: it appears in a tiny pop-up.
- New settings get an entry in `config.example.toml` with a short `# note` after the value and a comment block above a new section. The settings window shows both, so a new option needs no UI code.

### 5. Tests

- `python -m pytest` must pass. Tests may not touch the microphone, the desktop, the network or the user's real settings; `tests/conftest.py` shows how to fake them.
- New logic (a phrase, a parser, a summary) needs a test.

## Development setup

```sh
git clone https://github.com/<you>/heyisland.git ~/heyisland-dev
cd ~/heyisland-dev
./install.sh                  # or, for logic-only work: python3.12 -m venv .venv && .venv/bin/pip install httpx pytest ruff
.venv/bin/pip install pytest ruff
.venv/bin/ruff check .
.venv/bin/python -m pytest
```

Try a phrase without the microphone:

```sh
.venv/bin/python heyisland.py --ask "hey, what's the dollar rate"
```

Run the real thing with `./start.sh`, watch `~/.config/heyisland/heyisland.log`, and stop it with `./stop.sh`.

## Pull requests

1. **Fork**, then create a branch from `main`: `git checkout -b fix/island-position-gnome`.
2. Keep the PR **focused**: one issue, one PR. Avoid unrelated reformatting.
3. Write commit messages in the [Conventional Commits](https://www.conventionalcommits.org/) style:
   `feat: add "hey, lock the screen"`, `fix: island position on GNOME`, `docs: ...`, `test: ...`, `refactor: ...`, `chore: ...`
4. Fill in the PR template, including **how you tested it** and the privacy checklist.
5. CI (lint and tests) must be green. Every PR needs **one approving review** from a maintainer, and PRs are **squash-merged**.
6. Be patient and kind. Reviews usually happen within a week.

By contributing you agree that your work is released under the [MIT License](LICENSE) and you follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Project layout

| File | Job |
|---|---|
| `heyisland.py` | Microphone, wake word, speech-to-text, main loop |
| `triggers.py` | Which sentences count ("hey …"); pure and well tested |
| `commands.py` | Instant offline commands: media, browser, apps, YouTube |
| `features.py` | Routes add-on commands; routines, selected text, dev commands, reminders, notes, phone |
| `files.py` | Find and open files by voice (no index, nothing stored) |
| `clipboard.py` | Clipboard history, memory only |
| `look.py` | Screen and web-page questions |
| `devtools.py` | App helper and git helper (never pushes) |
| `brain.py` | Answers: exchange rates, weather, Groq, web search |
| `island.py` | The island pop-up from the taskbar clock (GTK 3, runs with the system Python) |
| `app.py` | The app window and tray icon; add a page here for new screens |
| `control.py` | Start/stop/check HeyIsland and read history (standard library only) |
| `compose.py` | Message box for the phone (system Python, GTK; prints JSON) |
| `phonelink.py` | Phone → laptop receiver (only your chat, files are saved and never opened) |
| `connect.py` | Groq and Telegram checks for the Connections page (standard library only, never raises) |
| `toggle.py` | Super+J (`--toggle`) |
| `settings_ui.py` | Settings window; built from config.example.toml, so a new option there shows up automatically |
| `settings.py` | Paths, config and keys |
