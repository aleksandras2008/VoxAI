"""Language for dictation (PgDn) and read-aloud (PgUp). Run with pythonw to open the picker window."""
from pathlib import Path

FILE = Path(__file__).parent / "kalba.txt"
# code -> (button label, edge-tts voice, Whisper hint prompt that teaches punctuation and letters)
LANGS = {
    "lt": ("Lietuvių", "lt-LT-OnaNeural", "Labas. Sukurk naują failą, o paskui paleisk testus."),
    "en": ("English", "en-US-JennyNeural", "Hello. Create a new file, then run the tests."),
    "ru": ("Русский", "ru-RU-SvetlanaNeural", "Привет. Создай новый файл, а потом запусти тесты."),
}


def current() -> str:
    try:
        code = FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "lt"
    return code if code in LANGS else "lt"


def choose(code: str) -> None:
    assert code in LANGS, code
    FILE.write_text(code, encoding="utf-8")


def window() -> None:
    import tkinter as tk
    root = tk.Tk()
    root.title("Kalba")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    label = tk.Label(root, font=("Segoe UI", 12))
    label.pack(padx=20, pady=(14, 6))

    def show():
        label.config(text=f"Dabar: {LANGS[current()][0]}")

    def pick(code):
        choose(code)
        show()
        root.after(700, root.destroy)

    for code, (name, _voice, _prompt) in LANGS.items():
        tk.Button(root, text=name, width=16, font=("Segoe UI", 12),
                  command=lambda c=code: pick(c)).pack(padx=20, pady=4)
    tk.Label(root, text="PgDn – diktavimas, PgUp – skaitymas", fg="gray").pack(padx=20, pady=(6, 14))
    show()
    root.mainloop()


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--test"]:
        import tempfile
        FILE = Path(tempfile.mkdtemp()) / "kalba.txt"
        assert current() == "lt"  # no file: Lithuanian
        choose("ru")
        assert current() == "ru"
        FILE.write_text("xx", encoding="utf-8")
        assert current() == "lt"  # unknown code falls back
        print("check ok")
    else:
        window()
