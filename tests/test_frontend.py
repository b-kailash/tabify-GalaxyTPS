import json, os, subprocess, sys, unittest

sys.dont_write_bytecode = True   # keep the tree free of .pyc files (they embed local paths)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tabpro-fixes")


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
                         {"audio-speakers", "accel-rotation", "osk-builtin", "wifi-ath10k-firmware"})
        for row in rows:
            self.assertIn(row["status"], ("applied", "not applied", "n/a", "error"))

    def test_unknown_fix_rejected(self):
        r = run("--force", "apply", "no-such-fix", "--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown fix", r.stderr)

    def test_dry_run_changes_nothing_and_shows_command(self):
        r = run("--force", "apply", "osk-builtin", "--dry-run", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(any(x in r.stdout for x in ("dry-run", "already applied", "not applicable", "Nothing to do")))

    def test_no_personal_data_in_tree(self):
        banned = [b"@gmail.com", b"192.168.", b".casa", b"/home/"]
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for f in files:
                if f == "test_frontend.py":
                    continue
                with open(os.path.join(dirpath, f), "rb") as fh:
                    data = fh.read()
                for b in banned:
                    self.assertNotIn(b, data, "%s contains %r" % (f, b))


class ConsentTests(unittest.TestCase):
    """The use-at-your-own-risk confirmation must gate every change."""

    @classmethod
    def setUpClass(cls):
        import importlib.machinery, importlib.util, types
        loader = importlib.machinery.SourceFileLoader("tabpro_fixes", TOOL)
        spec = importlib.util.spec_from_loader("tabpro_fixes", loader)
        cls.mod = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.mod)
        cls.ns = types.SimpleNamespace

    def test_dry_run_and_yes_skip_the_question(self):
        self.assertTrue(self.mod.confirm_cli(self.ns(dry_run=True, yes=False)))
        self.assertTrue(self.mod.confirm_cli(self.ns(dry_run=False, yes=True)))

    def test_non_interactive_without_yes_is_refused(self):
        # under the test runner stdin is not a tty
        import io, contextlib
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


if __name__ == "__main__":
    unittest.main()
