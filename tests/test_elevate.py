"""elevate.py with a fake sudo: no display, no real sudo, no GTK."""
import os
import unittest
from unittest import mock

import fakesudo
import elevate
from test_wizard import ROOT


class WithFakes(unittest.TestCase):
    def setUp(self):
        self.fk = fakesudo.Fakes()
        self.addCleanup(self.fk.close)
        patcher = mock.patch.dict(os.environ, self.fk.env())
        patcher.start()
        self.addCleanup(patcher.stop)
        elevate_timeouts = mock.patch.multiple(elevate, CHECK_TIMEOUT=3, PRIME_TIMEOUT=3)
        elevate_timeouts.start()
        self.addCleanup(elevate_timeouts.stop)


class CheckTests(WithFakes):
    def test_needs_a_password_until_primed_then_ok(self):
        self.assertEqual(elevate.check().code, elevate.NEEDS_PASSWORD)
        self.assertEqual(elevate.prime("s3cret-p\u00e4ss").code, elevate.OK)      # non-ASCII password
        self.assertEqual(elevate.check().code, elevate.OK)

    def test_user_outside_sudoers_is_not_allowed(self):
        self.fk.set("mode", "notallowed")
        res = elevate.check()
        self.assertEqual(res.code, elevate.NOT_ALLOWED)
        self.assertIn("sudoers", res.text)

    def test_a_host_named_like_a_lockout_is_still_not_allowed(self):
        for host in ("unlocked-1", "blocked-host"):
            self.assertEqual(elevate._classify("Sorry, user alice may not run sudo on %s." % host), elevate.NOT_ALLOWED)
            self.assertEqual(elevate._classify("sudo: a password is required on %s" % host), elevate.NEEDS_PASSWORD)
        self.assertEqual(elevate._classify("sudo: The account is locked due to 3 failed logins."), elevate.LOCKED)
        self.assertEqual(elevate._classify("sudo: Account locked due to 3 failed logins"), elevate.LOCKED)
        self.assertEqual(elevate._classify("the unlocked cupboard"), elevate.UNUSABLE)

    def test_prime_with_a_host_named_like_a_lockout_is_not_allowed(self):
        self.fk.set("mode", "primehostrefuse")
        res = elevate.prime("whatever")
        self.assertEqual(res.code, elevate.NOT_ALLOWED)
        self.assertIn("unlocked-1", res.text)

    def test_unrecognised_output_is_unusable_and_carries_the_raw_text(self):
        self.fk.set("mode", "weird")
        res = elevate.check()
        self.assertEqual(res.code, elevate.UNUSABLE)
        self.assertIn("frobnicated", res.text)

    def test_a_command_restricted_rule_is_caught_before_a_step(self):
        elevate.prime("s3cret-p\u00e4ss")
        self.fk.set("mode", "restricted")
        self.assertEqual(elevate.check().code, elevate.NOT_ALLOWED)

    def test_check_timeout_is_a_timeout(self):
        self.fk.set("mode", "hang")
        with mock.patch.object(elevate, "CHECK_TIMEOUT", 0.5):
            res = elevate.check()
        self.assertEqual(res.code, elevate.TIMEOUT)
        self.assertEqual(res.text, "sudo did not answer in time")

    def test_elevator_shape(self):
        with mock.patch("os.geteuid", return_value=0):
            self.assertIsNone(elevate.elevator())
        with mock.patch("os.geteuid", return_value=1000):
            self.assertEqual(elevate.elevator(), ["sudo", "-n"])
            with mock.patch("shutil.which", return_value=None):
                self.assertEqual(elevate.elevator(), "pkexec")


class PrimeTests(WithFakes):
    def test_wrong_then_right(self):
        self.assertEqual(elevate.prime("nope").code, elevate.WRONG_PASSWORD)
        self.assertEqual(elevate.prime("s3cret-p\u00e4ss").code, elevate.OK)

    def test_third_wrong_password_is_locked_not_wrong(self):
        codes = [elevate.prime("x").code for _ in range(3)]
        self.assertEqual(codes[:2], [elevate.WRONG_PASSWORD] * 2)
        self.assertEqual(codes[2], elevate.LOCKED)
        self.assertEqual(elevate.prime("s3cret-p\u00e4ss").code, elevate.LOCKED)       # every later attempt fails too

    def test_newline_or_nul_is_refused_before_sudo_runs(self):
        for bad in ("a\nb", "a\0b", "a\rb"):
            self.assertEqual(elevate.prime(bad).code, elevate.UNUSABLE)
        self.assertEqual(self.fk.read("calls"), "")

    def test_a_hung_prime_times_out_and_is_reaped(self):
        self.fk.set("mode", "primehang")
        with mock.patch.object(elevate, "PRIME_TIMEOUT", 0.5):
            self.assertEqual(elevate.prime("whatever").code, elevate.TIMEOUT)

    def test_cancel_kills_a_running_prime(self):
        import threading
        import time
        self.fk.set("mode", "primehang")
        out = []
        with mock.patch.object(elevate, "PRIME_TIMEOUT", 20):       # the real timeout: only a kill ends it within 2 s
            t = threading.Thread(target=lambda: out.append(elevate.prime("whatever")))
            t.start()
            time.sleep(0.5)
            elevate.cancel()
            t.join(2)
            alive = t.is_alive()
            if alive:
                elevate.cancel()
                t.join(25)
        self.assertFalse(alive, "cancel() did not end the prime")
        self.assertEqual(len(out), 1)
        self.assertNotEqual(out[0].code, elevate.TIMEOUT)

    def test_prime_ok_but_no_timestamp_leaves_check_failing(self):
        self.fk.set("mode", "notimestamp")
        self.assertEqual(elevate.prime("s3cret-p\u00e4ss").code, elevate.OK)
        self.assertEqual(elevate.check().code, elevate.NEEDS_PASSWORD)       # the window reports this; it never loops

    def test_the_password_never_reaches_argv_or_the_environment(self):
        elevate.prime("s3cret-p\u00e4ss")
        elevate.prime("wrong")
        self.assertEqual(self.fk.read("leak"), "")                           # the fake exits 99 and writes this on a leak
        self.assertNotIn("s3cret", self.fk.read("calls"))

    def test_a_root_step_built_for_sudo_sees_its_script_env_and_sudo_user(self):
        import pwd
        import subprocess
        import tempfile
        core = load_core()
        elevate.prime("s3cret-p\u00e4ss")
        me = pwd.getpwuid(os.getuid())
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "apply.sh")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write('echo "$TABPRO_USER|$TABPRO_HOME|$TABPRO_FIX_DIR|$TABPRO_EXTRA"\n')

            class Fix:
                root = True
                path = tmp
                extra_env = {"TABPRO_EXTRA": "opt"}

                @staticmethod
                def script(_a):
                    return script
            with mock.patch.dict(os.environ, {"SUDO_USER": me.pw_name}), mock.patch("os.geteuid", return_value=1000):
                self.assertEqual(core.invoking_user().pw_name, me.pw_name)         # SUDO_USER decides the user (the fake sudo does not set it; tools/sudo-matrix.sh checks the real one)
                cmd = core.build_command(Fix, "apply", elevate.elevator())
            self.assertEqual(cmd[:2], ["sudo", "-n"])
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "|".join((me.pw_name, me.pw_dir, tmp, "opt")))


class ExpiryTests(unittest.TestCase):
    def test_only_the_lone_password_line_with_exit_1_is_expiry(self):
        self.assertTrue(elevate.is_expiry(1, "sudo: a password is required\n"))
        self.assertFalse(elevate.is_expiry(2, "sudo: a password is required\n"))
        self.assertFalse(elevate.is_expiry(1, "installing\nsudo: a password is required\n"))      # side effects came first
        self.assertFalse(elevate.is_expiry(1, "sudo: a password is required\nmore\n"))
        self.assertFalse(elevate.is_expiry(1, ""))

    def test_auth_error_texts(self):
        for t in ("Failed to reboot system via logind: Interactive authentication required.", "Access denied",
                  "Call failed: Authentication is required"):
            self.assertTrue(elevate.is_auth_error(t), t)
        self.assertFalse(elevate.is_auth_error("Failed to connect to bus: No such file or directory"))

    def test_auth_error_for_the_logind_authorisation_text(self):
        self.assertTrue(elevate.is_auth_error("Failed to reboot system via logind: Access denied"))
        self.assertTrue(elevate.is_auth_error("Failed to reboot system via logind: Interactive authentication required."))
        self.assertTrue(elevate.is_auth_error("Call to Reboot failed: Authorization failed"))
        self.assertFalse(elevate.is_auth_error("Failed to reboot system via logind: There are users logged in."))


class OutputHeadTests(unittest.TestCase):
    def test_keeps_only_what_is_needed_to_tell_an_expiry(self):
        head = elevate.OutputHead()
        for _ in range(100000):
            head.add("installing a package with a long line of dnf output\n")
        self.assertLess(len(head.text()), 200)
        self.assertFalse(elevate.is_expiry(1, head.text()))

    def test_a_single_line_is_still_an_expiry_and_chunks_do_not_matter(self):
        head = elevate.OutputHead()
        for chunk in ("sudo: a pass", "word is req", "uired\n", "\n"):
            head.add(chunk)
        self.assertTrue(elevate.is_expiry(1, head.text()))

    def test_blank_lines_do_not_count(self):
        head = elevate.OutputHead()
        head.add("\n\nsudo: a password is required\n\n")
        self.assertTrue(elevate.is_expiry(1, head.text()))
        head.add("second line\n")
        self.assertFalse(elevate.is_expiry(1, head.text()))


class PasswordEncodingTests(WithFakes):
    def test_a_password_that_cannot_be_encoded_gets_fixed_words(self):
        res = elevate.prime("pass\ud800word")                 # a lone surrogate fails os.fsencode in any locale
        self.assertEqual(res.code, elevate.UNUSABLE)
        self.assertNotIn("\ud800", res.text)
        self.assertNotIn("surrogate", res.text.lower())
        self.assertNotIn("encode", res.text.lower())
        self.assertEqual(self.fk.read("calls"), "")             # sudo was never started


class ScriptsNeverElevateTests(unittest.TestCase):
    def test_no_step_or_fix_script_calls_sudo_or_pkexec_itself(self):
        """A step that asked for privileges on its own would fail without a terminal: the window elevates, scripts do not."""
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        found = []
        for base in ("steps", "fixes", "lib"):
            for d, _s, files in os.walk(os.path.join(root, base)):
                if "upstream" in d.split(os.sep):               # vendored scripts: their "run this with sudo" lines are only messages
                    continue
                for n in files:
                    if not n.endswith((".sh", ".py")):
                        continue
                    path = os.path.join(d, n)
                    with open(path, encoding="utf-8") as fh:
                        for i, line in enumerate(fh, 1):
                            code = line.split("#", 1)[0] if n.endswith(".sh") else line
                            if re.search(r"(^|[\s;&|(])(sudo|pkexec)(\s|$)", code):
                                found.append(f"{os.path.relpath(path, root)}:{i}")
        self.assertEqual(found, [])


class DocsClaimNoMoreThanIsKnownTests(unittest.TestCase):
    """The tablet checks are still open (typing into the dialog, the lockout rule, the reboot authorisation): the docs carry the
    tags until then. When a check passes, remove its tag and update this test in the same change."""

    def read(self, *parts):
        with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
            return fh.read()

    def test_the_readme_does_not_say_the_keyboard_works(self):
        text = self.read("README.md").replace("\n", " ")
        i = text.index("Root steps ask for your administrator password")
        self.assertNotIn("works", text[i:i + 260])
        self.assertIn("not yet confirmed", text[i:i + 260])

    def test_unverified_tablet_claims_are_tagged(self):
        ui = self.read("docs", "design", "ui-redesign.md").replace("\n", " ")
        self.assertRegex(ui, r"Fedora locks after three tries `\[⚠️ UNVERIFIED\]`")
        self.assertRegex(ui, r"lockout lasts about 10 minutes is `\[⚠️ UNVERIFIED\]`")
        self.assertRegex(ui, r"allows it for the active session `\[⚠️ UNVERIFIED\]`")
        dec = self.read("docs", "design", "decisions.md")
        line = next(ln for ln in dec.splitlines() if ln.startswith("**26."))
        self.assertIn("UNVERIFIED", line)


def load_core():
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("tabify_core", os.path.join(ROOT, "tabify-GalaxyTPS"))
    spec = importlib.util.spec_from_loader("tabify_core", loader)
    core = importlib.util.module_from_spec(spec)
    loader.exec_module(core)
    return core


class CommandTests(unittest.TestCase):
    def test_build_command_accepts_a_string_or_a_list(self):
        import importlib.machinery
        import importlib.util
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        loader = importlib.machinery.SourceFileLoader("tabify_core", os.path.join(root, "tabify-GalaxyTPS"))
        spec = importlib.util.spec_from_loader("tabify_core", loader)
        core = importlib.util.module_from_spec(spec)
        loader.exec_module(core)

        class Fix:
            root = True

            @staticmethod
            def script(_a):
                return "/x/apply.sh"
        with mock.patch.object(core, "script_env", return_value={"A": "1"}), mock.patch.object(core, "invoking_user"), \
                mock.patch("os.geteuid", return_value=1000):
            self.assertEqual(core.build_command(Fix, "apply", "pkexec")[:3], ["pkexec", "env", "A=1"])
            self.assertEqual(core.build_command(Fix, "apply", ["sudo", "-n"])[:4], ["sudo", "-n", "env", "A=1"])


if __name__ == "__main__":
    unittest.main()
