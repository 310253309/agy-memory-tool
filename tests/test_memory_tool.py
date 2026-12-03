import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
MEMORY_TOOL_PATH = REPO_ROOT / "skills" / "project-memory" / "scripts" / "memory_tool.py"
INSTALL_PATH = REPO_ROOT / "install.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


memory_tool = load_module("memory_tool", MEMORY_TOOL_PATH)
installer = load_module("installer", INSTALL_PATH)


def run_cli(mod, argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mod.main(argv)
    return rc, buf.getvalue()


class TestMemoryToolAndInstaller(unittest.TestCase):
    def test_init_idempotent_status_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "demo-proj"
            proj.mkdir()

            # Before init -> status exits 1
            rc, out = run_cli(memory_tool, ["status", "--project", str(proj)])
            self.assertEqual(rc, 1)
            self.assertIn("UNINITIALIZED", out)

            # Init creates .memory skeleton
            rc, out = run_cli(memory_tool, ["init", "--project", str(proj)])
            self.assertEqual(rc, 0)
            mem_file = proj / ".memory" / "MEMORY.md"
            readme_file = proj / ".memory" / "README.md"
            self.assertTrue(mem_file.is_file())
            self.assertTrue(readme_file.is_file())
            self.assertTrue((proj / ".memory" / "daily").is_dir())
            self.assertTrue((proj / ".memory" / "topics").is_dir())

            # Modify MEMORY.md > 200 lines & ensure second init preserves it
            custom_text = mem_file.read_text(encoding="utf-8") + "\nDEPLOY_TOKEN_REF=env\n" + "\n".join(
                f"- line {i}" for i in range(210)
            )
            mem_file.write_text(custom_text, encoding="utf-8")

            rc, out = run_cli(memory_tool, ["init", "--project", str(proj)])
            self.assertEqual(rc, 0)
            self.assertIn("KEPT_EXISTING", out)
            self.assertIn("DEPLOY_TOKEN_REF=env", mem_file.read_text(encoding="utf-8"))

            # Status warns when MEMORY.md > 200 lines
            rc, out = run_cli(memory_tool, ["status", "--project", str(proj)])
            self.assertEqual(rc, 0)
            self.assertIn("WARN: >200 lines", out)

            # Search finds case-insensitive match
            rc, out = run_cli(memory_tool, ["search", "--project", str(proj), "--query", "deploy_token_ref"])
            self.assertEqual(rc, 0)
            self.assertIn(".memory/MEMORY.md:", out)
            self.assertIn("DEPLOY_TOKEN_REF=env", out)

    def test_digest_filters_project_timezone_and_tool_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj_a = (root / "workspace_alpha").resolve()
            proj_b = (root / "workspace_beta").resolve()
            proj_a.mkdir()
            proj_b.mkdir()
            brain = root / "brain"

            # Fixed UTC timestamp formatted to local date
            now_utc = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
            ts_str = now_utc.isoformat().replace("+00:00", "Z")
            local_date_str = now_utc.astimezone().date().isoformat()

            # Conversation 1 belongs to proj_a
            conv_a = "11111111-1111-1111-1111-111111111111"
            log_a = brain / conv_a / ".system_generated" / "logs" / "transcript.jsonl"
            log_a.parent.mkdir(parents=True)
            entries_a = [
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": ts_str,
                    "content": (
                        "<CONTEXT_SUMMARY>old noise</CONTEXT_SUMMARY>"
                        f"<USER_REQUEST>\nWorking in {proj_a.as_posix()} please summarize\n</USER_REQUEST>"
                        "<ADDITIONAL_METADATA>meta</ADDITIONAL_METADATA>"
                    ),
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": ts_str,
                    "tool_calls": [{"name": "read_file"}],
                    "content": "intermediate tool step should be skipped",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": ts_str,
                    "content": "Alpha project final answer persisted cleanly.",
                },
            ]
            log_a.write_text("\n".join(json.dumps(x) for x in entries_a) + "\n", encoding="utf-8")

            # Conversation 2 belongs to proj_b (must be excluded)
            conv_b = "22222222-2222-2222-2222-222222222222"
            log_b = brain / conv_b / ".system_generated" / "logs" / "transcript.jsonl"
            log_b.parent.mkdir(parents=True)
            entries_b = [
                {
                    "type": "USER_INPUT",
                    "source": "USER_EXPLICIT",
                    "created_at": ts_str,
                    "content": f"<USER_REQUEST>Unrelated work in {proj_b.as_posix()}</USER_REQUEST>",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": ts_str,
                    "content": "Beta secret answer should NOT appear.",
                },
            ]
            log_b.write_text("\n".join(json.dumps(x) for x in entries_b) + "\n", encoding="utf-8")

            # Ensure env vars don't inject unrelated live conversation IDs
            old_env = {}
            for k in ("ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_PROJECT_ID"):
                old_env[k] = memory_tool.os.environ.pop(k, None)
            try:
                rc, out = run_cli(
                    memory_tool,
                    ["digest", "--project", str(proj_a), "--brain-dir", str(brain), "--date", local_date_str],
                )
            finally:
                for k, v in old_env.items():
                    if v is not None:
                        memory_tool.os.environ[k] = v

            self.assertEqual(rc, 0)
            self.assertIn("Alpha project final answer persisted cleanly.", out)
            self.assertNotIn("old noise", out)
            self.assertNotIn("intermediate tool step", out)
            self.assertNotIn("Beta secret answer", out)

    def test_installer_global_project_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_dir = root / "gemini_cfg"
            proj_dir = root / "my_repo"
            proj_dir.mkdir()

            # 1. Global install & uninstall
            rc, out = run_cli(installer, ["--global", "--config-dir", str(cfg_dir)])
            self.assertEqual(rc, 0)
            installed_plugin = cfg_dir / "plugins" / "project-memory"
            self.assertTrue((installed_plugin / "plugin.json").is_file())
            self.assertTrue((installed_plugin / "rules" / "AGENTS.md").is_file())
            self.assertTrue((installed_plugin / "skills" / "project-memory" / "SKILL.md").is_file())
            self.assertTrue((installed_plugin / "skills" / "project-memory" / "scripts" / "memory_tool.py").is_file())

            rc, out = run_cli(installer, ["--uninstall-global", "--config-dir", str(cfg_dir)])
            self.assertEqual(rc, 0)
            self.assertFalse(installed_plugin.exists())

            # 2. Project install + --init-memory
            rc, out = run_cli(installer, ["--project", str(proj_dir), "--init-memory"])
            self.assertEqual(rc, 0)
            rule_file = proj_dir / ".agents" / "rules" / "project-memory.md"
            self.assertTrue(rule_file.is_file())
            self.assertTrue(rule_file.read_text(encoding="utf-8").startswith("---\ntrigger: always_on\n---"))
            self.assertTrue((proj_dir / ".agents" / "skills" / "project-memory" / "SKILL.md").is_file())
            self.assertTrue((proj_dir / ".memory" / "MEMORY.md").is_file())

    def test_plugin_manifest_and_no_hardcoded_user_paths(self):
        manifest = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        allowed_keys = {
            "name", "description", "logo", "suggestedPrompts",
            "displayName", "version", "author", "homepage", "repository", "disabled",
        }
        self.assertTrue(set(manifest.keys()).issubset(allowed_keys), f"Unexpected keys: {set(manifest.keys()) - allowed_keys}")
        self.assertEqual(manifest["name"], "project-memory")

        forbidden = "users/" + "administrator"
        for f in REPO_ROOT.rglob("*"):
            if f.is_file() and ".git" not in f.parts and "__pycache__" not in f.parts and f.resolve() != Path(__file__).resolve():
                norm_text = f.read_text(encoding="utf-8", errors="replace").replace("\\", "/").lower()
                self.assertNotIn(forbidden, norm_text, f"Found hardcoded username path in {f}")


if __name__ == "__main__":
    unittest.main()
