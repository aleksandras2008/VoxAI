"""VoxAI installer: downloads the libraries, the speech model and voices, creates shortcuts.
Safe to run again: what is already downloaded is skipped."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = HERE / "venv" / "Scripts" / "python.exe"
PYW = HERE / "venv" / "Scripts" / "pythonw.exe"
# pilnas kelias: vien "powershell" kai kur randa nepaleidziama faila (WinError 193)
POWERSHELL = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
MODEL = "large-v3-turbo"  # tas pats kaip voxai.py
NVIDIA = ["nvidia-cublas-cu12==12.9.2.10", "nvidia-cudnn-cu12==9.29.0.40"]
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6"
QUALITY = ["medium", "high", "low", "x_low"]  # which Piper quality is taken first
DEFAULT_LANGS = ["lt", "en", "ru"]


def sha256(path: Path, algo: str = "sha256") -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, algo).hexdigest()


def fetch(url: str, dest: Path, digest: str = "", algo: str = "sha256") -> None:
    if dest.exists() and (not digest or sha256(dest, algo) == digest):
        return
    part = dest.with_name(dest.name + ".part")  # an interrupted download leaves no broken file
    with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
        shutil.copyfileobj(r, f)
    if digest and sha256(part, algo) != digest:
        part.unlink()
        raise RuntimeError(f"File is corrupted: {url}")
    part.replace(dest)


def shortcut(link: Path, script: str) -> None:
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:VOX_LINK);"
          "$s.TargetPath=$env:VOX_PYW;$s.Arguments='\"'+$env:VOX_SCRIPT+'\"';"
          "$s.WorkingDirectory=$env:VOX_DIR;$s.IconLocation=$env:VOX_DIR+'\\voxai.ico,0';$s.Save()")
    temp = HERE / "nuoroda.lnk"  # WScript.Shell nepriima visu raidziu kelyje, todel perkeliama su Python
    env = {**os.environ, "VOX_LINK": str(temp), "VOX_PYW": str(PYW),
           "VOX_SCRIPT": str(HERE / script), "VOX_DIR": str(HERE)}
    subprocess.run([POWERSHELL, "-NoProfile", "-Command", ps], env=env, check=True)
    link.unlink(missing_ok=True)
    shutil.move(temp, link)


def shell_folder(name: str) -> Path:
    out = subprocess.run([POWERSHELL, "-NoProfile", "-Command",
                          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                          f"[Environment]::GetFolderPath('{name}')"],
                         capture_output=True, encoding="utf-8", check=True).stdout.strip()
    return Path(out)


def add_hook(settings: Path) -> bool:
    """Claude Code: po kiekvieno atsakymo paleidzia reader.py. Kiti settings nelieciami."""
    data = json.loads(settings.read_text(encoding="utf-8-sig")) if settings.exists() else {}
    stop = data.setdefault("hooks", {}).setdefault("Stop", [])
    if "reader.py" in json.dumps(stop):
        return False
    command = f'"{PY.as_posix()}" "{(HERE / "reader.py").as_posix()}"'
    stop.append({"hooks": [{"type": "command", "command": command, "timeout": 900, "async": True}]})
    if settings.exists():
        shutil.copy2(settings, settings.with_name(settings.name + ".pries-voxai"))
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def ask_languages() -> list:
    """Languages the user speaks: Whisper handles all of them with one model; Piper voices are per language."""
    import language
    print("    Languages: codes separated by spaces, e.g. lt en ru de fr pl. All codes: https://github.com/openai/whisper#available-models-and-languages")
    answer = input(f"    Which languages do you speak? [{' '.join(DEFAULT_LANGS)}]: ").split()
    langs = [c for c in dict.fromkeys(answer) if c in language.NAMES]
    for c in set(answer) - set(langs):
        print(f"    Unknown language code '{c}', skipped")
    return langs or DEFAULT_LANGS


def piper_choice(index: dict, lang: str) -> list:
    """Up to two offline voices of the best available quality for a language (keys like 'lt_LT-ingute-medium')."""
    mine = {k: v for k, v in index.items() if v["language"]["family"] == lang}
    for quality in QUALITY:
        found = sorted(k for k, v in mine.items() if v["quality"] == quality)
        if found:
            return found[:2]
    return []


def download_voices(langs: list) -> None:
    import language
    index = json.loads(urllib.request.urlopen(f"{PIPER_URL}/voices.json", timeout=60).read())
    (HERE / "piper").mkdir(exist_ok=True)
    for lang in langs:
        names = piper_choice(index, lang)
        if not names:
            print(f"    {language.NAMES[lang]}: no offline voice exists, it will be read online (Microsoft)")
        for key in names:
            print(f"    {language.NAMES[lang]}: {key}")
            for path, info in index[key]["files"].items():
                if path.endswith((".onnx", ".onnx.json")):
                    fetch(f"{PIPER_URL}/{path}", HERE / "piper" / path.rsplit("/", 1)[1],
                          info["md5_digest"], "md5")


def yes(question: str) -> bool:
    return input(f"{question} [y/n]: ").strip().lower() in ("y", "yes", "t", "taip")


def main() -> None:
    print("1/4 Libraries")
    if not PY.exists():
        subprocess.run([sys.executable, "-m", "venv", str(HERE / "venv")], check=True)
    packages = ["-r", str(HERE / "requirements.txt")]
    if shutil.which("nvidia-smi"):
        packages += NVIDIA
    else:
        print("    No NVIDIA GPU found: dictation will run on the CPU, more slowly")
    subprocess.run([str(PY), "-m", "pip", "install", *packages], check=True)

    print("2/4 Speech recognition model (about 1.6 GB)")
    subprocess.run([str(PY), "-c", f"from faster_whisper import download_model; download_model('{MODEL}')"],
                   check=True)

    print("3/4 Languages and offline voices (about 60 MB per voice)")
    download_voices(ask_languages())

    print("4/4 Shortcuts")
    shortcut(shell_folder("Desktop") / "VoxAI.lnk", "settings.py")
    if yes("Start VoxAI with Windows?"):
        shortcut(shell_folder("Startup") / "VoxAI dictation.lnk", "voxai.py")
    if yes("Connect to Claude Code so its replies are read aloud?"):
        print("    Connected" if add_hook(Path.home() / ".claude" / "settings.json") else "    Already connected")
    if yes("Start VoxAI now?"):
        subprocess.Popen([str(PYW), str(HERE / "voxai.py")], cwd=HERE)
    print("Done. Settings: the VoxAI shortcut on the desktop. To add languages later, run install.bat again.")


def test() -> None:
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    s = tmp / "settings.json"
    s.write_text('{"model": "x", "hooks": {"Stop": [{"hooks": []}]}}', encoding="utf-8")
    assert add_hook(s) and not add_hook(s)  # antra karta nedubliuoja
    data = json.loads(s.read_text(encoding="utf-8"))
    assert data["model"] == "x" and len(data["hooks"]["Stop"]) == 2
    assert (tmp / "settings.json.pries-voxai").exists()
    src = tmp / "a"
    src.write_bytes(b"labas")
    good = sha256(src)
    fetch(src.as_uri(), tmp / "b", good)
    assert (tmp / "b").read_bytes() == b"labas"
    try:
        fetch(src.as_uri(), tmp / "c", "0" * 64)
        raise SystemExit("sugadintas failas priimtas")
    except RuntimeError:
        assert not (tmp / "c").exists()
    index = {"lt_LT-a-medium": {"language": {"family": "lt"}, "quality": "medium"},
             "lt_LT-b-medium": {"language": {"family": "lt"}, "quality": "medium"},
             "lt_LT-c-medium": {"language": {"family": "lt"}, "quality": "medium"},
             "de_DE-x-low": {"language": {"family": "de"}, "quality": "low"},
             "de_DE-y-high": {"language": {"family": "de"}, "quality": "high"}}
    assert piper_choice(index, "lt") == ["lt_LT-a-medium", "lt_LT-b-medium"]
    assert piper_choice(index, "de") == ["de_DE-y-high"] and piper_choice(index, "bo") == []  # no voice: []
    shortcut(tmp / "ąžuolas.lnk", "settings.py")
    assert (tmp / "ąžuolas.lnk").exists() and shell_folder("Desktop").is_dir()
    shutil.rmtree(tmp)
    print("check ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["--test"] else main()
