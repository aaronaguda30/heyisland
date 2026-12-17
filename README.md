<p align="center"><img src="icons/heyisland.svg" width="96" alt="HeyIsland icon"></p>

# HeyIsland

[![CI](https://github.com/kalyanram003/heyisland/actions/workflows/ci.yml/badge.svg)](https://github.com/kalyanram003/heyisland/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Good first issues](https://img.shields.io/github/issues/kalyanram003/heyisland/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/kalyanram003/heyisland/labels/good%20first%20issue)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

**A private, always-listening voice assistant for the Linux desktop.** Say *"hey, open YouTube"* or *"hey, what's the gold rate?"* and the answer grows out of your taskbar clock in a small island-shaped pop-up.

![Answer in the island](assets/answer.png)

- **Talks like you do.** Start any sentence with **"hey"**: *"hey, pause"*, *"hey, scroll down"*, *"hey, work mode"*. "Hey Jarvis" and "Hey Island" also work. Everything else you say is ignored.
- **Private by design.** Listening, speech detection and speech-to-text run **on your computer**. Audio is never recorded or sent anywhere. Sentences that don't start with "hey" are dropped without being logged. Your screen and pages are only sent when you ask about them ([details](#what-leaves-your-computer)).
- **Helps with real work.** Opens your files, remembers your last 5 copies, explains the error on your screen, summarises the page you're reading, tells you what's on port 8080, starts your app and writes your commit messages.
- **A real app.** A window with your status, microphone level, history, everything you can say and all settings, plus a tray icon that always comes with it.
- **No local LLM needed.** Questions go to [Groq](https://console.groq.com)'s free API, including live web search for scores, prices and news.
- **Light.** About 1.5 GB RAM and a few percent CPU while idle. No GPU needed.

## What you can say

| Kind | Examples |
|---|---|
| Media | "hey, pause", "play", "next", "skip 30 seconds", "volume up", "set volume to 40", "full screen" |
| Browser | "hey, open YouTube", "open github.com", "scroll down", "new tab", "close this tab", "go back" |
| YouTube | "hey, play lofi music", "play Arijit Singh songs on YouTube" |
| Apps | "hey, open terminal", "open calculator", "switch to Firefox", "close Spotify" |
| Questions | "hey, what's the gold rate", "what's India's score", "who won the last F1 race", "explain black holes" |
| Selected text | Select text anywhere, then "hey, explain this", "summarize this", "fix the grammar", "make this shorter", "translate this to Spanish", "reply to this", then "paste it" |
| Routines | "hey, work mode", "movie mode", "normal mode": your own tabs, apps, volume and Do Not Disturb |
| Dev | "hey, run the tests", "build", "git status", "what changed", "project my-api" (Maven, Gradle, npm detected) |
| App helper | "hey, is port 8080 free", "what's on port 3000", "which ports are in use", "free port 8080", "start the app", "is my app running", "stop the app", "show the last exception", "explain the last error" |
| Git helper | "hey, write a commit message", "review my changes", "write a pr description", "which branch", "last commit", "what did i do today" (copied to the clipboard; never pushes) |
| Reminders | "hey, remind me in 25 minutes to stretch", "remind me at 5:30 pm to call mom", "set a timer for 10 minutes" |
| Notes | "hey, note: ask about the deadline", "read my notes", "open my notes" |
| Files | "hey, open my resume", "find my invoice" then "open the second one", "where is my budget spreadsheet", "open the latest download", "open my last screenshot" |
| Screen | "hey, what's this error on my screen", "explain what's on my screen", "what's on my whole screen" |
| Web pages | "hey, summarise this page", "what's this article about", "what does this page say about pricing" |
| Clipboard | "hey, what did i copy", "paste the second one", "copy the third one", "paste the link i copied", "clear my clipboard history" (last 5, memory only) |
| Laptop → phone | **What you selected:** select photos or files in the file manager and say "hey, send this photo to my phone" (or "these files", "the selected files"); add "saying …" for a caption. **A screenshot:** "send this screenshot to my phone" sends the one you just took (saved or copied), "send a screenshot to my phone" takes a new one, "send this window to my phone". **Any file:** "send my resume to my phone", "send the latest download to my phone". **Messages:** "message my phone I'll be late" sends your words as you said them; "send a message to my phone" opens a box to type it (and attach files). Also "send this to my phone" (selected text or the link) and "send what i copied to my phone" |
| Phone → laptop | Send your bot text, links, photos, videos, voice notes or files: they're saved in **~/Island Files**, text and links are copied to your clipboard and a pop-up tells you. Then "hey, open island files", "what did i get from my phone", "open the last photo from my phone", "copy the last link from my phone" |

**Sounds:** a tick means it heard you, two rising ticks mean done, and a low tone means it couldn't.
**Island:** ![Listening](assets/listening.png) shows when it's listening, thinking, done, or answering. Click it to close.

## Install

Tested on Linux Mint 22 / Xfce. **Needs an X11 session** (Wayland isn't supported yet: typing keys, reading the active window and screenshots use X11 tools). The island and tray icon need GTK 3 and XApp.

```sh
sudo apt install xdotool wmctrl playerctl xclip scrot pulseaudio-utils libnotify-bin libportaudio2 python3-gi gir1.2-xapp-1.0
git clone https://github.com/kalyanram003/heyisland.git ~/heyisland
cd ~/heyisland && ./install.sh
```

The installer creates a Python 3.12 environment (it uses [uv](https://docs.astral.sh/uv/) if you have it), downloads the speech models (about 650 MB), adds **HeyIsland to your app menu** with its icon, starts the tray icon at login and binds **Super+J** to turn HeyIsland on or off.

Then open **HeyIsland** from your app menu. The first time, it opens on **Connections**:

1. **Groq** (answers, web search, screen and page questions): press *Get a free key*, paste it, *Test*, *Save key*. With a paid Groq plan, pick bigger models in the same page; *Test* lists every model your key can use.
2. **Phone** (optional, Telegram): the page walks you through it: create a bot with @BotFather, paste its token, message your bot, *Find my chat*, *Send a test message*, *Save*.

HeyIsland already controls your laptop without any key. Keys are saved only in `~/.config/heyisland/secrets.env` (private to you) and are only sent to the service they belong to. You can also write them there yourself:

```sh
GROQ_API_KEY=gsk_...        # free at https://console.groq.com/keys
TELEGRAM_BOT_TOKEN=...      # optional, from @BotFather
TELEGRAM_CHAT_ID=...        # optional, your Telegram chat id
```

To open it from a terminal: `/usr/bin/python3 ~/heyisland/app.py &`.

## The app

![The HeyIsland app](assets/app.png)

| Page | What's there |
|---|---|
| Home | On/off switch, microphone level (with a one-click fix), which keys are connected, things to try, recent commands |
| Connections | Groq key (test, save, replace with a paid key) and models; step-by-step phone setup with a test message; "Receive from my phone" and the Island Files folder |
| History | What HeyIsland heard and did since it started (speech without "hey" is never logged) |
| What you can say | Every command, searchable |
| Settings | Every option as a text field, switch or list |
| About | Version, privacy summary, links |

Only one copy runs. Closing the window keeps the tray icon; **Quit HeyIsland** in the tray menu stops everything.

## Turning it on and off

- **Tray icon:** the island with a blue wave means listening; grey with a slash means off. Left click toggles; right click opens the app, settings, history or quits.
- **The switch** on the app's Home page.
- **Super+J** toggles it from anywhere.
- **"hey, shut down Jarvis"** turns it off by voice.

Off really means off: the microphone is closed and the memory is freed. Your choice is remembered after a restart. However HeyIsland is started (app menu, Super+J, `start.sh`, login), the tray icon comes with it.

## Settings

Everything personal lives in `~/.config/heyisland/`, never in this folder:

| File | What |
|---|---|
| `config.toml` | Your name, country and currency, browser, sites, apps, **routines**, **dev commands**, models, app and git helpers, files, clipboard, screen, pages, phone. See [config.example.toml](config.example.toml). |
| `config.toml.bak` | The previous settings, kept each time the settings window saves |
| `app.log` | Output of the app started with "hey, start the app" |
| `secrets.env` | Your keys (chmod 600) |
| `notes.md`, `reminders.json` | Your notes and reminders |
| `heyisland.log`, `last_run.log` | Local logs |

**Settings window:** tray menu → *Open settings*, or say **"hey, open settings"** ("hey, open git settings" jumps to that page). Every option is a text field, switch or list, with the explanation from [config.example.toml](config.example.toml) under it. Saving keeps the old file as `config.toml.bak`, and HeyIsland picks the change up on your next command. You can still edit the file by hand ("hey, open the settings file") and say **"hey, reload settings"**.

**Routine example:**

```toml
[routines.study]
say = ["study mode", "focus mode"]
open_urls = ["https://notion.so", "https://www.youtube.com/watch?v=jfKfPfyJRdk"]
open_apps = ["code"]
close_apps = ["Discord"]
volume = 25
do_not_disturb = true
```

## What leaves your computer

| What | Where | When |
|---|---|---|
| The text of a question | Groq | Only questions that aren't laptop commands |
| Selected text | Groq | Only when you ask "explain this", "fix the grammar", etc. |
| Your git diff, or the last error | Groq | Only for "write a commit message", "review my changes", "explain the last error" |
| A screenshot of the window in front | Groq | Only when you ask about your screen. Deleted right after. |
| The text of the open web page | Groq | Only when you ask to summarise or ask about the page |
| Search query | YouTube | "play ... on YouTube" |
| Currency pair, city | open.er-api.com, wttr.in | Exchange rate and weather questions |
| Your message | Telegram | "send ... to my phone", reminders, long builds |
| A screenshot or a file you name | Telegram | Only "send a screenshot / my … to my phone" |
| Your key, to check it | Groq, Telegram | Only when you press Test, Check token, Find my chat or Send a test message in Connections |

Never sent: audio, anything you say without "hey", your clipboard history, and your screen or files unless you ask to send or ask about them. Things you send from your phone come to your laptop through Telegram, from your own bot.

## Free Groq limits

Per model on the free plan (checked December 2026): 10 requests per minute, 100 requests per day, 8,000 tokens per minute and 200,000 tokens per day. They refill continuously (about 1 request every 14 minutes) and there is no monthly cap. Laptop commands, exchange rates and weather don't use Groq at all. Normal questions use `qwen/qwen3.8-27b`, and live questions use `openai/gpt-oss-120b` with Groq's built-in browser search, falling back to `gpt-oss-20b`.

**Paid plan or other models:** put your paid key in the app (Connections → Groq) and choose the models there, or set `[models]` in `config.toml`. Web search needs a model with Groq's browser search (the gpt-oss models) and screen questions need one that reads images.

## How it works

```
mic ─▶ Silero VAD ─▶ sentence ─▶ Whisper base.en ─▶ starts with "hey"? ──no──▶ dropped
          │                                             │ yes
openWakeWord "hey jarvis" ─▶ island: Listening          ▼
                                              Whisper small.en (accurate)
                                                        │
      features (routines, screen and page, selection, dev, app and git, reminders,
                notes, clipboard, files, phone)
                                     ▼ not matched
                    commands (media, browser, apps, YouTube)  ─ instant, offline
                                     ▼ not matched
                    brain: rates / weather / Groq (+ web search) ─▶ island answer
```

| File | Job |
|---|---|
| `heyisland.py` | Microphone, wake word, speech-to-text, main loop |
| `triggers.py` | Which sentences count ("hey …") |
| `commands.py` | Instant offline commands |
| `features.py` | Routes add-on commands; routines, selected text, dev commands, reminders, notes, phone |
| `files.py` | Find and open files by voice |
| `clipboard.py` | Clipboard history (memory only) |
| `look.py` | Questions about your screen and the open web page |
| `devtools.py` | App helper (ports, start/stop, last exception) and git helper |
| `brain.py` | Answers: exchange rates, weather, Groq, web search |
| `island.py` | The island pop-up that grows out of the taskbar clock (GTK 3, system Python) |
| `app.py` | The HeyIsland app: tray icon and window (GTK 3, system Python, one copy at a time) |
| `control.py` | Start, stop and check HeyIsland; reads the history from the log |
| `compose.py` | The box to type a message for your phone (and attach files) |
| `phonelink.py` | Phone → laptop: receives from your bot and saves into Island Files |
| `connect.py` | Checks for the Connections page: Groq key and models, Telegram bot, chat and test message |
| `toggle.py` | Super+J (`--toggle`); kept for old autostart entries |
| `settings_ui.py` | The settings pages (shown in the app, or on their own) |
| `icons/` | App icon and tray icons (SVG) |
| `settings.py` | Paths, settings and keys |

## Troubleshooting

- **It never reacts:** check the app says **Listening** (or the tray icon shows the blue wave), and keep your microphone input around 30–40%. Higher levels distort speech, which the wake word can't recognise. The log (HeyIsland app → History → Open the log file) shows a wake score for each try.
- **Island in the wrong place:** change `[island] clock_offset_from_right` in your config.
- **Wakes up on its own:** start it with `HEYISLAND_WAKE_THRESHOLD=0.7`.
- **"Couldn't take a screenshot":** install `scrot` (`sudo apt install scrot`).
- **"Keep the browser in front":** page questions read the browser window that is in front, so ask while you're on that page.
- **App or git helper says "No project set":** say "hey, project <name>"; projects are looked up in `[dev] project_roots`.
- **Paste doesn't work in a terminal:** terminals paste with Ctrl+Shift+V; "paste the second one" puts the item on the clipboard, so press Ctrl+Shift+V yourself.
- **A button in the app seems to do nothing:** look in `~/.config/heyisland/app-errors.log`.
- **Phone → laptop says the bot comes from another program:** receiving needs a bot only HeyIsland uses. In Telegram, @BotFather → /newbot, then save the new token in Connections. Sending can keep using any bot.
- **Settings window changes not used:** HeyIsland reloads after its next command; if the file has an error, the window shows it and nothing is saved.

## Contributing

Contributions are welcome, especially support for more desktops (GNOME, KDE, Wayland). Start with an issue labelled [good first issue](https://github.com/kalyanram003/heyisland/labels/good%20first%20issue), and read [CONTRIBUTING.md](CONTRIBUTING.md) for the privacy, safety and style rules every change follows. Please be kind: see the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately: [SECURITY.md](SECURITY.md).

## License

MIT. Speech models are downloaded at install time and keep their own licenses: [openWakeWord](https://github.com/dscripka/openWakeWord) (Apache 2.0 code, CC BY-NC-SA 4.0 pre-trained models), [Silero VAD](https://github.com/snakers4/silero-vad) (MIT), and [Whisper](https://github.com/openai/whisper) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT).

**About the wake word model:** the "hey jarvis" model that `install.sh` downloads from openWakeWord is licensed CC BY-NC-SA 4.0, which means **non-commercial use only**. HeyIsland doesn't ship it in this repository; it's downloaded on your computer. Personal use is fine. If you build something commercial on HeyIsland, train your own wake word model (openWakeWord shows how) and use it instead.
