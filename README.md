# agy-memory-tool

可迁移、零第三方依赖的 **Antigravity 项目级持久记忆工具与插件**（`.memory/` + `project-memory` Skill + 自动加载规则）。

它让项目内的长期上下文与每日工作总结以纯 Markdown 沉淀在项目根目录的 `.memory/` 下：
- **同一长对话不怕上下文压缩（`/compact`）**：重要结论与进度已固化在 Markdown 中；
- **随时新开对话零失忆**：自动读取 `MEMORY.md` 与最近 1–2 天 `daily/*.md` 无缝续接；
- **换电脑 / 迁移项目零绑定**：`MEMORY.md` + `daily/` + `.agents/` 全部为纯文本 + Python 标准库脚本。

---

## 目录规范（在目标项目内）

```text
<project-root>/.memory/
├── README.md              # 目录约定说明
├── MEMORY.md              # 长期精炼核心记忆索引（建议 ≤ 200 行）
├── daily/
│   └── YYYY-MM-DD.md      # 按本地自然日归档的工作与对话总结
└── topics/                # 可选：较长的架构/排障专题档案
```

---

## 快速安装与跨电脑复现

> 仅依赖 **Python 3.10+ 标准库**，无需 `pip install` 任何第三方包，支持 Windows / macOS / Linux。

### 方式 1：直接作为 Antigravity 全局插件克隆安装（推荐，全机所有项目生效）

本仓库根目录本身即是一个合规的 Antigravity Plugin（含 `plugin.json`、`rules/AGENTS.md`、`skills/`），可直接克隆到全局插件目录：

```bash
# macOS / Linux
git clone https://github.com/310253309/agy-memory-tool.git ~/.gemini/config/plugins/project-memory

# Windows (PowerShell)
git clone https://github.com/310253309/agy-memory-tool.git "$env:USERPROFILE\.gemini\config\plugins\project-memory"
```

也可以先克隆到任意代码目录，再用安装脚本复制到全局插件目录：

```bash
python install.py --global
```

### 方式 2：给单个项目安装自包含 `.agents/`（随项目迁移，换电脑零配置）

如果希望某个项目不依赖新电脑是否装过全局插件，执行以下命令把规则、Skill 装入 `<项目路径>/.agents/`（加 `--init-memory` 可顺便初始化 `.memory/`）：

```bash
python install.py --project /path/to/your-project --init-memory
```

> 全局插件与项目内 `.agents/` 规则可安全共存，Antigravity 会按路径自动去重，且无 `.memory/` 目录的仓库保持零侵入、不会擅自创建文件。

### 卸载全局插件

```bash
python install.py --uninstall-global
```

---

## 日常使用方式

### 1. 对话内自然语言触发
- **初始化新项目**：`请用 project-memory 初始化本项目的 .memory 长期记忆`
- **随时保存重点**：`记住这个结论，更新到 .memory`
- **每日对话总结**：`总结今天对话并写入 .memory`
- **检索历史背景**：`查一下 .memory 里关于 XXX 的历史决策`

### 2. CLI 工具手动调用（`memory_tool.py`）

```bash
# 初始化 <project>/.memory/ 骨架（幂等，不覆盖已有文件）
python skills/project-memory/scripts/memory_tool.py init --project /path/to/project

# 查看 MEMORY.md 行数及最近日报状态
python skills/project-memory/scripts/memory_tool.py status --project /path/to/project

# 从本地 Antigravity 日志 (~/.gemini/antigravity/brain/*/transcript.jsonl) 提取指定日期问答摘录
python skills/project-memory/scripts/memory_tool.py digest --project /path/to/project --date 2026-12-03 --days 1

# 关键词检索 .memory/**/*.md
python skills/project-memory/scripts/memory_tool.py search --project /path/to/project --query "deploy"
```

---

## 每日自动总结（可选定时任务）

如果你希望像 Hermes 一样每晚固定时间自动总结当天对话并落盘到 `.memory/`：
- 可在 Antigravity 中发送 `/schedule`，或参考 [skills/project-memory/references/templates.md](skills/project-memory/references/templates.md) 第 4 节创建 `sidecar.json`（基于 `CRON_TZ` 定时调用 `digest` 并提炼更新日报）。

---

## 安全与仓库规范

- **严禁记录密钥**：工具与规则均约束不得向 `.memory/` 写入明文密码、API Secret、Passphrase、私钥或 Token。
- **Git 提交控制**：是否将各业务项目的 `.memory/` 与 `.agents/` 纳入 Git 由你自主决定；默认规则禁止 AI 在常规业务代码提交时顺手 `git add .memory/`。

---

## 开发与单元测试

```bash
python -m unittest discover -s tests -v
```
