# 0.94 · 邦友の酒

> 哥德巴赫猜想还没证完，但 0.94 已经可以喝了。

做哥德巴赫项目时，聊天或工具输出里一出现 **0.94**，Windows 就开始放《邦友の酒》，桌面右下角的 agent 图标钉在原地，跟果冻一样飞快地压扁、拉高、再压扁。

30 秒后自动醉倒收工。30 秒内再喊一次 0.94 就是**连击**：重新计时，抖得更快、更猛。每一杯都记在台账上，可以看看哪个 agent 最能喝。

支持 **Claude Code、Codex、DeepSeek Harness、Antigravity CLI**。监听器只读本机新增的会话记录，按工作目录认出本项目及其子目录的会话。

**认什么：** 用户消息、agent 回复、工具输出里单独的 `0.94`，以及中文“零点九四”。
**不认：** `0.941`、`10.94`、`1.0.94` 这类冒牌货；agent 的思考过程；别的项目的会话；装之前的旧消息。

## 安装

需要 Windows、Git、Python 3.10+（安装时勾上 tcl/tk）。自动取歌需要 PATH 里有 FFmpeg。

在要启用彩蛋的项目根目录打开 PowerShell：

~~~powershell
git clone https://github.com/Lucifer-St/goldbach-bangyou.git .agents/skills/goldbach-bangyou
cd .agents/skills/goldbach-bangyou
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe install.py
~~~

只用 Claude Code 的话，也可以克隆到 `.claude/skills/goldbach-bangyou`，这样 Claude 能直接发现这个 skill。

安装程序会从 B 站原视频截前 30 秒（自带淡入淡出，不会戛然而止），创建当前用户的开机启动项并开张。重复运行 `install.py` 是安全的：它会先请走旧进程，再用新代码重新开张。

## 常用命令

以下都在 skill 目录里用 `.\.venv\Scripts\python.exe` 运行：

| 命令 | 作用 |
|---|---|
| `install.py --preview` | 试喝一轮，顺便演示连击；不安装、不记账 |
| `install.py --status` | 是否在营业、绑在哪个项目、台账、有没有报错 |
| `install.py --start 12` | 换个段落：从第 12 秒开始截 30 秒 |
| `install.py --audio D:\Music\x.mp3` | 换成自己的歌。有 FFmpeg 时什么格式都行，没有时须是 PCM WAV |
| `install.py --refresh` | 重新从 B 站下载 |
| `install.py --uninstall` | 打烊：停掉监听、删除开机启动。酒和台账会保留 |

正式装好后，在项目会话里发一句“置信度 0.94”就能看到效果。

## 自定义图标

在 `assets/` 里放 `Codex.png`、`Claude.png`、`DeepSeek.png`、`Antigravity.png`（或试喝用的 `预览.png`），替换默认图标。

## 状态与排查

运行状态在 `%LOCALAPPDATA%\GoldbachBangyou\`：

- `status.txt`：最近一次开张、敬酒、醉倒的时间，以及台账摘要
- `tab.json`：台账（累计、今天、各客户端分别喝了几杯）
- `error.log`：解析出错时的记录。监听线程遇到怪日志只记一笔、接着干活，不会悄悄罢工

一台电脑同一时间只有一个吧台。在另一个项目里安装，监听会搬过去，安装程序会提示从哪搬到了哪。

## 开发

核心逻辑（日志解析、0.94 识别、zstd 分帧、项目范围判断、台账）不依赖 Windows，任何系统上都能跑测试：

~~~bash
pip install pytest zstandard watchdog Pillow
python -m pytest tests
~~~

原项目安装版已在真实 Codex 会话里验证过触发、动画和 30 秒收起；其余三个适配器按本机日志格式测试。客户端改了日志格式或目录，可能会喝不上。

## 致谢

音乐来源：[⚡️邦友の酒⚡️](https://www.bilibili.com/video/BV1VGYR6bECg/)。动画灵感：[我做了一个让软件变Q弹的程序](https://www.bilibili.com/video/BV1Hupg64Eh7/)。
