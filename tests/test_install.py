"""install.sh in a fake HOME: it may only ever delete a folder that carries its marker (R1) and a failed copy must
leave an earlier install working (R2). Nothing here touches the real home folder."""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_wizard import ROOT

INSTALL = os.path.join(ROOT, "install.sh")
APP_ID = "io.github.tabify_GalaxyTPS"


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        os.mkdir(self.home)
        self.default = os.path.join(self.home, ".local", "share", "tabify-GalaxyTPS")

    def run_install(self, *args, env_extra=None):
        env = {"PATH": os.environ["PATH"], "HOME": self.home}            # no XDG_DATA_HOME: the default prefix is under HOME
        env.update(env_extra or {})
        return subprocess.run(["bash", INSTALL, *args], env=env, capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL, cwd=self.tmp.name)

    def marker(self, d):
        with open(os.path.join(d, ".tabify-installed"), encoding="utf-8") as fh:
            return fh.read()

    def test_install_writes_the_marker_and_a_reinstall_replaces(self):
        r = self.run_install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("prefix=" + self.default, self.marker(self.default))
        stale = os.path.join(self.default, "stale.txt")
        open(stale, "w").close()
        self.assertEqual(self.run_install().returncode, 0)
        self.assertFalse(os.path.exists(stale))                          # replaced, not merged
        self.assertTrue(os.path.islink(os.path.join(self.home, ".local", "bin", "tabify-GalaxyTPS")))
        with open(os.path.join(self.home, ".local", "share", "applications", APP_ID + ".desktop"), encoding="utf-8") as fh:
            self.assertRegex(fh.read(), r'(?m)^Exec=".*/\.local/bin/tabify-GalaxyTPS"$')
        self.assertFalse([n for n in os.listdir(os.path.dirname(self.default)) if n.startswith(".tabify-")])    # no temp leftovers

    def test_uninstall_removes_only_what_it_installed(self):
        self.run_install()
        r = self.run_install("--uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.default))
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".local", "bin", "tabify-GalaxyTPS")))

    def test_a_folder_without_the_marker_is_never_replaced_or_removed(self):
        os.makedirs(self.default)
        keep = os.path.join(self.default, "mine.txt")
        open(keep, "w").close()
        r = self.run_install()
        self.assertNotEqual(r.returncode, 0)
        r2 = self.run_install("--uninstall")
        self.assertIn("left", r2.stderr)
        self.assertIn("rm -rf", r2.stderr)                                # tells the owner the manual command
        self.assertTrue(os.path.exists(keep))

    def test_a_marker_with_another_prefix_is_not_trusted(self):
        self.run_install()
        moved = os.path.join(self.tmp.name, "moved")
        shutil.copytree(self.default, moved, symlinks=True)               # its marker still names the old prefix
        r = self.run_install("--prefix", moved)
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(moved, "tabify-GalaxyTPS")))

    def test_an_install_from_before_the_marker_is_recognised_at_the_default_prefix_only(self):
        self.run_install()
        os.remove(os.path.join(self.default, ".tabify-installed"))
        self.assertEqual(self.run_install().returncode, 0)                # legacy layout at the default prefix: replaced
        self.assertIn("prefix=", self.marker(self.default))
        other = os.path.join(self.tmp.name, "other")
        shutil.copytree(self.default, other, symlinks=True)
        os.remove(os.path.join(other, ".tabify-installed"))
        self.assertNotEqual(self.run_install("--prefix", other).returncode, 0)    # the same files elsewhere: refused

    def test_dangerous_prefixes_are_refused(self):
        for bad in (self.home, "/", self.tmp.name, ROOT):
            r = self.run_install("--prefix", bad)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("refusing", r.stderr, bad)
        self.assertTrue(os.path.isdir(ROOT) and os.path.exists(INSTALL))

    def test_a_git_clone_is_refused(self):
        clone = os.path.join(self.tmp.name, "clone")
        os.makedirs(os.path.join(clone, ".git"))
        open(os.path.join(clone, "tabify-GalaxyTPS"), "w").close()
        r = self.run_install("--prefix", clone)
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(clone, "tabify-GalaxyTPS")))

    def test_a_failed_copy_leaves_the_old_install_working(self):
        self.run_install()
        with open(os.path.join(self.default, "keep.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
        bad = os.path.join(self.tmp.name, "badbin")
        os.mkdir(bad)
        with open(os.path.join(bad, "cp"), "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(bad, "cp"), 0o755)
        r = self.run_install(env_extra={"PATH": bad + os.pathsep + os.environ["PATH"]})
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(self.default, "keep.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.default, "tabify-GalaxyTPS")))
        self.assertFalse([n for n in os.listdir(os.path.dirname(self.default)) if n.startswith(".tabify-")])

    def test_a_percent_in_the_launcher_path_is_refused(self):
        home = os.path.join(self.tmp.name, "100%home")
        os.mkdir(home)
        r = subprocess.run(["bash", INSTALL], env={"PATH": os.environ["PATH"], "HOME": home}, capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL, cwd=self.tmp.name)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("desktop entry", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(home, ".local", "share", "tabify-GalaxyTPS")))

    def stub_mv(self, body):
        bad = os.path.join(self.tmp.name, "mvbin")
        os.makedirs(bad, exist_ok=True)
        real = shutil.which("mv")
        path = os.path.join(bad, "mv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\n" + body.replace("@REAL@", real))
        os.chmod(path, 0o755)
        return bad + os.pathsep + os.environ["PATH"]

    def test_a_signal_between_the_two_moves_puts_the_old_install_back(self):
        self.run_install()
        with open(os.path.join(self.default, "keep.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
        count = os.path.join(self.tmp.name, "mvcount")
        # the second mv (new into place) kills the installer with SIGTERM and moves nothing
        path = self.stub_mv('n=$(cat "%s" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "%s"\n'
                            'if [ "$n" = 2 ]; then kill -TERM $PPID; sleep 1; exit 1; fi\nexec @REAL@ "$@"\n' % (count, count))
        r = self.run_install(env_extra={"PATH": path})
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(self.default, "keep.txt")), r.stderr)       # the old install is back
        self.assertIn("prefix=" + self.default, self.marker(self.default))
        self.assertFalse([n for n in os.listdir(os.path.dirname(self.default)) if n.startswith(".tabify-")])

    def test_the_exit_trap_leaves_the_old_folder_alone_while_the_install_is_in_place(self):
        self.run_install()
        with open(os.path.join(self.default, "keep.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
        # the final `rm -rf "$old"` is interrupted (SIGTERM, after removing nothing): a whole old folder is left beside the
        # new install, which is in place. The trap must not move it back into the new install.
        stub = os.path.join(self.tmp.name, "rmbin")
        os.makedirs(stub)
        real = shutil.which("rm")
        with open(os.path.join(stub, "rm"), "w", encoding="utf-8") as fh:
            fh.write('#!/bin/sh\ncase "$*" in *.tabify-old.*) kill -TERM $PPID; sleep 1; exit 1;; esac\nexec %s "$@"\n' % real)
        os.chmod(os.path.join(stub, "rm"), 0o755)
        r = self.run_install(env_extra={"PATH": stub + os.pathsep + os.environ["PATH"]})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("prefix=" + self.default, self.marker(self.default))
        self.assertFalse(os.path.exists(os.path.join(self.default, "keep.txt")))              # the new install, not the old one
        self.assertEqual([n for n in os.listdir(self.default) if n.startswith(".tabify-old")], [])      # nothing nested inside it
        self.assertRegex(r.stderr, r"note: the earlier install was left in \S+\.tabify-old\.")      # the leftover is named
        self.assertTrue(os.path.exists(os.path.join(self.default, "tabify-GalaxyTPS")))

    def test_uninstall_keeps_a_launcher_that_points_elsewhere(self):
        self.run_install()
        launcher = os.path.join(self.home, ".local", "bin", "tabify-GalaxyTPS")
        os.remove(launcher)
        os.symlink("/usr/bin/true", launcher)
        self.run_install("--uninstall")
        self.assertTrue(os.path.islink(launcher))

    def test_help_prints_only_usage(self):
        r = self.run_install("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Usage:", r.stdout)
        self.assertNotIn("set -euo", r.stdout)
        self.assertNotIn("Why --system", r.stdout)

    def test_a_prefix_with_dots_and_spaces_is_resolved(self):
        d = os.path.join(self.tmp.name, "a b", "..", "c d")
        r = self.run_install("--prefix", d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "c d", ".tabify-installed")))


if __name__ == "__main__":
    unittest.main()
