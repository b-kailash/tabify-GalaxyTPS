"""step_model has no GTK: these tests need no display."""
import os
import subprocess
import sys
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


class NoGtkTests(unittest.TestCase):
    def test_imports_without_gi(self):
        r = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.modules['gi']=None; sys.path.insert(0, %r); import step_model" % ROOT],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
