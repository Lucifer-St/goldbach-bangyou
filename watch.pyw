"""0.94 · 邦友の酒 —— 盯着 agent 会话记录，一见 0.94 就开酒。

核心逻辑（解析、过滤、计数）不依赖 Windows，可以在任何系统上跑测试；
图形和声音部分只在 run() 里导入，只能在 Windows 上用。
"""
from pathlib import Path
import datetime
import json
import math
import os
import queue
import re
import sys
import threading
import time
import traceback
import wave
from urllib.parse import unquote, urlparse

BASE = Path(__file__).resolve().parent
PROJECT = BASE.parents[2]
HOME = Path.home()
STATE = Path(os.environ.get("LOCALAPPDATA") or HOME / ".local/share") / "GoldbachBangyou"
AUDIO = BASE / "assets/bangyou.wav"
STOP = STATE / "stop"            # install.py --uninstall 放下这张"打烊"牌，监听器看到就收摊
MUTEX = "Local\\GoldbachBangyouWatcher"
MAX_SECONDS = 30
BOUNCE = 0.84                    # 一次弹跳的秒数，连击时会变快

# 0.94 本体，以及中文念法。0.941、10.94、1.0.94 这些冒牌货一律不认。
NUMBER = re.compile(r"(?<![\d.])0\.94(?!\d|\.\d)|零点九四")
# 先按字节粗筛，省得每行都 json.loads；中文可能被转义成 \uXXXX
PREFILTER = (b"0.94", "零点九四".encode(), b"\\u96f6\\u70b9\\u4e5d\\u56db")

AG = HOME / ".gemini/antigravity-cli"
SOURCES = [
    ("Codex", HOME / ".codex/sessions", "*.jsonl"),
    ("Claude", HOME / ".claude/projects", "*.jsonl"),
    ("DeepSeek", HOME / ".dsh/sessions", "*.zstd"),
    ("DeepSeek", HOME / ".codex/deepseek-harness-fallback/sessions", "*.zstd"),
    ("Antigravity", AG / "brain", "transcript_full.jsonl"),
]
APPS = sorted({app for app, _, _ in SOURCES})

signals = queue.Queue()
_status_lock = threading.Lock()


# ---------------------------------------------------------------- 日志解析

def in_project(value):
    """会话的工作目录是不是本项目或其子目录。"""
    if not isinstance(value, str) or not value:
        return False
    if value.startswith("file:"):
        value = re.sub(r"^/+([A-Za-z]:)", r"\1", unquote(urlparse(value).path))   # file:///D:/x → D:/x
    try:
        return Path(value.removeprefix("\\\\?\\")).is_relative_to(PROJECT)
    except (TypeError, ValueError):
        return False


def content(value):
    """把各家五花八门的 content 结构拍平成纯文本。"""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(content(item) for item in value)
    if isinstance(value, dict) and value.get("type") in ("input_text", "output_text", "text", "tool_result"):
        return content(value.get("text", value.get("content")))
    return ""


def visible(app, row):
    """只取人和 agent 真正"说出口"的文字：消息正文和工具输出。思考过程不算。"""
    if not isinstance(row, dict):
        return ""
    kind = row.get("type")
    if app == "Codex" and kind == "response_item":
        item = row.get("payload") or {}
        if item.get("type") == "message" and item.get("role") in ("user", "assistant"):
            return content(item.get("content"))
        if item.get("type") in ("function_call_output", "custom_tool_call_output"):
            return content(item.get("output"))
    if app == "Claude" and kind in ("assistant", "user") and not row.get("isMeta"):
        return content((row.get("message") or {}).get("content"))
    if app == "DeepSeek" and kind in ("user/message", "assistant/message", "tool/result"):
        data = row.get("data") or {}
        return content((data.get("message") or data).get("content"))
    if app == "Antigravity" and row.get("source") in ("USER_EXPLICIT", "MODEL", "TOOL"):
        return content(row.get("content"))
    return ""


def hits(app, raw):
    """这段新增日志里有几行喊了 0.94。"""
    count = 0
    for line in raw.splitlines():
        if not any(token in line for token in PREFILTER):
            continue
        try:
            if NUMBER.search(visible(app, json.loads(line))):
                count += 1
        except (ValueError, TypeError, AttributeError):
            continue
    return count


def zstd_frames(raw):
    """DeepSeek 的日志是一串独立的 zstd 帧。返回 (每帧解出的内容, 已完整消费的字节数)。
    末尾没写完的半帧留到下次再读。"""
    import zstandard
    decoder = zstandard.ZstdDecompressor()
    chunks, used = [], 0
    while used < len(raw):
        frame = decoder.decompressobj()
        data = frame.decompress(raw[used:])
        if not frame.eof:
            break
        chunks.append(data)
        used = len(raw) - len(frame.unused_data)
    return chunks, used


def find_cwd(row):
    if not isinstance(row, dict):
        return None
    for holder in (row, row.get("payload"), row.get("data")):
        if isinstance(holder, dict) and isinstance(holder.get("cwd"), str):
            return holder["cwd"]
    return None


def ag_scope(path):
    try:
        records = json.loads((AG / "cache/conversation_metadata.json").read_bytes())["conversations"]
        uris = records[path.parents[2].name]["summary"]["WorkspaceURIs"]
        return any(map(in_project, uris)) if uris else None
    except Exception:
        return None


def project_scope(app, path, head_bytes=1 << 20, max_lines=64):
    """True = 本项目会话，False = 别人家的，None = 暂时还看不出来。"""
    if app == "Antigravity":
        return ag_scope(path)
    with path.open("rb") as stream:
        head = stream.read(head_bytes)
    chunks = zstd_frames(head)[0] if app == "DeepSeek" else [head]
    seen = 0
    for chunk in chunks:
        for line in chunk.splitlines():
            seen += 1
            if seen > max_lines:
                return None
            try:
                cwd = find_cwd(json.loads(line))
            except ValueError:
                continue
            if cwd:
                return in_project(cwd)
    return None


def read_new(app, path, offset):
    """从 offset 读到最新的完整记录。返回 (新内容块列表, 新 offset)。"""
    with path.open("rb") as stream:
        if stream.seek(0, 2) < offset:      # 文件被截断或重写了，从头来
            offset = 0
        stream.seek(offset)
        raw = stream.read()
    if app == "DeepSeek":
        chunks, used = zstd_frames(raw)
        return chunks, offset + used
    end = raw.rfind(b"\n") + 1               # 半行留到下次
    return [raw[:end]], offset + end


# ---------------------------------------------------------------- 台账与状态

class Tab:
    """酒吧台账：一共喝了几杯，今天喝了几杯，谁敬的最多。"""

    def __init__(self, path=None, save=True):
        self.path, self.save = path or STATE / "tab.json", save
        try:
            self.data = json.loads(self.path.read_text(encoding="utf8"))
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("total", 0)
        self.data.setdefault("by_app", {})
        self.data.setdefault("day", "")
        self.data.setdefault("today", 0)

    def pour(self, app):
        today = datetime.date.today().isoformat()
        if self.data["day"] != today:
            self.data["day"], self.data["today"] = today, 0
        self.data["total"] += 1
        self.data["today"] += 1
        self.data["by_app"][app] = self.data["by_app"].get(app, 0) + 1
        try:
            if not self.save:
                return self.data["total"]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf8")
        except OSError:
            pass
        return self.data["total"]

    def summary(self):
        today = self.data["today"] if self.data["day"] == datetime.date.today().isoformat() else 0
        by_app = "，".join(f"{k} {v}" for k, v in sorted(self.data["by_app"].items(), key=lambda kv: -kv[1]))
        return f"累计 {self.data['total']} 杯｜今天 {today} 杯" + (f"｜{by_app}" if by_app else "")


tab = None


def status(message):
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    lines = [f"{stamp} {message}", f"项目：{PROJECT}"]
    if tab:
        lines.append(f"台账：{tab.summary()}")
    with _status_lock:
        try:
            STATE.mkdir(parents=True, exist_ok=True)
            (STATE / "status.txt").write_text("\n".join(lines) + "\n", encoding="utf8")
        except OSError:
            pass


def log_error(where):
    """出错记一笔就接着干活，监听线程绝不能悄悄死掉。"""
    try:
        log = STATE / "error.log"
        if log.exists() and log.stat().st_size > 200_000:
            log.unlink()
        with log.open("a", encoding="utf8") as out:
            out.write(f"--- {datetime.datetime.now().isoformat(timespec='seconds')} {where}\n")
            out.write(traceback.format_exc())
    except OSError:
        pass


# ---------------------------------------------------------------- 监听线程

def watch():
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    updates = queue.Queue()

    class Changes(FileSystemEventHandler):
        def __init__(self, app, pattern):
            self.app, self.pattern = app, pattern

        def on_any_event(self, event):
            if not event.is_directory and event.event_type in ("created", "modified", "moved"):
                path = Path(getattr(event, "dest_path", "") or event.src_path)
                if path.match(self.pattern):
                    updates.put((self.app, path))

    offsets, allowed, pending = {}, {}, {}
    observer = Observer()
    found = []
    for app, directory, pattern in SOURCES:
        if not directory.is_dir():
            continue
        observer.schedule(Changes(app, pattern), str(directory), recursive=True)
        found.append(app)
        for path in directory.rglob(pattern):      # 旧账不算，只看开张以后的新消息
            try:
                offsets[path] = path.stat().st_size
            except OSError:
                pass
    observer.start()
    if found:
        status("🍶 开张了，静候 0.94。在岗：" + "、".join(sorted(set(found))))
    else:
        status("😴 开张了，但一个客户端的会话目录都没找到，酒没人点")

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
                        continue                    # 还没写出工作目录，等等再看
                    if scope is not None:
                        allowed[path] = scope
                if allowed.get(path):
                    chunks, offsets[path] = read_new(app, path, offsets.get(path, 0))
                    for chunk in chunks:
                        for _ in range(hits(app, chunk)):
                            signals.put(app)
            except FileNotFoundError:
                offsets.pop(path, None)
                allowed.pop(path, None)
            except Exception:
                log_error(f"{app} {path}")
            pending.pop(key, None)


# ---------------------------------------------------------------- 弹跳小人

def clip_seconds():
    try:
        with wave.open(str(AUDIO)) as clip:
            return max(3.0, min(MAX_SECONDS, clip.getnframes() / clip.getframerate()))
    except Exception:
        return MAX_SECONDS


def bounce_frames(icon, count=40, size=76):
    """预先算好一轮弹跳：落地压扁、起跳拉长、空中回弹。返回 [(图像, 离地高度 0~1)]。"""
    from PIL import Image
    frames = []
    for i in range(count):
        phase = i / count
        height = math.sin(math.pi * phase)
        squash = 0.31 * math.exp(-((min(phase, 1 - phase) / 0.07) ** 2)) - 0.12 * math.sin(2 * math.pi * phase) ** 2
        dims = (round(size * (1 + squash)), round(size / (1 + squash)))
        frames.append((icon.resize(dims, Image.Resampling.LANCZOS), height))
    return frames


def default_icon():
    from PIL import Image, ImageDraw
    icon = Image.new("RGBA", (96, 96))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((6, 6, 90, 90), radius=23, fill="#242739")
    draw.line([(23, 70), (48, 26), (73, 70)], fill="#82bfff", width=10, joint="curve")
    draw.ellipse((62, 14, 78, 30), fill="#ffd166")   # 一点腮红似的酒意
    return icon


def work_area(root):
    """任务栏不一定在下面，找出真正能放东西的区域。"""
    import ctypes
    rect = (ctypes.c_long * 4)()
    if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0):
        return tuple(rect)
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 48


def run(preview):
    import tkinter as tk
    import winsound
    import win32con
    import win32gui
    from PIL import Image, ImageTk

    global tab
    tab = Tab(save=not preview)          # 试喝不记账
    W, H, FLOOR, JUMP = 180, 182, 140, 33
    key = "#010203"
    font = "Microsoft YaHei UI"

    root = tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.wm_attributes("-transparentcolor", key)
    left, top, right, bottom = work_area(root)
    root.geometry(f"{W}x{H}+{right - W - 10}+{bottom - H - 6}")
    canvas = tk.Canvas(root, bg=key, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    sprite = canvas.create_image(W // 2, FLOOR, anchor="s")
    canvas.create_text(W // 2 + 1, FLOOR + 22, fill="#111111", font=(font, 10, "bold"), tags=("name", "shadow"))
    canvas.create_text(W // 2, FLOOR + 21, fill="white", font=(font, 10, "bold"), tags=("name", "label"))

    root.update_idletasks()
    hwnd = win32gui.GetParent(root.winfo_id()) or root.winfo_id()
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    # 不抢焦点、鼠标穿透、不进任务栏：喝酒归喝酒，不耽误干活
    win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style | 0x08000000 | 0x20 | 0x80 | 0x80000)

    frames = {}
    for app in APPS + ["预览"]:
        file = BASE / "assets" / (app + ".png")
        try:
            icon = Image.open(file).convert("RGBA") if file.exists() else default_icon()
        except Exception:
            icon = default_icon()
        frames[app] = [(ImageTk.PhotoImage(img), h) for img, h in bounce_frames(icon)]

    length = clip_seconds()
    state = {"app": None, "started": 0.0, "phase": 0.0, "last": 0.0, "combo": 0, "cup": 0}

    def label(text):
        canvas.itemconfigure("name", text=text)

    def close_up():
        winsound.PlaySound(None, 0)
        root.withdraw()

    def tick():
        if not preview and STOP.exists():
            close_up()
            status("🔒 打烊了（收到停止信号）")
            try:
                STOP.unlink()
            except OSError:
                pass
            root.destroy()
            return
        latest, poured = None, 0
        while not signals.empty():
            latest = signals.get()
            poured += 1
        now = time.monotonic()
        if latest:
            for _ in range(poured):
                state["cup"] = tab.pour(latest)
            state["combo"] = state["combo"] + poured if state["app"] else poured
            state["app"], state["started"] = latest, now
            state["last"] = now
            winsound.PlaySound(str(AUDIO), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            root.deiconify()
            n = state["combo"]
            label(f"{latest} · 第 {state['cup']} 杯" + (f" · ×{n}" if n > 1 else ""))
            status(f"🍻 {latest} 敬了一杯（第 {state['cup']} 杯" + (f"，连击 ×{n}）" if n > 1 else "）"))
        app = state["app"]
        if app:
            elapsed = now - state["started"]
            if elapsed >= length:
                close_up()
                status(f"🥴 {app} 这轮喝完了，连击 ×{state['combo']}")
                state["app"], state["combo"] = None, 0
                if preview:
                    root.destroy()
                    return
            else:
                combo = state["combo"]
                speed = min(1 + 0.25 * (combo - 1), 2.5)       # 越连越嗨
                lift = JUMP * min(1 + 0.15 * (combo - 1), 1.6)
                state["phase"] = (state["phase"] + (now - state["last"]) * speed / BOUNCE) % 1
                state["last"] = now
                image, height = frames[app][int(state["phase"] * len(frames[app]))]
                canvas.itemconfigure(sprite, image=image)
                canvas.coords(sprite, W // 2, FLOOR - lift * height)
        root.after(25 if state["app"] else 200, tick)

    if preview:
        signals.put("预览")
        root.after(3500, lambda: signals.put("预览"))       # 预览顺便演示一下连击
    else:
        try:
            STOP.unlink()                                   # 清掉上次没收走的打烊牌
        except OSError:
            pass
        threading.Thread(target=watch, daemon=True).start()
    tick()
    root.mainloop()


def main():
    import ctypes
    preview = "--preview" in sys.argv
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, MUTEX)
    if not preview and ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS：已经有人在看店
        return
    try:
        run(preview)
    except Exception:
        log_error("run")
        raise
    finally:
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
