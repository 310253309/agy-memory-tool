---
name: project-memory
description: >-
  Manage portable, project-scoped Markdown memory inside <project-root>/.memory/
  (MEMORY.md, daily/YYYY-MM-DD.md, and topics/*.md), and distill Antigravity
  conversation transcripts into daily summaries. Use this skill whenever the user
  mentions ".memory", asks to initialize project memory in a new or existing repo,
  summarize today's conversations ("总结今天对话", "写每日总结", "每日复盘"),
  save or archive important context/decisions ("记住这个", "保存到记忆", "归档对话"),
  update or deduplicate MEMORY.md, search past project memory, or set up daily
  scheduled auto-summarization across projects.
---

# Project Memory（项目级跨对话持久记忆）

在项目根目录的 `.memory/` 下维护一套**不绑定特定工具、可随仓库迁移**的 Markdown 记忆库，使同一对话无限延续（配合 `/compact`）或随时新开对话都能无缝衔接历史进展。

```text
<project-root>/.memory/
├── README.md              # 目录用途与人工编辑说明
├── MEMORY.md              # 长期精炼记忆索引（建议 ≤ 200 行，去重合并）
├── daily/
│   └── YYYY-MM-DD.md      # 按本地自然日归档的对话工作总结
└── topics/                # 可选：专题详述（架构/部署/排障档案）
```

配套规则负责自动发现并提示加载；本 Skill 提供标准化的初始化、日志摘录、提炼更新、检索与定时总结流程。

---

## 辅助脚本

本 Skill 自带纯 Python 3.10+ 标准库脚本（无需第三方依赖，跨 Windows / macOS / Linux）：
- 相对本 `SKILL.md` 路径：[./scripts/memory_tool.py](./scripts/memory_tool.py)
- 常见所在位置：
  - 项目内：`<project-root>/.agents/skills/project-memory/scripts/memory_tool.py`
  - 全局插件：`~/.gemini/config/plugins/project-memory/skills/project-memory/scripts/memory_tool.py`

> 执行前请用**当前实际加载的本 Skill 所在目录**拼出 `scripts/memory_tool.py` 的绝对路径（即替换下面示例中的 `<SCRIPT_PATH>`）。

常用子命令：
- `init --project "<dir>"`：幂等创建 `.memory/` 目录与初始模板（不覆盖已有文件）。
- `status --project "<dir>"`：查看 `MEMORY.md` 行数、最近 `daily/*.md` 与 `topics/*.md`。
- `digest --project "<dir>" [--date YYYY-MM-DD] [--days 1] [--conv-id <id>] [--max-chars 16000]`：从本地 Antigravity 会话日志提取目标日期的纯净问答摘录，供提炼总结。
- `search --project "<dir>" --query "<keyword>"`：在 `.memory/**/*.md` 中检索历史记忆。

---

## 四大核心工作流

### 1. 新项目初始化（跨项目复用）
当用户在新项目说“初始化项目记忆 / 启用 `.memory`”时：
1. 运行 `python "<SCRIPT_PATH>" init --project "<project-root>"`。
2. 快速扫描项目目录结构（如 README、核心配置、近期 git log，若存在），用真实观察到的信息填充 `.memory/MEMORY.md` 的基础项目档案，不要编造未读取的内容。

### 2. 每日对话总结与长期记忆沉淀
当用户要求“总结今天对话”、“归档刚才的讨论”或定时任务触发时：
1. 运行 `digest` 提取目标日期（默认为当天本地日期）属于当前项目的对话摘录：
   ```bash
   python "<SCRIPT_PATH>" digest --project "<project-root>" --date YYYY-MM-DD
   ```
   若当前对话已完整涵盖全天内容，也可结合刚刚验证的文件/命令结果一并提炼。
2. **先读再合**：若目标 `daily/YYYY-MM-DD.md` 已存在，先用 `read_file` 读取原内容，合并去重后更新，不要粗暴覆盖早期已记录的有效事项。
3. **语义提炼（严禁流水账）**：按 [references/templates.md](./references/templates.md) 的格式写入 `.memory/daily/YYYY-MM-DD.md`，必须归纳为：
   - 核心进展与产出（含关键文件相对路径、`commit`、实测结果/数值）
   - 拍板的决策与原因
   - 踩坑与经验教训
   - 遗留待办与下一步
   **不要直接把 `digest` 输出的原始对话逐句贴进去。**
4. **反哺长期记忆 `MEMORY.md`**：评估今天是否有“长期有效且会跨周复用”的新结论（架构变动、服务器变更、持久配置、运维红线），若有则同步更新 `.memory/MEMORY.md`；已过时的旧状态及时替换或删减，保持 `MEMORY.md` 在 **200 行以内**（细枝末节拆入 `topics/*.md` 并在 `MEMORY.md` 放链接）。

### 3. 新对话恢复上下文 & 历史检索
- 在拥有 `.memory/` 的项目中开启新对话，或刚刚执行过 `/compact` 压缩时：
  1. 先读取 `.memory/MEMORY.md` 和最近 1～2 天的 `.memory/daily/*.md`。
  2. 当用户追问更早历史时，使用 `search --project "<project-root>" --query "<关键词>"` 定位具体 `daily/*.md` 或 `topics/*.md` 再精准读取，不要一次把所有旧日报全塞进上下文。

### 4. 配置每日自动总结（可选定时任务）
若用户希望像 Hermes 一样“每天晚上自动总结当天对话并写入 `.memory/`”：
- 阅读 [references/templates.md](./references/templates.md) 中的定时自动化章节，引导用户通过 `/schedule` 或创建后台 Cron Sidecar 实现；若本机与项目路径在不同系统运行，提醒调整 CRON 时区与项目路径。

---

## 写入红线与验证要求

1. **安全脱敏**：严禁把明文密码、API Secret/Key/Passphrase、私钥、Bearer Token 等凭证写入 `.memory/`（必须保留时仅写脱敏占位或环境变量名）。
2. **事实核验**：只写入在文件或命令输出中亲眼确认过的路径、数字、命令结果和参数。
3. **Git 提交隔离**：是否将 `.memory/` 纳入 Git 由用户决定（共享团队记忆 vs 个人私有加入 `.gitignore`）。未获用户明确指令前，不要主动修改 `.gitignore` 或把 `.memory/` 提交进业务代码 commit。
4. **落盘验证**：每次生成或大规模整理 `.memory/` 后，运行一次 `status --project "<project-root>"` 确认目录健康与文件行数合理。
