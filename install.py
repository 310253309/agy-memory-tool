#!/usr/bin/env python3
"""
Cross-platform installer for agy-memory-tool (Antigravity Project Memory).

Modes:
  --global [--config-dir PATH]            Install as an Antigravity global plugin
  --project DIR [--init-memory]           Install self-contained .agents/ into a project
  --uninstall-global [--config-dir PATH]  Remove the global plugin installation
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


REPO_ROOT = Path(__file__).resolve().parent
PLUGIN_DIR_NAME = "project-memory"
IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.py[cod]", ".pytest_cache", ".DS_Store", "Thumbs.db")


def default_config_dir(raw: str | None) -> Path:
    if raw:
        return Path(raw).expanduser().resolve()
    return Path.home() / ".gemini" / "config"


def copy_skill_tree(dst_skill_dir: Path) -> None:
    src_skill_dir = REPO_ROOT / "skills" / "project-memory"
    if not src_skill_dir.is_dir():
        raise FileNotFoundError(f"Missing source skill directory: {src_skill_dir}")
    if dst_skill_dir.exists():
        shutil.rmtree(dst_skill_dir)
    dst_skill_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_skill_dir, dst_skill_dir, ignore=IGNORE_PATTERNS)


def install_global(config_dir: Path) -> int:
    target = config_dir / "plugins" / PLUGIN_DIR_NAME
    (target / "rules").mkdir(parents=True, exist_ok=True)

    for rel in ("plugin.json", "README.md"):
        shutil.copy2(REPO_ROOT / rel, target / rel)
    shutil.copy2(REPO_ROOT / "rules" / "AGENTS.md", target / "rules" / "AGENTS.md")
    copy_skill_tree(target / "skills" / "project-memory")

    print(f"INSTALLED GLOBAL PLUGIN: {target}")
    return 0


def uninstall_global(config_dir: Path) -> int:
    target = config_dir / "plugins" / PLUGIN_DIR_NAME
    if target.exists():
        shutil.rmtree(target)
        print(f"REMOVED GLOBAL PLUGIN: {target}")
    else:
        print(f"NOT INSTALLED (nothing to remove): {target}")
    return 0


def install_project(project_dir: Path, init_memory: bool) -> int:
    project_root = project_dir.expanduser().resolve()
    if not project_root.exists():
        raise FileNotFoundError(f"Project directory does not exist: {project_root}")

    agents_dir = project_root / ".agents"
    rules_dir = agents_dir / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)

    rule_body = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    rule_content = "---\ntrigger: always_on\n---\n\n" + rule_body.lstrip()
    rule_target = rules_dir / "project-memory.md"
    rule_target.write_text(rule_content, encoding="utf-8")

    skill_target = agents_dir / "skills" / "project-memory"
    copy_skill_tree(skill_target)
    print(f"INSTALLED PROJECT AGENTS: {agents_dir}")

    if init_memory:
        tool_script = skill_target / "scripts" / "memory_tool.py"
        subprocess.run(
            [sys.executable, "-u", str(tool_script), "init", "--project", str(project_root)],
            check=True,
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Install agy-memory-tool globally or into a project")
    grp = p.add_mutually_exclusive_group(required=True)
    grp.add_argument("--global", dest="do_global", action="store_true", help="Install as Antigravity global plugin")
    grp.add_argument("--project", default=None, help="Install self-contained .agents/ into target project directory")
    grp.add_argument("--uninstall-global", action="store_true", help="Uninstall global Antigravity plugin")

    p.add_argument("--config-dir", default=None, help="Override Antigravity config root (default: ~/.gemini/config)")
    p.add_argument("--init-memory", action="store_true", help="Also initialize <project>/.memory/ when using --project")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.do_global:
        return install_global(default_config_dir(args.config_dir))
    if args.uninstall_global:
        return uninstall_global(default_config_dir(args.config_dir))
    return install_project(Path(args.project), bool(args.init_memory))


if __name__ == "__main__":
    raise SystemExit(main())
