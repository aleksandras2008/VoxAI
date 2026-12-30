# VoxAI

**English** · [Lietuvių](README.lt.md)

*Hold a key to dictate into any window, and hear AI assistants' replies read aloud. Windows only. Speech in about 100 languages; the settings window follows the chosen language (Lithuanian, English, Russian, German, Polish, Latvian, Spanish, French; English for the rest).*

- **Dictation.** Hold a key, speak, release: the text is typed into the active window. Speech recognition (Whisper) runs on your own computer, on the GPU if you have an NVIDIA card.
- **Read aloud.** Reads replies from Claude Code, Cline, Antigravity, CodeGPT and Hermes.
- **Languages.** Pick any of Whisper's ~100 languages in the settings. Voices: Microsoft voices for most languages (online), plus offline Piper voices for the languages you chose at install.

## Install

1. Click **Code**, then **Download ZIP**, and unzip it somewhere permanent, for example `C:\VoxAI`.
2. Run `install.bat`. When asked, type the language codes you speak, for example `en de fr`, or press Enter for `lt en ru`.

The installer downloads what is missing:

| What | Size |
|---|---|
| Python 3.11, if missing (via `winget`) | about 25 MB |
| Libraries | a few hundred MB; over 1 GB with an NVIDIA card |
| Whisper speech model `large-v3-turbo` (one model for all languages) | about 1.6 GB |
| Offline Piper voices for your chosen languages, up to two per language, where they exist | about 60 MB per voice |

If a download breaks, run `install.bat` again. To add more languages later, run it again and list them.

An NVIDIA GPU is not required, but recognition is slower without one.

## Keys

| Key | What it does |
|---|---|
| PgDn (hold) | Dictate |
| PgUp | Read the reply, pause, resume |
| F9 | Hands-free: listens without holding a key |

Keys, language, voice and speed are changed with the **VoxAI** shortcut on the desktop.

## Good to know

- The keys only work while a Claude or VS Code window is open.
- In VS Code, Chrome and Edge, Enter is pressed after dictated text, so the message is sent at once. Turn this off in the settings ("Press Enter after dictation") to only type the text.
- The default voices are Microsoft's (`edge-tts`): the text being read is sent to their servers. To avoid that, pick a voice marked "offline" in the settings; it exists only for languages that have a Piper voice.
- Dictated text is written to `dictation.log` in the program folder. The file stays on your computer.
- For the read key to recognise an open chat in VS Code, turn on the setting `editor.accessibilitySupport`: `on`.
- If Print Screen sends Insert on your keyboard, create an empty file `insert.on` in the program folder: Insert will then take a screenshot.

## Voice licences

Piper voices are downloaded from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices). Each voice has its own terms (see its model card there), and some do not allow commercial use. Examples:

- **en_GB-alba-medium:** CC-BY-4.0, University of Edinburgh dataset.
- **en_GB-alan-medium:** all rights reserved, not licensed for commercial use.
