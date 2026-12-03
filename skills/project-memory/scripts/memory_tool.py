#!/usr/bin/env python3
"""
Portable Project Memory CLI (.memory/) for Antigravity workspaces.

Pure Python 3.10+ standard-library helper supporting:
  - init   : Idempotently scaffold <project>/.memory/{README.md,MEMORY.md,daily/,topics/}
  - status : Report MEMORY.md line count and recent daily/topic notes
  - digest : Stream local Antigravity transcript.jsonl logs for a project/date range
  - search : Case-insensitive keyword search across <project>/.memory/**/*.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterable


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


DEFAULT_README = """# `.memory/` 项目记忆库说明

本目录用于跨对话、跨时间窗口持久保存本项目的关键知识与每日对话总结，全部为纯 Markdown 文件，可随项目目录整体迁移。

- `MEMORY.md`：长期核心记忆索引（保持精炼，建议 ≤ 200 行）。
- `daily/YYYY-MM-DD.md`：按本地自然日归档的工作与对话精华总结。
- `topics/*.md`：可选专题文档，用于存放细节较多的专项档案。

> 安全约定：严禁在本目录任何文件中记录明文密码、API Secret、Passphrase、私钥或 Token。
"""


def make_default_memory(project_name: str, today_str: str) -> str:
    return f"""# {project_name} 长期核心记忆 (MEMORY)

> 最后校准：{today_str} | 定位：跨对话长期背景与关键事实索引

## 1. 项目概览与核心目录
- **项目目录**：`{project_name}`
- **核心模块**：（待补充）

## 2. 运行环境与关键配置
- （待补充）

## 3. 已拍板的核心架构与业务决策
- **[{today_str}]** 启用项目级 `.memory/` 跨对话记忆体系。

## 4. 关键红线与踩坑备忘
- 严禁记录明文密钥、密码或未经验证的猜测性结论。

## 5. 每日总结与专题索引
- 每日归档见 `daily/YYYY-MM-DD.md`
"""


def resolve_project_root(raw: str | None) -> Path:
    base = Path(raw) if raw else Path.cwd()
    return base.resolve()


def default_brain_dir(raw: str | None) -> Path:
    if raw:
        return Path(raw).expanduser().resolve()
    env_dir = os.environ.get("ANTIGRAVITY_BRAIN_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path.home() / ".gemini" / "antigravity" / "brain"


def parse_iso_to_local(ts_str: str) -> dt.datetime | None:
    if not ts_str:
        return None
    s = ts_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone()


def cmd_init(args: argparse.Namespace) -> int:
    proj = resolve_project_root(args.project)
    mem_dir = proj / ".memory"
    daily_dir = mem_dir / "daily"
    topics_dir = mem_dir / "topics"

    daily_dir.mkdir(parents=True, exist_ok=True)
    topics_dir.mkdir(parents=True, exist_ok=True)

    today_str = dt.datetime.now().astimezone().strftime("%Y-%m-%d")
    created: list[str] = []
    skipped: list[str] = []

    readme_path = mem_dir / "README.md"
    if not readme_path.exists():
        readme_path.write_text(DEFAULT_README, encoding="utf-8")
        created.append(str(readme_path))
    else:
        skipped.append(str(readme_path))

    memory_path = mem_dir / "MEMORY.md"
    if not memory_path.exists():
        memory_path.write_text(make_default_memory(proj.name, today_str), encoding="utf-8")
        created.append(str(memory_path))
    else:
        skipped.append(str(memory_path))

    gitkeep_path = topics_dir / ".gitkeep"
    if not any(topics_dir.iterdir()):
        gitkeep_path.write_text("", encoding="utf-8")
        created.append(str(gitkeep_path))

    print(f"PROJECT: {proj}")
    print(f"MEMORY_DIR: {mem_dir}")
    print(f"CREATED ({len(created)}): {created}")
    if skipped:
        print(f"KEPT_EXISTING ({len(skipped)}): {skipped}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    proj = resolve_project_root(args.project)
    mem_dir = proj / ".memory"
    if not mem_dir.exists():
        print(f"UNINITIALIZED: {mem_dir} does not exist.")
        return 1

    memory_path = mem_dir / "MEMORY.md"
    if memory_path.exists():
        lines = memory_path.read_text(encoding="utf-8", errors="replace").splitlines()
        mtime = dt.datetime.fromtimestamp(memory_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        warn = " [WARN: >200 lines, consider pruning]" if len(lines) > 200 else ""
        print(f"MEMORY.md: {len(lines)} lines, updated {mtime}{warn}")
    else:
        print("MEMORY.md: MISSING")

    daily_dir = mem_dir / "daily"
    daily_files = sorted(daily_dir.glob("*.md"), reverse=True) if daily_dir.exists() else []
    print(f"DAILY_NOTES ({len(daily_files)} total, showing latest {min(10, len(daily_files))}):")
    for f in daily_files[:10]:
        line_cnt = len(f.read_text(encoding="utf-8", errors="replace").splitlines())
        print(f"  - daily/{f.name} ({line_cnt} lines)")

    topics_dir = mem_dir / "topics"
    topic_files = sorted(p for p in topics_dir.glob("*.md")) if topics_dir.exists() else []
    print(f"TOPIC_NOTES ({len(topic_files)} total):")
    for f in topic_files:
        line_cnt = len(f.read_text(encoding="utf-8", errors="replace").splitlines())
        print(f"  - topics/{f.name} ({line_cnt} lines)")
    return 0


def fetch_project_conv_ids_via_api() -> list[str]:
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    project_id = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    if not (ls_addr and csrf and project_id):
        return []

    url = f"http://{ls_addr}/product.v1.ConversationService/ListConversations"
    payload = json.dumps({
        "projectId": project_id,
        "pageSize": 50,
        "includeArchived": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return []

    ids: list[str] = []
    for conv in data.get("conversations", []):
        cid = conv.get("id") or conv.get("conversationId")
        if cid:
            ids.append(str(cid))
    return ids


def transcript_mentions_project(transcript_path: Path, project_root: Path) -> bool:
    """Fallback filter when ConversationService API is unavailable."""
    posix_norm = project_root.as_posix().lower()
    # Also handle URL-encoded colon on Windows like file:///e%3A/_workspace/...
    encoded_norm = posix_norm.replace(":", "%3a")
    # Inspect up to first 60 lines and last 60 lines quickly
    try:
        with transcript_path.open("r", encoding="utf-8", errors="replace") as f:
            head: list[str] = []
            for idx, line in enumerate(f):
                norm_line = line.replace("\\\\", "/").replace("\\", "/").lower()
                if posix_norm in norm_line or encoded_norm in norm_line:
                    return True
                if idx >= 80:
                    break
                head.append(norm_line)
        # If very small or missed in head, do a streaming scan of remaining lines
        with transcript_path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                norm_line = line.replace("\\\\", "/").replace("\\", "/").lower()
                if posix_norm in norm_line or encoded_norm in norm_line:
                    return True
    except OSError:
        return False
    return False


def discover_transcripts(
    brain_dir: Path,
    project_root: Path,
    explicit_conv_id: str | None,
    min_mtime: float,
) -> list[tuple[str, Path]]:
    results: list[tuple[str, Path]] = []
    seen: set[str] = set()

    def add_if_exists(cid: str):
        if not cid or cid in seen:
            return
        tpath = brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl"
        if tpath.is_file():
            seen.add(cid)
            results.append((cid, tpath))

    if explicit_conv_id:
        add_if_exists(explicit_conv_id.strip())
        return results

    cur_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    if cur_cid:
        add_if_exists(cur_cid)

    for cid in fetch_project_conv_ids_via_api():
        add_if_exists(cid)

    # Fallback scan of recent brain folders mentioning this project's path
    if brain_dir.is_dir():
        candidates: list[tuple[float, str, Path]] = []
        for entry in brain_dir.iterdir():
            if not entry.is_dir() or entry.name in seen:
                continue
            tpath = entry / ".system_generated" / "logs" / "transcript.jsonl"
            if not tpath.is_file():
                continue
            try:
                mtime = tpath.stat().st_mtime
            except OSError:
                continue
            if mtime < min_mtime:
                continue
            candidates.append((mtime, entry.name, tpath))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for _mtime, cid, tpath in candidates[:40]:
            if transcript_mentions_project(tpath, project_root):
                seen.add(cid)
                results.append((cid, tpath))

    return results


USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
STRIP_TAGS_RE = re.compile(
    r"<(?:CONTEXT_SUMMARY|ADDITIONAL_METADATA|SYSTEM_MESSAGE)>.*?</(?:CONTEXT_SUMMARY|ADDITIONAL_METADATA|SYSTEM_MESSAGE)>",
    re.DOTALL,
)


def clean_user_text(raw: str) -> str:
    m = USER_REQ_RE.search(raw)
    if m:
        text = m.group(1)
    else:
        text = STRIP_TAGS_RE.sub("", raw)
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def shorten(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n... [已截断，完整内容见原始 transcript]"


def extract_records(
    tpath: Path,
    start_date: dt.date,
    end_date: dt.date,
) -> list[dict]:
    records: list[dict] = []
    with tpath.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            rtype = obj.get("type")
            if rtype not in ("USER_INPUT", "PLANNER_RESPONSE"):
                continue
            if rtype == "PLANNER_RESPONSE":
                if obj.get("tool_calls"):
                    continue
                content = (obj.get("content") or "").strip()
                if not content:
                    continue
            else:
                if obj.get("source") not in (None, "USER_EXPLICIT"):
                    continue
                content = clean_user_text(obj.get("content") or "")
                if not content:
                    continue

            local_dt = parse_iso_to_local(obj.get("created_at") or "")
            if local_dt is None:
                continue
            d = local_dt.date()
            if d < start_date or d > end_date:
                continue
            records.append({
                "dt": local_dt,
                "date": d.isoformat(),
                "time": local_dt.strftime("%H:%M:%S"),
                "role": "User" if rtype == "USER_INPUT" else "Assistant",
                "text": content,
            })
    return records


def cmd_digest(args: argparse.Namespace) -> int:
    proj = resolve_project_root(args.project)
    brain_dir = default_brain_dir(args.brain_dir)
    now_local = dt.datetime.now().astimezone()
    if args.date:
        end_date = dt.date.fromisoformat(args.date)
    else:
        end_date = now_local.date()
    days = max(1, int(args.days))
    start_date = end_date - dt.timedelta(days=days - 1)

    # Allow 24h slack before start_date midnight in UTC vs local mtime filtering
    min_mtime = dt.datetime.combine(start_date - dt.timedelta(days=1), dt.time.min).timestamp()
    convs = discover_transcripts(brain_dir, proj, args.conv_id, min_mtime)

    print(f"# 会话摘录 ({start_date.isoformat()} ~ {end_date.isoformat()})")
    print(f"- 项目目录: `{proj}`")
    print(f"- 扫描本地会话数: {len(convs)}")
    print()

    if not convs:
        print("（未在指定日期范围与项目路径下匹配到本地会话日志。）")
        return 0

    total_chars = 0
    max_chars = max(1000, int(args.max_chars))
    matched_convs = 0
    truncated_notice = False

    for cid, tpath in convs:
        recs = extract_records(tpath, start_date, end_date)
        if not recs:
            continue
        matched_convs += 1
        header = f"## 会话 `{cid[:8]}` ({cid}) — 共 {len(recs)} 条核心问答"
        print(header)
        total_chars += len(header) + 1
        for rec in recs:
            lim = 600 if rec["role"] == "User" else 900
            snippet = shorten(rec["text"], lim)
            block = f"\n### [{rec['date']} {rec['time']}] {rec['role']}\n{snippet}\n"
            if total_chars + len(block) > max_chars:
                truncated_notice = True
                break
            print(block, end="")
            total_chars += len(block)
        print()
        if truncated_notice:
            break

    if matched_convs == 0:
        print("（指定日期区间内无用户/助手有效对话记录。）")
    elif truncated_notice:
        print(f"\n> 提示：输出已达到 `--max-chars={max_chars}` 上限，如需查看更多请调大参数或分单日/单会话提取。")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    proj = resolve_project_root(args.project)
    mem_dir = proj / ".memory"
    if not mem_dir.exists():
        print(f"UNINITIALIZED: {mem_dir} does not exist.")
        return 1

    query = args.query.strip()
    if not query:
        print("Empty query.", file=sys.stderr)
        return 2
    q_lower = query.lower()

    files = sorted(mem_dir.rglob("*.md"))
    hits = 0
    for f in files:
        rel = f.relative_to(proj).as_posix()
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for idx, line in enumerate(lines, 1):
            if q_lower in line.lower():
                print(f"{rel}:{idx}: {line.strip()}")
                hits += 1
                if hits >= args.max_hits:
                    print(f"... reached --max-hits={args.max_hits}")
                    return 0
    if hits == 0:
        print(f"No matches for '{query}' in {mem_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Portable project .memory/ CLI for Antigravity")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize .memory/ in target project")
    p_init.add_argument("--project", default=None, help="Project root path (default: CWD)")
    p_init.set_defaults(func=cmd_init)

    p_st = sub.add_parser("status", help="Show .memory/ status and file counts")
    p_st.add_argument("--project", default=None, help="Project root path (default: CWD)")
    p_st.set_defaults(func=cmd_status)

    p_dig = sub.add_parser("digest", help="Extract clean Q&A digest from local transcript.jsonl")
    p_dig.add_argument("--project", default=None, help="Project root path (default: CWD)")
    p_dig.add_argument("--date", default=None, help="End local date YYYY-MM-DD (default: today)")
    p_dig.add_argument("--days", type=int, default=1, help="Number of local days ending at --date")
    p_dig.add_argument("--conv-id", default=None, help="Explicit conversation ID")
    p_dig.add_argument("--brain-dir", default=None, help="Override Antigravity brain directory")
    p_dig.add_argument("--max-chars", type=int, default=16000, help="Output char cap")
    p_dig.set_defaults(func=cmd_digest)

    p_src = sub.add_parser("search", help="Keyword search across .memory/**/*.md")
    p_src.add_argument("--project", default=None, help="Project root path (default: CWD)")
    p_src.add_argument("--query", required=True, help="Case-insensitive keyword")
    p_src.add_argument("--max-hits", type=int, default=30, help="Maximum matching lines")
    p_src.set_defaults(func=cmd_search)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
