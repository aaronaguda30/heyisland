# The HeyIsland app

HeyIsland has two parts: the **voice assistant**, which listens for "hey…", and the **app**, which shows what's going on and lets you set things up. The app has a tray icon next to the clock and a window with seven pages.

Open the window from the app menu (**HeyIsland**), from the tray icon's menu, or with `/usr/bin/python3 ~/heyisland/app.py`.

## The tray icon

| Do this | What happens |
|---|---|
| Left-click | Turn HeyIsland on or off. Off closes the microphone and frees its memory. |
| Right-click | Menu: open the window, turn on or off, Features, Phone, Island Files, History, Settings, Quit. |
| Super+J | Turn on or off from anywhere, even with the window closed. |

Closing the window keeps the tray icon. **Quit HeyIsland** stops everything; at the next login it comes back on or off, as you left it.

## The pages

### Home

What you need day to day, top to bottom:

1. **On or off**, with a switch.
2. **Get started** (it says **All set** once everything works): the microphone level, AI answers and the phone. Each row shows ✓ or !, says what's wrong in plain words, and has a button that fixes it or opens the right page. AI answers and the phone are optional: HeyIsland controls your laptop without them.
3. **Try saying**: a few things to start with.
4. **Recent**: the last few commands and what happened.

### Features

Every feature, one card each:

- **what it does**, in one line
- a badge: **Works offline** (no key needed), **Needs Groq** (a free key) or **Needs phone** (the Telegram setup). Hover a badge to read what it means.
- **examples** of what to say; **More examples** opens the rest
- a button to its **settings** or setup page

Type in the search box (Ctrl+F) to find a feature by any word: "screenshot", "port", "phone", "copy", "offline".

### Phone

- **Send to your phone**: whether it's connected.
- **Receive from your phone**: the switch, its status, and the **Island Files** folder (change it, or open it).
- **From your phone, recently**: the last things you sent from the phone, with **Open** (files) or **Copy** (text and links).
- **What you can say**.
- **Set up your phone**: five steps with a button for each. Once your phone works, this folds away as "Change the bot or set it up again".

Receiving needs a bot that only HeyIsland uses: Telegram lets one program read a bot's messages. Make the bot on the laptop (web.telegram.org) so you can paste its token.

### AI answers

- **Groq key**: paste a free or paid key, **Test** (checks it and lists your models), **Save key**, or **Remove saved key**. Keys are hidden (the eye shows them) and only the last 4 characters are ever displayed.
- **Advanced: choose models**: which model answers questions, searches the web and reads the screen, each with a backup. **Free-plan defaults** puts the original ones back.

### History, Settings, About

- **History**: what HeyIsland heard and did since it started. Speech without "hey" is never logged.
- **Settings**: every option in `config.toml` as switches, numbers, text fields and lists. **Save** checks your changes and keeps a backup (`config.toml.bak`).
- **About**: privacy, keyboard shortcuts, licenses, links to GitHub and bug reports.

## Keyboard and accessibility

| Keys | Does |
|---|---|
| Alt+1 … Alt+7 | Open Home, Features, Phone, AI answers, History, Settings, About |
| Ctrl+F | Search features |
| Ctrl+W | Close the window (HeyIsland keeps running) |
| Tab, Shift+Tab, arrows | Move between controls and pages |
| Space, Enter | Press a button or flip a switch |
| Super+J | Turn HeyIsland on or off, from anywhere |

- Every switch, field and icon-only control has a name a screen reader (Orca) reads out.
- Status is never shown by colour alone: there's always a ✓, ! or ✗ and words.
- Colours are chosen for contrast on both light and dark themes.
- Text follows your system font size, and the window works at about 800 × 480 and larger.

## Design rules (for contributors)

If you change the app, keep it simple for someone who has never seen it:

1. **One page, one job.** Home is for today, Features explains, Phone and AI answers set things up, Settings holds everything else.
2. **Say what it does, then what it needs.** Every feature names its need (offline, Groq, phone) and links to where you set it up.
3. **The fix is one click away.** A problem shown anywhere comes with the button that fixes it.
4. **Advanced things fold away.** Models, bot setup once it works and long example lists sit in expanders.
5. **Plain words.** "Receive from your phone", not "Enable inbound polling". No jargon without a short explanation.
6. **Never colour alone, never icon alone.** Pair colour with a symbol and words; give icon-only controls a name (`named()` in `app.py`).
7. **Keys stay secret.** Never show a key in full, never log one, and save only to `secrets.env`.
8. **One list of features.** Features live in `catalog.py`. The Features page, Home suggestions and the README table are made from it, and a test keeps the README in step (`python3 tools/readme_features.py`).

To look at the window without your own data, render it offscreen with a temporary settings folder (`XDG_CONFIG_HOME`) and fake keys. Never put screenshots with real keys, chat ids or file names in the repo.
