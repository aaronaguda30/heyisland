# Security policy

HeyIsland listens to a microphone and can control the desktop, so security and privacy problems are taken seriously.

## Reporting a vulnerability

**Please don't open a public issue.** Report it privately through GitHub's form instead:
**[Report a vulnerability](https://github.com/kalyanram003/heyisland/security/advisories/new)**

Please include what an attacker could do, how to reproduce it, and the version (`git log -1 --format=%h`). You'll get a reply within 7 days. Once it's fixed, you'll be credited in the advisory unless you'd rather not be.

## What counts

- Audio, or speech without the trigger, being stored or sent anywhere
- A spoken or injected phrase that runs a command not listed in the code or `config.toml`
- Keys or personal data leaking into logs, the island, Telegram, or anything sent to Groq that the user didn't ask for
- Other users on the same computer being able to read `~/.config/heyisland/` or send messages to the island socket

## Supported versions

Only the latest commit on `main` is supported.
