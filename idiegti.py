"""VoxAI diegiklis: parsiuncia bibliotekas, kalbos atpazinimo modeli ir balsus, sukuria nuorodas.
Galima leisti pakartotinai: kas jau parsiusta, praleidziama."""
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
VOICES_URL = ("https://huggingface.co/rhasspy/piper-voices/resolve/"
              "6992629d6fdfcf57cbf19cae34e747a532a390f6/lt/lt_LT")
VOICES = {"ingute": "31bdf1df5339e7da0e0f8c8e847e0f9e720bb732c0ffc7fb3d81970844b441d8",
          "reginute1": "0417c4ef351686ec0b0e7bf63426aefc72faea4a7693cfcb2f01ea8f6ee986ee"}


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url: str, dest: Path, digest: str = "") -> None:
    if dest.exists() and (not digest or sha256(dest) == digest):
        return
    part = dest.with_name(dest.name + ".dalis")  # nutrukes siuntimas nepaliks sugadinto failo
    with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
        shutil.copyfileobj(r, f)
    if digest and sha256(part) != digest:
        part.unlink()
        raise RuntimeError(f"Failas sugadintas: {url}")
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
    """Claude Code: po kiekvieno atsakymo paleidzia skaityk.py. Kiti nustatymai nelieciami."""
    data = json.loads(settings.read_text(encoding="utf-8-sig")) if settings.exists() else {}
    stop = data.setdefault("hooks", {}).setdefault("Stop", [])
    if "skaityk.py" in json.dumps(stop):
        return False
    command = f'"{PY.as_posix()}" "{(HERE / "skaityk.py").as_posix()}"'
    stop.append({"hooks": [{"type": "command", "command": command, "timeout": 900, "async": True}]})
    if settings.exists():
        shutil.copy2(settings, settings.with_name(settings.name + ".pries-voxai"))
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def yes(question: str) -> bool:
    return input(f"{question} [t/n]: ").strip().lower() in ("t", "taip", "y", "yes")


def main() -> None:
    print("1/4 Bibliotekos")
    if not PY.exists():
        subprocess.run([sys.executable, "-m", "venv", str(HERE / "venv")], check=True)
    packages = ["-r", str(HERE / "requirements.txt")]
    if shutil.which("nvidia-smi"):
        packages += NVIDIA
    else:
        print("    NVIDIA vaizdo plokstes nera: diktavimas veiks per procesoriu, leciau")
    subprocess.run([str(PY), "-m", "pip", "install", *packages], check=True)

    print("2/4 Kalbos atpazinimo modelis (apie 1,6 GB)")
    subprocess.run([str(PY), "-c", f"from faster_whisper import download_model; download_model('{MODEL}')"],
                   check=True)

    print("3/4 Lietuviski balsai be interneto (apie 130 MB)")
    (HERE / "piper").mkdir(exist_ok=True)
    for name, digest in VOICES.items():
        file = f"lt_LT-{name}-medium.onnx"
        fetch(f"{VOICES_URL}/{name}/medium/{file}", HERE / "piper" / file, digest)
        fetch(f"{VOICES_URL}/{name}/medium/{file}.json", HERE / "piper" / f"{file}.json")

    print("4/4 Nuorodos")
    shortcut(shell_folder("Desktop") / "VoxAI.lnk", "nustatymai.py")
    if yes("Paleisti VoxAI kartu su Windows?"):
        shortcut(shell_folder("Startup") / "VoxAI diktavimas.lnk", "voxai.py")
    if yes("Prijungti prie Claude Code, kad atsakymai butu skaitomi balsu?"):
        print("    Prijungta" if add_hook(Path.home() / ".claude" / "settings.json") else "    Jau buvo prijungta")
    if yes("Paleisti VoxAI dabar?"):
        subprocess.Popen([str(PYW), str(HERE / "voxai.py")], cwd=HERE)
    print("Baigta. Nustatymai: nuoroda VoxAI darbalaukyje.")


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
    shortcut(tmp / "ąžuolas.lnk", "nustatymai.py")
    assert (tmp / "ąžuolas.lnk").exists() and shell_folder("Desktop").is_dir()
    shutil.rmtree(tmp)
    print("check ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["--test"] else main()
