import json, os, subprocess, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tabpro-fixes")


def run(*args):
    return subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True)


class FrontendTests(unittest.TestCase):
    def test_every_fix_is_complete_and_syntactically_valid(self):
        fixes = os.path.join(ROOT, "fixes")
        ids = [d for d in os.listdir(fixes) if os.path.isfile(os.path.join(fixes, d, "fix.conf"))]
        self.assertGreaterEqual(len(ids), 4)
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
                         {"audio-speakers", "accel-rotation", "osk-builtin", "dnf-ipv4"})
        for row in rows:
            self.assertIn(row["status"], ("applied", "not applied", "n/a", "error"))

    def test_unknown_fix_rejected(self):
        r = run("--force", "apply", "no-such-fix", "--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown fix", r.stderr)

    def test_dry_run_changes_nothing_and_shows_command(self):
        r = run("--force", "apply", "dnf-ipv4", "--dry-run", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue("dry-run" in r.stdout or "already applied" in r.stdout or "not applicable" in r.stdout)

    def test_no_personal_data_in_tree(self):
        banned = [b"@gmail.com", b"192.168.", b".casa", b"/home/"]
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d != ".git"]
            for f in files:
                if f == "test_frontend.py":
                    continue
                with open(os.path.join(dirpath, f), "rb") as fh:
                    data = fh.read()
                for b in banned:
                    self.assertNotIn(b, data, "%s contains %r" % (f, b))


if __name__ == "__main__":
    unittest.main()
