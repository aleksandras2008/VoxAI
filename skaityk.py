"""Claude Code Stop hook: reads Claude's last reply aloud (edge-tts or offline Piper; language and voice from nustatymai.py, Lithuanian by default).
Only when balsas.on exists; the End key (voxai.py) toggles it: pause, then resume."""
import asyncio
import ctypes
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
FLAG = HERE / "balsas.on"
PIDFILE = HERE / "skaito.pid"  # which reading process owns the speaker
SOURCEFILE = HERE / "skaito.saltinis"  # whose reply is being read (claude/cline/antigravity); gone when done
MAX_PAUSE = 600  # a reading paused longer than 10 min is dropped (hook timeout is 900 s)
MAX_CHARS = 1500  # long replies get cut so speech stays short


def last_reply(data: dict) -> str:
    if data.get("last_assistant_message"):
        return data["last_assistant_message"]
    text = ""
    path = data.get("transcript_path")
    if path and Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get("message") or {}
            if entry.get("type") == "assistant" and isinstance(message.get("content"), list):
                parts = [c.get("text", "") for c in message["content"] if c.get("type") == "text"]
                if any(parts):
                    text = "\n".join(parts)
    return text


def speakable(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)           # code blocks are not read
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)          # links: keep the label
    text = re.sub(r"[`*_#>|]", "", text)
    text = re.sub(r"https?://\S+", "", text)
    return " ".join(text.split())[:MAX_CHARS]


def app_pids() -> list:
    """PIDs of every running claude.exe (Claude desktop) and code.exe (VS Code)."""
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("exe", wintypes.WCHAR * 260)]

    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = wintypes.HANDLE(k.CreateToolhelp32Snapshot(2, 0))  # 2 = processes
    e, procs = Entry(size=ctypes.sizeof(Entry)), {}
    ok = k.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        procs[e.pid] = (e.parent, e.exe.lower())
        ok = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    return [pid for pid, (_, exe) in procs.items() if exe in ("claude.exe", "code.exe")]


def has_window(pids: list) -> bool:
    """Is any of these processes showing a window (a minimized one counts, one hidden in the tray does not)."""
    from ctypes import wintypes
    user32, seen = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            seen.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return bool(seen)


def claude_focused() -> bool:
    """Is the foreground window a Claude / VS Code one?"""
    from ctypes import wintypes
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.windll.user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value in app_pids()


def claude_open() -> bool:
    """False = every Claude / VS Code window is closed: VoxAI stays quiet until one is opened."""
    return has_window(app_pids())


def play(mp3: Path, source: str = "claude"):
    """Plays the file. End (removes balsas.on) pauses, End again resumes; a newer reply takes over."""
    import os
    import time
    mine = str(os.getpid())
    PIDFILE.write_text(mine)
    SOURCEFILE.write_text(source)
    mci = ctypes.windll.winmm.mciSendStringW
    mci(f'open "{mp3}" type mpegvideo alias tts', None, 0, None)
    import nustatymai
    status = ctypes.create_unicode_buffer(32)
    paused_at = None
    if FLAG.exists():
        mci("play tts", None, 0, None)
    else:  # reading is off: wait paused, so End starts this newest reply
        paused_at = time.time()
    try:
        while PIDFILE.read_text() == mine:
            if not claude_open():
                break
            on = FLAG.exists()
            # shortcut: a Hermes browser tab also pauses here when the setting is off
            if on and not nustatymai.load()["kitame"] and not claude_focused():
                on = False  # other window in front: pause, resume when back
            if not on and paused_at is None:
                mci("pause tts", None, 0, None)
                paused_at = time.time()
            elif on and paused_at is not None:
                mci("play tts", None, 0, None)  # play also resumes; resume fails if never started
                paused_at = None
            if paused_at is not None and time.time() - paused_at > MAX_PAUSE:
                break
            if paused_at is None:
                mci("status tts mode", status, 32, None)
                if status.value != "playing":
                    break
            time.sleep(0.1)
    finally:
        mci("close tts", None, 0, None)
        mp3.unlink(missing_ok=True)
        if PIDFILE.read_text() == mine:
            SOURCEFILE.unlink(missing_ok=True)


async def main():
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
    text = speakable(last_reply(data))
    if not text:
        return
    import kalba
    import nustatymai
    lang, rate = kalba.current(), nustatymai.load()["greitis"]
    voice = nustatymai.voice(lang)
    if not voice:
        return  # no voice for this language
    # own file per reply: a paused older reading keeps its file open
    base = Path(tempfile.gettempdir()) / f"claude_atsakymas_{os.getpid()}"
    if voice.startswith("piper:"):
        audio = piper_wav(text, voice[6:], rate, base.with_suffix(".wav"))
    else:
        try:
            import edge_tts
            audio = base.with_suffix(".mp3")
            await edge_tts.Communicate(text, voice, rate=rate).save(str(audio))
        except Exception:  # no internet / Microsoft dropped the connection: local voice if this language has one
            local = nustatymai.piper_voices(lang)
            if not local:
                raise
            audio = piper_wav(text, local[0], rate, base.with_suffix(".wav"))
    play(audio, data.get("saltinis", "claude"))


def piper_wav(text: str, model: str, rate: str, out: Path) -> Path:
    """Offline Piper voice (models in piper/). rate like '+20%' -> 1.2x faster speech."""
    import wave
    from piper_tts import PiperVoice, SynthesisConfig
    speed = 1 + int(rate.rstrip("%")) / 100
    voice = PiperVoice.load(str(HERE / "piper" / f"{model}.onnx"))
    with wave.open(str(out), "wb") as w:
        voice.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1 / speed))
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        assert speakable("Labas **tu**. [failas](a.md) `x`\n```\ncode\n```\nhttps://a.lt") == "Labas tu. failas x"
        print("check ok")
    else:
        try:
            asyncio.run(main())
        except Exception:  # a hook's errors are invisible, so keep them in a log
            import logging
            import traceback
            logging.basicConfig(filename=HERE / "skaityk.log", encoding="utf-8")
            logging.error(traceback.format_exc())
            raise
