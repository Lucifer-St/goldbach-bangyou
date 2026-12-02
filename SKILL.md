---
name: goldbach-bangyou
description: 哥德巴赫攻略组的 0.94 彩蛋：会话里一出现 0.94，Windows 右下角就放《邦友の酒》并让 agent 图标像果冻一样 Q 弹 30 秒。用户想安装、试喝（预览）、换歌、查看状态/台账、关掉彩蛋，或问“刚才怎么突然放歌了”时使用。
---

# 0.94 · 邦友の酒

一个 Windows 登录启动的小酒馆（`watch.pyw`），盯着本机 Codex、Claude Code、DeepSeek Harness、Antigravity 的会话记录。只要本项目（及子目录）的会话里，用户消息、agent 回复或工具输出出现单独的 **0.94**（或“零点九四”），就开一瓶：

- 播《邦友の酒》前 30 秒，右下角图标原地果冻抖，飞快地压扁、拉高；
- 30 秒内再次命中算**连击**，抖得更快更猛；
- 每一杯都记在台账上。0.941、10.94 这种冒牌货不认，思考过程里的不算。

日常不需要 agent 做任何事，它自己会听。

## 用户找你时怎么办

所有命令都在本 skill 目录里用 venv 的 Python 运行（`.venv\Scripts\python.exe`，下文简写为 `python`）。

| 用户说 | 你做 |
|---|---|
| 装一下 / 开张 | 按 README 的安装步骤：建 venv、装依赖、`python install.py` |
| 试一下 / 听听看 | `python install.py --preview`（不记账，顺便演示一次连击） |
| 换首歌 / 换一段 | `python install.py --audio 路径` 或 `python install.py --start 秒数` |
| 状态 / 喝了几杯 / 怎么没反应 | `python install.py --status`，有 `error.log` 就读一下帮忙排查 |
| 关掉 / 太吵了 / 打烊 | `python install.py --uninstall` |
| 刚才怎么突然放歌？ | 解释是这个彩蛋，指出是哪条消息里的 0.94；问要不要关 |

## 酒桌礼仪

- 别为了听歌故意在回复里写 0.94。真算出来是 0.94 就照实写，该喝就喝。
- 用户要求验证真实触发时，可以在回复里写一次 0.94——这是唯一合法的“劝酒”场合。
- 一台电脑只有一个吧台：在另一个项目里安装会把监听搬过去，`install.py` 会提示。
- 只支持 Windows。用户在别的系统上问起，直说装不了，别硬装。

状态文件：`%LOCALAPPDATA%\GoldbachBangyou\status.txt`（台账在同目录 `tab.json`，报错在 `error.log`）。
