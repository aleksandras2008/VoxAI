"""Settings: language, dictation and reading keys, reading speed.
Run with pythonw to open the settings window; saving restarts voxai.py so new keys apply."""
import json
import os
import subprocess
from pathlib import Path

import language

HERE = Path(__file__).parent
FILE = HERE / "settings.json"
DEFAULTS = {"dictate": "page down", "read": "page up", "hands_free": "f9", "speed": "+20%",
            "always": False, "drop_old": False, "other_windows": True, "send_enter": True}
# key name for the keyboard library -> label; insert is taken (Print Screen fix in voxai.py)
KEYS = {"page down": "PgDn", "page up": "PgUp", "home": "Home", "end": "End",
        "pause": "Pause", "scroll lock": "Scroll Lock", "caps lock": "Caps Lock", **{f"f{n}": f"F{n}" for n in range(1, 13)}}
AUTO_FLAG = HERE / "voice.on"  # present = new replies are read aloud automatically (reader.py)
# Microsoft (edge-tts) voices: the list comes from their server once a month, then from edge_voices.json
VOICE_CACHE = HERE / "edge_voices.json"
EDGE_PREFIX = {"no": "nb", "jw": "jv", "tl": "fil", "yue": "zh-HK"}  # Whisper code -> edge-tts locale prefix
PIPER_LABELS = {"lt_LT-reginute1-medium": "Reginute", "lt_LT-ingute-medium": "Ingute"}
OLD_KEYS = {"diktavimas": "dictate", "skaitymas": "read", "laisvos": "hands_free", "greitis": "speed",
            "nuolat": "always", "nutraukti": "drop_old", "kitame": "other_windows", "balsai": "voices"}
SPEEDS = ("-10%", "+0%", "+20%", "+40%")  # labels: language.t(speed)


def load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = {OLD_KEYS.get(k, k): v for k, v in data.items()}  # files saved by the first (Lithuanian-key) version
    s = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}
    if s["dictate"] not in KEYS or s["read"] not in KEYS or s["dictate"] == s["read"]:
        s["dictate"], s["read"] = DEFAULTS["dictate"], DEFAULTS["read"]
    if s["hands_free"] not in KEYS or s["hands_free"] in (s["dictate"], s["read"]):
        s["hands_free"] = next(k for k in ("f9", "f10", "f12") if k not in (s["dictate"], s["read"]))
    if s["speed"] not in SPEEDS:
        s["speed"] = DEFAULTS["speed"]
    s["always"] = s["always"] is True
    s["drop_old"] = s["drop_old"] is True
    s["other_windows"] = s["other_windows"] is not False  # default: keep reading in other windows
    s["send_enter"] = s["send_enter"] is not False  # default: Enter after dictated text
    s["voices"] = {lang: v for lang, v in data.get("voices", {}).items()
                   if lang in language.NAMES and isinstance(v, str) and voice_fits(lang, v)
                   } if isinstance(data.get("voices"), dict) else {}
    return s


def voice_fits(lang: str, voice_id: str) -> bool:
    """A voice id belongs to a language: 'lt-LT-OnaNeural' / 'piper:lt_LT-ingute-medium' for 'lt'."""
    return voice_id.startswith(EDGE_PREFIX.get(lang, lang) + "-") or voice_id.startswith(f"piper:{lang}_")


def edge_voices() -> list:
    """All Microsoft voices (ShortName, Gender, Locale). Offline: the cached list, or nothing."""
    import time
    try:
        cached = json.loads(VOICE_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cached = None
    if cached and time.time() - VOICE_CACHE.stat().st_mtime < 30 * 86400:
        return cached
    try:
        import asyncio
        import edge_tts
        from concurrent.futures import ThreadPoolExecutor  # own thread: reader.py already runs an event loop
        with ThreadPoolExecutor(1) as pool:
            listed = pool.submit(asyncio.run, edge_tts.list_voices()).result(timeout=20)
        fresh = [{k: v[k] for k in ("ShortName", "Gender", "Locale")} for v in listed]
        VOICE_CACHE.write_text(json.dumps(fresh), encoding="utf-8")
        return fresh
    except Exception:  # no internet: an old list is better than none
        return cached or []


def piper_voices(lang: str) -> list:
    """Offline Piper voices downloaded for this language (piper/ folder), e.g. 'lt_LT-ingute-medium'."""
    return sorted(p.stem for p in (HERE / "piper").glob(f"{lang}_*.onnx"))


def voices_for(lang: str) -> dict:
    """Voice id -> label for the language: Microsoft voices, then offline Piper ones."""
    genders = {"Female": language.t("female"), "Male": language.t("male")}
    out = {v["ShortName"]: f"{v['ShortName'].split('-', 2)[2].removesuffix('Neural')} "
                           f"({genders.get(v['Gender'], v['Gender'])}, {v['Locale']})"
           for v in edge_voices() if v["ShortName"].startswith(EDGE_PREFIX.get(lang, lang) + "-")}
    default = language.DEFAULT_VOICES.get(lang)  # first: the default, then the language's home region (de-DE)
    first = [k for k in out if k == default] + [k for k in out if k != default and k.startswith(f"{lang}-{lang.upper()}-")]
    out = {**{k: out[k] for k in first}, **out}
    for name in piper_voices(lang):
        out[f"piper:{name}"] = f"{PIPER_LABELS.get(name, name)} ({language.t('offline')})"
    return out


def voice(lang: str):
    """Chosen read-aloud voice for this language, else its default; None = no voice exists."""
    chosen = load()["voices"].get(lang)
    return chosen or language.DEFAULT_VOICES.get(lang) or next(iter(voices_for(lang)), None)


def save(s: dict) -> None:
    FILE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def restart_dictation() -> None:
    ps = ("Get-CimInstance Win32_Process -Filter \"Name like 'pythonw%'\" | "
          "Where-Object CommandLine -match 'voxai.py' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    # full path: a bare "powershell" resolved to a non-executable file here (WinError 193)
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(exe), "-NoProfile", "-Command", ps], creationflags=subprocess.CREATE_NO_WINDOW)
    subprocess.Popen([str(HERE / "venv" / "Scripts" / "pythonw.exe"), str(HERE / "voxai.py")], cwd=HERE)


def window() -> None:
    import tkinter as tk
    from tkinter import ttk
    s = load()
    root = tk.Tk()
    root.title(language.t("title"))
    root.attributes("-topmost", True)
    root.resizable(False, False)
    font = ("Segoe UI", 11)
    lang_now = language.current()
    voices_now = voices_for(lang_now) or {"": language.t("no_voice")}
    t, speeds = language.t, {k: language.t(k) for k in SPEEDS}
    rows = [(t("language"), language.NAMES, lang_now),
            (t("voice"), voices_now, voice(lang_now) if voice(lang_now) in voices_now else next(iter(voices_now))),
            (t("speed"), speeds, s["speed"]),
            (t("hands_free"), KEYS, s["hands_free"]),
            (t("dictate_key"), KEYS, s["dictate"]),
            (t("read_key"), KEYS, s["read"])]
    boxes = []
    for i, (title, options, value) in enumerate(rows):
        tk.Label(root, text=title, font=font).grid(row=i, column=0, sticky="w", padx=14, pady=6)
        box = ttk.Combobox(root, values=list(options.values()), state="readonly", width=18, font=font)
        box.set(options[value])
        box.grid(row=i, column=1, padx=14, pady=6)
        boxes.append([box, options])
    auto = tk.BooleanVar(value=AUTO_FLAG.exists())
    tk.Checkbutton(root, text=t("auto"), variable=auto, font=font).grid(
        row=len(rows), column=0, columnspan=2, sticky="w", padx=10, pady=6)
    drop = tk.BooleanVar(value=s["drop_old"])
    tk.Checkbutton(root, text=t("drop"), variable=drop, font=font).grid(
        row=len(rows) + 1, column=0, columnspan=2, sticky="w", padx=10, pady=6)
    other = tk.BooleanVar(value=s["other_windows"])
    tk.Checkbutton(root, text=t("other"), variable=other, font=font).grid(
        row=len(rows) + 2, column=0, columnspan=2, sticky="w", padx=10, pady=6)
    enter = tk.BooleanVar(value=s["send_enter"])
    tk.Checkbutton(root, text=t("enter"), variable=enter, font=font).grid(
        row=len(rows) + 3, column=0, columnspan=2, sticky="w", padx=10, pady=6)
    status = tk.Label(root, text="", font=font)
    status.grid(row=len(rows) + 5, column=0, columnspan=2, pady=(0, 10))

    def picked(i):
        box, options = boxes[i]
        return next(k for k, v in options.items() if v == box.get())

    def on_lang(_e):  # the voice list follows the chosen language
        lang = picked(0)
        voices = voices_for(lang) or {"": language.t("no_voice")}
        boxes[1][1] = voices
        boxes[1][0].config(values=list(voices.values()))
        current = voice(lang)
        boxes[1][0].set(voices[current] if current in voices else next(iter(voices.values())))
    boxes[0][0].bind("<<ComboboxSelected>>", on_lang)

    def on_save():
        lang, chosen_voice, speed, hands_free, dictate, read = (picked(i) for i in range(6))
        if len({dictate, read, hands_free}) < 3:
            status.config(text=t("keys_differ"), fg="red")
            return
        keys_changed = (dictate, read, hands_free) != (s["dictate"], s["read"], s["hands_free"])
        language.choose(lang)
        save({"dictate": dictate, "read": read, "hands_free": hands_free, "speed": speed,
              "always": load()["always"],  # toggled only by the hands-free key
              "drop_old": drop.get(), "other_windows": other.get(), "send_enter": enter.get(),
              "voices": {**s["voices"], **({lang: chosen_voice} if chosen_voice else {})}})
        if auto.get():
            AUTO_FLAG.touch()
        else:
            AUTO_FLAG.unlink(missing_ok=True)
        if keys_changed:
            restart_dictation()  # keys are hooked at startup; language and speed are read each time
        status.config(text=t("saved") + (t("restarted") if keys_changed else ""), fg="green")
        root.after(1500, root.destroy)

    tk.Button(root, text=t("save"), font=font, width=14, command=on_save).grid(
        row=len(rows) + 4, column=0, columnspan=2, pady=10)
    root.mainloop()


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--test"]:
        import tempfile
        FILE = Path(tempfile.mkdtemp()) / "settings.json"
        assert load() == {**DEFAULTS, "voices": {}}  # no file: defaults
        save({"dictate": "home", "read": "end", "hands_free": "f2", "speed": "+0%", "always": True,
              "voices": {"lt": "lt-LT-LeonasNeural"}})
        assert load() == {"dictate": "home", "read": "end", "hands_free": "f2", "speed": "+0%",
                          "always": True, "drop_old": False, "other_windows": True, "send_enter": True,
                          "voices": {"lt": "lt-LT-LeonasNeural"}}
        assert voice("lt") == "lt-LT-LeonasNeural" and voice("ru") == "ru-RU-SvetlanaNeural"
        assert voice_fits("lt", "piper:lt_LT-ingute-medium") and not voice_fits("lt", "en-US-GuyNeural")
        assert voice_fits("no", "nb-NO-PernilleNeural") and voice_fits("zh", "zh-TW-HsiaoChenNeural")
        save({"dictate": "f9", "read": "end", "hands_free": "f9"})  # hands-free key clash -> next free
        assert load()["hands_free"] == "f10"
        save({"dictate": "end", "read": "end", "speed": "fast", "always": "yes",
              "voices": {"lt": "en-US-GuyNeural"}})  # clash, bad speed, wrong-language voice fall back
        assert load() == {**DEFAULTS, "voices": {}}
        save({"diktavimas": "home", "skaitymas": "end", "balsai": {"lt": "lt-LT-LeonasNeural"}})  # old key names
        assert load()["dictate"] == "home" and load()["voices"] == {"lt": "lt-LT-LeonasNeural"}
        print("check ok")
    else:
        window()
