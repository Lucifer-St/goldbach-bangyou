"""核心逻辑测试，任何系统都能跑：python -m pytest tests"""
import importlib.machinery
import importlib.util
import json
from pathlib import Path

import pytest
import zstandard

HERE = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("watch", str(HERE / "watch.pyw"))
spec = importlib.util.spec_from_loader("watch", loader)
watch = importlib.util.module_from_spec(spec)
loader.exec_module(watch)


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    root = tmp_path / "goldbach"
    (root / "sub").mkdir(parents=True)
    monkeypatch.setattr(watch, "PROJECT", root)
    return root


def line(row):
    return (json.dumps(row, ensure_ascii=False) + "\n").encode()


@pytest.mark.parametrize("text, hit", [
    ("置信度 0.94", True),
    ("0.94.", True),
    ("(0.94)", True),
    ("-0.94", True),
    ("零点九四", True),
    ("0.941", False),
    ("10.94", False),
    ("1.0.94", False),
    ("0.94.1", False),
    ("0.9400", False),
    ("0.93", False),
])
def test_number(text, hit):
    assert bool(watch.NUMBER.search(text)) is hit


def test_claude_rows():
    say = line({"type": "assistant", "message": {"content": [{"type": "text", "text": "大概 0.94"}]}})
    tool = line({"type": "user", "message": {"content": [{"type": "tool_result", "content": "p=0.94"}]}})
    meta = line({"type": "user", "isMeta": True, "message": {"content": "0.94"}})
    think = line({"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "0.94"}]}})
    assert watch.hits("Claude", say + tool + meta + think) == 2


def test_codex_rows():
    msg = line({"type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                     "content": [{"type": "output_text", "text": "0.94"}]}})
    out = line({"type": "response_item", "payload": {"type": "function_call_output", "output": "0.94"}})
    sysmsg = line({"type": "response_item", "payload": {"type": "message", "role": "system", "content": "0.94"}})
    assert watch.hits("Codex", msg + out + sysmsg) == 2


def test_escaped_chinese_still_hits():
    raw = (json.dumps({"type": "assistant", "message": {"content": "零点九四"}}) + "\n").encode()
    assert b"\\u" in raw
    assert watch.hits("Claude", raw) == 1


def test_garbage_does_not_crash():
    assert watch.hits("Claude", b"0.94 not json\n[0.94]\n\"0.94\"\n{\"type\": \"user\", \"message\": 0.94}\n") == 0


def test_in_project(project):
    assert watch.in_project(str(project / "sub"))
    assert watch.in_project(project.as_uri())
    assert not watch.in_project(str(project.parent / "goldbach-other"))
    assert not watch.in_project(None)
    assert not watch.in_project(42)


def test_scope_claude_and_codex(tmp_path, project):
    claude = tmp_path / "c.jsonl"
    claude.write_bytes(line({"type": "summary"}) + line({"type": "user", "cwd": str(project)}))
    assert watch.project_scope("Claude", claude) is True
    codex = tmp_path / "x.jsonl"
    codex.write_bytes(line({"type": "session_meta", "payload": {"cwd": "/somewhere/else"}}))
    assert watch.project_scope("Codex", codex) is False
    unknown = tmp_path / "u.jsonl"
    unknown.write_bytes(line({"type": "summary"}) + b'{"half')
    assert watch.project_scope("Claude", unknown) is None


def test_zstd_frames_and_scope(tmp_path, project):
    c = zstandard.ZstdCompressor()
    first = c.compress(line({"type": "meta"}))           # cwd 不在第一帧也要找得到
    second = c.compress(line({"type": "user/message", "cwd": str(project),
                              "data": {"content": "0.94"}}))
    path = tmp_path / "d.zstd"
    path.write_bytes(first + second[:-3])               # 第二帧还没写完
    chunks, used = watch.read_new("DeepSeek", path, 0)
    assert used == len(first) and len(chunks) == 1
    path.write_bytes(first + second)
    assert watch.project_scope("DeepSeek", path) is True
    chunks, used = watch.read_new("DeepSeek", path, used)
    assert used == len(first + second)
    assert sum(watch.hits("DeepSeek", chunk) for chunk in chunks) == 1


def test_read_new_keeps_half_line(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_bytes(b'{"a": 1}\n{"b":')
    chunks, offset = watch.read_new("Claude", path, 0)
    assert chunks == [b'{"a": 1}\n'] and offset == 9
    path.write_bytes(b"{}\n")                            # 被截断重写
    chunks, offset = watch.read_new("Claude", path, offset)
    assert chunks == [b"{}\n"] and offset == 3


def test_tab(tmp_path):
    tab = watch.Tab(tmp_path / "tab.json")
    tab.pour("Claude")
    tab.pour("Claude")
    assert tab.pour("Codex") == 3
    again = watch.Tab(tmp_path / "tab.json")
    assert again.data["by_app"] == {"Claude": 2, "Codex": 1}
    assert "累计 3 杯" in again.summary() and "今天 3 杯" in again.summary()
    dry = watch.Tab(tmp_path / "dry.json", save=False)
    dry.pour("预览")
    assert not (tmp_path / "dry.json").exists()


def test_jelly_frames():
    frames = watch.jelly_frames(watch.default_icon(), 0.3)
    assert len(frames) == 24
    widths = [f.width for f in frames]
    heights = [f.height for f in frames]
    assert max(widths) > 76 * 1.25 and min(widths) < 76 / 1.25    # 真的扁过也高过
    for f in frames:                                               # 面积基本守恒
        assert abs(f.width * f.height - 76 * 76) / (76 * 76) < 0.05
    big = watch.jelly_frames(watch.default_icon(), watch.AMPS[-1])
    assert max(f.width for f in big) > max(widths)                 # 连击幅度更大


def test_watch_end_to_end(tmp_path, project, monkeypatch):
    """真的起一个监听线程，往会话日志里追加消息，看能不能喊出来。"""
    import threading
    import time
    logs = tmp_path / "claude"
    logs.mkdir()
    old = logs / "old.jsonl"
    old.write_bytes(line({"type": "user", "cwd": str(project), "message": {"content": "旧的 0.94 不算"}}))
    monkeypatch.setattr(watch, "SOURCES", [("Claude", logs, "*.jsonl")])
    monkeypatch.setattr(watch, "STATE", tmp_path / "state")
    while not watch.signals.empty():
        watch.signals.get()
    threading.Thread(target=watch.watch, daemon=True).start()
    time.sleep(0.5)
    other = logs / "other.jsonl"
    other.write_bytes(line({"type": "user", "cwd": "/elsewhere", "message": {"content": "0.94"}}))
    with old.open("ab") as f:
        f.write(line({"type": "assistant", "message": {"content": "新的 0.94 要算"}}))
    deadline = time.time() + 5
    got = []
    while time.time() < deadline and not got:
        time.sleep(0.1)
        while not watch.signals.empty():
            got.append(watch.signals.get())
    time.sleep(0.8)
    while not watch.signals.empty():
        got.append(watch.signals.get())
    assert got == ["Claude"]
    assert "开张" in (tmp_path / "state/status.txt").read_text(encoding="utf8")


def test_clip_seconds(tmp_path, monkeypatch):
    import wave
    clip = tmp_path / "clip.wav"
    with wave.open(str(clip), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(8000)
        out.writeframes(b"\0\0" * 8000 * 12)
    monkeypatch.setattr(watch, "AUDIO", clip)
    assert watch.clip_seconds() == 12
    monkeypatch.setattr(watch, "AUDIO", tmp_path / "missing.wav")
    assert watch.clip_seconds() == watch.MAX_SECONDS
