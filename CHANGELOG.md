# Changelog

What changed in each version of HeyIsland. Newest first. Versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

### Added
- Send exactly what you mean to your phone: files selected in the file manager, the screenshot you just took, a message in your own words, or a typing box with attachments.
- Phone → laptop: anything you send your HeyIsland bot is saved in `~/Island Files`.
- Connections page: set up Groq (free or paid key, choose models) and the phone step by step.
- Features page in the app, with what each feature does, what it needs and what to say.

### Fixed
- Copying an image no longer stops the clipboard history.
- The app now says when a phone bot wasn't saved yet.

### Security and privacy
- A test fails if anything shaped like an API key or bot token is committed.
- `received.jsonl` and `app-errors.log` stop growing past about 1 MB.

## 0.2.0

- The HeyIsland app: tray icon, window with Home, History, What you can say, Settings and About.
- Files, clipboard history, screen and page questions, app and git helpers, editable settings.

## 0.1.0

- First public version: wake word, offline speech-to-text, laptop commands, answers from Groq, the island pop-up.
