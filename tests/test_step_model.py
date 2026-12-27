"""step_model has no GTK: these tests need no display."""
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import step_model as sm  # noqa: E402


def steps(*ids):
    return [SimpleNamespace(id=i, title=i.title(), phase="system") for i in ids]


class FirstRunTests(unittest.TestCase):
    def test_saved_done_is_returning(self):
        self.assertFalse(sm.is_first_run({"steps": {"a": {"result": "done"}}}))

    def test_empty_or_tampered_state_is_first_run(self):
        for bad in ({}, None, [], "x", {"steps": []}, {"steps": {"a": "done"}}, {"steps": {"a": {"result": "failed"}}}):
            self.assertTrue(sm.is_first_run(bad), bad)

    def test_detection_alone_does_not_make_a_returning_user(self):
        # first run is decided from saved state only; the detection argument is not even an input
        self.assertTrue(sm.is_first_run({}))


class RowTests(unittest.TestCase):
    def key(self, detected, results=None, reboot=(), sid="a"):
        return sm.step_key(sid, detected, results or {}, set(reboot))

    def test_states(self):
        self.assertEqual(self.key({}), sm.CHECKING)
        self.assertEqual(self.key({"a": "applied"}), sm.DONE)
        self.assertEqual(self.key({"a": "not applied"}), sm.NOT_APPLIED)
        self.assertEqual(self.key({"a": "n/a"}), sm.NOT_APPLICABLE)
        self.assertEqual(self.key({"a": "error"}), sm.COULD_NOT_CHECK)

    def test_session_markers_show_only_while_not_applied(self):
        self.assertEqual(self.key({"a": "not applied"}, {"a": "skipped"}), sm.SKIPPED)
        self.assertEqual(self.key({"a": "not applied"}, {"a": "failed"}), sm.FAILED)
        self.assertEqual(self.key({"a": "applied"}, {"a": "skipped"}), sm.DONE)       # detection wins
        self.assertEqual(self.key({"a": "applied"}, {"a": "failed"}), sm.DONE)

    def test_reverted_shows_as_not_applied(self):
        self.assertEqual(self.key({"a": "not applied"}, {"a": "reverted"}), sm.NOT_APPLIED)

    def test_needs_reboot_stays(self):
        self.assertEqual(self.key({"a": "applied"}, reboot=["a"]), sm.NEEDS_REBOOT)
        self.assertEqual(self.key({"a": "not applied"}, reboot=["a"]), sm.NEEDS_REBOOT)
        self.assertEqual(self.key({}, reboot=["a"]), sm.NEEDS_REBOOT)

    def test_every_key_has_an_icon_and_a_label(self):
        for k in (sm.CHECKING, sm.DONE, sm.NOT_APPLIED, sm.NOT_APPLICABLE, sm.COULD_NOT_CHECK, sm.SKIPPED, sm.FAILED, sm.NEEDS_REBOOT):
            self.assertIn(k, sm.ICONS)
            self.assertIn(k, sm.LABELS)

    def test_rows_in_order(self):
        st = steps("a", "b")
        out = sm.rows(st, {"a": "applied"}, {}, set())
        self.assertEqual([r.step_id for r in out], ["a", "b"])
        self.assertEqual([r.key for r in out], [sm.DONE, sm.CHECKING])


class ResumeTests(unittest.TestCase):
    def test_all_done_is_none(self):
        st = steps("a", "b")
        self.assertIsNone(sm.resume_index(st, {"a": "applied", "b": "applied"}, {}))

    def test_none_done_is_first(self):
        st = steps("a", "b")
        self.assertEqual(sm.resume_index(st, {"a": "not applied", "b": "not applied"}, {}), 0)

    def test_skip_in_the_middle_is_passed_over(self):
        st = steps("a", "b", "c")
        det = {"a": "applied", "b": "not applied", "c": "not applied"}
        self.assertEqual(sm.resume_index(st, det, {"b": "skipped"}), 2)

    def test_error_is_not_done(self):
        st = steps("a", "b")
        self.assertEqual(sm.resume_index(st, {"a": "error", "b": "applied"}, {}), 0)

    def test_n_a_is_never_a_target(self):
        st = steps("a", "b")
        self.assertEqual(sm.resume_index(st, {"a": "n/a", "b": "not applied"}, {}), 1)

    def test_reverted_and_failed_stop_resume(self):
        st = steps("a", "b")
        det = {"a": "not applied", "b": "not applied"}
        self.assertEqual(sm.resume_index(st, det, {"a": "reverted"}), 0)
        self.assertEqual(sm.resume_index(st, det, {"a": "failed"}), 0)

    def test_failed_then_skipped_moves_on(self):
        st = steps("a", "b")
        det = {"a": "not applied", "b": "not applied"}
        self.assertEqual(sm.resume_index(st, det, {"a": "skipped"}), 1)

    def test_saved_progress_stands_in_before_detection(self):
        st = steps("a", "b")
        self.assertEqual(sm.resume_index(st, {}, {}, saved_done={"a"}), 1)
        self.assertEqual(sm.resume_index(st, {}, {}), 0)


class PositionTests(unittest.TestCase):
    def test_numbers_never_exceed_the_count(self):
        st = steps("a", "b", "c", "d")
        det = {"a": "not applied", "b": "n/a", "c": "not applied", "d": "n/a"}
        m = sm.shown_count(st, det)
        self.assertEqual(m, 2)
        for s in st:
            n = sm.position(st, det, s.id)
            if det[s.id] == "n/a":
                self.assertIsNone(n)
            else:
                self.assertTrue(1 <= n <= m, (s.id, n, m))

    def test_a_step_turning_na_changes_the_numbers(self):
        st = steps("a", "b", "c")
        self.assertEqual(sm.position(st, {}, "c"), 3)
        self.assertEqual(sm.position(st, {"b": "n/a"}, "c"), 2)
        self.assertIsNone(sm.position(st, {"b": "n/a"}, "b"))

    def test_unknown_step(self):
        self.assertIsNone(sm.position(steps("a"), {}, "zzz"))


class BootIdTests(unittest.TestCase):
    def test_a_nonexistent_path_is_none_and_a_file_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(sm.read_boot_id(os.path.join(tmp, "nope")))
            path = os.path.join(tmp, "boot_id")
            with open(path, "w") as fh:
                fh.write("abc-123\n")
            self.assertEqual(sm.read_boot_id(path), "abc-123")
            with open(path, "w") as fh:
                fh.write("\n")
            self.assertIsNone(sm.read_boot_id(path))


class PendingFromStateTests(unittest.TestCase):
    IDS = {"a", "b"}

    def test_keeps_only_this_boot_and_known_steps(self):
        state = {"reboot_pending": {"a": "boot1", "b": "boot0", "zzz": "boot1", "c": 5}}
        self.assertEqual(sm.pending_from_state(state, self.IDS, "boot1"), {"a"})
        self.assertEqual(state["reboot_pending"], {"a": "boot1"})            # cleaned in place

    def test_bad_markers_and_an_unreadable_boot_id_give_nothing(self):
        for bad in ("text", ["a"], {"a": 5}, None, 7):
            state = {"reboot_pending": bad}
            self.assertEqual(sm.pending_from_state(state, self.IDS, "boot1"), set(), bad)
            self.assertNotIn("reboot_pending", state)
        state = {"reboot_pending": {"a": "boot1"}}
        self.assertEqual(sm.pending_from_state(state, self.IDS, None), set())
        self.assertNotIn("reboot_pending", state)
        self.assertEqual(sm.pending_from_state({}, self.IDS, "boot1"), set())
        self.assertEqual(sm.pending_from_state("x", self.IDS, "boot1"), set())


class ResumeSkipsPendingTests(unittest.TestCase):
    def test_a_pending_step_is_skipped_before_and_after_detection(self):
        st = steps("a", "b", "c")
        self.assertEqual(sm.resume_index(st, {}, {}, saved_done={"a"}, reboot={"b"}), 2)           # before detection
        detected = {"a": "applied", "b": "not applied", "c": "not applied"}
        self.assertEqual(sm.resume_index(st, detected, {}, saved_done={"a"}, reboot={"b"}), 2)     # after detection
        self.assertEqual(sm.resume_index(st, detected, {}, saved_done={"a"}), 1)                   # without the marker it stops on b


class KernelAfterBootTests(unittest.TestCase):
    def runner(self, rc, out):
        return lambda cmd: (rc, out)

    def test_install_times_parse(self):
        self.assertEqual(sm.kernel_install_times(self.runner(0, "100\n200\n300\n")), [100, 200, 300])

    def test_unknown_answers_are_none(self):
        for rc, out in ((1, "package kernel-core is not installed\n"), (0, ""), (0, "\n"), (0, "100\nabc\n"), (0, "1e5\n")):
            self.assertIsNone(sm.kernel_install_times(self.runner(rc, out)), (rc, out))

    def test_a_missing_or_failing_runner_is_none(self):
        def missing(cmd):
            raise FileNotFoundError("rpm")

        def hangs(cmd):
            raise subprocess.TimeoutExpired(cmd, 10)
        self.assertIsNone(sm.kernel_install_times(missing))
        self.assertIsNone(sm.kernel_install_times(hangs))

    def test_the_rule(self):
        self.assertFalse(sm.kernel_after_boot([100, 200, 300], 500))        # older kernels are kept next to the running one
        self.assertTrue(sm.kernel_after_boot([100, 600], 500))
        self.assertFalse(sm.kernel_after_boot([500], 500))                  # installed at the boot second counts as before
        self.assertTrue(sm.kernel_after_boot([501], 500))
        self.assertIsNone(sm.kernel_after_boot(None, 500))
        self.assertIsNone(sm.kernel_after_boot([], 500))
        self.assertIsNone(sm.kernel_after_boot([100], None))

    def test_boot_time_is_now_minus_uptime(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "uptime")
            with open(path, "w") as fh:
                fh.write("120.50 400.00\n")
            self.assertEqual(sm.boot_time(path, now=1000), 879.5)
            self.assertIsNone(sm.boot_time(os.path.join(tmp, "nope"), now=1000))
            with open(path, "w") as fh:
                fh.write("garbage\n")
            self.assertIsNone(sm.boot_time(path, now=1000))


class TextWizardNeverMarksTests(unittest.TestCase):
    def test_only_the_window_and_the_model_know_the_reboot_marker(self):
        # The text wizard has no reboot card; if it ever starts to write the marker this test says where to look.
        for name in ("wizard.py", "tabify-GalaxyTPS", "core.py"):
            path = os.path.join(ROOT, name)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    self.assertNotIn("reboot_pending", fh.read(), name)


class NoGtkTests(unittest.TestCase):
    def test_imports_without_gi(self):
        r = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.modules['gi']=None; sys.path.insert(0, %r); import step_model" % ROOT],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
