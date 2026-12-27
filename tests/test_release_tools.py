"""tools/check-tag-on-main.sh in a scratch git repository: a commit on main passes, one only on a side branch fails."""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_wizard import ROOT

SCRIPT = os.path.join(ROOT, "tools", "check-tag-on-main.sh")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class TagOnMainTests(unittest.TestCase):
    def git(self, *args, cwd=None, check=True):
        env = dict(os.environ, **GIT_ENV)
        return subprocess.run(["git", *args], cwd=cwd or self.work, env=env, capture_output=True, text=True, check=check)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        origin = os.path.join(tmp.name, "origin.git")
        self.work = os.path.join(tmp.name, "work")
        self.git("init", "-q", "--bare", "-b", "main", origin, cwd=tmp.name)
        self.git("clone", "-q", origin, self.work, cwd=tmp.name)
        self.commit("one")
        self.git("push", "-q", "origin", "HEAD:main")
        self.main_sha = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("checkout", "-q", "-b", "side")
        self.commit("side")
        self.git("push", "-q", "origin", "side")
        self.side_sha = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("fetch", "-q", "origin")

    def commit(self, name):
        with open(os.path.join(self.work, name), "w", encoding="utf-8") as fh:
            fh.write(name)
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def check(self, sha):
        env = dict(os.environ, **GIT_ENV)
        return subprocess.run(["bash", SCRIPT, sha], cwd=self.work, env=env, capture_output=True, text=True)

    def test_a_commit_on_main_passes(self):
        self.assertEqual(self.check(self.main_sha).returncode, 0)

    def test_a_commit_only_on_a_side_branch_fails(self):
        r = self.check(self.side_sha)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not on origin/main", r.stderr)

    def test_an_unknown_commit_is_an_error(self):
        self.assertEqual(self.check("0" * 40).returncode, 2)


BUILD = os.path.join(ROOT, "tools", "build-release.sh")


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class BuildReleaseTests(unittest.TestCase):
    """tools/build-release.sh --worktree in a scratch repository: the output folder is never packed, wherever it is."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "tools"))
        shutil.copy(BUILD, os.path.join(self.repo, "tools", "build-release.sh"))
        with open(os.path.join(self.repo, "hello.txt"), "w", encoding="utf-8") as fh:
            fh.write("hi")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=dict(os.environ, **GIT_ENV), capture_output=True, text=True, check=True)

    def build(self, *args, cwd=None, script=None):
        env = dict(os.environ, **GIT_ENV)
        return subprocess.run(["bash", script or os.path.join(self.repo, "tools", "build-release.sh"), "--worktree", *args],
                              cwd=cwd or self.repo, env=env, capture_output=True, text=True, timeout=60)

    def members(self, out):
        r = subprocess.run(["tar", "tzf", os.path.join(out, "tabify-GalaxyTPS.tar.gz")], capture_output=True, text=True, check=True)
        return r.stdout.split()

    def assertPacked(self, out, folder_name=None):
        names = self.members(out)
        self.assertIn("tabify-GalaxyTPS/hello.txt", names)
        self.assertIn("tabify-GalaxyTPS/VERSION", names)
        if folder_name:
            self.assertEqual([n for n in names if folder_name in n], [], names)

    def test_the_default_folder_is_not_packed_on_a_second_build(self):
        self.assertEqual(self.build().returncode, 0)
        r = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPacked(os.path.join(self.repo, "dist"), "dist/")

    def test_an_absolute_folder_inside_the_repository_is_not_packed(self):
        out = os.path.join(self.repo, "build", "out")
        self.assertEqual(self.build(out).returncode, 0)
        r = self.build(out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPacked(out, "build/")

    def test_a_relative_folder_inside_the_repository_is_not_packed(self):
        self.assertEqual(self.build("rel-out").returncode, 0)
        r = self.build("rel-out")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPacked(os.path.join(self.repo, "rel-out"), "rel-out/")

    def test_a_relative_folder_outside_the_repository_is_relative_to_the_caller(self):
        work = os.path.join(self.tmp, "elsewhere")
        os.mkdir(work)
        r = self.build("../out", cwd=work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPacked(os.path.join(self.tmp, "out"))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "out")))

    def test_the_repository_reached_through_a_symlink(self):
        link = os.path.join(self.tmp, "link")
        os.symlink(self.repo, link)
        out = os.path.join(link, "via-link")
        self.assertEqual(self.build(out, script=os.path.join(link, "tools", "build-release.sh")).returncode, 0)
        r = self.build(out, script=os.path.join(link, "tools", "build-release.sh"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPacked(os.path.join(self.repo, "via-link"), "via-link/")

    def test_the_repository_folder_and_a_tracked_folder_are_refused(self):
        os.makedirs(os.path.join(self.repo, "docs"))
        with open(os.path.join(self.repo, "docs", "a.md"), "w", encoding="utf-8") as fh:
            fh.write("x")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "docs")
        for out in (self.repo, os.path.join(self.repo, "docs")):
            r = self.build(out)
            self.assertEqual(r.returncode, 2, (out, r.stderr))
            self.assertIn("OUTDIR", r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "docs", "a.md")))

    def test_a_fresh_untracked_folder_is_accepted(self):
        r = self.build("brand-new/dir")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPacked(os.path.join(self.repo, "brand-new", "dir"), "brand-new/")


if __name__ == "__main__":
    unittest.main()
