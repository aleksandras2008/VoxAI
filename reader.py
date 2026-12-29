"""Claude Code Stop hook: reads Claude's last reply aloud (edge-tts or offline Piper; language and voice from settings.py, Lithuanian by default).
Only when voice.on exists; the End key (voxai.py) toggles it: pause, then resume."""
import asyncio
import ctypes
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
FLAG = HERE / "voice.on"
PIDFILE = HERE / "reading.pid"  # which reading process owns the speaker
SOURCEFILE = HERE / "reading.source"  # whose reply is being read (claude/cline/antigravity); gone when done
QUEUE = HERE / "queue"  # one empty file per reply, named by arrival time: replies are read in that order, each to its end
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


def take_ticket(alone: bool = False) -> Path:
    """Joins the queue. alone = the user asked for this reply by key: everything else waiting is dropped."""
    QUEUE.mkdir(exist_ok=True)
    if alone:
        for t in QUEUE.iterdir():
            t.unlink(missing_ok=True)
    ticket = QUEUE / f"{time.time_ns():020d}_{os.getpid()}"
    ticket.touch()
    return ticket


def alive(pid: int) -> bool:
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    running = k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 258  # WAIT_TIMEOUT = has not ended
    k.CloseHandle(ctypes.c_void_p(h))
    return running


def ahead(ticket: Path) -> bool:
    """Is an older reply still waiting or being read? Tickets of killed readers are cleared."""
    for t in QUEUE.iterdir():
        if t.name < ticket.name:
            if alive(int(t.name.split("_")[1])):
                return True
            t.unlink(missing_ok=True)
    return False


def wait_turn(ticket: Path) -> bool:
    """False = dropped: the user asked for another reply by key, waited too long, or every window is closed."""
    start = time.time()
    while ticket.exists() and ahead(ticket):
        if time.time() - start > MAX_PAUSE or not claude_open():
            return False
        time.sleep(0.2)
    return ticket.exists()


def play(mp3: Path, source: str, ticket: Path):
    """Plays the file. End (removes voice.on) pauses, End again resumes; the next reply waits until this one is done."""
    mine = str(os.getpid())
    PIDFILE.write_text(mine)
    SOURCEFILE.write_text(source)
    mci = ctypes.windll.winmm.mciSendStringW
    mci(f'open "{mp3}" type mpegvideo alias tts', None, 0, None)
    import settings
    status = ctypes.create_unicode_buffer(32)
    paused_at, started = None, FLAG.exists()
    if FLAG.exists():
        mci("play tts", None, 0, None)
    else:  # reading is off: wait paused, so End starts this newest reply
        paused_at = time.time()
    try:
        while PIDFILE.read_text() == mine:
            if not claude_open():
                break
            if not started and time.time() - paused_at > 60 and any(t.name > ticket.name for t in QUEUE.iterdir()):
                break  # reading is off and this one was never started: End should start the newest reply
            on = FLAG.exists()
            # shortcut: a Hermes browser tab also pauses here when the setting is off
            if on and not settings.load()["other_windows"] and not claude_focused():
                on = False  # other window in front: pause, resume when back
            if not on and paused_at is None:
                mci("pause tts", None, 0, None)
                paused_at = time.time()
            elif on and paused_at is not None:
                mci("play tts", None, 0, None)  # play also resumes; resume fails if never started
                paused_at, started = None, True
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
    # Claude's Stop hook always names its event; a Claude transcript without it is the user's key press
    ticket = take_ticket("transcript_path" in data and "hook_event_name" not in data or bool(data.get("now")))
    try:
        await read(text, data, ticket)
    finally:
        ticket.unlink(missing_ok=True)


async def read(text: str, data: dict, ticket: Path):
    import language
    import settings
    lang, rate = language.current(), settings.load()["speed"]
    voice = settings.voice(lang)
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
            local = settings.piper_voices(lang)
            if not local:
                raise
            audio = piper_wav(text, local[0], rate, base.with_suffix(".wav"))
    if wait_turn(ticket):
        play(audio, data.get("saltinis", "claude"), ticket)
    else:
        audio.unlink(missing_ok=True)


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
        import subprocess
        QUEUE, claude_open = Path(tempfile.mkdtemp()), lambda: True
        other = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        older = QUEUE / f"{1:020d}_{other.pid}"
        older.touch()
        mine = take_ticket()
        newer = QUEUE / f"{time.time_ns() + 10**9:020d}_{other.pid}"
        newer.touch()
        assert ahead(mine)  # the older reply is read first, although this one is ready
        other.communicate(b"\n")
        assert wait_turn(mine) and not older.exists() and newer.exists()  # killed reader does not block, a newer one waits
        mine = take_ticket(alone=True)
        assert list(QUEUE.iterdir()) == [mine]  # asked by key: the rest is dropped
        print("check ok")
    else:
        try:
            asyncio.run(main())
        except Exception:  # a hook's errors are invisible, so keep them in a log
            import logging
            import traceback
            logging.basicConfig(filename=HERE / "reader.log", encoding="utf-8")
            logging.error(traceback.format_exc())
            raise
