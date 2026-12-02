# 0.94 · 邦友の酒

做哥德巴赫项目时，聊天或工具输出里一出现 **0.94**，Windows 就播放《邦友の酒》，桌面右下角的 Agent 图标跟着压扁、拉长、弹起。30 秒后音乐和动画一起停，再次命中就重新计时。

支持 **Claude Code、DeepSeek Harness、Antigravity CLI 和 Codex**。监听器在本机读取新增的会话记录，通过工作目录识别目标项目及其子目录，像 0.941 这样的数值会跳过。

## 安装

需要 Windows、Git、Python 3.10 或更高版本（含 tkinter）。自动获取音乐需要 PATH 中有 FFmpeg 和 ffprobe。在要启用彩蛋的项目根目录打开 PowerShell，运行：

~~~powershell
git clone https://github.com/Lucifer-St/goldbach-bangyou.git .agents/skills/goldbach-bangyou
cd .agents/skills/goldbach-bangyou
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe install.py
~~~

安装程序从 B 站原视频取前 30 秒，创建当前用户的登录启动项并启动监听。若下载受限，或你想换首歌，可以用已有的 PCM WAV 完成安装：

~~~powershell
.\.venv\Scripts\python.exe install.py --audio "D:\Music\clip.wav"
~~~

只想试听一次，在安装命令末尾加上 `--preview`。正式安装后，在项目会话里发一条含触发数字的消息即可试用。默认显示弹性图案和客户端名，可在 assets 目录添加 Codex.png、Claude.png、DeepSeek.png 或 Antigravity.png 替换对应图标。

## 状态与停用

运行状态在 `%LOCALAPPDATA%\GoldbachBangyou\status.txt`。监听器使用单个登录启动项，每次绑定一个项目。要停用，在任务管理器里结束命令行指向该项目 watch.pyw 的 pythonw.exe，然后在 `shell:startup` 中删除 Goldbach Bangyou 快捷方式。

原项目安装版已在真实 Codex 会话验证触发、动画和 30 秒收起。其余三个适配器已按本机日志格式测试。客户端变更日志格式或目录可能影响触发。

音乐来源：[⚡️邦友の酒⚡️](https://www.bilibili.com/video/BV1VGYR6bECg/)。动画灵感：[我做了一个让软件变Q弹的程序](https://www.bilibili.com/video/BV1Hupg64Eh7/)。
