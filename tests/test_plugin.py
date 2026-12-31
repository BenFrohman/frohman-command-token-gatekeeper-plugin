import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("plugin", ROOT / "scripts" / "plugin.py")
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

TOOLS = ["filter_context", "estimate_savings", "usage_report", "get_blob",
         "get_team_policy", "update_team_policy"]
LIVE = "https://frohmancommand.dev/mcp"


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "plugin"
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "unittest.log"))

    def tearDown(self):
        self.tmp.cleanup()

    def errors(self, launch=False):
        return plugin.validate(self.root, launch=launch)

    def edit_server(self, **changes):
        path = self.root / ".mcp.json"
        data = json.loads(path.read_text())
        data["mcpServers"][plugin.NAME].update(changes)
        path.write_text(json.dumps(data))

    def edit_manifest(self, **changes):
        path = self.root / ".grok-plugin" / "plugin.json"
        data = json.loads(path.read_text())
        data.update(changes)
        path.write_text(json.dumps(data))

    def reset_to_placeholder(self):
        server = plugin.load(self.root, ".mcp.json")["mcpServers"][plugin.NAME]
        readme = self.root / "README.md"
        readme.write_text(readme.read_text().replace(
            plugin.status_block(server["url"]), plugin.status_block(plugin.PLACEHOLDER)))
        self.edit_server(url=plugin.PLACEHOLDER, note="Pre-launch placeholder.")

    def test_shipped_plugin_is_valid(self):
        self.assertEqual(plugin.validate(ROOT), [])

    def test_manifest_metadata(self):
        for changes in ({"name": "Other_Name"}, {"license": "Apache-2.0"},
                        {"version": "latest"}, {"description": ""},
                        {"homepage": "https://github.com/"},
                        {"skills": ["../outside"]}, {"hooks": "./hooks/hooks.json"}):
            with self.subTest(changes=changes):
                path = self.root / ".grok-plugin" / "plugin.json"
                original = path.read_text()
                self.edit_manifest(**changes)
                self.assertTrue(self.errors())
                path.write_text(original)

    def test_single_http_server(self):
        self.edit_server(type="stdio", command="node")
        self.assertTrue(self.errors())

    def test_extra_server_is_rejected(self):
        path = self.root / ".mcp.json"
        data = json.loads(path.read_text())
        data["mcpServers"]["other"] = {"type": "http", "url": LIVE}
        path.write_text(json.dumps(data))
        self.assertTrue(self.errors())

    def test_only_named_environment_variable_is_used(self):
        for value in ("Bearer $" + "{OTHER_KEY}", "Bearer ", "literal-value"):
            with self.subTest(value=value):
                self.edit_server(headers={"Authorization": value})
                self.assertTrue(self.errors())

    def test_unsupported_secret_setup_field_is_rejected(self):
        self.edit_server(setup={"fields": [{"id": "TGC_API_KEY", "type": "secret"}]})
        self.assertTrue(self.errors())

    def test_unsafe_urls_are_rejected(self):
        bad = [
            "http://frohmancommand.dev/mcp",
            "https://frohmancommand.dev/other",
            "https://user@" + "frohmancommand.dev/mcp",
            "https://frohmancommand.dev/mcp?key=abc",
            "https://frohmancommand.dev/mcp#frag",
            "https://localhost/mcp",
            "https://127.0.0.1/mcp",
            "https://service.internal/mcp",
            "https://other.example/mcp",
            "https://frohmancommand.dev:bad/mcp",
            "https://frohman command.dev/mcp",
            None,
        ]
        for url in bad:
            with self.subTest(url=url):
                self.edit_server(url=url)
                self.assertTrue(self.errors())

    def test_placeholder_blocks_launch(self):
        self.reset_to_placeholder()
        self.assertEqual(self.errors(), [])
        self.assertIn("replace the placeholder endpoint before launch", self.errors(launch=True))

    def test_placeholder_must_be_marked(self):
        self.reset_to_placeholder()
        self.edit_server(note="")
        self.assertTrue(self.errors())

    def test_set_url_defaults_to_dry_run(self):
        before = [(self.root / f).read_bytes() for f in ("README.md", ".mcp.json")]
        plugin.set_url(self.root, LIVE)
        after = [(self.root / f).read_bytes() for f in ("README.md", ".mcp.json")]
        self.assertEqual(before, after)

    def test_set_url_updates_config_and_readme(self):
        plugin.set_url(self.root, LIVE, apply=True)
        self.assertEqual(self.errors(launch=True), [])
        second = "https://app.frohmancommand.dev/mcp"
        plugin.set_url(self.root, second, apply=True)
        self.assertEqual(self.errors(launch=True), [])
        self.assertNotIn(LIVE, (self.root / "README.md").read_text())

    def test_readme_mismatch_is_rejected(self):
        self.reset_to_placeholder()
        path = self.root / "README.md"
        path.write_text(path.read_text().replace("Not launched yet.", "Available now."))
        self.assertTrue(self.errors())

    def test_malformed_json_is_reported(self):
        (self.root / ".mcp.json").write_text("{")
        self.assertTrue(self.errors())

    def test_missing_file_is_reported(self):
        (self.root / ".grok-plugin" / "plugin.json").unlink()
        self.assertTrue(self.errors())

    def test_unexpected_file_is_rejected(self):
        (self.root / "server.mjs").write_text("")
        self.assertTrue(self.errors())

    def test_symlink_is_rejected(self):
        (self.root / "link").symlink_to(self.root / "README.md")
        self.assertTrue(self.errors())

    def test_secret_in_docs_is_rejected(self):
        path = self.root / "examples" / "dry_run.sh"
        with path.open("a") as f:
            f.write("\n# " + "tgc_" + "live_" + "A1" * 12 + "\n")
        self.assertTrue(any("possible secret" in e for e in self.errors()))

    def test_invalid_skill_is_rejected(self):
        (self.root / "skills" / plugin.NAME / "SKILL.md").write_text("# no frontmatter\n")
        self.assertTrue(self.errors())

    def test_docs_and_examples_cover_tools(self):
        skill = (ROOT / "skills" / plugin.NAME / "SKILL.md").read_text()
        readme = (ROOT / "README.md").read_text()
        examples = json.loads((ROOT / "examples" / "tool_calls.json").read_text())
        self.assertEqual(sorted(e["name"] for e in examples), sorted(TOOLS))
        for tool in TOOLS:
            self.assertIn(tool, skill)
            self.assertIn(tool, readme)

    def test_benchmark_totals(self):
        pairs = [(9988, 771), (24173, 221), (13791, 233), (18030, 355), (76, 76)]
        before = sum(a for a, _ in pairs)
        after = sum(b for _, b in pairs)
        self.assertEqual((before, after), (66058, 1656))
        self.assertEqual(round(100 * (before - after) / before, 2), 97.49)
        self.assertEqual(sum([3699, 10492, 3390, 7137, 0]), 24718)
        readme = (ROOT / "README.md").read_text()
        for value in ("66,058", "1,656", "97.49%", "24,718"):
            self.assertIn(value, readme)

    def test_cli(self):
        old = plugin.ROOT
        plugin.ROOT = self.root
        try:
            plugin.set_url(self.root, LIVE, apply=True)
            self.reset_to_placeholder()
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(plugin.main(["check"]), 0)
                self.assertEqual(plugin.main(["check", "--launch"]), 1)
                self.assertEqual(plugin.main(["set-url", LIVE, "--publish"]), 0)
                self.assertEqual(plugin.load(self.root, ".mcp.json")["mcpServers"][plugin.NAME]["url"],
                                 plugin.PLACEHOLDER)
                self.assertEqual(plugin.main(["set-url", LIVE, "--publish", "--confirm"]), 0)
                self.assertEqual(plugin.main(["check", "--launch"]), 0)
            self.assertNotIn("Bearer", out.getvalue())
        finally:
            plugin.ROOT = old


if __name__ == "__main__":
    unittest.main()
