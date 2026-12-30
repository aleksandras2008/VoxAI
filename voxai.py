"""Diktavimas: laikai PgDn -> irasoma is mikrofono; atleidi -> Whisper atpazista
lietuviskai, tekstas irasomas i aktyvu langa ir (VS Code / Chrome / Edge) paspaudziamas Enter.
Viskas vyksta siame kompiuteryje, internetas nereikalingas (isskyrus pirma modelio atsisiuntima).
"""
import ctypes
import logging
import os
import queue
from collections import deque
import sys
import threading
import time
import winsound
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).parent
logging.basicConfig(filename=HERE / "dictation.log", level=logging.INFO,
                    format="%(asctime)s %(message)s", encoding="utf-8")
log = logging.info

# CUDA DLLs come from pip packages (nvidia-cublas-cu12, nvidia-cudnn-cu12), so Whisper can run on the GPU.
for sub in ("cublas", "cudnn"):
    dll_dir = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia" / sub / "bin"
    if dll_dir.is_dir():
        os.add_dll_directory(str(dll_dir))
        os.environ["PATH"] = str(dll_dir) + os.pathsep + os.environ["PATH"]

# The model is cached on disk; asking huggingface.co at start can hang forever.
# shortcut: a new MODEL needs one run with this line removed, to download it.
os.environ["HF_HUB_OFFLINE"] = "1"

import keyboard  # noqa: E402
import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

import language  # noqa: E402
import settings  # noqa: E402
from reader import claude_open  # noqa: E402

HOTKEY = settings.load()["dictate"]  # the hold-to-dictate key; changed in the settings window
MODEL = "large-v3-turbo"
LANGUAGE = "lt"
SAMPLE_RATE = 16000
MIN_SECONDS = 0.4                       # a shorter key press is ignored
PAUSE_S = 1.5                           # always-listen mode: this much silence = end of a sentence
MIN_SPEECH_S = 0.6
MAX_PHRASE_S = 30.0
ENTER_APPS = {"code.exe", "chrome.exe", "msedge.exe"}
BROWSERS = {"chrome.exe", "msedge.exe"}


def load_model() -> WhisperModel:
    try:
        # GTX 1650 has no tensor cores: float16 took 7.6 s/phrase, int8_float32 1.2 s
        m = WhisperModel(MODEL, device="cuda", compute_type="int8_float32")
        m.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language=LANGUAGE)  # checks that CUDA really works
        log("model on GPU")
        return m
    except Exception as e:  # no CUDA libraries, or too little VRAM
        log(f"GPU failed ({e}); using CPU")
        return WhisperModel(MODEL, device="cpu", compute_type="int8")


def drop_reading() -> None:
    """Stop the reply being read aloud for good (reader.py quits when its PID file changes),
    and drop the replies waiting behind it: a new question means the old answers are not wanted."""
    (HERE / "reading.pid").write_text("")
    for t in (HERE / "queue").glob("*"):  # a waiting reader quits when its ticket is gone
        t.unlink(missing_ok=True)
    (HERE / "reading.source").unlink(missing_ok=True)


def foreground_title() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def foreground_exe() -> str:
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(260)
        size = wintypes.DWORD(260)
        kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        return Path(buf.value).name.lower()
    finally:
        kernel32.CloseHandle(h)


PANELS = {"cline": "cline", "antigravity": "antigravity", "continue": None,  # webview title -> source
          "codegpt": "codegpt", "codegpt chat": "codegpt"}


def focused_panel():
    """Which VS Code chat panel has focus: cline, antigravity, claude (its panel is titled after the
    conversation, so any other webview) or None (editor, terminal). Needs editor.accessibilitySupport on."""
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
        walker, el = uia.ControlViewWalker, uia.GetFocusedElement()
        for _ in range(40):
            if not el:
                return None
            name = el.CurrentName.strip().lower()
            if el.CurrentAutomationId in ("active-frame", "RootWebArea") and name in PANELS:
                return PANELS[name]
            if "webview-overlay-content" in el.CurrentClassName:  # left the webview: not Cline/Antigravity
                return "claude"
            el = walker.GetParentElement(el)
    except Exception:
        logging.exception("focused_panel")
    return None


def is_prompt_echo(text: str, prompt: str) -> bool:
    """True when the text is only words of the hint prompt (Whisper hallucination on silence)."""
    words = lambda s: [w for w in "".join(c if c.isalnum() else " " for c in s.lower()).split()]
    import difflib
    t, p = words(text), words(prompt)
    # near matches too: Whisper garbles the echo ("kusurk" for "sukurk")
    return len(t) >= 2 and all(difflib.get_close_matches(w, p, n=1, cutoff=0.6) for w in t)


class Dictation:
    def __init__(self, model: WhisperModel):
        self.model = model
        self.cpu_model = None  # loaded only if the GPU fails mid-session
        self.was_reading = False
        self.frames: list[np.ndarray] = []
        self.recording = False
        self.started = 0.0
        self.jobs: queue.Queue = queue.Queue()
        # "Visada klausyti" mode: the mic cuts phrases itself on pauses (energy-based)
        self.always = False   # refreshed by _watch from settings.json
        self.speaking = False  # read-aloud is playing: do not record it
        self.off = False  # no Claude / VS Code window: keys pass through, the mic is ignored
        self.live: list[np.ndarray] = []
        self.preroll: deque = deque(maxlen=10)  # ~0.3 s before speech starts, so the first syllable is kept
        self.speech = self.silence = 0.0
        self.noise = 0.005
        threading.Thread(target=self._watch, daemon=True).start()
        self.stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                     callback=self._on_audio)
        self.stream.start()
        threading.Thread(target=self._worker, daemon=True).start()

    def _watch(self):
        while True:
            try:
                self.always = settings.load()["always"]
            except Exception:
                self.always = False
            self.speaking = (HERE / "voice.on").exists() and (HERE / "reading.source").exists()
            try:
                self.off = not claude_open()
            except Exception:
                logging.exception("claude_open")
            time.sleep(0.3)

    def _on_audio(self, data, frames, t, status):
        chunk = data[:, 0].copy()
        if self.recording:
            self.frames.append(chunk)
            return
        if self.off or not self.always or self.speaking:
            self.live.clear()
            self.speech = self.silence = 0.0
            return
        self._segment(chunk)

    def _segment(self, chunk):
        """Always-listen: collect speech, send the phrase after PAUSE_S of silence (or MAX_PHRASE_S)."""
        rms = float(np.sqrt(np.mean(chunk ** 2)))
        dur = len(chunk) / SAMPLE_RATE
        if rms > max(0.01, self.noise * 3):
            if not self.live:
                self.live.extend(self.preroll)
            self.live.append(chunk)
            self.speech += dur
            self.silence = 0.0
        else:
            self.noise = 0.95 * self.noise + 0.05 * rms
            self.preroll.append(chunk)
            if not self.live:
                return
            self.live.append(chunk)
            self.silence += dur
        if self.silence >= PAUSE_S or self.speech >= MAX_PHRASE_S:
            if self.speech >= MIN_SPEECH_S:  # shorter = a cough or a click
                self.jobs.put(np.concatenate(self.live))
            self.live.clear()
            self.speech = self.silence = 0.0

    def press(self, event):
        if event.is_keypad or (self.off and not self.recording):  # numpad 3 has the same code as PgDn
            return True
        if self.recording:  # keyboard auto-repeat while the key is held
            return
        self.frames, self.recording, self.started = [], True, time.time()
        # pause read-aloud while recording (reader.py watches voice.on); release() turns it back on
        flag = HERE / "voice.on"
        self.was_reading = flag.exists()
        flag.unlink(missing_ok=True)
        if settings.load()["drop_old"]:  # new task given: the old reply is dropped, not resumed
            drop_reading()
        winsound.Beep(880, 60)

    def release(self, event):
        if event.is_keypad:
            return True
        if not self.recording:
            return True if self.off else None
        self.recording = False
        if self.was_reading:  # reading was on before dictation: keep auto-reading the next replies
            (HERE / "voice.on").touch()
        held = time.time() - self.started
        winsound.Beep(600, 60)
        if held >= MIN_SECONDS and self.frames:
            self.jobs.put(np.concatenate(self.frames))

    @staticmethod
    def _transcribe(model, audio, code) -> str:
        segments, _ = model.transcribe(audio, language=code, beam_size=5,
                                       vad_filter=True, initial_prompt=language.hint(code) or None)
        return " ".join(s.text.strip() for s in segments).strip()

    def _worker(self):
        while True:
            audio = self.jobs.get()
            t0 = time.time()
            try:
                code = language.current()  # read each time: the Kalba window changes it without a restart
                text = self._transcribe(self.model, audio, code)
            except Exception as e:  # GPU busy or out of memory (a game): fall back to the CPU
                log(f"GPU transcribe failed ({e}); retrying on CPU")
                try:
                    if self.cpu_model is None:
                        self.cpu_model = WhisperModel(MODEL, device="cpu", compute_type="int8")
                    text = self._transcribe(self.cpu_model, audio, code)
                except Exception:
                    logging.exception("transcribe failed")
                    continue
            log(f"{len(audio) / SAMPLE_RATE:.1f}s audio -> {time.time() - t0:.1f}s: {text!r}")
            if not text or is_prompt_echo(text, language.hint(code)):
                if text:  # Whisper repeats its hint prompt on silence/noise: never send that as a command
                    log(f"dropped prompt echo: {text!r}")
                continue
            keyboard.write(text)
            if settings.load()["send_enter"] and foreground_exe() in ENTER_APPS:
                time.sleep(0.15)
                keyboard.send("enter")


def main():
    log("starting")
    d = Dictation(load_model())
    # suppress=True: the key no longer scrolls the page, it only controls the microphone
    keyboard.on_press_key(HOTKEY, d.press, suppress=True)
    keyboard.on_release_key(HOTKEY, d.release, suppress=True)
    # On some keyboards Print Screen without Fn sends Insert: Insert then takes a full-screen screenshot (to the clipboard)
    # numpad 0 (same code as Insert) is passed through
    # only active when the file insert.on exists: on other keyboards Insert must stay Insert
    if (HERE / "insert.on").exists():
        keyboard.on_press_key("insert", lambda e: True if e.is_keypad else keyboard.send("print screen"),
                              suppress=True)
    # Read key: left to the browser (page scroll),
    # elsewhere it turns reading Claude's replies aloud on/off (reader.py checks voice.on)
    def toggle_voice(e):
        exe = foreground_exe()
        if e.is_keypad or d.off:  # numpad 9 has the same code as PgUp
            return True
        hermes_tab = exe in BROWSERS and "hermes" in foreground_title().lower()
        if exe in BROWSERS and not hermes_tab:
            return True  # True = the key is not suppressed, the browser gets PgUp
        # the hook thread must return fast (Windows drops slow hooks): the work runs in a thread
        threading.Thread(target=end_action, args=(exe, hermes_tab), daemon=True).start()

    def end_action(exe, hermes_tab=False):
        flag = HERE / "voice.on"
        # VS Code: PgUp on a Claude/Cline/Antigravity panel reads that panel's newest reply,
        # PgUp again on the same panel pauses/resumes; a Hermes browser tab works the same way
        panel = "hermes" if hermes_tab else focused_panel() if exe == "code.exe" else None
        reading = HERE / "reading.source"
        current = reading.read_text() if reading.exists() else None
        if panel and panel != current:
            # stop the other panel's paused reading first, or turning the flag on resumes it
            (HERE / "reading.pid").write_text("")
            if not watcher.read_latest(panel):
                winsound.Beep(300, 150)  # this panel has no reply to read
                return
            flag.touch()
            winsound.Beep(1200, 150)
        elif flag.exists():
            flag.unlink()
            winsound.Beep(500, 150)
        else:
            flag.touch()
            winsound.Beep(1200, 150)
    keyboard.on_press_key(settings.load()["read"], toggle_voice, suppress=True)

    def on_enter(_e):  # typed a new request (Enter sends it): drop the old reply, as dictating does
        if (HERE / "reading.source").exists() and settings.load()["drop_old"] \
                and foreground_exe() in ENTER_APPS | {"claude.exe"}:
            drop_reading()
    keyboard.on_press_key("enter", on_enter)  # not suppressed: Enter still reaches the app

    def toggle_hands_free(e):  # "Laisvos rankos": the mic listens without holding a key
        if e.is_keypad or d.off:
            return True
        s = settings.load()
        s["always"] = not s["always"]
        settings.save(s)
        d.always = s["always"]  # at once, not after the next _watch tick
        log(f"hands-free {'on' if s['nuolat'] else 'off'}")
        # high beep = listening, low = off; in a thread so the keyboard hook returns fast
        threading.Thread(target=winsound.Beep, args=(1300 if s["always"] else 400, 200), daemon=True).start()
    keyboard.on_press_key(settings.load()["hands_free"], toggle_hands_free, suppress=True)
    import watcher  # Cline and Antigravity replies are read aloud too
    threading.Thread(target=watcher.run, daemon=True).start()
    log(f"ready: hold {HOTKEY} to dictate")
    winsound.Beep(1000, 120)
    keyboard.wait()


if __name__ == "__main__":
    main()
