"""Prepare audio and launch the Windows project watcher."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import wave

from win32com.client import Dispatch

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, help="Use a local PCM WAV")
    parser.add_argument("--preview", action="store_true", help="Preview for 30 seconds")
    args = parser.parse_args()
    if BASE.parent.name != "skills" or BASE.parent.parent.name != ".agents":
        parser.error("Install under PROJECT/.agents/skills/goldbach-bangyou")
    audio = BASE / "assets/bangyou.wav"
    audio.parent.mkdir(exist_ok=True)
    if args.audio and args.audio.resolve() != audio:
        with wave.open(str(args.audio)) as source:
            if not source.getnframes():
                parser.error("Empty WAV file")
        shutil.copyfile(args.audio, audio)
    elif not audio.exists():
        subprocess.run([
            sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "ba/b",
            "--download-sections", "*0-30", "-x", "--audio-format", "wav",
            "-o", str(audio.with_suffix(".%(ext)s")),
            "https://www.bilibili.com/video/BV1VGYR6bECg/",
        ], check=True)
    with wave.open(str(audio)) as source:
        if not source.getnframes():
            parser.error("Empty WAV file")
    gui = Path(sys.executable).with_name("pythonw.exe")
    watcher = BASE / "watch.pyw"
    if args.preview:
        subprocess.Popen([gui, watcher, "--preview"], cwd=BASE)
        return
    shell = Dispatch("WScript.Shell")
    startup = Path(shell.SpecialFolders("Startup"))
    shortcut = shell.CreateShortcut(str(startup / "Goldbach Bangyou.lnk"))
    shortcut.TargetPath = str(gui)
    shortcut.Arguments = f'"{watcher}"'
    shortcut.WorkingDirectory = str(BASE)
    shortcut.Save()
    subprocess.Popen([gui, watcher], cwd=BASE)


if __name__ == "__main__":
    main()
