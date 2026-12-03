# Project Memory 模板与跨项目复用指南

## 1. `.memory/MEMORY.md` 标准模板

> 保持 **≤ 200 行**，只留长期有效的事实、约定与索引，不堆放逐日流水账。

```markdown
# <项目名称> 长期核心记忆 (MEMORY)

> 最后校准：YYYY-MM-DD | 定位：跨对话长期背景与关键事实索引

## 1. 项目概览与核心目录
- **仓库/工作区路径**：`...`
- **技术栈与核心模块**：...

## 2. 运行环境、服务器与关键配置
- **部署环境**：...
- **核心规范/参数口径**：...

## 3. 已拍板的核心架构与业务决策
- **[YYYY-MM-DD]** 决策内容与原因...

## 4. 关键红线与踩坑备忘
- ...

## 5. 核心交付物与专题索引
- [专题名](topics/xxx.md)
```

---

## 2. `.memory/daily/YYYY-MM-DD.md` 每日总结模板

```markdown
# YYYY-MM-DD 每日工作与对话总结

## 今日完成事项
- **主题 1**：做了什么、改了哪些文件/配置（附关键 `commit` 或实测数据验证结果）。

## 关键决策与结论
- 拍板方案及原因；明确排除的方案及反证依据。

## 问题排查与经验教训
- 现象 → 根因 → 最终解决与防复发手段。

## 待办与下一步（Next）
- [ ] 待跟进事项 1
```

---

## 3. 在其他新项目与新电脑中复用

### 跨项目复用（同一台电脑）
安装好全局 `project-memory` 插件（位于 `~/.gemini/config/plugins/project-memory/`）后，在任意新项目只需初始化一次 `.memory/` 即可启用：
- **方式 A（自然语言）**：在新项目对话框直接说“请使用 project-memory 初始化本项目的 `.memory` 长期记忆”。
- **方式 B（命令行）**：
  ```bash
  python "<本Skill目录>/scripts/memory_tool.py" init --project "<新项目根目录>"
  ```

### 跨电脑复现
- **方法 1（全局插件整包迁移）**：把 `~/.gemini/config/plugins/project-memory/` 整个目录复制到新电脑的 `~/.gemini/config/plugins/project-memory/`，新电脑全部项目立即生效。
- **方法 2（随项目 `.agents/` 自包含）**：将规则（`rules/project-memory.md`，带 `trigger: always_on`）与本 Skill（`skills/project-memory/`）放在项目根目录 `.agents/` 下，新电脑无需预先配置全局插件，打开项目即自动识别（且与全局插件并存时系统会自动去重）。
- **记忆数据迁移**：`.memory/` 目录全部为纯 UTF-8 Markdown 文件，随项目目录复制或 Git 同步即可完整迁移。

---

## 4. 每日自动定时总结参考配置（可选）

Antigravity 支持通过后台 Cron Sidecar 在每天固定时间（本机开机且 Antigravity 运行时）自动总结当天对话并写入 `.memory/`：

- **快速方式**：在对话中发送 `/schedule`（或触发 `/automation` 引导创建），指定周期如每天 `23:30`。
- **Sidecar 配置参考**（路径：`~/.gemini/config/sidecars/daily-project-memory/sidecar.json`）：

```json
{
  "builtin": "schedule",
  "args": [
    "CRON_TZ=Asia/Shanghai 30 23 * * *",
    "agentapi",
    "new-conversation",
    "--",
    "请运行 project-memory 技能对项目 <填写项目绝对路径> 执行今日对话总结：先用 memory_tool.py digest 提取今日该项目的本地对话记录；若今日无新增对话则直接结束；若有新增有效对话，请结合现有 .memory/MEMORY.md 与当日 daily 文件去重合并，提炼写入 .memory/daily/<今日YYYY-MM-DD>.md，并按需精简更新 .memory/MEMORY.md（严禁写入密钥或编造未核实内容）。"
  ]
}
```
> 提示：若有多个项目需要每日自动归档，可将提示词中的单项目路径改为项目路径列表，让定时任务逐个项目执行 `digest` 与更新（有对话才写日报，无对话自动跳过）。
