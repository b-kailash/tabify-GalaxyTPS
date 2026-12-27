"""The claude-code wizard step, run for real against stubs: no network, no real claude, temporary homes only."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

from test_wizard import ROOT, STEPS, make_fake_path, read

STEP = os.path.join(STEPS, "claude-code")
SRC = "b-kailash/tabify-GalaxyTPS"
PLUGIN = "galaxytab@tabify-galaxytps"

# What the stub curl writes as "the installer": it checks its own environment, then lays down a stub claude.
INSTALLER = r"""#!/bin/sh
echo "installer $* SUDO_USER=${SUDO_USER-unset}" >> "$LOG"
[ -z "${SUDO_USER:-}${SUDO_UID:-}${SUDO_GID:-}${SUDO_COMMAND:-}" ] || exit 7
[ "$HOME" = "$EXPECT_HOME" ] || exit 8
[ "$(readlink /proc/self/fd/0)" = /dev/null ] || exit 9
[ "${INSTALLER_MODE:-ok}" != fail-nobin ] || exit 1
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/claude" "$HOME/.claude/downloads"
cat > "$HOME/.local/bin/claude" <<'STUB'
#!/bin/sh
echo "claude $*" >> "$LOG"
[ -z "${SUDO_USER:-}${SUDO_UID:-}${SUDO_GID:-}${SUDO_COMMAND:-}" ] || exit 7
[ "$HOME" = "$EXPECT_HOME" ] || exit 8
[ "$(readlink /proc/self/fd/0)" = /dev/null ] || exit 9
case "${CLAUDE_MODE:-ok}" in
    fail) exit 1 ;;
    hang) trap '' TERM; exec sleep 30 ;;
esac
exit 0
STUB
chmod +x "$HOME/.local/bin/claude"
[ "${INSTALLER_MODE:-ok}" != fail-withbin ] || exit 1
exit 0
"""

CURL = r"""
echo "curl $*" >> "$LOG"
out=""
while [ $# -gt 0 ]; do [ "$1" = -o ] && out="$2"; shift; done
case "${CURL_MODE:-ok}" in
    fail) exit 22 ;;
    html) printf '<html>captive portal</html>\n' > "$out" ;;
    *) cat "$INSTALLER_FILE" > "$out" ;;
esac
"""


class StepCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.home = os.path.join(t, "me")
        self.tmpdir = os.path.join(t, "tmpdir")
        os.makedirs(self.home)
        os.makedirs(self.tmpdir)
        self.log = os.path.join(t, "calls.log")
        open(self.log, "w", encoding="utf-8").close()
        self.installer = os.path.join(t, "installer.sh")
        with open(self.installer, "w", encoding="utf-8") as fh:
            fh.write(INSTALLER)
        self.marks = os.path.join(self.home, ".local", "state", "tabify-GalaxyTPS")

    def run_script(self, name, dry=False, curl=True, uid="1000", uname=None, extra=None):
        scripts = {"id": "echo " + uid, "readlink": 'exec %s "$@"' % shutil.which("readlink")}
        if curl:
            scripts["curl"] = CURL
        if uname:
            scripts["uname"] = "echo " + uname
        fake = self.fake(scripts)
        env = {"PATH": fake, "TABPRO_LIB": os.path.join(ROOT, "lib"), "TABPRO_HOME": self.home, "HOME": "/nonexistent",
               "TABPRO_USER": "nobody", "SUDO_USER": "x", "SUDO_UID": "1000", "SUDO_GID": "1000", "SUDO_COMMAND": "/usr/bin/x", "LOG": self.log, "EXPECT_HOME": self.home,
               "TMPDIR": self.tmpdir, "INSTALLER_FILE": self.installer, "TABPRO_DRY_RUN": "1" if dry else "0"}
        env.update(extra or {})
        return subprocess.run(["bash", os.path.join(STEP, name)], env=env, capture_output=True, text=True, timeout=90)

    def fake(self, scripts):
        base = os.path.join(self.tmp.name, "fake%d" % self.counter())
        os.makedirs(base)
        return make_fake_path(base, scripts)

    _n = [0]

    def counter(self):
        StepCase._n[0] += 1
        return StepCase._n[0]

    def apply(self, **kw):
        return self.run_script("apply.sh", **kw)

    def revert(self, **kw):
        return self.run_script("revert.sh", **kw)

    def calls(self):
        with open(self.log, encoding="utf-8") as fh:
            return fh.read().splitlines()

    def mark(self, name):
        return os.path.exists(os.path.join(self.marks, name))

    def put_mark(self, name):
        os.makedirs(self.marks, exist_ok=True)
        open(os.path.join(self.marks, name), "w", encoding="utf-8").close()

    def snapshot(self):
        found = []
        for d, dirs, files in os.walk(self.home):
            found += [os.path.join(d, x) for x in dirs + files]
        return sorted(found)

    def put_claude(self):
        path = os.path.join(self.home, ".local", "bin")
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, "claude"), "w", encoding="utf-8") as fh:
            fh.write('#!/bin/sh\necho "claude $*" >> "$LOG"\n[ -z "${SUDO_USER:-}${SUDO_UID:-}${SUDO_GID:-}${SUDO_COMMAND:-}" ] || exit 7\n'
                     '[ "$HOME" = "$EXPECT_HOME" ] || exit 8\n[ "$(readlink /proc/self/fd/0)" = /dev/null ] || exit 9\nexit 0\n')
        os.chmod(os.path.join(path, "claude"), 0o755)


class ApplyTests(StepCase):
    def test_preview_prints_and_changes_nothing(self):
        r = self.apply(dry=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("https://claude.ai/install.sh", r.stdout)
        self.assertIn("claude plugin marketplace add " + SRC, r.stdout)
        self.assertIn("claude plugin install " + PLUGIN, r.stdout)
        self.assertEqual(self.snapshot(), [])
        self.assertEqual(os.listdir(self.tmpdir), [])
        self.assertEqual(self.calls(), [])

    def test_preview_without_curl_only_warns(self):
        r = self.apply(dry=True, curl=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("curl is not installed", r.stderr)

    def test_apply_installs_adds_the_plugin_and_marks_both(self):
        r = self.apply()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn("installer stable SUDO_USER=unset", calls)             # run with HOME in the temp home, no SUDO_USER
        self.assertEqual([c for c in calls if c.startswith("claude ")],
                         ["claude plugin marketplace add " + SRC, "claude plugin install " + PLUGIN])
        self.assertTrue(self.mark("claude-code.installed") and self.mark("claude-plugin.installed"))
        self.assertEqual(os.listdir(self.tmpdir), [])                          # the temporary folder is gone
        self.assertIn("Run claude once to sign in", r.stdout)

    def test_the_plugin_option_must_be_exactly_yes(self):
        for value in ("no", "bogus"):
            with self.subTest(value):
                self.setUp()
                r = self.apply(extra={"TABPRO_OPT_PLUGIN": value})
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual([c for c in self.calls() if c.startswith("claude ")], [])
                self.assertEqual("unknown plugin option" in r.stdout, value == "bogus")           # a hand-runner is told why
                self.assertTrue(self.mark("claude-code.installed"))
                self.assertFalse(self.mark("claude-plugin.installed"))

    def test_a_second_run_does_not_download_again_but_still_adds_a_missing_plugin(self):
        self.assertEqual(self.apply(extra={"TABPRO_OPT_PLUGIN": "no"}).returncode, 0)
        self.assertEqual(self.apply().returncode, 0)
        self.assertEqual(len([c for c in self.calls() if c.startswith("curl ")]), 1)
        self.assertTrue(self.mark("claude-plugin.installed"))

    def test_an_existing_unmarked_claude_gets_the_plugin_but_no_markers(self):
        self.put_claude()
        r = self.apply()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c for c in self.calls() if c.startswith("curl ")], [])
        self.assertIn("claude plugin install " + PLUGIN, self.calls())
        self.assertFalse(self.mark("claude-code.installed") or self.mark("claude-plugin.installed"))
        r = self.revert()
        self.assertIn("nothing to undo", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.home, ".local", "bin", "claude")))        # never removed

    def test_a_failing_or_hanging_plugin_call_is_a_warning(self):
        for mode in ("fail", "hang"):
            with self.subTest(mode):
                self.setUp()
                started = time.monotonic()
                r = self.apply(extra={"CLAUDE_MODE": mode, "TABPRO_CLAUDE_TIMEOUT": "1"})
                self.assertLess(time.monotonic() - started, 20, "timeout -k must kill a child that ignores TERM")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("run these by hand", r.stderr)
                self.assertTrue(self.mark("claude-code.installed"))
                self.assertFalse(self.mark("claude-plugin.installed"))

    def test_download_problems_fail_cleanly(self):
        cases = (("no curl", {"curl": False}, "curl is needed"),
                 ("curl exit 22", {"extra": {"CURL_MODE": "fail"}}, "could not download"),
                 ("not a script", {"extra": {"CURL_MODE": "html"}}, "not a script"))
        for name, kw, text in cases:
            with self.subTest(name):
                self.setUp()
                self.put_mark("claude-code.installed")                          # stale: the binary is not there
                self.put_mark("claude-plugin.installed")
                r = self.apply(**kw)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(text, r.stderr)
                self.assertFalse(self.mark("claude-code.installed") or self.mark("claude-plugin.installed"))
                self.assertEqual(os.listdir(self.tmpdir), [])
                self.assertEqual([c for c in self.calls() if c.startswith("installer")], [])

    def test_an_installer_that_fails_leaves_markers_that_follow_the_disk(self):
        r = self.apply(extra={"INSTALLER_MODE": "fail-nobin"})
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.mark("claude-code.installed"))
        self.setUp()
        r = self.apply(extra={"INSTALLER_MODE": "fail-withbin"})
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(self.mark("claude-code.installed"))                   # a binary exists, so Revert can remove it

    def test_root_is_refused(self):
        r = self.apply(uid="0")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("normal user", r.stderr)
        self.assertEqual(self.snapshot(), [])

    def test_an_existing_binary_needs_no_curl_to_get_the_plugin(self):
        self.put_claude()
        r = self.apply(curl=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("claude plugin install " + PLUGIN, self.calls())

    def test_preview_with_an_existing_binary_says_so_and_changes_nothing(self):
        self.put_claude()
        before = self.snapshot()
        r = self.apply(dry=True, curl=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already installed", r.stdout)
        self.assertIn("claude plugin install " + PLUGIN, r.stdout)
        self.assertNotIn("after the install", r.stdout)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.calls(), [])

    def test_a_bad_home_is_refused_and_nothing_runs(self):
        for name in ("apply.sh", "revert.sh"):
            for home, case in (("", "empty"), ("/", "slash")):
                with self.subTest(name + " " + case):
                    self.put_mark("claude-code.installed")
                    r = self.run_script(name, extra={"TABPRO_HOME": home, "HOME": home})
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("home folder", r.stderr)
                    self.assertEqual(self.calls(), [])
                    self.assertTrue(self.mark("claude-code.installed"))

    def test_apply_clears_stale_markers_when_the_binary_is_gone(self):
        self.put_mark("claude-code.installed")
        self.put_mark("claude-plugin.installed")
        self.apply(extra={"INSTALLER_MODE": "fail-nobin"})
        self.assertFalse(self.mark("claude-code.installed") or self.mark("claude-plugin.installed"))


class RevertTests(StepCase):
    def installed(self):
        self.assertEqual(self.apply().returncode, 0)
        with open(os.path.join(self.home, ".claude", "settings.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        open(self.log, "w", encoding="utf-8").close()

    def test_revert_removes_only_what_this_step_installed(self):
        self.installed()
        r = self.revert()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("left in place", r.stderr)                 # the plugin calls ran with the right HOME and no SUDO_USER
        self.assertEqual(self.calls(), ["claude plugin uninstall " + PLUGIN, "claude plugin marketplace remove tabify-galaxytps"])
        for gone in (".local/bin/claude", ".local/share/claude", ".claude/downloads"):
            self.assertFalse(os.path.exists(os.path.join(self.home, gone)), gone)
        self.assertTrue(os.path.exists(os.path.join(self.home, ".claude", "settings.json")))       # the rest of ~/.claude stays
        self.assertFalse(self.mark("claude-code.installed") or self.mark("claude-plugin.installed"))

    def test_a_second_revert_removes_nothing(self):
        self.installed()
        self.revert()
        before = self.snapshot()
        r = self.revert()
        self.assertEqual(r.returncode, 0)
        self.assertIn("nothing to undo", r.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_revert_refuses_root(self):
        self.installed()
        before = self.snapshot()
        r = self.revert(uid="0")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("normal user", r.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_revert_with_only_the_program_marker_makes_no_claude_calls(self):
        self.installed()
        os.remove(os.path.join(self.marks, "claude-plugin.installed"))
        r = self.revert()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local", "bin", "claude")))
        self.assertFalse(self.mark("claude-code.installed"))

    def test_revert_with_the_binary_already_gone_still_clears_the_markers(self):
        self.put_mark("claude-code.installed")
        self.put_mark("claude-plugin.installed")
        r = self.revert()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.mark("claude-code.installed") or self.mark("claude-plugin.installed"))

    def test_revert_with_only_the_plugin_marker_keeps_the_binary(self):
        self.put_claude()
        self.put_mark("claude-plugin.installed")
        r = self.revert()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("claude plugin uninstall " + PLUGIN, self.calls())
        self.assertTrue(os.path.exists(os.path.join(self.home, ".local", "bin", "claude")))
        self.assertFalse(self.mark("claude-plugin.installed"))

    def test_a_failing_or_hanging_claude_leaves_the_plugin_but_clears_the_markers(self):
        for mode in ("fail", "hang"):
            with self.subTest(mode):
                self.setUp()
                self.installed()
                started = time.monotonic()
                r = self.revert(extra={"CLAUDE_MODE": mode, "TABPRO_CLAUDE_TIMEOUT": "1"})
                self.assertLess(time.monotonic() - started, 25, "timeout -k must kill a child that ignores TERM")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("left in place; run by hand", r.stderr)
                self.assertFalse(self.mark("claude-code.installed") or self.mark("claude-plugin.installed"))

    def test_revert_preview_prints_and_changes_nothing(self):
        self.installed()
        before = self.snapshot()
        r = self.revert(dry=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("claude plugin uninstall " + PLUGIN, r.stdout)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.calls(), [])


class StaticTests(unittest.TestCase):
    def test_the_installer_is_never_piped_into_a_shell(self):
        for name in ("apply.sh", "revert.sh"):
            text = read(os.path.join(STEP, name))
            self.assertNotRegex(text, r"\|\s*(ba)?sh\b", name)

    def test_the_names_match_the_marketplace_and_the_readme(self):
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            market = json.load(fh)
        with open(os.path.join(ROOT, "plugins", "galaxytab", ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            plugin = json.load(fh)
        apply_text = read(os.path.join(STEP, "apply.sh"))
        revert_text = read(os.path.join(STEP, "revert.sh"))
        self.assertIn("PLUGIN=%s@%s" % (plugin["name"], market["name"]), apply_text)
        self.assertIn("PLUGIN=%s@%s" % (plugin["name"], market["name"]), revert_text)
        self.assertIn("MARKET=" + market["name"], revert_text)
        self.assertIn("SRC=" + SRC, apply_text)
        self.assertIn("/plugin marketplace add " + SRC, read(os.path.join(ROOT, "README.md")))

    def test_the_step_is_available_on_image_based_systems(self):
        text = read(os.path.join(STEP, "step.conf"))
        self.assertNotRegex(text, r"(?m)^atomic=no\b")

    def test_detect_gives_unsupported_absent_present(self):
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "me")
            os.makedirs(os.path.join(home, ".local", "bin"))

            def detect(uname):
                base = os.path.join(t, "f" + uname)
                os.makedirs(base, exist_ok=True)
                fake = make_fake_path(base, {"uname": "echo " + uname}) if not os.path.isdir(os.path.join(base, "bin")) \
                    else os.path.join(base, "bin")
                return subprocess.run(["bash", os.path.join(STEP, "detect.sh")], env={"PATH": fake, "TABPRO_HOME": home},
                                      capture_output=True, text=True, timeout=30).returncode
            self.assertEqual(detect("riscv64"), 2)
            self.assertEqual(detect("x86_64"), 1)
            path = os.path.join(home, ".local", "bin", "claude")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\n")
            os.chmod(path, 0o755)
            self.assertEqual(detect("x86_64"), 0)
            self.assertEqual(detect("aarch64"), 0)


if __name__ == "__main__":
    unittest.main()
