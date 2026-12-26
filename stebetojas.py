"""Reads Cline and Antigravity final replies aloud through skaityk.py (End pauses/resumes, same as Claude).
Runs as a thread inside voxai.py. Only replies that appear after start are read."""
import json
import logging
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
HOME = Path.home()
CLINE = HOME / ".cline" / "data" / "sessions"
ANTIGRAVITY = HOME / ".gemini" / "antigravity" / "brain"
CLAUDE = HOME / ".claude" / "projects"
HERMES_DB = HOME / "AppData" / "Local" / "hermes" / "state.db"
CODEGPT_DB = HOME / ".codegpt" / "db.sqlite"
PYTHON = HERE / "venv" / "Scripts" / "pythonw.exe"


def cline_reply(path: Path):
    """Last assistant text in a Cline session, only if it is the final answer (no tool call)."""
    msgs = json.loads(path.read_text(encoding="utf-8")).get("messages", [])
    if not msgs or msgs[-1].get("role") != "assistant":
        return None
    parts = msgs[-1].get("content") or []
    if isinstance(parts, str):
        return msgs[-1].get("id"), parts
    if any(p.get("type") == "tool_use" for p in parts):
        return None
    text = "\n".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
    return (msgs[-1].get("id"), text) if text else None


def is_subagent(conv: Path) -> bool:
    """Antigravity browser subagents report to the parent agent: their answers are not for the user."""
    for f in (conv / ".system_generated" / "messages").glob("*.json"):
        if "Parent Agent" in f.read_text(encoding="utf-8", errors="ignore"):
            return True
    return False


def antigravity_reply(path: Path):
    """Last step of an Antigravity transcript, only if it is a finished model answer without tool calls."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return None
    d = json.loads(lines[-1])
    if d.get("type") != "PLANNER_RESPONSE" or d.get("status") != "DONE" or d.get("tool_calls"):
        return None
    text = (d.get("content") or "").strip()
    return (d.get("step_index"), text) if text else None


def hermes_reply(_path: Path):
    """Newest Hermes message (all chats share state.db), only if it is a finished assistant answer."""
    con = sqlite3.connect(f"file:{HERMES_DB.as_posix()}?mode=ro", uri=True, timeout=2)
    try:
        row = con.execute("select id, role, content, finish_reason from messages "
                          "where active = 1 order by id desc limit 1").fetchone()
    finally:
        con.close()
    if not row or row[1] != "assistant" or row[3] != "stop" or not (row[2] or "").strip():
        return None
    return row[0], row[2].strip()


def hermes_last(_path: Path) -> str:
    con = sqlite3.connect(f"file:{HERMES_DB.as_posix()}?mode=ro", uri=True, timeout=2)
    try:
        row = con.execute("select content from messages where active = 1 and role = 'assistant' "
                          "and trim(coalesce(content, '')) != '' order by id desc limit 1").fetchone()
    finally:
        con.close()
    return row[0].strip() if row else ""


def _codegpt_row(only_last: bool):
    con = sqlite3.connect(f"file:{CODEGPT_DB.as_posix()}?mode=ro", uri=True, timeout=2)
    try:
        where = "" if only_last else "where role = 'assistant' and trim(coalesce(content, '')) != ''"
        return con.execute(f"select id, role, content from message {where} order by id desc limit 1").fetchone()
    finally:
        con.close()


def _no_think(text: str) -> str:
    return re.sub(r"(?s)<think>.*?(</think>|$)", "", text or "").strip()


def codegpt_reply(path: Path):
    """Newest CodeGPT message if it is an assistant answer that stopped growing (the row is written while streaming)."""
    if time.time() - path.stat().st_mtime < 2:
        return None  # still being written: check() looks again next round
    row = _codegpt_row(only_last=True)
    if not row or row[1] != "assistant":
        return None
    text = _no_think(row[2])
    return (row[0], text) if text else None


def codegpt_last(_path: Path) -> str:
    row = _codegpt_row(only_last=False)
    return _no_think(row[2]) if row else ""


def sources():
    if CODEGPT_DB.exists():
        wal = CODEGPT_DB.with_name(CODEGPT_DB.name + "-wal")
        yield (wal if wal.exists() else CODEGPT_DB), codegpt_reply, "codegpt"
    for p in CLINE.glob("*/*.messages.json"):
        yield p, cline_reply, "cline"
    for p in ANTIGRAVITY.glob("*/.system_generated/logs/transcript_full.jsonl"):
        if not is_subagent(p.parents[2]):
            yield p, antigravity_reply, "antigravity"
    if HERMES_DB.exists():
        # WAL mode: new rows land in state.db-wal first, so its mtime is the change signal
        wal = HERMES_DB.with_name(HERMES_DB.name + "-wal")
        yield (wal if wal.exists() else HERMES_DB), hermes_reply, "hermes"


def cline_last(path: Path) -> str:
    """Last assistant text in a Cline session, even if a tool call follows it."""
    for m in reversed(json.loads(path.read_text(encoding="utf-8")).get("messages", [])):
        parts = m.get("content") or []
        text = parts if isinstance(parts, str) else "\n".join(
            p.get("text", "") for p in parts if p.get("type") == "text")
        if m.get("role") == "assistant" and text.strip():
            return text.strip()
    return ""


def antigravity_last(path: Path) -> str:
    for line in reversed(path.read_text(encoding="utf-8").splitlines()):
        d = json.loads(line)
        if d.get("type") == "PLANNER_RESPONSE" and (d.get("content") or "").strip():
            return d["content"].strip()
    return ""


def read_latest(source: str) -> bool:
    """End on a panel: read that panel's newest reply (the newest conversation file of that tool)."""
    if source == "claude":
        files = list(CLAUDE.glob("*/*.jsonl"))
        if files:
            _spawn({"transcript_path": str(max(files, key=lambda f: f.stat().st_mtime))}, source)
        return bool(files)
    files = [(p, reader) for p, _r, src in sources() if src == source
             for reader in [{"cline": cline_last, "hermes": hermes_last, "codegpt": codegpt_last}.get(src, antigravity_last)]]
    if not files:
        return False
    path, reader = max(files, key=lambda f: f[0].stat().st_mtime)
    text = reader(path)
    if text:
        _spawn({"last_assistant_message": text}, source)
    return bool(text)


def _spawn(data: dict, source: str):
    p = subprocess.Popen([str(PYTHON), str(HERE / "skaityk.py")], stdin=subprocess.PIPE,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    p.stdin.write(json.dumps({**data, "saltinis": source}).encode("utf-8"))
    p.stdin.close()


def check(seen: dict, mtimes: dict, say) -> None:
    for path, reader, source in sources():
        try:
            m = path.stat().st_mtime
            if mtimes.get(path) == m:
                continue
            first = path not in mtimes
            mtimes[path] = m
            reply = reader(path)
            if reply is None and source == "codegpt":
                mtimes[path] = None  # answer may still be streaming with no further file change: look again
        except (OSError, ValueError, sqlite3.Error):
            continue  # file mid-write: next round reads it again
        if reply and seen.get(path) != reply[0]:
            seen[path] = reply[0]
            if not first:
                say(reply[1], source)
            # first sight of a file = state at start; an old answer is not read


def run(interval: float = 1.0):
    say = lambda text, source: _spawn({"last_assistant_message": text}, source)  # noqa: E731
    seen, mtimes = {}, {}
    check(seen, mtimes, lambda *_: None)
    while True:
        time.sleep(interval)
        try:
            check(seen, mtimes, say)
        except Exception:
            logging.exception("stebetojas")


if __name__ == "__main__" and sys.argv[1:] == ["--test"]:
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    CLINE = tmp / "cline"
    ANTIGRAVITY = tmp / "ag"
    HERMES_DB = tmp / "state.db"
    db = sqlite3.connect(HERMES_DB)
    db.execute("create table messages (id integer primary key, role, content, finish_reason, active default 1)")
    db.execute("insert into messages (role, content, finish_reason) values ('assistant', 'senas H', 'stop')")
    db.commit()
    s = CLINE / "a"; s.mkdir(parents=True)
    f = s / "a.messages.json"
    f.write_text(json.dumps({"messages": [{"id": "1", "role": "assistant", "content": [{"type": "text", "text": "senas"}]}]}), encoding="utf-8")
    log = ANTIGRAVITY / "c" / ".system_generated" / "logs"; log.mkdir(parents=True)
    t = log / "transcript_full.jsonl"
    t.write_text("", encoding="utf-8")
    said, seen, mt = [], {}, {}
    say = lambda text, _src: said.append(text)  # noqa: E731
    check(seen, mt, say)
    assert said == [], said  # old answers are not read
    time.sleep(0.05)
    f.write_text(json.dumps({"messages": [{"id": "2", "role": "assistant", "content": [
        {"type": "text", "text": "dar dirbu"}, {"type": "tool_use", "name": "x"}]}]}), encoding="utf-8")
    t.write_text(json.dumps({"step_index": "5", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "AG atsakymas"}) + "\n", encoding="utf-8")
    check(seen, mt, say)
    assert said == ["AG atsakymas"], said  # tool step skipped
    time.sleep(0.05)
    f.write_text(json.dumps({"messages": [{"id": "3", "role": "assistant", "content": [{"type": "text", "text": "Cline galas"}]}]}), encoding="utf-8")
    check(seen, mt, say)
    assert said == ["AG atsakymas", "Cline galas"], said
    assert cline_last(f) == "Cline galas" and antigravity_last(t) == "AG atsakymas"
    time.sleep(0.05)
    db.execute("insert into messages (role, content, finish_reason) values ('assistant', '', 'tool_calls')")
    db.commit()
    check(seen, mt, say)
    assert said == ["AG atsakymas", "Cline galas"], said  # Hermes tool step skipped
    time.sleep(0.05)
    db.execute("insert into messages (role, content, finish_reason) values ('assistant', 'Hermes galas', 'stop')")
    db.commit()
    db.close()
    check(seen, mt, say)
    assert said == ["AG atsakymas", "Cline galas", "Hermes galas"], said
    assert hermes_last(HERMES_DB) == "Hermes galas"
    import os
    CODEGPT_DB = tmp / "db.sqlite"
    g = sqlite3.connect(CODEGPT_DB)
    g.execute("create table message (id integer primary key, content, role)")
    g.execute("insert into message (content, role) values ('<think>mąsto</think> \nLabas! Kaip padėti?', 'assistant')")
    g.commit()
    old = time.time() - 10
    os.utime(CODEGPT_DB, (old, old))
    check(seen, mt, say)
    assert said[-1] == "Hermes galas", said  # first sight of CodeGPT: old answer not read
    g.execute("insert into message (content, role) values ('<think>planas', 'assistant')")
    g.commit()
    check(seen, mt, say)  # fresh write: still streaming, nothing read
    assert said[-1] == "Hermes galas", said
    g.execute("update message set content = '<think>planas</think> Atsakymas' where id = 2")
    g.commit()
    g.close()
    os.utime(CODEGPT_DB, (old, old))  # writing stopped
    check(seen, mt, say)
    assert said[-1] == "Atsakymas", said
    assert codegpt_last(CODEGPT_DB) == "Atsakymas"
    print("check ok")
