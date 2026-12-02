from pathlib import Path
import ctypes
import datetime
import json
import math
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import winsound
from urllib.parse import unquote, urlparse

from PIL import Image, ImageDraw, ImageTk
import zstandard
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

BASE = Path(__file__).resolve().parent
PROJECT = BASE.parents[2]
HOME = Path.home()
STATE = Path(os.environ["LOCALAPPDATA"]) / "GoldbachBangyou"
STATE.mkdir(exist_ok=True)
NUMBER = re.compile(r"(?<![\d.])0\.94(?!\d|\.\d)")
AG = HOME / ".gemini/antigravity-cli"
SOURCES = [
    ("Codex", HOME / ".codex/sessions", "*.jsonl"),
    ("Claude", HOME / ".claude/projects", "*.jsonl"),
    ("DeepSeek", HOME / ".dsh/sessions", "*.zstd"),
    ("DeepSeek", HOME / ".codex/deepseek-harness-fallback/sessions", "*.zstd"),
    ("Antigravity", AG / "brain", "transcript_full.jsonl"),
]
signals = queue.Queue()


def in_project(value):
    if not value:
        return False
    if value.startswith("file:"):
        value = unquote(urlparse(value).path).lstrip("/")
    return Path(value.removeprefix("\\\\?\\")).is_relative_to(PROJECT)


def content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(content(item) for item in value)
    if isinstance(value, dict) and value.get("type") in ("input_text", "output_text", "text", "tool_result"):
        return content(value.get("text", value.get("content")))
    return ""


def visible(app, row):
    kind = row.get("type")
    if app == "Codex" and kind == "response_item":
        item = row["payload"]
        if item.get("type") == "message" and item.get("role") in ("user", "assistant"):
            return content(item.get("content"))
        if item.get("type") in ("function_call_output", "custom_tool_call_output"):
            return content(item.get("output"))
    if app == "Claude" and kind in ("assistant", "user") and not row.get("isMeta"):
        return content(row.get("message", {}).get("content"))
    if app == "DeepSeek" and kind in ("user/message", "assistant/message", "tool/result"):
        data = row["data"]
        return content(data.get("message", data).get("content"))
    if app == "Antigravity" and row.get("source") in ("USER_EXPLICIT", "MODEL", "TOOL"):
        return content(row.get("content"))
    return ""


def ag_scope(path):
    try:
        records = json.loads((AG / "cache/conversation_metadata.json").read_bytes())["conversations"]
        uris = records[path.parents[2].name]["summary"]["WorkspaceURIs"]
        return any(map(in_project, uris)) if uris else None
    except (KeyError, OSError, ValueError, TypeError):
        return None


def open_log(app, path):
    raw = path.open("rb")
    if app == "DeepSeek":
        return zstandard.ZstdDecompressor().stream_reader(raw)
    return raw


def project_scope(app, path):
    if app == "Antigravity":
        return ag_scope(path)
    import io
    with io.BufferedReader(open_log(app, path)) as stream:
        for _ in range(48):
            line = stream.readline()
            if not line:
                break
            row = json.loads(line)
            cwd = row.get("cwd") or (row.get("payload") or {}).get("cwd")
            if cwd:
                return in_project(cwd)
    return None


class Changes(FileSystemEventHandler):
    def __init__(self, app, pattern, updates):
        self.app, self.pattern, self.updates = app, pattern, updates

    def on_any_event(self, event):
        if not event.is_directory and event.event_type in ("created", "modified", "moved"):
            path = Path(getattr(event, "dest_path", "") or event.src_path)
            if path.match(self.pattern):
                self.updates.put((self.app, path))


def watch():
    updates = queue.Queue()
    offsets, allowed = {}, {}
    observer = Observer()
    for app, directory, pattern in SOURCES:
        if directory.is_dir():
            observer.schedule(Changes(app, pattern, updates), str(directory), recursive=True)
            for path in directory.rglob(pattern):
                try:
                    offsets[path] = path.stat().st_size
                except OSError:
                    pass
    observer.start()
    status("ready")
    pending = {}
    while True:
        try:
            key = updates.get(timeout=0.4)
            pending.setdefault(key, time.monotonic())
        except queue.Empty:
            pass
        for key, since in list(pending.items()):
            app, path = key
            try:
                if path not in allowed:
                    scope = project_scope(app, path)
                    if scope is None and time.monotonic() - since < 45:
                        continue
                    if scope is not None:
                        allowed[path] = scope
                if allowed.get(path):
                    offset = offsets.get(path, 0)
                    with path.open("rb") as stream:
                        if stream.seek(0, 2) < offset:
                            offset = 0
                        stream.seek(offset)
                        raw = stream.read()
                    if app == "DeepSeek":
                        # Independent appended zstd frames. Retry incomplete frames on the next write.
                        decoder = zstandard.ZstdDecompressor()
                        used = 0
                        while used < len(raw):
                            frame = decoder.decompressobj()
                            decoded = frame.decompress(raw[used:])
                            if not frame.eof:
                                break
                            used = len(raw) - len(frame.unused_data)
                            check_lines(app, decoded)
                        offsets[path] = offset + used
                    else:
                        end = raw.rfind(b"\n") + 1
                        check_lines(app, raw[:end])
                        offsets[path] = offset + end
            except (OSError, ValueError, KeyError, zstandard.ZstdError):
                pass
            pending.pop(key, None)


def check_lines(app, raw):
    for line in raw.splitlines():
        if b"0.94" in line:
            try:
                if NUMBER.search(visible(app, json.loads(line))):
                    signals.put(app)
            except (ValueError, TypeError, AttributeError, KeyError):
                continue


def status(message):
    (STATE / "status.txt").write_text(f"{datetime.datetime.now().isoformat(timespec='seconds')} {message}\n", encoding="utf8")


def run(preview):
    root = tk.Tk()
    root.withdraw()
    key = "#010203"
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.wm_attributes("-transparentcolor", key)
    root.geometry(f"150x155+{root.winfo_screenwidth()-175}+{root.winfo_screenheight()-225}")
    canvas = tk.Canvas(root, bg=key, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    sprite = canvas.create_image(75, 125, anchor="s")
    canvas.create_text(75, 141, fill="white", font=("Segoe UI", 10, "bold"), tags="name")
    import win32gui
    import win32con
    root.update_idletasks()
    hwnd = win32gui.GetParent(root.winfo_id()) or root.winfo_id()
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style | 0x08000000 | 0x20 | 0x80 | 0x80000)
    frames = {}
    for app in {s[0] for s in SOURCES}:
        file = BASE / "assets" / (app + ".png")
        if file.exists():
            icon = Image.open(file).convert("RGBA")
        else:
            icon = Image.new("RGBA", (96, 96))
            draw = ImageDraw.Draw(icon)
            draw.rounded_rectangle((6, 6, 90, 90), radius=23, fill="#242739")
            draw.line([(23,70),(48,26),(73,70)], fill="#82bfff", width=10, joint="curve")
        frames[app] = []
        for i in range(40):
            phase = i / 40
            height = math.sin(math.pi * phase)
            squash = 0.31 * math.exp(-((min(phase, 1-phase)/0.07)**2)) - 0.12 * math.sin(2*math.pi*phase)**2
            size = (round(76*(1+squash)), round(76/(1+squash)))
            frames[app].append((ImageTk.PhotoImage(icon.resize(size, Image.Resampling.LANCZOS)), round(124-33*height)))
    started, active = 0, None
    def tick():
        nonlocal active, started
        latest = None
        while not signals.empty():
            latest = signals.get()
        if latest:
            active, started = latest, time.monotonic()
            winsound.PlaySound(str(BASE / "assets/bangyou.wav"), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            root.deiconify()
            canvas.itemconfigure("name", text=active)
            status("playing " + active)
        if active:
            elapsed = time.monotonic()-started
            if elapsed >= 30:
                winsound.PlaySound(None, 0)
                root.withdraw()
                status("finished " + active)
                active = None
                if preview:
                    root.destroy()
                    return
            else:
                image, y = frames[active][int(elapsed*40/0.84) % 40]
                canvas.itemconfigure(sprite, image=image)
                canvas.coords(sprite, 75, y)
        root.after(25 if active else 200, tick)
    if preview:
        signals.put("Codex")
    else:
        threading.Thread(target=watch, daemon=True).start()
    tick()
    root.mainloop()


if __name__ == "__main__":
    preview = "--preview" in sys.argv
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\GoldbachBangyouWatcher")
    if preview or ctypes.windll.kernel32.GetLastError() != 183:
        run(preview)
