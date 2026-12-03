<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="0.94 · 邦友の酒：agent 一说出 0.94，Windows 右下角就放歌、图标果冻抖 30 秒">
</p>

<p align="center">
  哥德巴赫攻略组的整活 skill。<br>
  研究做着做着，算出来一个 <b>0.94</b>，那就喝一杯。
</p>

<p align="center">
  <img src="./assets/readme/ritual.svg" width="100%" alt="它怎么运作：会话里出现 0.94 → 确认是本项目且确实是 0.94 → 放《邦友の酒》、图标原地果冻抖 → 30 秒后自动停，台账记一杯">
</p>

## 这是什么

一个在后台待着的 Windows 小程序。它只读本机 agent 的会话记录，运行时不联网，也不会改你的项目文件。这个项目（含子目录）的会话里一出现 0.94，它就：

- 播《邦友の酒》前 30 秒，带淡入淡出；
- 让右下角的 agent 图标原地果冻抖：压扁、拉高、再压扁；
- 30 秒内又出现一次就算**连击**，重新计时，抖得更快更猛；
- 每一杯都记在台账上，看看哪个 agent 最能喝。

支持 **Claude Code、Codex、DeepSeek Harness、Antigravity CLI**。

<p align="center">
  <img src="./assets/readme/what-counts.svg" width="100%" alt="哪些算 0.94：0.94、0.94.、(0.94)、零点九四 算；0.941、10.94、1.0.94、0.9400 和 agent 思考过程里的不算">
</p>

<p align="center">
  <img src="./assets/readme/mygo-live.png" width="100%" alt="MyGO!!!!! 五人海报与《邦友の酒》30 秒音轨">
</p>

## 安装

需要 Windows、Git、Python 3.10+（安装时勾上 tcl/tk）。自动下载歌曲需要 PATH 里有 FFmpeg。

在要启用彩蛋的项目根目录打开 PowerShell：

~~~powershell
git clone https://github.com/Lucifer-St/goldbach-bangyou.git .agents/skills/goldbach-bangyou
cd .agents/skills/goldbach-bangyou
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe install.py
~~~

只用 Claude Code 的话，也可以克隆到 `.claude/skills/goldbach-bangyou`，Claude 能直接发现这个 skill。

安装程序会从 B 站原视频截前 30 秒，创建开机启动项并开始运行。重复运行 `install.py` 没关系，它会先关掉旧的再启动新的。装好后在会话里发一句“置信度 0.94”试试。

## 常用命令

都在 skill 目录里用 `.\.venv\Scripts\python.exe` 运行：

| 命令 | 作用 |
|---|---|
| `install.py --preview` | 试听一轮，顺便演示连击；不安装、不记账 |
| `install.py --status` | 有没有在运行、绑在哪个项目、台账、有没有报错 |
| `install.py --start 12` | 换一段：从第 12 秒开始截 30 秒 |
| `install.py --audio D:\Music\x.mp3` | 换成自己的歌（有 FFmpeg 时什么格式都行，没有时要 PCM WAV） |
| `install.py --refresh` | 重新从 B 站下载 |
| `install.py --uninstall` | 关掉并删除开机启动；歌和台账会保留 |

## 换图标

在 `assets/` 里放 `Codex.png`、`Claude.png`、`DeepSeek.png`、`Antigravity.png`（试听用的是 `预览.png`），就会替换默认的九四酱。

## 出问题了？

运行状态都在 `%LOCALAPPDATA%\GoldbachBangyou\`：

- `status.txt`：最近一次启动、触发、结束的时间和台账摘要
- `tab.json`：台账（累计、今天、各 agent 分别几杯）
- `error.log`：读日志出错时的记录，出错了程序也会继续运行

一台电脑同时只能绑一个项目。在别的项目里安装，会自动改绑过去，安装程序会提示。

已在真实 Codex 会话里验证过触发、动画和 30 秒自动停止；另外三个客户端按本机日志格式测试过。客户端改了日志格式或位置，可能就不灵了。

## 开发

核心逻辑（读日志、认 0.94、解 zstd、判断项目、台账）不依赖 Windows，任何系统都能跑测试：

~~~bash
pip install pytest zstandard watchdog Pillow
python -m pytest tests
~~~

## 致谢

音乐：[⚡️邦友の酒⚡️](https://www.bilibili.com/video/BV1VGYR6bECg/)　动画灵感：[我做了一个让软件变Q弹的程序](https://www.bilibili.com/video/BV1Hupg64Eh7/)
