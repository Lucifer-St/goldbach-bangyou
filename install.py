"""0.94 · 邦友の酒 —— 备酒、上架、开张、打烊，一条命令搞定。

    python install.py                 安装并开张（默认从 B 站取前 30 秒）
    python install.py --preview       试喝 30 秒，不安装
    python install.py --status        看看店里什么情况
    python install.py --uninstall     打烊：停掉监听、删掉开机启动
    python install.py --start 12      从第 12 秒开始截 30 秒（换个段落）
    python install.py --audio x.mp3   用自己的歌（有 FFmpeg 时任何格式都行）
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import wave

BASE = Path(__file__).resolve().parent
PROJECT = BASE.parents[2]
AUDIO = BASE / "assets/bangyou.wav"
WATCHER = BASE / "watch.pyw"
STATE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "GoldbachBangyou"
STOP = STATE / "stop"
MUTEX = "Local\\GoldbachBangyouWatcher"
SHORTCUT = "Goldbach Bangyou.lnk"
SOURCE_URL = "https://www.bilibili.com/video/BV1VGYR6bECg/"
CLIP = 30


def say(message):
    print(message, flush=True)


def die(message):
    say(f"❌ {message}")
    sys.exit(1)


# ---------------------------------------------------------------- 店面

def running():
    """看店的进程还在不在（靠它持有的互斥量判断，不用翻进程列表）。"""
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenMutexW(0x00100000, False, MUTEX)   # SYNCHRONIZE
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return False


def stop_watcher():
    if not running():
        return True
    STATE.mkdir(parents=True, exist_ok=True)
    STOP.touch()
    for _ in range(40):
        time.sleep(0.2)
        if not running():
            return True
    STOP.unlink(missing_ok=True)
    say("⚠️  老版本的监听器不认打烊牌。请在任务管理器里结束命令行含 watch.pyw 的 pythonw.exe。")
    return False


def startup_dir():
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"


def shortcut_target():
    """返回开机启动项现在指向哪个 watch.pyw，没有就是 None。"""
    link = startup_dir() / SHORTCUT
    if not link.exists():
        return None
    from win32com.client import Dispatch
    return Dispatch("WScript.Shell").CreateShortcut(str(link)).Arguments.strip('" ')


def pythonw():
    gui = Path(sys.executable).with_name("pythonw.exe")
    if not gui.exists():
        die(f"找不到 {gui}，请用 venv 里的 python.exe 运行本脚本")
    return gui


def install_shortcut():
    from win32com.client import Dispatch
    shell = Dispatch("WScript.Shell")
    link = shell.CreateShortcut(str(startup_dir() / SHORTCUT))
    link.TargetPath = str(pythonw())
    link.Arguments = f'"{WATCHER}"'
    link.WorkingDirectory = str(BASE)
    link.Description = "0.94 · 邦友の酒"
    link.Save()


# ---------------------------------------------------------------- 酒窖

def has_ffmpeg():
    return shutil.which("ffmpeg") is not None


def check_wav(path):
    try:
        with wave.open(str(path)) as clip:
            seconds = clip.getnframes() / clip.getframerate()
    except (wave.Error, EOFError) as error:
        die(f"{path.name} 不是 Windows 能直接播的 PCM WAV（{error}）。装个 FFmpeg 我来帮你转。")
    if seconds <= 0:
        die(f"{path.name} 是空的，一滴酒都没有")
    return seconds


def to_wav(source, start=0.0):
    """统一转成 44.1kHz 16bit PCM，截 30 秒，开头 0.3 秒淡入、结尾 2 秒淡出，不再戛然而止。"""
    AUDIO.parent.mkdir(exist_ok=True)
    tmp = AUDIO.with_suffix(".tmp.wav")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-ss", str(start), "-t", str(CLIP), "-i", str(source),
        "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le",
        "-af", f"afade=t=in:d=0.3,afade=t=out:st={CLIP - 2}:d=2", str(tmp),
    ], check=True)
    check_wav(tmp)
    tmp.replace(AUDIO)


def download(start):
    if not has_ffmpeg():
        die("从 B 站截取需要 FFmpeg（和 ffprobe）在 PATH 里。或者用 --audio 指定本地 WAV。")
    say(f"🎵 正在从 B 站打酒（{start:g}s 起 {CLIP}s）……")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([
            sys.executable, "-m", "yt_dlp", "--no-playlist", "--quiet", "--progress", "-f", "ba/b",
            "--download-sections", f"*{start:g}-{start + CLIP:g}", "-o", str(Path(tmp) / "raw.%(ext)s"),
            SOURCE_URL,
        ], check=True)
        raw = next(Path(tmp).glob("raw.*"), None)
        if raw is None:
            die("下载好像没成功。网络受限的话可以用 --audio 指定本地文件。")
        to_wav(raw)


def prepare_audio(args):
    if args.audio:
        source = args.audio.expanduser().resolve()
        if not source.is_file():
            die(f"找不到 {source}")
        if has_ffmpeg():
            to_wav(source, args.start or 0)
        else:
            if args.start:
                die("--start 需要 FFmpeg")
            check_wav(source)
            AUDIO.parent.mkdir(exist_ok=True)
            if source != AUDIO:
                shutil.copyfile(source, AUDIO)
        say(f"🎵 换酒完成：{source.name}")
    elif args.refresh or args.start is not None or not AUDIO.exists():
        download(args.start or 0)
    seconds = check_wav(AUDIO)
    if seconds > CLIP + 0.5:
        say(f"ℹ️  这首有 {seconds:.0f} 秒，只会喝前 {CLIP} 秒")


# ---------------------------------------------------------------- 命令

def show_status():
    status = STATE / "status.txt"
    say("🟢 营业中" if running() else "⚫ 没开门")
    target = shortcut_target()
    if target is None:
        say("开机自启：无")
    elif Path(target) == WATCHER:
        say("开机自启：本项目")
    else:
        say(f"开机自启：绑在别的项目上 → {target}")
    say(f"酒：{'已备好' if AUDIO.exists() else '还没打'}（{AUDIO}）")
    if status.exists():
        say("—— status.txt ——")
        say(status.read_text(encoding="utf8").rstrip())
    errors = STATE / "error.log"
    if errors.exists() and errors.stat().st_size:
        say(f"⚠️  有报错记录：{errors}")


def uninstall():
    stopped = stop_watcher()
    link = startup_dir() / SHORTCUT
    if link.exists():
        target = shortcut_target()
        link.unlink()
        say(f"🧹 已移除开机启动（原来绑在 {Path(target).parents[3] if target else '?'}）")
    if stopped:
        say("🔒 打烊了。酒和台账都还在，下次 python install.py 就能重新开张。")


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--audio", type=Path, help="用本地音频（无 FFmpeg 时须是 PCM WAV）")
    parser.add_argument("--start", type=float, help="从第几秒开始截取")
    parser.add_argument("--refresh", action="store_true", help="重新从 B 站下载")
    parser.add_argument("--preview", action="store_true", help="试喝一轮，不安装")
    parser.add_argument("--status", action="store_true", help="查看运行状态和台账")
    parser.add_argument("--uninstall", action="store_true", help="停止并移除开机启动")
    args = parser.parse_args()

    if sys.platform != "win32":
        die("只支持 Windows（要用 winsound 和桌面窗口）")
    if args.status:
        return show_status()
    if args.uninstall:
        return uninstall()

    if BASE.parent.name != "skills" or BASE.parent.parent.name not in (".agents", ".claude"):
        parser.error("请装在 项目/.agents/skills/goldbach-bangyou 或 项目/.claude/skills/goldbach-bangyou")
    try:
        import tkinter  # noqa: F401
    except ImportError:
        die("这个 Python 没带 tkinter，重装 Python 时勾上 tcl/tk")

    prepare_audio(args)
    gui = pythonw()
    if args.preview:
        subprocess.Popen([str(gui), str(WATCHER), "--preview"], cwd=BASE)
        say("🍶 试喝开始，看右下角。")
        return

    old = shortcut_target()
    stop_watcher()                       # 重装时先把旧进程请走，不然新代码不生效
    install_shortcut()
    subprocess.Popen([str(gui), str(WATCHER)], cwd=BASE)
    if old and Path(old) != WATCHER:
        say(f"🔁 吧台从 {Path(old).parents[3]} 搬到了 {PROJECT}（一台电脑只有一个吧台）")
    say(f"✅ 开张！项目 {PROJECT} 里的 agent 一说 0.94，右下角就开酒。")
    say("   试一下：在会话里发一句“置信度 0.94”。查看状态：python install.py --status")


if __name__ == "__main__":
    main()
