"""Language for dictation and read-aloud. Run with pythonw to open the picker window."""
from pathlib import Path

FILE = Path(__file__).parent / "language.txt"
# Whisper language code -> name; the first three lead the lists, the rest are alphabetical
_FIRST = {"lt": "Lietuvių", "en": "English", "ru": "Русский"}
_OTHERS = {
    "af": "Afrikaans", "am": "Amharic", "ar": "Arabic", "as": "Assamese", "az": "Azerbaijani",
    "ba": "Bashkir", "be": "Belarusian", "bg": "Bulgarian", "bn": "Bengali", "bo": "Tibetan",
    "br": "Breton", "bs": "Bosnian", "ca": "Catalan", "cs": "Czech", "cy": "Welsh", "da": "Danish",
    "de": "German", "el": "Greek", "es": "Spanish", "et": "Estonian", "eu": "Basque", "fa": "Persian",
    "fi": "Finnish", "fo": "Faroese", "fr": "French", "gl": "Galician", "gu": "Gujarati",
    "ha": "Hausa", "haw": "Hawaiian", "he": "Hebrew", "hi": "Hindi", "hr": "Croatian",
    "ht": "Haitian Creole", "hu": "Hungarian", "hy": "Armenian", "id": "Indonesian", "is": "Icelandic",
    "it": "Italian", "ja": "Japanese", "jw": "Javanese", "ka": "Georgian", "kk": "Kazakh",
    "km": "Khmer", "kn": "Kannada", "ko": "Korean", "la": "Latin", "lb": "Luxembourgish",
    "ln": "Lingala", "lo": "Lao", "lv": "Latvian", "mg": "Malagasy", "mi": "Maori",
    "mk": "Macedonian", "ml": "Malayalam", "mn": "Mongolian", "mr": "Marathi", "ms": "Malay",
    "mt": "Maltese", "my": "Burmese", "ne": "Nepali", "nl": "Dutch", "nn": "Nynorsk",
    "no": "Norwegian", "oc": "Occitan", "pa": "Punjabi", "pl": "Polish", "ps": "Pashto",
    "pt": "Portuguese", "ro": "Romanian", "sa": "Sanskrit", "sd": "Sindhi", "si": "Sinhala",
    "sk": "Slovak", "sl": "Slovenian", "sn": "Shona", "so": "Somali", "sq": "Albanian",
    "sr": "Serbian", "su": "Sundanese", "sv": "Swedish", "sw": "Swahili", "ta": "Tamil",
    "te": "Telugu", "tg": "Tajik", "th": "Thai", "tk": "Turkmen", "tl": "Tagalog", "tr": "Turkish",
    "tt": "Tatar", "uk": "Ukrainian", "ur": "Urdu", "uz": "Uzbek", "vi": "Vietnamese",
    "yi": "Yiddish", "yo": "Yoruba", "zh": "Chinese", "yue": "Cantonese",
}
NAMES = {**_FIRST, **dict(sorted(_OTHERS.items(), key=lambda kv: kv[1]))}
# Whisper hint prompt: teaches punctuation and letters. Other languages work without one.
HINTS = {
    "lt": "Labas. Sukurk naują failą, o paskui paleisk testus.",
    "en": "Hello. Create a new file, then run the tests.",
    "ru": "Привет. Создай новый файл, а потом запусти тесты.",
}
DEFAULT_VOICES = {"lt": "lt-LT-OnaNeural", "en": "en-US-JennyNeural", "ru": "ru-RU-SvetlanaNeural"}


def t(key: str) -> str:
    """Window text in the chosen language (English if it has no translation)."""
    import texts
    return texts.get(key, current())


def hint(code: str) -> str:
    return HINTS.get(code, "")


def current() -> str:
    try:
        code = FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "lt"
    return code if code in NAMES else "lt"


def choose(code: str) -> None:
    assert code in NAMES, code
    FILE.write_text(code, encoding="utf-8")


def window() -> None:
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title(t("picker_title"))
    root.attributes("-topmost", True)
    root.resizable(False, False)
    font = ("Segoe UI", 12)
    box = ttk.Combobox(root, values=list(NAMES.values()), state="readonly", width=20, font=font)
    box.set(NAMES[current()])
    box.pack(padx=20, pady=(14, 6))
    label = tk.Label(root, text="", font=font)
    label.pack()

    def save():
        code = next(c for c, n in NAMES.items() if n == box.get())
        choose(code)
        label.config(text=t("saved"), fg="green")
        root.after(700, root.destroy)

    tk.Button(root, text=t("save"), width=16, font=font, command=save).pack(padx=20, pady=6)
    tk.Label(root, text=t("picker_hint"), fg="gray").pack(padx=20, pady=(6, 14))
    root.mainloop()


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--test"]:
        import tempfile
        FILE = Path(tempfile.mkdtemp()) / "language.txt"
        assert current() == "lt"  # no file: Lithuanian
        choose("de")
        assert current() == "de" and hint("de") == "" and hint("ru")
        FILE.write_text("xx", encoding="utf-8")
        assert current() == "lt"  # unknown code falls back
        assert t("save") == "Išsaugoti"
        choose("ja")
        assert t("save") == "Save"  # no Japanese block: English
        assert len(NAMES) == 100 and list(NAMES)[:3] == ["lt", "en", "ru"]
        print("check ok")
    else:
        window()
