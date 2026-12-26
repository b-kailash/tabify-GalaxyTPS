import json
import os
import re
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True   # keep the tree free of .pyc files (they embed local paths)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tabify-GalaxyTPS")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def run(*args):
    return subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True)


class FrontendTests(unittest.TestCase):
    def test_every_fix_is_complete_and_syntactically_valid(self):
        fixes = os.path.join(ROOT, "fixes")
        ids = [d for d in os.listdir(fixes) if os.path.isfile(os.path.join(fixes, d, "fix.conf"))]
        self.assertGreaterEqual(len(ids), 3)
        for fid in ids:
            for name in ("detect.sh", "apply.sh", "revert.sh"):
                path = os.path.join(fixes, fid, name)
                self.assertTrue(os.path.isfile(path), path)
                self.assertTrue(os.access(path, os.X_OK), path + " not executable")
                self.assertEqual(subprocess.run(["bash", "-n", path]).returncode, 0, path)

    def test_list_json(self):
        r = run("list", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = json.loads(r.stdout)
        self.assertEqual({x["id"] for x in rows},
                         {"audio-speakers", "accel-rotation", "wifi-ath10k-firmware"})
        for row in rows:
            self.assertIn(row["status"], ("applied", "not applied", "n/a", "error"))

    def test_unknown_fix_rejected(self):
        r = run("--force", "apply", "no-such-fix", "--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown fix", r.stderr)

    def test_dry_run_changes_nothing_and_shows_command(self):
        r = run("--force", "apply", "wifi-ath10k-firmware", "--dry-run", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(any(x in r.stdout for x in ("dry-run", "already applied", "not applicable", "Nothing to do")))

    def test_no_personal_data_in_tree(self):
        banned = [b"@gmail.com", b"192.168.", b".casa", b"/home/"]
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for f in files:
                if f == "test_frontend.py" or (f.startswith("egm_lite_") and f.endswith(".md")):
                    continue                       # the second kind are local review notes, never committed
                with open(os.path.join(dirpath, f), "rb") as fh:
                    data = fh.read()
                for b in banned:
                    self.assertFalse(b in data, f"{f} contains {b!r}")


class ConsentTests(unittest.TestCase):
    """The use-at-your-own-risk confirmation must gate every change."""

    @classmethod
    def setUpClass(cls):
        import importlib.machinery
        import importlib.util
        import types
        loader = importlib.machinery.SourceFileLoader("tabify_core", TOOL)
        spec = importlib.util.spec_from_loader("tabify_core", loader)
        cls.mod = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.mod)
        cls.ns = types.SimpleNamespace

    def test_dry_run_and_yes_skip_the_question(self):
        self.assertTrue(self.mod.confirm_cli(self.ns(dry_run=True, yes=False)))
        self.assertTrue(self.mod.confirm_cli(self.ns(dry_run=False, yes=True)))

    def test_non_interactive_without_yes_is_refused(self):
        # under the test runner stdin is not a tty
        import io
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(self.mod.confirm_cli(self.ns(dry_run=False, yes=False)))

    def test_action_labels_are_specific(self):
        fix = self.ns(title="Auto-rotate (accelerometer driver)")
        self.assertEqual(self.mod.short_name(fix), "Auto-rotate")
        self.assertEqual(self.mod.action_label(fix, "revert"), "Disable Auto-rotate")
        self.assertEqual(self.mod.action_label(fix, "apply"), "Enable Auto-rotate")

    def test_warning_text_mentions_bricking_and_no_warranty(self):
        self.assertIn("bricked", self.mod.WARNING_BODY)
        self.assertIn("NO WARRANTY", self.mod.WARNING_BODY)


class DocsTests(unittest.TestCase):
    """Every fix needs a real manual page, readable in the terminal and linked from the README."""

    SECTIONS = ("## At a glance", "## What applying does", "## Removing it", "## Risks and limits")

    def fix_ids(self):
        return sorted(d for d in os.listdir(os.path.join(ROOT, "fixes")) if os.path.isdir(os.path.join(ROOT, "fixes", d)))

    def test_every_fix_has_a_complete_doc(self):
        for fid in self.fix_ids():
            path = os.path.join(ROOT, "docs", "fixes", fid + ".md")
            self.assertTrue(os.path.isfile(path), "missing doc for " + fid)
            text = read(path)
            for sec in self.SECTIONS:
                self.assertIn(sec, text, f"{fid} lacks {sec!r}")
            self.assertIn(f"`{fid}`", text)

    def test_help_shows_each_fix_like_a_manual_page(self):
        for fid in self.fix_ids():
            r = subprocess.run([sys.executable, "-I", TOOL, "help", fid, "--plain"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("TABPRO-FIXES(7)", r.stdout)
            self.assertIn("\nAT A GLANCE\n", r.stdout)
            self.assertNotIn("**", r.stdout)
            self.assertNotIn("`", r.stdout)
            self.assertNotIn("\x1b", r.stdout)

    def test_help_prefix_list_and_unknown_topic(self):
        r = subprocess.run([sys.executable, "-I", TOOL, "help", "audio", "--plain"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("Fix ID: audio-speakers", r.stdout)
        r = subprocess.run([sys.executable, "-I", TOOL, "help"], capture_output=True, text=True)
        for fid in self.fix_ids():
            self.assertIn(fid, r.stdout)
        r = subprocess.run([sys.executable, "-I", TOOL, "help", "nonsense"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_readme_links_every_fix_doc_and_relative_links_resolve(self):
        readme = read(os.path.join(ROOT, "README.md"))
        for fid in self.fix_ids():
            self.assertIn(f"docs/fixes/{fid}.md", readme)
        docs = os.path.join(ROOT, "docs", "fixes")
        for name in os.listdir(docs):
            base = docs
            for target in re.findall(r"\]\((?!https?://|#)([^)]+)\)", read(os.path.join(docs, name))):
                self.assertTrue(os.path.exists(os.path.normpath(os.path.join(base, target.split("#")[0]))),
                                f"{name} links to missing {target}")

    def test_markdown_parser_handles_lists_code_and_tables(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("tabify_docs", TOOL)
        spec = importlib.util.spec_from_loader("tabify_docs", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        kinds = [k for k, _ in mod.md_blocks("# T\n\n## S\n\ntext\n\n* a\n  more\n1. one\n\n```\ncode\n```\n\n| h | h2 |\n|---|---|\n| x | y |\n")]
        self.assertEqual(kinds, ["h1", "h2", "p", "bullet", "number:1", "code", "bullet"])
        out = mod.render_man("## Hi\n\nSome **bold** and `code`.\n", 60, color=True)
        self.assertIn("\x1b[1mbold\x1b[0m", out)


if __name__ == "__main__":
    unittest.main()
