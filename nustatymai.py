"""Nustatymai: kalba, diktavimo ir skaitymo mygtukai, skaitymo greitis.
Run with pythonw to open the settings window; saving restarts voxai.py so new keys apply."""
import json
import os
import subprocess
from pathlib import Path

import kalba

HERE = Path(__file__).parent
FILE = HERE / "nustatymai.json"
DEFAULTS = {"diktavimas": "page down", "skaitymas": "page up", "laisvos": "f9", "greitis": "+20%",
            "nuolat": False, "nutraukti": False, "kitame": True}
# key name for the keyboard library -> label; insert is taken (Print Screen fix in voxai.py)
KEYS = {"page down": "PgDn", "page up": "PgUp", "home": "Home", "end": "End",
        "pause": "Pause", "scroll lock": "Scroll Lock", "caps lock": "Caps Lock", **{f"f{n}": f"F{n}" for n in range(1, 13)}}
AUTO_FLAG = HERE / "balsas.on"  # present = new replies are read aloud automatically (skaityk.py)
# edge-tts voices per language; the first is the default (kalba.LANGS)
VOICES = {
    "lt": {"lt-LT-OnaNeural": "Ona (moteris)", "lt-LT-LeonasNeural": "Leonas (vyras)",
           "piper:lt_LT-reginute1-medium": "Reginutė (be interneto)",
           "piper:lt_LT-ingute-medium": "Ingutė (be interneto)"},
    "en": {"en-US-JennyNeural": "Jenny (moteris)", "en-US-AriaNeural": "Aria (moteris)",
           "en-US-GuyNeural": "Guy (vyras)", "en-US-AndrewNeural": "Andrew (vyras)",
           "en-GB-SoniaNeural": "Sonia (britė)", "en-GB-RyanNeural": "Ryan (britas)"},
    "ru": {"ru-RU-SvetlanaNeural": "Svetlana (moteris)", "ru-RU-DmitryNeural": "Dmitry (vyras)"},
}
SPEEDS = {"-10%": "Lėtai (0.9x)", "+0%": "Normaliai (1x)", "+20%": "Greičiau (1.2x)", "+40%": "Greitai (1.4x)"}


def load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    s = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}
    if s["diktavimas"] not in KEYS or s["skaitymas"] not in KEYS or s["diktavimas"] == s["skaitymas"]:
        s["diktavimas"], s["skaitymas"] = DEFAULTS["diktavimas"], DEFAULTS["skaitymas"]
    if s["laisvos"] not in KEYS or s["laisvos"] in (s["diktavimas"], s["skaitymas"]):
        s["laisvos"] = next(k for k in ("f9", "f10", "f12") if k not in (s["diktavimas"], s["skaitymas"]))
    if s["greitis"] not in SPEEDS:
        s["greitis"] = DEFAULTS["greitis"]
    s["nuolat"] = s["nuolat"] is True
    s["nutraukti"] = s["nutraukti"] is True
    s["kitame"] = s["kitame"] is not False  # default: keep reading in other windows
    s["balsai"] = {lang: v for lang, v in data.get("balsai", {}).items()
                   if lang in VOICES and v in VOICES[lang]} if isinstance(data.get("balsai"), dict) else {}
    return s


def voice(lang: str) -> str:
    """Chosen read-aloud voice for this language, else the language's default."""
    return load()["balsai"].get(lang) or kalba.LANGS[lang][1]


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
    root.title("VoxAI nustatymai")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    font = ("Segoe UI", 11)
    lang_now = kalba.current()
    rows = [("Kalba", {c: v[0] for c, v in kalba.LANGS.items()}, lang_now),
            ("Balsas", VOICES[lang_now], s["balsai"].get(lang_now) or kalba.LANGS[lang_now][1]),
            ("Skaitymo greitis", SPEEDS, s["greitis"]),
            ("Laisvos rankos", KEYS, s["laisvos"]),
            ("Diktavimo mygtukas (laikyti)", KEYS, s["diktavimas"]),
            ("Skaitymo mygtukas", KEYS, s["skaitymas"])]
    boxes = []
    for i, (title, options, value) in enumerate(rows):
        tk.Label(root, text=title, font=font).grid(row=i, column=0, sticky="w", padx=14, pady=6)
        box = ttk.Combobox(root, values=list(options.values()), state="readonly", width=18, font=font)
        box.set(options[value])
        box.grid(row=i, column=1, padx=14, pady=6)
        boxes.append([box, options])
    auto = tk.BooleanVar(value=AUTO_FLAG.exists())
    tk.Checkbutton(root, text="Automatinis skaitymas", variable=auto, font=font).grid(
        row=len(rows), column=0, columnspan=2, sticky="w", padx=10, pady=6)
    drop = tk.BooleanVar(value=s["nutraukti"])
    tk.Checkbutton(root, text="Naujos užduoties metu nebeskaityti senojo atsakymo", variable=drop, font=font).grid(
        row=len(rows) + 1, column=0, columnspan=2, sticky="w", padx=10, pady=6)
    other = tk.BooleanVar(value=s["kitame"])
    tk.Checkbutton(root, text="Kalbėti ir persijungus į kitą langą", variable=other, font=font).grid(
        row=len(rows) + 2, column=0, columnspan=2, sticky="w", padx=10, pady=6)
    status = tk.Label(root, text="", font=font)
    status.grid(row=len(rows) + 4, column=0, columnspan=2, pady=(0, 10))

    def picked(i):
        box, options = boxes[i]
        return next(k for k, v in options.items() if v == box.get())

    def on_lang(_e):  # the voice list follows the chosen language
        lang = picked(0)
        voices = VOICES[lang]
        boxes[1][1] = voices
        boxes[1][0].config(values=list(voices.values()))
        boxes[1][0].set(voices[s["balsai"].get(lang) or kalba.LANGS[lang][1]])
    boxes[0][0].bind("<<ComboboxSelected>>", on_lang)

    def on_save():
        lang, chosen_voice, speed, hands_free, dictate, read = (picked(i) for i in range(6))
        if len({dictate, read, hands_free}) < 3:
            status.config(text="Mygtukai turi skirtis", fg="red")
            return
        keys_changed = (dictate, read, hands_free) != (s["diktavimas"], s["skaitymas"], s["laisvos"])
        kalba.choose(lang)
        save({"diktavimas": dictate, "skaitymas": read, "laisvos": hands_free, "greitis": speed,
              "nuolat": load()["nuolat"],  # toggled only by the hands-free key
              "nutraukti": drop.get(), "kitame": other.get(),
              "balsai": {**s["balsai"], lang: chosen_voice}})
        if auto.get():
            AUTO_FLAG.touch()
        else:
            AUTO_FLAG.unlink(missing_ok=True)
        if keys_changed:
            restart_dictation()  # keys are hooked at startup; language and speed are read each time
        status.config(text="Išsaugota" + (" – diktavimas paleistas iš naujo" if keys_changed else ""), fg="green")
        root.after(1500, root.destroy)

    tk.Button(root, text="Išsaugoti", font=font, width=14, command=on_save).grid(
        row=len(rows) + 3, column=0, columnspan=2, pady=10)
    root.mainloop()


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--test"]:
        import tempfile
        FILE = Path(tempfile.mkdtemp()) / "nustatymai.json"
        assert load() == {**DEFAULTS, "balsai": {}}  # no file: defaults
        save({"diktavimas": "home", "skaitymas": "end", "laisvos": "f2", "greitis": "+0%", "nuolat": True,
              "balsai": {"lt": "lt-LT-LeonasNeural"}})
        assert load() == {"diktavimas": "home", "skaitymas": "end", "laisvos": "f2", "greitis": "+0%",
                          "nuolat": True, "nutraukti": False, "kitame": True, "balsai": {"lt": "lt-LT-LeonasNeural"}}
        assert voice("lt") == "lt-LT-LeonasNeural" and voice("ru") == "ru-RU-SvetlanaNeural"
        save({"diktavimas": "f9", "skaitymas": "end", "laisvos": "f9"})  # hands-free key clash -> next free
        assert load()["laisvos"] == "f10"
        save({"diktavimas": "end", "skaitymas": "end", "greitis": "fast", "nuolat": "yes",
              "balsai": {"lt": "en-US-GuyNeural"}})  # clash, bad speed, wrong-language voice fall back
        assert load() == {**DEFAULTS, "balsai": {}}
        print("check ok")
    else:
        window()
