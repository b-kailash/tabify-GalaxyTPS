"""Tests for the second bug-fix round: modes, option validation, elevator, step selection, default
command, markup escaping, background detection, and warning-free windows."""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace

import fakesudo
from test_wizard import ROOT, TOOL, core, make_fake_path, read, wizard

sys.path.insert(0, ROOT)
from detect_pool import DetectPool  # noqa: E402
from textutil import esc  # noqa: E402


def have_gi():
    try:
        import gi  # noqa: F401
    except ImportError:
        return False
    return True


def step(step_id):
    return next(s for s in wizard.load_steps(core, core.load_fixes()) if s.id == step_id)


# ---------------------------------------------------------------------------
# B1: scripts are stored executable in git (read from the index, never from the working tree)
# ---------------------------------------------------------------------------
class GitModeTests(unittest.TestCase):
    EXTRA = ("tabify-GalaxyTPS", "wizard.py", "tools/gen-wizard-doc.py", "steps/app-grid/grid.py")

    def test_scripts_are_stored_executable(self):
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        inside = subprocess.run(["git", "-C", ROOT, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
        if inside.returncode != 0:
            self.skipTest("not a git checkout (for example an exported tarball)")
        listing = subprocess.run(["git", "-C", ROOT, "ls-files", "-s"], capture_output=True, text=True, check=True).stdout
        wrong = []
        for line in listing.splitlines():
            meta, path = line.split("\t", 1)
            mode = meta.split()[0]
            is_script = (re.fullmatch(r"(steps|fixes)/[^/]+/(detect|apply|revert)\.sh", path) is not None
                         or path in self.EXTRA)
            if is_script and mode != "100755":
                wrong.append(f"{path} is {mode}")
        self.assertEqual(wrong, [], "run: git update-index --chmod=+x <file>")


# ---------------------------------------------------------------------------
# B2: option values from the state file are untrusted
# ---------------------------------------------------------------------------
class OptionValidationTests(unittest.TestCase):
    def check(self, step_id, raw):
        notes = []
        return wizard.clean_values(step(step_id), raw, warn=notes.append), notes

    def test_valid_values_pass_unchanged(self):
        raw = {"cache": "5000", "reconnect": "no"}
        values, notes = self.check("vlc", raw)
        self.assertEqual(values["cache"], "5000")
        self.assertEqual(values["reconnect"], "no")
        self.assertEqual(notes, [])

    def test_tampered_choice_becomes_the_default(self):
        values, notes = self.check("vlc", {"cache": "3000; rm -rf /"})
        self.assertEqual(values["cache"], step("vlc").defaults()["cache"])
        self.assertEqual(len(notes), 1)

    def test_wrong_types_become_defaults(self):
        for bad in (None, 5, ["a"], {"x": 1}):
            values, notes = self.check("vlc", {"cache": bad})
            self.assertEqual(values["cache"], step("vlc").defaults()["cache"], bad)
            self.assertEqual(len(notes), 1, bad)

    def test_multi_drops_unknown_items(self):
        values, notes = self.check("remove-software", {"groups": "vm,evil,crash"})
        self.assertEqual(values["groups"], "vm,crash")
        self.assertEqual(len(notes), 1)

    def test_multi_with_only_unknown_items_becomes_the_default(self):
        values, _ = self.check("remove-software", {"groups": "evil,worse"})
        self.assertEqual(values["groups"], step("remove-software").defaults()["groups"])

    def test_multi_empty_selection_is_valid(self):
        values, notes = self.check("remove-software", {"groups": ""})
        self.assertEqual(values["groups"], "")
        self.assertEqual(notes, [])

    def test_removed_option_is_ignored(self):
        values, notes = self.check("vlc", {"cache": "5000", "gone": "x"})
        self.assertNotIn("gone", values)
        self.assertEqual(notes, [])

    def test_whole_options_entry_of_wrong_type(self):
        values, notes = self.check("vlc", "nonsense")
        self.assertEqual(values, step("vlc").defaults())
        self.assertEqual(len(notes), 1)

    def test_the_same_warnings_repeat_on_every_load(self):
        raw = {"cache": "bad"}
        self.assertEqual(self.check("vlc", raw)[1], self.check("vlc", raw)[1])

    def test_state_file_of_wrong_shape_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wizard.json")
            for content in ('[1, 2]', '{"steps": 5}', "not json"):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(content)
                original = wizard.state_path
                wizard.state_path = lambda _core, p=path: p
                try:
                    self.assertEqual(wizard.load_state(core), {"steps": {}}, content)
                finally:
                    wizard.state_path = original


class StateRoutingTests(unittest.TestCase):
    """The text wizard must hand tampered saved options to the steps only after clean_values."""

    def test_text_wizard_cleans_saved_options_before_running_a_step(self):
        seen = []
        saved = (wizard.state_path, wizard.run_step, wizard.detect_step)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wizard.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"steps": {"vlc": {"options": {"cache": "3000; touch /tmp/pwned", "reconnect": ["x"]}}}}, fh)
            wizard.state_path = lambda _core: path
            wizard.detect_step = lambda _core, _step: "not applied"
            wizard.run_step = lambda _core, st, values, *a, **kw: seen.append((st.id, dict(values))) or 0
            args = SimpleNamespace(yes=True, preset="recommended", dry_run=True, force=True, cli=True, only=None, skip=None,
                                   list=False, revert=None)
            try:
                wizard.cmd_wizard_cli(core, args, core.load_fixes(), [step("vlc")])
            finally:
                wizard.state_path, wizard.run_step, wizard.detect_step = saved
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][1], step("vlc").defaults())


class StateOverrideTests(unittest.TestCase):
    """TABPRO_WIZARD_STATE points the wizard at another progress file (tests); never honoured as root."""

    def setUp(self):
        self.saved_env = os.environ.get("TABPRO_WIZARD_STATE")
        self.saved_euid = wizard.os.geteuid

    def tearDown(self):
        wizard.os.geteuid = self.saved_euid
        if self.saved_env is None:
            os.environ.pop("TABPRO_WIZARD_STATE", None)
        else:
            os.environ["TABPRO_WIZARD_STATE"] = self.saved_env

    def test_override_is_the_exact_path_for_a_normal_user(self):
        wizard.os.geteuid = lambda: 1000
        os.environ["TABPRO_WIZARD_STATE"] = "/some/where/state.json"
        self.assertEqual(wizard.state_path(core), "/some/where/state.json")

    def test_override_is_ignored_as_root(self):
        wizard.os.geteuid = lambda: 0
        os.environ["TABPRO_WIZARD_STATE"] = "/some/where/state.json"
        self.assertNotEqual(wizard.state_path(core), "/some/where/state.json")
        self.assertTrue(wizard.state_path(core).endswith(os.path.join(".local", "state", "tabify-GalaxyTPS", "wizard.json")))

    def test_without_the_variable_the_home_path_is_used(self):
        os.environ.pop("TABPRO_WIZARD_STATE", None)
        self.assertTrue(wizard.state_path(core).endswith("wizard.json"))
        self.assertIn(".local", wizard.state_path(core))

    def test_save_to_an_override_creates_no_directories_and_never_chowns(self):
        wizard.os.geteuid = lambda: 1000
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["TABPRO_WIZARD_STATE"] = os.path.join(tmp, "missing-dir", "s.json")
            self.assertFalse(wizard.save_state(core, {"steps": {}}))          # no makedirs for an override
            self.assertFalse(os.path.exists(os.path.join(tmp, "missing-dir")))
            path = os.path.join(tmp, "s.json")
            os.environ["TABPRO_WIZARD_STATE"] = path
            self.assertTrue(wizard.save_state(core, {"steps": {"a": {"result": "done"}}}))
            self.assertEqual(json.loads(read(path)), {"steps": {"a": {"result": "done"}}})

    def test_state_override_is_none_when_the_wizard_sees_euid_zero(self):
        # as root the override is not honoured at all, so a root save goes to the invoking user's home, not the variable
        wizard.os.geteuid = lambda: 0
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["TABPRO_WIZARD_STATE"] = os.path.join(tmp, "s.json")
            self.assertIsNone(wizard.state_override())


# ---------------------------------------------------------------------------
# B7: saving progress reports failure instead of hiding it
# ---------------------------------------------------------------------------
class SaveStateTests(unittest.TestCase):
    def test_returns_true_then_false(self):
        original = wizard.state_path
        try:
            with tempfile.TemporaryDirectory() as tmp:
                wizard.state_path = lambda _core: os.path.join(tmp, "sub", "wizard.json")
                self.assertTrue(wizard.save_state(core, {"steps": {}}))
                self.assertEqual(json.loads(read(os.path.join(tmp, "sub", "wizard.json"))), {"steps": {}})
                blocker = os.path.join(tmp, "file")
                with open(blocker, "w", encoding="utf-8") as fh:
                    fh.write("x")
                wizard.state_path = lambda _core: os.path.join(blocker, "wizard.json")   # a file where a directory is needed
                self.assertFalse(wizard.save_state(core, {"steps": {}}))
        finally:
            wizard.state_path = original


# ---------------------------------------------------------------------------
# B3: a missing sudo or pkexec is a reported failure, not a traceback
# ---------------------------------------------------------------------------
@unittest.skipIf(os.geteuid() == 0, "as root no elevator is used")
class MissingElevatorTests(unittest.TestCase):
    def test_run_fix_returns_127_and_reports(self):
        lines = []
        rc = core.run_fix(step("snapshot"), "apply", elevator="no-such-elevator-xyz", on_output=lines.append)
        self.assertEqual(rc, 127)
        self.assertIn("cannot start", "".join(lines))

    def test_dry_run_does_not_need_the_elevator(self):
        lines = []
        rc = core.run_fix(step("snapshot"), "apply", elevator="no-such-elevator-xyz", dry_run=True, on_output=lines.append)
        self.assertEqual(rc, 0)

    def test_text_wizard_reaches_its_summary_and_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = make_fake_path(tmp, {})                     # bash and basic tools, but no sudo or pkexec
            code = (
                "import sys; sys.path.insert(0, {!r}); sys.dont_write_bytecode = True\n"
                "import importlib.machinery as m, importlib.util as u\n"
                "l = m.SourceFileLoader('core', {!r}); sp = u.spec_from_loader('core', l); c = u.module_from_spec(sp)\n"
                "sys.modules['core'] = c; l.exec_module(c)\n"
                "import wizard\n"
                "wizard.detect_step = lambda core, st: 'not applied'\n"
                "wizard.state_path = lambda core: {!r}\n"
                "st = [s for s in wizard.load_steps(c, c.load_fixes()) if s.id == 'snapshot']\n"
                "a = type('A', (), dict(yes=True, preset='minimal', dry_run=False, force=True, cli=True, only=None, skip=None, list=False, revert=None))()\n"
                "sys.exit(wizard.cmd_wizard_cli(c, a, c.load_fixes(), st))\n"
            ).format(ROOT, TOOL, os.path.join(tmp, "wizard.json"))
            env = {"PATH": fake, "HOME": tmp, "TABPRO_STATE_DIR": tmp}
            r = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("cannot start", r.stdout)
            self.assertIn("Summary", r.stdout)
            self.assertNotIn("Traceback", r.stderr)


# ---------------------------------------------------------------------------
# B6: --only / --skip
# ---------------------------------------------------------------------------
class StepSelectionTests(unittest.TestCase):
    def tool(self, *args):
        return subprocess.run([sys.executable, "-B", TOOL] + list(args), capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_unknown_id_exits_2_on_stderr(self):
        r = self.tool("wizard", "--only", "nosuch", "--list")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown step(s): nosuch", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_unknown_revert_id_also_exits_2(self):
        r = self.tool("wizard", "--revert", "nosuch")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown step(s): nosuch", r.stderr)

    def test_empty_only_or_skip_is_an_error_not_every_step(self):
        for args in (("--only", ""), ("--only", ","), ("--skip", "")):
            r = self.tool("wizard", *args, "--list")
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("needs at least one step id", r.stderr)
            self.assertEqual(r.stdout, "")

    def test_unknown_id_is_an_error_even_in_skip(self):
        self.assertEqual(self.tool("wizard", "--skip", "nosuch", "--list").returncode, 2)

    def test_only_then_skip_with_comma_repeated_and_duplicate_forms(self):
        r = self.tool("wizard", "--only", "vlc,games,vlc", "--only", "repos", "--skip", "games", "--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("vlc", r.stdout)
        self.assertIn("repos", r.stdout)
        self.assertNotIn("games", r.stdout)
        self.assertEqual(r.stdout.count("\n  vlc "), 1)

    @unittest.skipIf(core.hardware_check()[0], "this machine is a TabPro S")
    def test_hardware_only_selection_on_another_machine_runs_nothing(self):
        r = self.tool("wizard", "--only", "audio-speakers", "--cli", "--yes", "--preset", "minimal", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("leaving out the hardware step(s) audio-speakers", r.stderr)
        self.assertIn("Nothing to do", r.stdout)


# ---------------------------------------------------------------------------
# B8: no command means the wizard
# ---------------------------------------------------------------------------
class DefaultCommandTests(unittest.TestCase):
    def run_main(self, argv, display=True):
        seen = []
        original = wizard.cmd_wizard
        wizard.cmd_wizard = lambda c, args, fixes: seen.append(args) or 0
        saved = {k: os.environ.pop(k, None) for k in ("WAYLAND_DISPLAY", "DISPLAY")}
        if display:
            os.environ["WAYLAND_DISPLAY"] = "wayland-test"
        try:
            rc = core.main(argv)
        finally:
            wizard.cmd_wizard = original
            os.environ.pop("WAYLAND_DISPLAY", None)
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v
        return rc, seen

    def test_no_command_runs_the_wizard(self):
        rc, seen = self.run_main([])
        self.assertEqual((rc, len(seen)), (0, 1))
        self.assertEqual(seen[0].cmd, "wizard")

    def test_global_force_still_applies(self):
        _, seen = self.run_main(["--force"])
        self.assertTrue(seen[0].force)

    def test_stray_option_belongs_to_the_wizard(self):
        _, seen = self.run_main(["--dry-run"])
        self.assertTrue(seen[0].dry_run)

    def test_options_with_values_and_no_command_belong_to_the_wizard(self):
        _, seen = self.run_main(["--preset", "recommended", "-y", "--cli", "--dry-run"])
        self.assertEqual((seen[0].preset, seen[0].yes, seen[0].cli, seen[0].dry_run), ("recommended", True, True, True))
        _, seen = self.run_main(["--only", "snapshot", "--list"])
        self.assertEqual((seen[0].only, seen[0].list), (["snapshot"], True))
        _, seen = self.run_main(["--force", "--skip", "games"])
        self.assertTrue(seen[0].force)
        self.assertEqual(seen[0].skip, ["games"])

    def test_explicit_commands_are_unchanged(self):
        _, seen = self.run_main(["wizard", "--cli"])
        self.assertTrue(seen[0].cli)

    def test_explicit_cli_or_dry_run_needs_no_display_or_terminal(self):
        # nobody to ask, but --cli / --dry-run are explicit requests: the wizard runs (stubbed here), no usage text
        saved = {k: os.environ.pop(k, None) for k in ("WAYLAND_DISPLAY", "DISPLAY")}
        original_stdin, original_wizard, seen = sys.stdin, wizard.cmd_wizard, []
        wizard.cmd_wizard = lambda c, args, fixes: seen.append(args) or 0
        try:
            with open(os.devnull, encoding="utf-8") as devnull:
                sys.stdin = devnull
                self.assertEqual(core.main(["--dry-run", "--cli"]), 0)
        finally:
            sys.stdin, wizard.cmd_wizard = original_stdin, original_wizard
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v
        self.assertEqual(len(seen), 1)

    def test_no_display_and_no_terminal_prints_usage_and_exits_2(self):
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        r = subprocess.run([sys.executable, "-B", TOOL], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage:", r.stderr)


# ---------------------------------------------------------------------------
# W1/W2: markup escaping
# ---------------------------------------------------------------------------
class ManualAnchorTests(unittest.TestCase):
    def test_every_step_has_a_heading_the_manual_page_button_can_find(self):
        """The window scrolls docs/WIZARD.md to "<id> - <title>"; the heading must be there as a heading block."""
        headings = {body.replace("`", "") for kind, body in core.md_blocks(core.read_doc(os.path.join(ROOT, "docs", "WIZARD.md")))
                    if kind.startswith("h")}
        for st in wizard.load_steps(core, core.load_fixes()):
            self.assertIn(f"{st.id} - {st.title}", headings, st.id)


class EscapeTests(unittest.TestCase):
    def test_esc(self):
        self.assertEqual(esc("TV & Streaming"), "TV &amp; Streaming")
        self.assertEqual(esc("<b>a</b>"), "&lt;b&gt;a&lt;/b&gt;")
        self.assertEqual(esc("A & B <c>"), "A &amp; B &lt;c&gt;")
        self.assertEqual(esc("&amp;"), "&amp;amp;")          # literal text: escaped once, at the widget
        self.assertEqual(esc(None), "")

    def test_conf_strings_keep_a_plain_ampersand(self):
        confs = [os.path.join(d, n) for base_dir in ("steps", "fixes") for d, _s, files in os.walk(os.path.join(ROOT, base_dir))
                 for n in files if n.endswith(".conf")]
        for path in confs:
            self.assertNotIn("&amp;", read(path), path + ": write a plain &; the window escapes it")

    def test_data_derived_widget_text_is_escaped(self):
        """A raw '&' in a title, subtitle or description reaches libadwaita as markup and logs a warning."""
        # widgets that parse markup: the measured ones from MARKUP_TABLE, plus those that have no property to measure
        widgets = {name for name, parses in MARKUP_TABLE.items() if parses == "True"} | {"PreferencesGroup", "SwitchRow", "ComboRow", "Toast", "StatusPage"}
        setters = {"set_title", "set_subtitle", "set_description"}
        returns_escaped = {"esc", "base_subtitle"}                # base_subtitle() escapes what it returns
        bad_literal = re.compile(r"&(?!(amp|lt|gt|quot|apos|#\d+);)|<")
        problems = []

        def check(node, where):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if bad_literal.search(node.value):
                    problems.append(f"{where}: literal needs escaping: {node.value[:40]!r}")
            elif isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
                if name not in returns_escaped:
                    problems.append(f"{where}: not wrapped in esc()")
            else:
                problems.append(f"{where}: not wrapped in esc()")

        plain_receivers = {"title_widget"}         # Adw.WindowTitle takes plain text (see MarkupTableTests)
        for rel in ("wizard.py", "tabify-GalaxyTPS", "ui_window.py"):
            tree = ast.parse(read(os.path.join(ROOT, rel)))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                recv = node.func.value
                if isinstance(recv, ast.Attribute) and recv.attr in plain_receivers:
                    continue
                where = "%s:%d" % (rel, node.lineno)
                if node.func.attr in widgets:
                    for kw in node.keywords:
                        if kw.arg in ("title", "subtitle", "description"):
                            check(kw.value, where)
                elif node.func.attr in setters and node.args:
                    check(node.args[0], where)
        self.assertEqual(problems, [])

    def test_no_deprecated_message_dialog_outside_the_fallback(self):
        for rel in ("wizard.py", "tabify-GalaxyTPS", "ui_window.py"):
            self.assertNotIn("MessageDialog", read(os.path.join(ROOT, rel)), rel)


# ---------------------------------------------------------------------------
# C6: background detection (no GTK needed)
# ---------------------------------------------------------------------------
def wait_until(predicate, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class DetectPoolTests(unittest.TestCase):
    def setUp(self):
        self.delivered, self.idle_calls = [], []

    def deliver(self, key, status, error):
        self.delivered.append((key, status, error))

    def test_request_does_not_block_and_delivers_later(self):
        release = threading.Event()
        pool = DetectPool(lambda item: (release.wait(5), item)[1], self.deliver)
        pool.request("a", "applied")
        self.assertTrue(pool.busy)                       # the stub is still blocked, the caller is not
        self.assertEqual(self.delivered, [])
        release.set()
        self.assertTrue(wait_until(lambda: self.delivered))
        self.assertEqual(self.delivered, [("a", "applied", None)])
        self.assertTrue(wait_until(lambda: not pool.busy))

    def test_newest_request_wins_and_idle_follows_the_last_one(self):
        release = threading.Event()
        pool = DetectPool(lambda item: (release.wait(5) if item == "slow" else None, item)[1], self.deliver,
                          on_idle=lambda: self.idle_calls.append(1))
        pool.request("k", "slow")
        pool.request("k", "fast")
        self.assertTrue(wait_until(lambda: self.delivered))           # "fast" arrives while "slow" is still running
        self.assertEqual(self.idle_calls, [])                         # not idle yet: one request is outstanding
        release.set()
        self.assertTrue(wait_until(lambda: self.idle_calls))          # the superseded result still ends in one idle call
        self.assertEqual([d[1] for d in self.delivered], ["fast"])
        self.assertEqual(len(self.idle_calls), 1)

    def test_results_after_close_are_dropped(self):
        release, done = threading.Event(), threading.Event()
        def detect(item):
            release.wait(5)
            done.set()
            return item
        pool = DetectPool(detect, self.deliver, on_idle=lambda: self.idle_calls.append(1))
        pool.request("a", "x")
        self.assertFalse(pool.closed)
        pool.close()
        self.assertTrue(pool.closed)
        release.set()
        self.assertTrue(done.wait(5))
        self.assertTrue(wait_until(lambda: not pool.busy))
        time.sleep(0.1)                                  # let a wrongly delivered result show up
        self.assertEqual((self.delivered, self.idle_calls), ([], []))
        pool.request("b", "y")                          # nothing starts after close
        self.assertFalse(pool.busy)

    def test_exception_is_delivered_as_an_error(self):
        def boom(_item):
            raise RuntimeError("no")
        pool = DetectPool(boom, self.deliver)
        pool.request("a", "x")
        self.assertTrue(wait_until(lambda: self.delivered))
        key, status, error = self.delivered[0]
        self.assertIsNone(status)
        self.assertIsInstance(error, RuntimeError)

    def test_a_failing_deliver_callback_does_not_break_the_pool(self):
        seen = []
        def broken(key, *_rest):
            seen.append(key)
            raise RuntimeError("window is gone")
        pool = DetectPool(lambda item: item, broken, on_idle=lambda: self.idle_calls.append(1))
        pool.request("a", "x")
        self.assertTrue(wait_until(lambda: self.idle_calls))         # idle still follows a failed delivery
        pool.request("b", "y")
        self.assertTrue(wait_until(lambda: len(seen) == 2))          # and the pool keeps working


@unittest.skipUnless(have_gi(), "needs PyGObject")
class DetectPoolMainLoopTests(unittest.TestCase):
    """Delivery through a GLib main context, iterated by hand (no display needed)."""

    def setUp(self):
        from gi.repository import GLib
        self.GLib, self.context, self.got = GLib, GLib.MainContext.new(), []
        self.queued = threading.Event()               # set once deliver() has attached its idle source

    def to_main_loop(self, *args):
        source = self.GLib.idle_source_new()
        source.set_callback(lambda *_a: (self.got.append(args), False)[1])
        source.attach(self.context)
        self.queued.set()

    def drain(self):
        while self.context.iteration(False):
            pass

    def test_callback_runs_only_when_the_loop_iterates_after_the_stub_finishes(self):
        release = threading.Event()
        pool = DetectPool(lambda item: (release.wait(5), item)[1], self.to_main_loop)
        pool.request("a", "applied")
        self.drain()                                     # the loop runs while detection is still blocked
        self.assertEqual(self.got, [])
        release.set()
        self.assertTrue(self.queued.wait(5))             # delivery itself, not just busy turning false
        self.drain()
        self.assertEqual(self.got, [("a", "applied", None)])

    def test_callback_after_close_is_dropped(self):
        release, finished = threading.Event(), threading.Event()
        def detect(item):
            release.wait(5)
            return item
        pool = DetectPool(detect, self.to_main_loop, on_idle=finished.set)
        pool.request("a", "applied")
        pool.close()
        release.set()
        self.assertTrue(wait_until(lambda: not pool.busy))
        self.assertFalse(self.queued.wait(0.3))          # nothing was handed to the main loop
        self.drain()
        self.assertEqual(self.got, [])


# ---------------------------------------------------------------------------
# W4/W5: the windows start and close without warnings
# ---------------------------------------------------------------------------
DRIVER = r"""
import os, runpy, sys
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
mode, delay = sys.argv[1], int(sys.argv[2])
if os.environ.get("TEST_WIDTH"):                 # open the window at an explicit width (a mapped window will not shrink)
    _orig = Gtk.Window.set_default_size
    Gtk.Window.set_default_size = lambda self, w, h: _orig(self, int(os.environ["TEST_WIDTH"]), h)
sys.path.insert(0, %(root)r)
import json, threading, time
import ui_window, wizard
DETECT = {}                                       # step id -> status; the shared controllable fake detect
GATE = threading.Event()
GATE.set()
def fake_detect(core, step):
    if os.environ.get("TEST_SLOW_DETECT"):
        time.sleep(3)
    GATE.wait(20)
    return DETECT.get(step.id, "not applied")
wizard.detect_step = fake_detect
def wait_for(cond, timeout=10):
    end = time.time() + timeout
    ctx = GLib.MainContext.default()
    tick = GLib.timeout_add(20, lambda: True)         # wakes a blocking iteration so the condition is looked at often
    try:
        while not cond() and time.time() < end:
            ctx.iteration(True)
    finally:
        GLib.source_remove(tick)
    return cond()
def saved_ids(path=os.environ.get("TABPRO_WIZARD_STATE", "")):
    try:
        with open(path) as fh:
            return sorted(json.load(fh).get("steps", {}))
    except (OSError, ValueError):
        return []
def labels(w):
    return [b.get_label() for b in w.action_buttons]
def sens(w):
    return [b.get_sensitive() for b in w.action_buttons]
def hook_rc(rc, gate=None, calls=None):
    def hook(core, st, values, action="apply", preview=False, elevator="sudo", on_output=None):
        if calls is not None:
            calls.append((st.id, action, preview))
        if gate is not None:
            gate.wait(20)
        on_output("fake output\n")
        if rc == "raise":
            raise RuntimeError("boom")
        return rc
    return hook
if os.environ.get("TEST_BOOT_ID"):
    ui_window.boot_id_hook = lambda: os.environ["TEST_BOOT_ID"]
KERNEL_QUERIES = []
if os.environ.get("TEST_KERNEL"):                # {"times": [install times] or null, "boot": boot time or null}
    _kv = json.loads(os.environ["TEST_KERNEL"])
    ui_window.install_times_hook = lambda: KERNEL_QUERIES.append(threading.current_thread() is threading.main_thread()) or _kv["times"]
    ui_window.boot_time_hook = lambda: _kv["boot"]
if os.environ.get("TEST_GATE"):
    ui_window.gate_enabled = True
def texts(w):
    out = []
    def walk(x):
        if isinstance(x, Gtk.Label):
            out.append(x.get_label())
        c = x.get_first_child()
        while c is not None:
            walk(c)
            c = c.get_next_sibling()
    walk(w.scroller)
    return out
def root_step(w, sid=None):
    return next(s for s in w.steps if s.root and (sid is None or s.id == sid))
def dialog_heading(w):
    d = w.warn_dialog
    return None if d is None else d.get_heading()
polls = [0]
def windows():
    return [w for w in Gtk.Window.list_toplevels() if hasattr(w, "busy")]
def act():
    for w in windows():
        if mode == "guard":
            w.busy = True            # as if a root step were running: closing must ask first
            w.close()
            print("GUARD window_alive=%%s" %% (w in Gtk.Window.list_toplevels() and w.get_visible()), flush=True)
        elif mode == "dialog":
            w.run_with_risk(w.steps[0], False)           # the risk dialog, whatever this machine reports
            print("DIALOG shown=%%s busy=%%s" %% (w.warn_dialog is not None, w.busy), flush=True)
        elif mode == "narrow":
            print("NARROW width=%%s page=%%s collapsed=%%s sidebar=%%s" %% (w.get_width(), w.current_step_id, w.split_view.get_collapsed(),
                                                         w.split_view.get_show_sidebar()), flush=True)
            w.start_steps()
            print("NARROW after-start list_button=%%s sidebar=%%s" %% (w.list_btn.get_visible(), w.split_view.get_show_sidebar()),
                  flush=True)
        elif mode == "wide":
            print("WIDE width=%%s page=%%s collapsed=%%s sidebar=%%s" %% (w.get_width(), w.current_step_id, w.split_view.get_collapsed(),
                                                                w.split_view.get_show_sidebar()), flush=True)
            w.start_steps()
            print("WIDE after-start collapsed=%%s sidebar=%%s" %% (w.split_view.get_collapsed(), w.split_view.get_show_sidebar()),
                  flush=True)
        elif mode == "busyrule":
            step = w.steps[0]
            w.detected[step.id] = "not applied"               # seeded, so the card has its Skip, Preview and Apply
            w.show_step(step)
            w.busy, w.running_id = True, step.id
            w.apply_busy_state()
            print("BUSY list=%%s buttons=%%s limits=%%s locks=%%s" %% (w.listbox.get_sensitive(),
                  [b.get_sensitive() for b in w.action_buttons], w.act_limits.get_enabled(), [x.get_sensitive() for x in w.lock_widgets]), flush=True)
            w.busy, w.running_id = False, None
            w.apply_busy_state()
            print("IDLE list=%%s limits=%%s buttons=%%s locks=%%s" %% (w.listbox.get_sensitive(), w.act_limits.get_enabled(),
                  [b.get_sensitive() for b in w.action_buttons], [x.get_sensitive() for x in w.lock_widgets]), flush=True)
        elif mode == "page":
            print("PAGE %%s resume=%%s" %% (w.current_step_id, getattr(w.resume_step(), "id", None)), flush=True)
        elif mode == "docs":
            step = w.steps[0]
            w.show_limitations()
            wait_for(lambda: False, 0.3)
            print("DOCS limitations=%%s" %% w.nav.get_visible_page().get_title(), flush=True)
            w.nav.pop()
            w.show_manual(step)                       # opened while the first page may still be closing: no duplicate-tag error
            wait_for(lambda: False, 0.3)
            print("DOCS manual=%%s" %% w.nav.get_visible_page().get_title(), flush=True)
            w.nav.pop()
            wait_for(lambda: False, 0.5)
            print("DOCS back=%%s" %% w.nav.get_visible_page().get_title(), flush=True)
        elif mode == "preset":
            w.set_preset("minimal")
            w.set_preset("recommended")
            print("PRESET busy=%%s page=%%s results=%%s" %% (w.busy, w.current_step_id, w.results), flush=True)
        elif mode == "skipfail":
            step = w.steps[0]
            ui_window.run_step_hook = hook_rc(1)
            w.run(step, "apply", False)
            wait_for(lambda: not w.busy)
            print("FAILED results=%%s" %% w.results.get(step.id), flush=True)
            w.skip(step)
            print("SKIPPED results=%%s resume=%%s" %% (w.results.get(step.id), w.resume_step().id), flush=True)
        elif mode == "raising":
            step = w.steps[0]
            ui_window.run_step_hook = hook_rc("raise")
            w.run(step, "apply", False)
            ok = wait_for(lambda: not w.busy)
            print("RAISED idle=%%s results=%%s saved=%%s" %% (ok, w.results.get(step.id), saved_ids()), flush=True)
        elif mode == "buttons":
            step = w.steps[0]
            out = {}
            for status in ("not applied", "applied", "n/a", "error"):
                w.detected[step.id] = status
                w.show_step(step)
                out[status] = (labels(w), sens(w))
            w.detected.pop(step.id)
            w.show_step(step)
            out["checking"] = (labels(w), sens(w))
            for k, v in out.items():
                print("BUTTONS %%s %%s %%s" %% (k.replace(" ", "_"), "|".join(v[0]), v[1]), flush=True)
            DETECT[step.id] = "error"
            w.recheck(step)
            wait_for(lambda: w.detected.get(step.id) == "error")
            print("RECHECK1 %%s" %% "|".join(labels(w)), flush=True)
            DETECT[step.id] = "not applied"
            w.recheck(step)
            wait_for(lambda: w.detected.get(step.id) == "not applied")
            print("RECHECK2 %%s" %% "|".join(labels(w)), flush=True)
        elif mode == "applieduntilrefresh":
            step = w.steps[0]
            ui_window.run_step_hook = hook_rc(0)
            GATE.clear()                       # detection after the run stays pending
            w.run(step, "apply", False)
            wait_for(lambda: not w.busy)
            print("AFTERRUN labels=%%s sensitive=%%s" %% ("|".join(labels(w)), sens(w)), flush=True)
            GATE.set()
            wait_for(lambda: w.detected.get(step.id) is not None)
            print("REFRESHED labels=%%s" %% "|".join(labels(w)), flush=True)
        elif mode == "lastnext":
            for s_ in w.steps:
                w.detected[s_.id] = "not applied"
            last = w.steps[-1]
            w.show_step(last)
            w.go_next(last)
            print("LASTNEXT page=%%s" %% w.current_step_id, flush=True)
            w.detected[w.steps[1].id] = "n/a"
            w.show_step(w.steps[0])
            w.go_next(w.steps[0])
            print("SKIPNA page=%%s expect=%%s" %% (w.current_step_id, w.steps[2].id), flush=True)
        elif mode == "na":
            step = w.steps[0]
            w.detected[step.id] = "not applied"
            w.show_step(step)
            first = w.title_widget.get_subtitle()
            w.detected[step.id] = "n/a"
            w.update_chrome()
            print("NA before=%%r after=%%r dots=%%s" %% (first, w.title_widget.get_subtitle(), w.dots.get_visible()), flush=True)
        elif mode == "subtitle":
            step = w.steps[0]
            gate = threading.Event()
            ui_window.run_step_hook = hook_rc(0, gate)
            w.show_step(step)
            w.run(step, "apply", False)
            w.update_chrome()
            w.on_detect_idle()
            print("SUBTITLE %%s" %% w.title_widget.get_subtitle(), flush=True)
            gate.set()
            wait_for(lambda: not w.busy)
        elif mode == "collapsed":
            w.show_step(w.steps[0])
            print("COLLAPSED_START collapsed=%%s" %% w.split_view.get_collapsed(), flush=True)
            w.on_collapsed_changed(True)
            print("COLLAPSED sidebar=%%s" %% w.split_view.get_show_sidebar(), flush=True)
            w.on_collapsed_changed(False)
            print("WIDENED sidebar=%%s" %% w.split_view.get_show_sidebar(), flush=True)
        elif mode in ("closeanyway", "closeanyway-revert"):
            step = w.steps[0]
            gate = threading.Event()
            action = "apply" if mode == "closeanyway" else "revert"
            if action == "revert":
                w.state.setdefault("steps", {})[step.id] = {"options": {}, "time": "t", "result": "done"}
                wizard.save_state(w.core, w.state)
            ui_window.run_step_hook = hook_rc(0, gate)
            w.run(step, action, False)
            w.close()                                          # asks first
            print("ASKED dialog=%%s alive=%%s" %% (w.dialog_open(), w.get_visible()), flush=True)
            w.answer_dialog("wait")
            print("KEPT busy=%%s dialog=%%s alive=%%s" %% (w.busy, w.dialog_open(), w.get_visible()), flush=True)
            w.close()
            w.answer_dialog("close")
            gate.set()
            wait_for(lambda: not w.held and not w.busy)
            print("CLOSED %%s saved=%%s" %% (action, saved_ids()), flush=True)
        elif mode == "savefail-reboot":
            toasts = []
            _add = w.toasts.add_toast
            w.toasts.add_toast = lambda t: (toasts.append(t.get_title()), _add(t))[1]
            wizard.save_state = lambda *a, **k: False
            ui_window.quit_hook = lambda: None
            ui_window.reboot_command = ["true"]
            w.reboot.add(w.steps[0].id)
            w.show_finish()
            w.reboot_now()
            print("SAVEFAIL toasts=%%s" %% toasts, flush=True)
        elif mode.startswith("reboot-"):
            kind = mode.split("-", 1)[1]
            quits = []
            ui_window.quit_hook = lambda: quits.append(1)
            ui_window.reboot_command = {"ok": ["true"], "fail": ["false"], "missing": ["/nonexistent/reboot"],
                                        "timeout": ["sleep", "5"]}[kind]
            if kind == "timeout":
                ui_window.REBOOT_TIMEOUT = 1
            w.reboot.add(w.steps[0].id)                        # a step that needs a reboot: the finish page offers the button
            w.show_finish()
            w.reboot_now()
            during = (w.rebooting, w.listbox.get_sensitive(), sens(w))
            w.close()                                          # the guard covers a reboot in progress
            print("REBOOTING flag=%%s list=%%s buttons=%%s guard_dialog=%%s" %% (during + (w.dialog_open(),)), flush=True)
            w.answer_dialog("wait")
            wait_for(lambda: not w.rebooting, 15)
            print("REBOOTED %%s quits=%%s rebooting=%%s list=%%s buttons=%%s" %% (kind, len(quits), w.rebooting, w.listbox.get_sensitive(), sens(w)), flush=True)
        elif mode == "startpage":
            gate = threading.Event()
            ui_window.run_step_hook = hook_rc(0, gate)
            app = w.get_application()
            shown = []
            _add = w.toasts.add_toast
            w.toasts.add_toast = lambda t: (shown.append(t.get_title()), _add(t))[1]
            w.show_step(w.steps[-1])
            w.run(w.steps[-1], "apply", False)
            app.activate_action("start-page", GLib.Variant.new_string("hardware"))
            wait_for(lambda: False, 0.5)
            print("BUSY_LAUNCH page=%%s last=%%s toasts=%%s" %% (w.current_step_id, w.steps[-1].id, shown), flush=True)
            gate.set()
            wait_for(lambda: not w.busy)
            w.show_step(w.steps[-1])
            app.activate_action("start-page", GLib.Variant.new_string("hardware"))
            wait_for(lambda: w.current_step_id != w.steps[-1].id, 3)
            first_hw = next((s_.id for s_ in w.steps if s_.phase == wizard.HARDWARE_PHASE), w.steps[0].id)
            print("IDLE_LAUNCH page=%%s expect=%%s" %% (w.current_step_id, first_hw), flush=True)
        elif mode == "runrevert":
            step = next(s for s in w.steps if os.path.isfile(s.script("revert")))
            calls = []
            def hook(core, st, values, action="apply", preview=False, elevator="sudo", on_output=None):
                calls.append((st.id, action, preview))
                on_output("fake output\n")
                return 0
            ui_window.run_step_hook = hook
            def phase2():
                print("APPLIED results=%%s saved=%%s" %% (w.results.get(step.id), step.id in w.state.get("steps", {})), flush=True)
                w.run(step, "revert", False)
                GLib.timeout_add(1500, phase3)
                return False
            def phase3():
                print("REVERTED results=%%s saved=%%s calls=%%s" %% (w.results.get(step.id), step.id in w.state.get("steps", {}),
                      calls), flush=True)
                w.run(step, "apply", True)
                GLib.timeout_add(1000, phase4)
                return False
            def phase4():
                print("PREVIEW results=%%s calls=%%s" %% (w.results.get(step.id), calls[-1]), flush=True)
                GLib.timeout_add(300, finish)
                return False
            w.run(step, "apply", False)
            GLib.timeout_add(1500, phase2)
        elif mode.startswith("pw-"):
            kind = mode[3:]
            import elevate
            step = root_step(w, "smt")
            calls = []
            ui_window.run_step_hook = hook_rc(0, None, calls)
            PW = open(os.path.join(os.environ["FAKE_DIR"], "password"), encoding="utf-8").read()
            def asking():
                return w.warn_dialog is not None and w.password_entry is not None and dialog_heading(w) == "Administrator password"
            def type_in(text, rid="ok"):
                w.password_entry.set_text(text)
                w.answer_dialog(rid)
            if kind == "passwordless":
                print("PRIME", elevate.prime(PW).code, flush=True)
                w.run(step, "apply", False)
                wait_for(lambda: calls and not w.busy)
                print("PASSWORDLESS dialog=%%s calls=%%s results=%%s" %% (w.warn_dialog is not None, len(calls), w.results.get(step.id)), flush=True)
            elif kind in ("ok", "busy"):
                w.show_step(step)
                w.run(step, "apply", False)
                wait_for(asking)
                print("ASKING busy=%%s list=%%s buttons=%%s limits=%%s calls=%%s" %% (w.busy, w.listbox.get_sensitive(), sens(w), w.act_limits.get_enabled(), len(calls)), flush=True)
                w.run(step, "apply", False)                       # a second start while asking is ignored
                if kind == "busy":
                    # libadwaita keeps a window's close request back while a dialog shows, so the handler is called directly
                    ret = w.on_close_request(w)
                    print("CLOSEDASKING ret=%%s busy=%%s authing=%%s calls=%%s saved=%%s" %% (ret, w.busy, w.authing, len(calls), saved_ids()), flush=True)
                else:
                    type_in(PW)
                    wait_for(lambda: calls and not w.busy)
                    print("OK calls=%%s results=%%s wrong=%%s dialog=%%s saved=%%s" %% (len(calls), w.results.get(step.id), w.wrong_passwords, w.warn_dialog is not None, saved_ids()), flush=True)
                    buf = w.log_for(step.id)
                    with open(os.environ["TABPRO_WIZARD_STATE"], encoding="utf-8") as fh:
                        state_text = fh.read()
                    print("LEAKCHECK log=%%s state=%%s title=%%s" %% (PW in buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False), PW in state_text, PW in w.title_widget.get_subtitle()), flush=True)
            elif kind == "primeclose":
                w.run(step, "apply", False)
                wait_for(asking)
                type_in(PW)
                wait_for(lambda: open(os.path.join(os.environ["FAKE_DIR"], "calls")).read().count("-S") == 1, 5)
                import elevate as _el
                running = _el._child is not None
                ret = w.on_close_request(w)                        # the prime is hanging: the close request kills it and asks nothing
                wait_for(lambda: _el._child is None, 5)
                print("PRIMECLOSE running=%%s ret=%%s authing=%%s busy=%%s child_gone=%%s calls=%%s saved=%%s" %% (running, ret, w.authing, w.busy, _el._child is None, len(calls), saved_ids()), flush=True)
            elif kind == "empty":
                w.run(step, "apply", False)
                wait_for(asking)
                print("EMPTY confirm_enabled=%%s" %% w.warn_dialog.get_response_enabled("ok"), flush=True)
                w.password_entry.set_text("x")
                print("TYPED confirm_enabled=%%s" %% w.warn_dialog.get_response_enabled("ok"), flush=True)
                w.password_entry.set_text("")
                w.answer_dialog("ok")                              # an empty answer re-asks and is not a try
                wait_for(lambda: asking() and w.authing)
                print("EMPTYANSWER wrong=%%s asking=%%s" %% (w.wrong_passwords, asking()), flush=True)
                w.answer_dialog("cancel")
            elif kind == "cancel":
                w.show_step(step)
                w.run(step, "apply", False)
                wait_for(asking)
                type_in("", "cancel")
                wait_for(lambda: not w.busy)
                print("CANCELLED busy=%%s buttons=%%s calls=%%s wrong=%%s saved=%%s results=%%s" %% (w.busy, sens(w), len(calls), w.wrong_passwords, saved_ids(), w.results.get(step.id)), flush=True)
            elif kind == "wrong-then-right":
                w.run(step, "apply", False)
                wait_for(asking)
                type_in("nope")
                wait_for(lambda: w.wrong_passwords == 1 and asking())
                print("WRONG1 wrong=%%s reasked=%%s" %% (w.wrong_passwords, asking()), flush=True)
                print("WRONGNOTE %%s" %% w.warn_dialog.get_body().replace(chr(10), " "), flush=True)
                type_in(PW)
                wait_for(lambda: calls and not w.busy)
                print("RIGHT calls=%%s wrong=%%s results=%%s" %% (len(calls), w.wrong_passwords, w.results.get(step.id)), flush=True)
            elif kind == "two-wrong":
                clock = [1000.0]
                ui_window.now_hook = lambda: clock[0]
                w.run(step, "apply", False)
                wait_for(asking)
                type_in("nope")
                wait_for(lambda: w.wrong_passwords == 1 and asking())
                type_in("nope2")
                wait_for(lambda: w.wrong_passwords == 2 and dialog_heading(w) == "Cannot get administrator rights")
                print("TWOWRONG heading=%%s busy=%%s calls=%%s" %% (dialog_heading(w), w.busy, len(calls)), flush=True)
                w.answer_dialog("ok")
                w.run(step, "apply", False)                        # no third try, and no password dialog
                wait_for(lambda: dialog_heading(w) == "Cannot get administrator rights")
                print("REFUSED asking=%%s heading=%%s calls=%%s busy=%%s" %% (asking(), dialog_heading(w), len(calls), w.busy), flush=True)
                print("STAMPED %%s" %% (w.locked_at == 1000.0), flush=True)
                w.answer_dialog("ok")
                clock[0] += 601                                    # the second-wrong-password path stamped the time: it decays
                w.run(step, "apply", False)
                wait_for(asking)
                print("LIFTED asking=%%s wrong=%%s" %% (asking(), w.wrong_passwords), flush=True)
                w.answer_dialog("cancel")
            elif kind in ("preview-update", "preview-fix", "preview-expiry"):
                if kind == "preview-fix":
                    pstep = next(s for s in w.steps if s.phase == wizard.HARDWARE_PHASE)
                else:
                    pstep = next(s for s in w.steps if s.id == "system-update")
                print("KIND %%s root=%%s kind=%%s" %% (kind, pstep.root, pstep.kind), flush=True)
                if kind == "preview-expiry":
                    print("PRIME", elevate.prime(PW).code, flush=True)
                    def lone(core, st, values, action="apply", preview=False, elevator="sudo", on_output=None):
                        on_output("sudo: a password is required\n")
                        return 1
                    ui_window.run_step_hook = lone
                w.run(pstep, "apply", True)                        # a preview
                if kind == "preview-update":
                    wait_for(asking)
                    print("PREVIEWASK asking=%%s busy=%%s calls=%%s" %% (asking(), w.busy, len(calls)), flush=True)
                    type_in(PW)
                    wait_for(lambda: calls and not w.busy)
                    print("PREVIEWRAN calls=%%s %%s" %% (len(calls), calls[0]), flush=True)
                elif kind == "preview-fix":
                    wait_for(lambda: calls and not w.busy)
                    print("PREVIEWFIX asking=%%s calls=%%s %%s" %% (asking(), len(calls), calls[0]), flush=True)
                else:
                    wait_for(lambda: not w.busy and not w.authing)
                    buf = w.log_for(pstep.id)
                    wait_for(lambda: "expired" in buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False), 3)
                    log = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
                    print("PREVIEWEXPIRED expired=%%s failed_line=%%s" %% ("expired" in log, "preview failed" in log), flush=True)
            elif kind in ("raise-check", "raise-prime"):
                CANARY = "canary\ud800word"
                secret = RuntimeError("could not encode " + CANARY)
                def boom(*a):
                    raise secret
                if kind == "raise-check":
                    elevate.check = boom
                else:
                    elevate.prime = boom
                w.run(step, "apply", False)
                if kind == "raise-prime":
                    wait_for(asking)
                    type_in("canary-typed")
                wait_for(lambda: dialog_heading(w) == "Cannot get administrator rights")
                body = w.warn_dialog.get_body()
                print("GUARD %%s busy=%%s authing=%%s wrong=%%s calls=%%s fixed=%%s leaked=%%s entry=%%r" %% (
                    kind, w.busy, w.authing, w.wrong_passwords, len(calls), "Something went wrong while checking sudo" in body,
                    "canary" in body or "encode" in body, w.password_entry.get_text() if w.password_entry else ""), flush=True)
                w.answer_dialog("ok")
            elif kind == "decay":
                clock = [1000.0]
                ui_window.now_hook = lambda: clock[0]
                refused = lambda: dialog_heading(w) == "Cannot get administrator rights"
                w.lock_out()                                       # what a locked result or a second wrong password does
                w.run(step, "apply", False)
                wait_for(refused)
                print("DECAY1 asking=%%s wrong=%%s body=%%s" %% (asking(), w.wrong_passwords, "at least 10 minutes" in w.warn_dialog.get_body()), flush=True)
                w.answer_dialog("ok")
                clock[0] += 599
                w.run(step, "apply", False)
                wait_for(refused)
                print("DECAY2 asking=%%s wrong=%%s" %% (asking(), w.wrong_passwords), flush=True)
                w.answer_dialog("ok")
                clock[0] += 2                                      # 601 s after the stamp
                w.run(step, "apply", False)
                wait_for(asking)
                print("DECAY3 asking=%%s wrong=%%s stamp=%%s" %% (asking(), w.wrong_passwords, w.locked_at), flush=True)
                type_in(PW)
                wait_for(lambda: calls and not w.busy)
                print("DECAY4 calls=%%s wrong=%%s stamp=%%s" %% (len(calls), w.wrong_passwords, w.locked_at), flush=True)
            elif kind in ("notallowed", "weird", "locked", "notimestamp", "restricted"):
                clock = [1000.0]
                ui_window.now_hook = lambda: clock[0]
                w.run(step, "apply", False)
                wait_for(lambda: dialog_heading(w) == "Cannot get administrator rights" or asking())
                if asking():
                    type_in("bad" if kind == "locked" else PW)
                    wait_for(lambda: dialog_heading(w) == "Cannot get administrator rights")
                print("REFUSE %%s heading=%%s calls=%%s busy=%%s body=%%s" %% (kind, dialog_heading(w), len(calls), w.busy, w.warn_dialog.get_body().replace(chr(10), " ")), flush=True)
                w.answer_dialog("ok")
                if kind == "locked":                               # the locked result stamped the time too
                    print("LOCKSTAMP %%s wrong=%%s" %% (w.locked_at == 1000.0, w.wrong_passwords), flush=True)
                    clock[0] += 601
                    w.run(step, "apply", False)
                    wait_for(asking)
                    print("LOCKLIFT asking=%%s wrong=%%s" %% (asking(), w.wrong_passwords), flush=True)
                    w.answer_dialog("cancel")
            elif kind == "expiry":
                print("PRIME", elevate.prime(PW).code, flush=True)
                def lone(core, st, values, action="apply", preview=False, elevator="sudo", on_output=None):
                    on_output("sudo: a password is required\n")
                    return 1
                def after_work(core, st, values, action="apply", preview=False, elevator="sudo", on_output=None):
                    on_output("installing things\n")
                    on_output("sudo: a password is required\n")
                    return 1
                ui_window.run_step_hook = lone
                w.run(step, "apply", False)
                wait_for(lambda: not w.busy and not w.authing)
                wait_for(lambda: "expired" in w.log_for(step.id).get_text(w.log_for(step.id).get_start_iter(), w.log_for(step.id).get_end_iter(), False), 3)
                log = w.log_for(step.id).get_text(w.log_for(step.id).get_start_iter(), w.log_for(step.id).get_end_iter(), False)
                print("EXPIRED expired=%%s results=%%s" %% ("expired" in log, w.results.get(step.id)), flush=True)
                ui_window.run_step_hook = after_work
                w.run(step, "apply", False)
                wait_for(lambda: not w.busy and w.results.get(step.id) == "failed")
                log = w.log_for(step.id).get_text(w.log_for(step.id).get_start_iter(), w.log_for(step.id).get_end_iter(), False)
                print("ORDINARY expired=%%s results=%%s" %% ("expired" in log, w.results.get(step.id)), flush=True)
                plain = next((s for s in w.steps if not s.root), None)          # a step that never needed sudo
                print("NONROOT found=%%s" %% (plain is not None), flush=True)
                ui_window.run_step_hook = lone
                w.run(plain, "apply", False)
                wait_for(lambda: not w.busy and w.results.get(plain.id) == "failed")
                log = w.log_for(plain.id).get_text(w.log_for(plain.id).get_start_iter(), w.log_for(plain.id).get_end_iter(), False)
                print("NONROOTRESULT expired=%%s results=%%s" %% ("expired" in log, w.results.get(plain.id)), flush=True)
        elif mode.startswith("pwreboot-"):
            kind = mode.split("-", 1)[1]
            quits = []
            ui_window.quit_hook = lambda: quits.append(1)
            PW = open(os.path.join(os.environ["FAKE_DIR"], "password"), encoding="utf-8").read()
            w.reboot.add(w.steps[0].id)
            w.show_finish()
            w.reboot_now()
            if kind == "allowed" or kind == "other":
                wait_for(lambda: not w.rebooting, 10)
                print("REBOOT %%s quits=%%s rebooting=%%s dialog=%%s" %% (kind, len(quits), w.rebooting, w.warn_dialog is not None), flush=True)
            else:
                wait_for(lambda: w.warn_dialog is not None, 10)
                print("AUTH rebooting=%%s busy=%%s heading=%%s" %% (w.rebooting, w.busy, dialog_heading(w)), flush=True)
                if kind == "cancel":
                    w.password_entry.set_text("")
                    w.answer_dialog("cancel")
                    wait_for(lambda: not w.rebooting, 5)
                    print("CANCELREBOOT rebooting=%%s buttons=%%s quits=%%s" %% (w.rebooting, sens(w), len(quits)), flush=True)
                else:
                    w.password_entry.set_text(PW)
                    w.answer_dialog("ok")
                    wait_for(lambda: not w.rebooting, 10)
                    print("REBOOT %%s quits=%%s rebooting=%%s" %% (kind, len(quits), w.rebooting), flush=True)
        elif mode == "handover":
            import subprocess
            first_hw = next((s_.id for s_ in w.steps if s_.phase == wizard.HARDWARE_PHASE), w.steps[0].id)
            w.show_step(w.steps[-1])
            p = subprocess.Popen([sys.executable, "-B", %(tool)r, "--force", "gui"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            wait_for(lambda: w.current_step_id == first_hw, 15)
            out, err = p.communicate(timeout=30)
            print("HANDOVER page=%%s expect=%%s rc=%%s" %% (w.current_step_id, first_hw, p.returncode), flush=True)
            p = subprocess.Popen([sys.executable, "-B", %(tool)r, "--force", "gui", "--only", "snapshot"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            wait_for(lambda: p.poll() is not None, 15)
            out, err = p.communicate(timeout=30)
            print("NOTICE %%s" %% out.strip(), flush=True)
        elif mode == "confirmrevert":
            calls = []
            def hook(core, st, values, action="apply", preview=False, elevator="sudo", on_output=None):
                calls.append((st.id, action, preview, dict(values) == st.defaults()))
                on_output("fake output\n")
                return 0
            ui_window.run_step_hook = hook
            step = next(s_ for s_ in w.steps if os.path.isfile(s_.script("revert")) and s_.options)
            DETECT[step.id] = "applied"
            w.values[step.id] = dict(w.values[step.id], **{step.options[0].name: step.options[0].choices[-1][0]})   # not the defaults
            w.detected[step.id] = "applied"
            w.show_step(step)
            w.confirm_revert(step)
            print("REVERTASK dialog=%%s" %% (w.warn_dialog is not None), flush=True)
            w.answer_dialog("go")
            wait_for(lambda: calls and not w.busy)
            print("REVERTED calls=%%s results=%%s" %% (calls, w.results.get(step.id)), flush=True)
            wait_for(lambda: w.detected.get(step.id) is not None)
            print("ROW %%s" %% [r.label for r in w.rows() if r.step_id == step.id][0], flush=True)
        elif mode == "riskonce":
            calls = []
            ui_window.run_step_hook = hook_rc(0, None, calls)
            a, b = w.steps[0], w.steps[1]
            w.run_with_risk(a, False)
            print("RISK first dialog=%%s" %% (w.warn_dialog is not None), flush=True)
            w.answer_dialog("go")
            wait_for(lambda: calls and not w.busy)
            w.run_with_risk(b, False)
            asked = w.warn_dialog is not None
            wait_for(lambda: len(calls) == 2 and not w.busy)
            print("RISK second dialog=%%s calls=%%s" %% (asked, len(calls)), flush=True)
        elif mode == "buttonlists":
            plain = w.steps[0]                                    # every shipped step has a revert script: pretend this one has none
            again = next(s_ for s_ in w.steps if os.path.isfile(s_.script("revert")) and s_.oneshot and not s_.options)
            real_has_script = w.has_script
            w.has_script = lambda st, name: False if st.id == plain.id else real_has_script(st, name)
            for st_ in (plain, again):
                w.detected[st_.id] = "applied"
                w.show_step(st_)
                print("LIST %%s %%s" %% (st_.id, "|".join(labels(w))), flush=True)
        elif mode == "nontab":
            print("NONTAB page=%%s first=%%s banner=%%s" %% (w.current_step_id, w.steps[0].id, [t for t in texts(w) if "not a Galaxy TabPro S" in t]), flush=True)
        elif mode == "rebootoffers":
            out = {}
            w.show_finish(); out["finish_none"] = labels(w)
            w.show_all_set(); out["allset_none"] = labels(w)
            w.reboot.add(w.steps[0].id)
            w.show_finish(); out["finish_pending"] = labels(w)
            w.show_all_set(); out["allset_pending"] = labels(w)
            for k, v in out.items():
                print("OFFER %%s %%s" %% (k, "|".join(v)), flush=True)
        elif mode == "pending":
            step = next(s for s in w.steps if s.id == "smt")
            calls = []
            ui_window.run_step_hook = hook_rc(0, None, calls)
            w.show_step(step)
            w.run(step, "apply", False)
            wait_for(lambda: calls and not w.busy)
            wait_for(lambda: w.detected.get(step.id) is not None)
            print("PENDING labels=%%s sens=%%s reboot=%%s" %% ("|".join(labels(w)), sens(w), sorted(w.reboot)), flush=True)
            print("PENDINGTEXT %%s" %% " / ".join(t for t in texts(w) if "Reboot" in t or "Applied" in t), flush=True)
            print("STATE pending=%%s resume=%%s" %% (w.state.get("reboot_pending"), getattr(w.resume_step(), "id", None)), flush=True)
            ui_window.run_step_hook = hook_rc(1, None, calls)
            w.run(step, "apply", False)
            wait_for(lambda: len(calls) == 2 and not w.busy)
            wait_for(lambda: w.detected.get(step.id) is not None)
            print("PENDINGFAIL labels=%%s results=%%s texts=%%s" %% ("|".join(labels(w)), w.results.get(step.id), " / ".join(t for t in texts(w) if "Failed" in t)), flush=True)
            ui_window.run_step_hook = hook_rc(0, None, calls)
            w.run(step, "revert", False)
            wait_for(lambda: len(calls) == 3 and not w.busy)
            wait_for(lambda: w.detected.get(step.id) is not None)
            print("PENDINGREVERT texts=%%s" %% " / ".join(t for t in texts(w) if "Reverted" in t), flush=True)
            w.go_next(step)
            print("LATER page=%%s" %% w.current_step_id, flush=True)
        elif mode == "relaunch":
            step = next(s for s in w.steps if s.id == "smt")
            w.show_step(step)
            print("RELAUNCH page=%%s reboot=%%s labels=%%s resume=%%s" %% (w.current_step_id, sorted(w.reboot), "|".join(labels(w)), getattr(w.resume_step(), "id", None)), flush=True)
            w.show_all_set()
            print("ALLSET labels=%%s" %% "|".join(labels(w)), flush=True)
        elif mode in ("kernelnew", "kernelsame", "kernelsmt"):
            step = next(s for s in w.steps if s.id == ("smt" if mode == "kernelsmt" else "system-update"))
            calls = []
            ui_window.run_step_hook = hook_rc(0, None, calls)
            DETECT[step.id] = "applied"
            w.show_step(step)
            w.run(step, "apply", False)
            wait_for(lambda: calls and not w.busy)
            wait_for(lambda: w.detected.get(step.id) == "applied")
            print("UPDATE labels=%%s reboot=%%s pending=%%s newkernel=%%s" %% ("|".join(labels(w)), sorted(w.reboot), w.state.get("reboot_pending"), w.new_kernel), flush=True)
            print("UPDATETEXT %%s" %% " / ".join(t for t in texts(w) if "kernel" in t), flush=True)
            print("QUERIES %%s ONMAIN %%s" %% (len(KERNEL_QUERIES), KERNEL_QUERIES), flush=True)
            hw = next(s for s in w.steps if s.phase == wizard.HARDWARE_PHASE)
            w.show_step(hw)
            print("HARDWARE %%s" %% " / ".join(t for t in texts(w) if "kernel" in t), flush=True)
    if mode not in ("plain", "guard", "dialog", "narrow", "wide", "busyrule", "runrevert"):
        GLib.timeout_add(300, finish)                 # the mode is done: close now, not at a fixed time
    return False
def finish():
    for w in windows():
        d = w.get_visible_dialog() if hasattr(w, "get_visible_dialog") else None
        if d is not None:
            d.force_close()                          # a window with a dialog showing does not close
        w.busy = False
        w.close_confirmed = True
        w.close()
    for w in Gtk.Window.list_toplevels():
        w.close()
    return False
def poll():
    polls[0] += 1
    found = windows()
    if not found:
        if polls[0] > 300:           # 15 s without a window: fail now, not at the test timeout
            print("NO WINDOW", flush=True)
            os._exit(3)
        return True
    if mode == "midflight":
        print("MIDFLIGHT busy=%%s" %% found[0].pool.busy, flush=True)   # detection is slowed by the fake bash
        found[0].close()
        GLib.timeout_add(1500, finish)
    else:
        GLib.timeout_add(delay, act)
        GLib.timeout_add(delay + (1500 if mode in ("plain", "guard", "dialog", "narrow", "wide", "busyrule") else 40000), finish)
    return False
GLib.timeout_add(50, poll)
sys.argv = ["tabify-GalaxyTPS"] + sys.argv[3:]
if mode == "nontab":     # hermetic: whatever machine this runs on, its DMI id is not read
    import builtins
    _open = builtins.open
    def _no_dmi(path, *a, **k):
        if str(path).startswith("/sys/class/dmi/id/"):
            raise FileNotFoundError(path)
        return _open(path, *a, **k)
    builtins.open = _no_dmi
runpy.run_path(%(tool)r, run_name="__main__")
"""
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALLOWED = (re.compile(r"gdk_frame_timings_presented"),)
BUS_NOISE = (re.compile(r"xdg-desktop-portal|atk-bridge|org\.a11y\.Bus"),)       # only the test that runs a private session bus
SUSPECT = re.compile(r"Warning|WARNING|Gtk-|Gdk-|Adwaita-|Traceback", re.I)


def have_display():
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        return False
    probe = subprocess.run([sys.executable, "-c", "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')"],
                           capture_output=True)
    return probe.returncode == 0


MARKUP_PROBE = r"""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk
Adw.init()
t = "A & B <c>"
print("ActionRow", Adw.ActionRow(title=t).get_use_markup())
print("ExpanderRow", Adw.ExpanderRow(title=t).get_use_markup())
print("Banner", Adw.Banner(title=t).get_use_markup())


def labels(widget):
    found, child = [], widget.get_first_child()
    while child:
        if isinstance(child, Gtk.Label):
            found.append(child)
        found += labels(child)
        child = child.get_next_sibling()
    return found


# WindowTitle: measured on the labels it renders (a stored property is always the raw string and proves nothing).
title_labels = labels(Adw.WindowTitle(title=t, subtitle=t))
assert len(title_labels) == 2, title_labels
print("WindowTitle", any(label.get_use_markup() for label in title_labels))
"""

# The expected table, one meaning for every value: "True" = the widget parses its text as markup (so needs esc()),
# "False" = it shows the text as given (never esc()). The static esc() rule above reads it.
MARKUP_TABLE = {"ActionRow": "True", "ExpanderRow": "True", "Banner": "False", "WindowTitle": "False"}


@unittest.skipUnless(have_display(), "needs PyGObject with GTK 4, libadwaita and a display")
class MarkupTableTests(unittest.TestCase):
    """ActionRow and ExpanderRow parse markup (use esc()); Banner and WindowTitle show the text as given (never esc(); WindowTitle
    is measured on its rendered labels). NavigationPage's title is shown by a header bar the page does not own, so it is not
    measured here. StatusPage has no property: it is escaped in the code and checked by the static rule. The same table holds on
    libadwaita 1.4 and 1.5 (the Fedora 39 and 40 container runs)."""

    def test_widget_markup_table(self):
        r = subprocess.run([sys.executable, "-B", "-c", MARKUP_PROBE], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = dict(line.split() for line in r.stdout.splitlines())
        self.assertEqual(got, MARKUP_TABLE)


@unittest.skipUnless(have_display(), "needs PyGObject with GTK 4, libadwaita and a display")
class WindowSmokeTests(unittest.TestCase):
    def isolated(self, tmp, slow_detection=False, width=None):
        """PATH and HOME for a window run: elevators are marker scripts (so a spawned step is noticed), no state anywhere."""
        mark = os.path.join(tmp, "spawned")
        scripts = {"sudo": 'echo "$0 $*" >> "%s"; exit 1' % mark, "pkexec": 'echo "$0 $*" >> "%s"; exit 1' % mark}
        fake = make_fake_path(tmp, scripts)
        env = {k: os.environ[k] for k in ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE",
                                          "DBUS_SESSION_BUS_ADDRESS", "XDG_CURRENT_DESKTOP", "GDK_BACKEND", "GSK_RENDERER",
                                          "LIBGL_ALWAYS_SOFTWARE", "NO_AT_BRIDGE") if k in os.environ}
        env.update({"PATH": fake, "HOME": tmp, "XDG_STATE_HOME": tmp, "XDG_CONFIG_HOME": tmp, "XDG_DATA_HOME": tmp,
                    "XDG_CACHE_HOME": tmp, "TABPRO_STATE_DIR": tmp,
                    "TABPRO_WIZARD_STATE": os.path.join(tmp, "progress-state.json")})
        env["GTK_A11Y"] = "none"                 # no accessibility bus: a test must never depend on (or disturb) the desktop's
        if slow_detection:                       # the fake detect takes a while, so detection is certainly in flight
            env["TEST_SLOW_DETECT"] = "1"
        if width:
            env["TEST_WIDTH"] = str(width)
        return env, mark

    def check(self, r, tmp, mark, writes_state=False, allow=()):
        suspects = [ln for ln in r.stderr.splitlines() if SUSPECT.search(ln) and not any(a.search(ln) for a in ALLOWED + tuple(allow))]
        self.assertEqual(suspects, [], "\n".join(r.stderr.splitlines()[-15:]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr[-800:])
        self.assertFalse(os.path.exists(mark), "a window started a root step: " + read(mark) if os.path.exists(mark) else "")
        written = [f for _d, _s, files in os.walk(tmp) for f in files if f in ("wizard.json", "progress-state.json")]
        if not writes_state:
            self.assertEqual(written, [], "a window wrote the progress file")

    def run_window(self, mode, delay, *args, slow=False, width=None, writes_state=False, seed=None, env_extra=None, force=True, wrap=(), allow=()):
        with tempfile.TemporaryDirectory() as tmp:
            env, mark = self.isolated(tmp, slow, width)
            if env_extra:
                env.update(env_extra)
                if env.pop("PRIVATE_RUNTIME", None):                  # a private session bus must not touch the desktop's runtime folder
                    rt = os.path.join(tmp, "run")
                    os.mkdir(rt, 0o700)
                    wl = env.get("WAYLAND_DISPLAY", "")
                    if wl and not os.path.isabs(wl):
                        env["WAYLAND_DISPLAY"] = os.path.join(env.get("XDG_RUNTIME_DIR", ""), wl)
                    env["XDG_RUNTIME_DIR"] = rt
                if "PATH_FIRST" in env_extra:                         # the fake sudo and systemctl come first on PATH
                    env["PATH"] = env.pop("PATH_FIRST") + os.pathsep + env["PATH"]
            if seed is not None:                                  # saved progress written before the window opens
                with open(env["TABPRO_WIZARD_STATE"], "w", encoding="utf-8") as fh:
                    json.dump(seed, fh)
            driver = os.path.join(tmp, "driver.py")
            with open(driver, "w", encoding="utf-8") as fh:
                fh.write(DRIVER % {"tool": TOOL, "root": ROOT_DIR})
            r = subprocess.run(list(wrap) + [sys.executable, "-B", driver, mode, str(delay)] + (["--force"] if force else []) + list(args), env=env,
                               capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=tmp)
            self.assertNotIn("NO WINDOW", r.stdout)
            self.check(r, tmp, mark, writes_state, allow)
            return r

    def test_fix_window_opens_and_closes(self):
        self.run_window("plain", 2500, "gui")

    def test_fix_window_closes_while_detection_is_in_flight(self):
        r = self.run_window("midflight", 0, "gui", slow=True)
        self.assertIn("MIDFLIGHT busy=True", r.stdout)         # it really was closed mid-detection

    def test_fix_window_risk_dialog_then_close(self):
        r = self.run_window("dialog", 2500, "gui")
        self.assertIn("DIALOG shown=True busy=False", r.stdout)        # asked first, nothing started

    def test_wide_window_shows_the_list_from_the_first_step(self):
        r = self.run_window("wide", 2500, "wizard", width=1200)
        if "collapsed=True" in r.stdout.splitlines()[0]:
            self.skipTest("the window did not get the requested width (small screen or tiling compositor)")
        self.assertIn("page=welcome collapsed=False sidebar=False", r.stdout)           # hidden on the welcome page
        self.assertIn("WIDE after-start collapsed=False sidebar=True", r.stdout)

    def test_narrow_window_collapses_the_list_behind_a_button(self):
        r = self.run_window("narrow", 2500, "wizard", width=480)
        if "NARROW width=" in r.stdout and int(r.stdout.split("NARROW width=")[1].split()[0]) > 700:
            self.skipTest("the compositor ignores the requested window width (tiling); covered in the Xvfb container run")
        self.assertRegex(r.stdout, r"NARROW width=\d+ page=welcome collapsed=True sidebar=False")
        self.assertIn("NARROW after-start list_button=True sidebar=False", r.stdout)

    def test_busy_rule_locks_the_window_and_unlocks_it(self):
        r = self.run_window("busyrule", 2500, "wizard", width=1200)
        busy = next(ln for ln in r.stdout.splitlines() if ln.startswith("BUSY"))
        self.assertIn("list=False", busy)
        self.assertIn("limits=False", busy)
        self.assertNotIn("True", busy.split("buttons=")[1].split("limits")[0])     # every action button is off
        self.assertIn("buttons=[False, False, False]", busy)                       # and there are buttons to switch off
        self.assertNotIn("True", busy.split("locks=")[1])                           # the Manual button and the option widgets are locked
        self.assertNotEqual(busy.split("locks=")[1].strip(), "[]")
        idle = next(ln for ln in r.stdout.splitlines() if ln.startswith("IDLE"))
        self.assertIn("list=True limits=True buttons=[True, True, True]", idle)
        self.assertNotIn("False", idle.split("locks=")[1])

    def out(self, mode, **kw):
        return self.run_window(mode, 2500, "wizard", width=1200, **kw).stdout

    def test_first_run_shows_welcome_and_saved_progress_shows_all_set(self):
        self.assertRegex(self.out("page"), r"PAGE welcome resume=\S+")
        done = {"steps": {"snapshot": {"options": {}, "time": "t", "result": "done"}}}
        o = self.run_window("page", 2500, "wizard", width=1200, seed=done, writes_state=True).stdout
        self.assertRegex(o, r"PAGE all-set resume=\S+")

    def test_docs_viewer_and_limitations_open_and_go_back(self):
        o = self.out("docs")
        self.assertIn("DOCS limitations=Known limitations", o)
        self.assertRegex(o, r"DOCS manual=(?!Known limitations|Setup)\S")
        self.assertIn("DOCS back=Setup", o)

    def test_a_preset_marks_steps_but_never_runs_one(self):
        o = self.out("preset")                  # check() also fails the test if a root step was started
        self.assertIn("PRESET busy=False page=welcome results={}", o)

    def test_failed_step_then_skip_moves_resume_on(self):
        o = self.out("skipfail")
        self.assertIn("FAILED results=failed", o)
        self.assertRegex(o, r"SKIPPED results=skipped resume=(?!snapshot)\S+")

    def test_a_raising_step_hook_never_leaves_the_window_busy(self):
        o = self.out("raising")
        self.assertIn("RAISED idle=True results=failed saved=[]", o)

    def test_buttons_follow_detection(self):
        o = self.out("buttons")
        line = lambda k: next(ln for ln in o.splitlines() if ln.startswith("BUTTONS " + k + " "))   # noqa: E731
        self.assertIn("Skip|Preview|Apply", line("not_applied"))
        self.assertIn("Next|Revert", line("applied"))
        self.assertIn(" Next ", line("n/a") + " ")
        self.assertNotIn("Apply", line("n/a"))
        self.assertIn("Check again|Skip|Next", line("error"))
        checking = line("checking")
        self.assertIn("Next", checking)
        self.assertIn("[False]", checking)                       # insensitive while checking
        self.assertIn("RECHECK1 Check again|Skip|Next", o)
        self.assertIn("RECHECK2 Skip|Preview|Apply", o)

    def test_buttons_stay_off_until_the_refresh_after_a_run(self):
        o = self.out("applieduntilrefresh", writes_state=True)
        self.assertIn("AFTERRUN labels=Next sensitive=[False]", o)
        self.assertIn("REFRESHED labels=Skip|Preview|Apply", o)       # applied OK but still detected as not applied: Apply stays

    def test_next_goes_to_finish_after_the_last_step_and_skips_n_a(self):
        o = self.out("lastnext")
        self.assertIn("LASTNEXT page=finish", o)
        self.assertRegex(o, r"SKIPNA page=(\S+) expect=\1")

    def test_not_applicable_step_shows_no_number(self):
        o = self.out("na")
        self.assertRegex(o, r"NA before='Step 1 of \d+' after='Not applicable' dots=False")

    def test_header_keeps_naming_the_running_step(self):
        self.assertIn("SUBTITLE Running:", self.out("subtitle", writes_state=True))

    def test_list_closes_when_collapsed_and_returns_when_widened(self):
        o = self.out("collapsed")
        if "COLLAPSED_START collapsed=True" in o:
            self.skipTest("the window did not get the requested width (small screen or tiling compositor)")
        self.assertIn("COLLAPSED sidebar=False", o)
        self.assertIn("WIDENED sidebar=True", o)

    def test_close_anyway_still_records_an_apply(self):
        o = self.out("closeanyway", writes_state=True)
        self.assertIn("ASKED dialog=True alive=True", o)
        self.assertIn("KEPT busy=True dialog=False alive=True", o)
        self.assertRegex(o, r"CLOSED apply saved=\['[a-z0-9-]+'\]")

    def test_close_anyway_still_records_a_revert(self):
        o = self.out("closeanyway-revert", writes_state=True)
        self.assertIn("CLOSED revert saved=[]", o)

    def test_a_failed_save_before_the_reboot_shows_a_toast(self):
        o = self.out("savefail-reboot", writes_state=True)
        self.assertIn("SAVEFAIL toasts=[\"Could not save the wizard's progress\"]", o)

    def test_reboot_paths(self):
        ok = self.out("reboot-ok", writes_state=True)
        self.assertIn("REBOOTING flag=True list=False buttons=[False, False] guard_dialog=True", ok)
        self.assertIn("REBOOTED ok quits=1", ok)
        for kind in ("fail", "missing", "timeout"):
            o = self.out("reboot-" + kind, writes_state=True)
            self.assertRegex(o, "REBOOTED %s quits=0 rebooting=False list=True buttons=\\[True, True\\]" % kind)

    # ---- Phase 6: the in-window password prompt (fake sudo, see fakesudo.py) ------------------------
    def gated(self, mode, files=None, extra=None, **kw):
        fk = fakesudo.Fakes()
        self.addCleanup(fk.close)
        for k, v in (files or {}).items():
            fk.set(k, v)
        env = {"PATH_FIRST": fk.bin, "FAKE_DIR": fk.dir, "TEST_GATE": "1"}
        env.update(extra or {})
        r = self.run_window(mode, 2500, "wizard", width=1200, env_extra=env, writes_state=True, **kw)
        self.assertEqual(fk.read("leak"), "", "the fake sudo saw the password in argv or the environment")
        self.assertNotIn(fk.read("password"), r.stdout + r.stderr)
        self.assertNotIn("canary", r.stderr)                    # the guard tests' secret never reaches stderr
        return r.stdout, fk

    def test_password_dialog_then_the_step_runs_once(self):
        o, fk = self.gated("pw-ok")
        self.assertIn("ASKING busy=True list=False buttons=[False, False, False] limits=False calls=0", o)    # R3: busy while asking
        self.assertIn("OK calls=1 results=done wrong=0 dialog=False", o)

    def test_a_preview_of_a_root_step_that_is_not_a_fix_asks_for_the_password(self):
        o, fk = self.gated("pw-preview-update")
        self.assertIn("kind=step", o)
        self.assertIn("PREVIEWASK asking=True busy=True calls=0", o)
        self.assertIn("PREVIEWRAN calls=1 ('system-update', 'apply', True)", o)

    def test_a_preview_of_a_hardware_fix_asks_nothing(self):
        o, fk = self.gated("pw-preview-fix")
        self.assertIn("kind=fix", o)
        self.assertRegex(o, r"PREVIEWFIX asking=False calls=1 \('[a-z0-9-]+', 'apply', True\)")

    def test_an_expired_preview_says_so_and_is_not_rerun(self):
        o, fk = self.gated("pw-preview-expiry")
        self.assertIn("PREVIEWEXPIRED expired=True failed_line=False", o)

    def test_the_password_is_nowhere_it_should_not_be(self):
        o, fk = self.gated("pw-ok")
        self.assertIn("LEAKCHECK log=False state=False title=False", o)
        self.assertEqual(fk.read("tally", "0").strip(), "0")

    def test_the_wrong_password_note_names_the_lockout_risk(self):
        o, fk = self.gated("pw-wrong-then-right")
        self.assertIn("WRONGNOTE ", o)
        self.assertIn("That password was wrong. Repeated wrong passwords can lock the account.", o)

    def test_a_guard_turns_a_crashing_worker_into_a_fixed_message(self):
        for kind in ("raise-check", "raise-prime"):
            o, fk = self.gated("pw-" + kind)
            self.assertIn("GUARD %s busy=False authing=False wrong=0 calls=0 fixed=True leaked=False entry=''" % kind, o)
            self.assertNotIn("canary", o)

    def test_the_two_wrong_limit_decays_after_ten_minutes(self):
        o, fk = self.gated("pw-decay")
        self.assertIn("DECAY1 asking=False wrong=2 body=True", o)
        self.assertIn("DECAY2 asking=False wrong=2", o)                  # 599 s: still refused
        self.assertIn("DECAY3 asking=True wrong=0 stamp=None", o)        # 601 s: offered again
        self.assertIn("DECAY4 calls=1 wrong=0 stamp=None", o)

    def test_a_password_free_sudo_asks_nothing(self):
        o, fk = self.gated("pw-passwordless")
        self.assertIn("PASSWORDLESS dialog=False calls=1 results=done", o)

    def test_cancel_runs_nothing_and_restores_the_buttons(self):
        o, fk = self.gated("pw-cancel")
        self.assertIn("CANCELLED busy=False buttons=[True, True, True] calls=0 wrong=0 saved=[] results=None", o)
        self.assertEqual(fk.read("tally", "0").strip(), "0")

    def test_wrong_then_right_password(self):
        o, fk = self.gated("pw-wrong-then-right")
        self.assertIn("WRONG1 wrong=1 reasked=True", o)
        self.assertIn("RIGHT calls=1 wrong=0 results=done", o)

    def test_two_wrong_passwords_close_the_dialog_and_the_window_then_refuses(self):
        o, fk = self.gated("pw-two-wrong")
        self.assertIn("TWOWRONG heading=Cannot get administrator rights busy=False calls=0", o)
        self.assertIn("REFUSED asking=False heading=Cannot get administrator rights calls=0 busy=False", o)
        self.assertIn("STAMPED True", o)                                 # the second wrong password went through lock_out()
        self.assertIn("LIFTED asking=True wrong=0", o)                   # and the wait lifts it
        self.assertEqual(fk.read("tally").strip(), "2")                  # the third try never reached sudo

    def test_an_empty_password_is_never_a_try(self):
        o, fk = self.gated("pw-empty")
        self.assertIn("EMPTY confirm_enabled=False", o)
        self.assertIn("TYPED confirm_enabled=True", o)
        self.assertIn("EMPTYANSWER wrong=0 asking=True", o)

    def test_a_close_request_while_the_dialog_is_open_cancels_the_authorisation_and_changes_nothing(self):
        o, fk = self.gated("pw-busy")
        self.assertIn("CLOSEDASKING ret=False busy=False authing=False calls=0 saved=[]", o)

    def test_closing_the_window_while_the_prime_runs_kills_it_and_changes_nothing(self):
        o, fk = self.gated("pw-primeclose", files={"mode": "primehang"})
        self.assertIn("PRIMECLOSE running=True ret=False authing=False busy=False child_gone=True calls=0 saved=[]", o)

    def test_sudo_refusals_say_so_and_run_nothing(self):
        for kind, files, word in (("notallowed", {"mode": "notallowed"}, "may not run administrator"),
                                  ("weird", {"mode": "weird"}, "frobnicated"),
                                  ("locked", {"deny": 1}, "locked"),
                                  ("restricted", {"mode": "restricted"}, "not allowed to execute"),
                                  ("notimestamp", {"mode": "notimestamp"}, "still asks")):
            o, fk = self.gated("pw-" + kind, files=files)
            line = next(ln for ln in o.splitlines() if ln.startswith("REFUSE"))
            self.assertIn("calls=0 busy=False", line, kind)
            self.assertIn(word, line, kind)
            if kind == "locked":
                self.assertIn("LOCKSTAMP True wrong=2", o)                # a locked result went through lock_out()
                self.assertIn("LOCKLIFT asking=True wrong=0", o)
        self.assertEqual(fk.read("calls").count("-S"), 1)       # notimestamp: one prime, no retry loop

    def test_expiry_is_told_apart_from_an_ordinary_failure(self):
        o, fk = self.gated("pw-expiry")
        self.assertIn("EXPIRED expired=True results=None", o)
        self.assertIn("ORDINARY expired=False results=failed", o)
        self.assertIn("NONROOT found=True", o)
        self.assertIn("NONROOTRESULT expired=False results=failed", o)           # no sudo was involved: a plain failure

    def test_reboot_probe_needs_no_password_when_polkit_allows_it(self):
        o, fk = self.gated("pwreboot-allowed")
        self.assertIn("REBOOT allowed quits=1 rebooting=False dialog=False", o)
        self.assertEqual(fk.read("systemctl_calls").strip(), "reboot --no-ask-password")
        self.assertEqual(fk.read("calls"), "")

    def test_reboot_denied_then_the_dialog_then_sudo(self):
        o, fk = self.gated("pwreboot-auth", files={"systemctl_mode": "auth"})
        self.assertIn("AUTH rebooting=True busy=True heading=Administrator password", o)
        self.assertIn("REBOOT auth quits=1 rebooting=False", o)
        self.assertIn("-n systemctl reboot", fk.read("calls"))

    def test_reboot_denied_then_cancel_restores_the_buttons(self):
        o, fk = self.gated("pwreboot-cancel", files={"systemctl_mode": "auth"})
        self.assertRegex(o, r"CANCELREBOOT rebooting=False buttons=\[True, True\] quits=0")

    def test_an_unrelated_reboot_failure_shows_no_dialog(self):
        o, fk = self.gated("pwreboot-other", files={"systemctl_mode": "other"})
        self.assertIn("REBOOT other quits=0 rebooting=False dialog=False", o)

    # ---- Phase 6b: a step waiting for a reboot ---------------------------------------------------------
    BOOT = {"TEST_BOOT_ID": "boot-one"}

    def test_a_step_that_needs_a_reboot_offers_reboot_instead_of_apply(self):
        o = self.out("pending", env_extra=self.BOOT, writes_state=True)
        line = next(ln for ln in o.splitlines() if ln.startswith("PENDING "))
        self.assertIn("labels=Reboot now|Reboot later|Revert", line)
        self.assertNotIn("Apply", line)
        self.assertNotIn("Preview", line)
        self.assertIn("sens=[True, True, True]", line)
        self.assertIn("Applied. Reboot to finish.", o)
        self.assertIn("STATE pending={'smt': 'boot-one'}", o)
        self.assertNotIn("resume=smt", o)                                   # resume passes over the pending step
        fail = next(ln for ln in o.splitlines() if ln.startswith("PENDINGFAIL"))
        self.assertIn("Reboot now|Reboot later|Revert|Apply", fail)           # a failed re-run can be tried again
        self.assertIn("results=failed", fail)
        self.assertIn("Failed", fail)
        self.assertIn("Reverted. Reboot to finish.", o)
        self.assertRegex(o, r"LATER page=\S+")

    def test_relaunch_with_the_same_boot_shows_the_reboot_card_and_another_boot_does_not(self):
        seed = {"steps": {"snapshot": {"options": {}, "time": "t", "result": "done"}}, "reboot_pending": {"smt": "boot-one"}}
        o = self.out("relaunch", env_extra=self.BOOT, seed=seed, writes_state=True)
        self.assertIn("RELAUNCH page=smt reboot=['smt'] labels=Reboot now|Reboot later|Revert", o)
        self.assertNotIn("resume=smt", o)
        self.assertRegex(o, r"ALLSET labels=Reboot now")
        o = self.out("relaunch", env_extra={"TEST_BOOT_ID": "boot-two"}, seed=seed, writes_state=True)
        self.assertIn("reboot=[]", o)
        self.assertNotIn("Reboot now|Reboot later", o)

    def test_a_marker_of_the_wrong_shape_is_ignored(self):
        for bad in ("text", ["smt"], {"smt": 5}, {"unknown-step": "boot-one"}):
            seed = {"steps": {"snapshot": {"options": {}, "time": "t", "result": "done"}}, "reboot_pending": bad}
            self.assertIn("reboot=[]", self.out("relaunch", env_extra=self.BOOT, seed=seed, writes_state=True))

    def test_an_update_that_installed_a_kernel_offers_continue_without_rebooting(self):
        env = dict(self.BOOT, TEST_KERNEL='{"times": [100, 600], "boot": 500}')
        o = self.out("kernelnew", env_extra=env, writes_state=True)
        self.assertIn("UPDATE labels=Reboot now|Continue without rebooting|Revert|Run again reboot=['system-update']", o)
        self.assertIn("QUERIES 1 ONMAIN [False]", o)                     # one rpm query, on the worker thread, never the UI thread
        self.assertIn("newkernel=True", o)
        self.assertIn("A new kernel was installed. Rebooting before the hardware fixes is safest.", o)
        self.assertIn("A new kernel was installed but not started yet.", o.split("HARDWARE")[1])

    def test_an_update_with_no_kernel_installed_after_boot_does_not_ask_for_a_reboot(self):
        env = dict(self.BOOT, TEST_KERNEL='{"times": [100, 200, 300], "boot": 500}')   # older kernels are kept next to the running one
        o = self.out("kernelsame", env_extra=env, writes_state=True)
        self.assertIn("UPDATE labels=Next|Revert|Run again reboot=[] pending=None newkernel=False", o)

    def test_an_unknown_kernel_answer_keeps_the_reboot_card_without_the_sentence(self):
        for kernel in ('{"times": null, "boot": 500}', '{"times": [100], "boot": null}', '{"times": [], "boot": 500}'):
            o = self.out("kernelnew", env_extra=dict(self.BOOT, TEST_KERNEL=kernel), writes_state=True)
            self.assertIn("reboot=['system-update']", o)
            self.assertIn("newkernel=False", o)
            self.assertNotIn("A new kernel was installed.", o)

    def test_only_system_update_asks_rpm_about_kernels(self):
        o = self.out("kernelsmt", env_extra=dict(self.BOOT, TEST_KERNEL='{"times": [900], "boot": 500}'), writes_state=True)
        self.assertIn("QUERIES 0 ONMAIN []", o)
        self.assertIn("newkernel=False", o)

    def test_second_launch_is_ignored_while_busy_and_honoured_when_idle(self):
        o = self.out("startpage", writes_state=True)
        busy = next(ln for ln in o.splitlines() if ln.startswith("BUSY_LAUNCH"))
        self.assertRegex(busy, r"page=(\S+) last=\1 ")                       # the page did not move
        self.assertIn("Finish the current step first", busy)                   # the toast was shown
        self.assertRegex(o, r"IDLE_LAUNCH page=(\S+) expect=\1")

    def test_confirmed_revert_runs_the_revert_with_default_options(self):
        o = self.out("confirmrevert", writes_state=True)
        self.assertIn("REVERTASK dialog=True", o)
        self.assertRegex(o, r"REVERTED calls=\[\('[a-z0-9-]+', 'revert', False, True\)\] results=reverted")      # defaults, not the chosen option
        self.assertIn("ROW ", o)

    def test_the_risk_dialog_appears_once_per_session(self):
        o = self.out("riskonce", writes_state=True)
        self.assertIn("RISK first dialog=True", o)
        self.assertIn("RISK second dialog=False calls=2", o)

    def test_button_lists_for_a_step_without_revert_and_for_a_run_again_step(self):
        o = self.out("buttonlists")
        plain = [ln for ln in o.splitlines() if ln.startswith("LIST")][0]
        self.assertTrue(plain.split()[2].startswith("Next"))
        self.assertNotIn("Revert", plain)                                           # no revert script, no Revert button
        self.assertRegex(o, r"LIST [a-z0-9-]+ Next\|Revert\|Run again\n")

    def test_reboot_now_is_offered_on_finish_and_on_all_set_only_while_a_reboot_is_pending(self):
        o = self.out("rebootoffers")
        self.assertRegex(o, r"OFFER finish_none Close\n")
        self.assertRegex(o, r"OFFER finish_pending Reboot now\|Close\n")
        self.assertNotIn("Reboot now", next(ln for ln in o.splitlines() if ln.startswith("OFFER allset_none")))
        self.assertIn("Reboot now", next(ln for ln in o.splitlines() if ln.startswith("OFFER allset_pending")))

    def test_gui_on_a_machine_that_is_not_a_tabpro_starts_on_the_first_step_with_a_note(self):
        r = self.run_window("nontab", 2500, "gui", width=1200, force=False)
        line = next(ln for ln in r.stdout.splitlines() if ln.startswith("NONTAB"))
        self.assertRegex(line, r"page=(\S+) first=\1 ")
        self.assertIn("not a Galaxy TabPro S", line.split("banner=")[1])

    def test_a_second_process_hands_over_to_the_running_window(self):
        if not os.environ.get("TABPRO_PRIVATE_BUS_TESTS"):
            self.skipTest("starts a private session bus (and, on a desktop, its portals): set TABPRO_PRIVATE_BUS_TESTS=1; the container runs do")
        if not (shutil.which("dbus-run-session") and shutil.which("dbus-daemon")):
            self.skipTest("needs dbus-run-session and dbus-daemon for a private session bus")
        r = self.run_window("handover", 2500, "wizard", width=1200, writes_state=True, env_extra={"PRIVATE_RUNTIME": "1", "GTK_USE_PORTAL": "0", "ADW_DISABLE_PORTAL": "1"}, wrap=(shutil.which("dbus-run-session"), "--dbus-daemon=" + shutil.which("dbus-daemon"), "--"), allow=BUS_NOISE)
        m = re.search(r"HANDOVER page=(\S+) expect=(\S+) rc=(\d+)", r.stdout)
        self.assertEqual((m.group(1), m.group(3)), (m.group(2), "0"), r.stdout)
        self.assertIn("A setup window is already open; its step selection was kept.", r.stdout)

    def test_gui_with_no_display_says_so_and_runs_the_text_menu(self):
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        r = subprocess.run([sys.executable, "-B", TOOL, "gui"], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertIn("No desktop session: using the text menu.", r.stderr)

    def test_apply_revert_and_preview_through_the_window(self):
        r = self.run_window("runrevert", 2500, "wizard", width=1200, writes_state=True)
        self.assertIn("APPLIED results=done saved=True", r.stdout)
        self.assertIn("REVERTED results=reverted saved=False", r.stdout)
        self.assertRegex(r.stdout, r"PREVIEW results=reverted calls=\('[a-z0-9-]+', 'apply', True\)")

    def test_fix_window_close_guard(self):
        r = self.run_window("guard", 2500, "gui")
        self.assertIn("GUARD window_alive=True", r.stdout)       # the first close() was intercepted

    def test_wizard_window_opens_and_closes(self):
        self.run_window("plain", 2500, "wizard")

    def test_wizard_window_close_guard(self):
        r = self.run_window("guard", 2500, "wizard")
        self.assertIn("GUARD window_alive=True", r.stdout)

    def test_default_command_opens_the_wizard(self):
        self.run_window("plain", 2500)

    def test_screenshot_runs_visit_every_page_cleanly(self):
        # The fix window's own run needs an applicable fix on the host, so it is covered by the cases above.
        with tempfile.TemporaryDirectory() as shots, tempfile.TemporaryDirectory() as tmp:
            env, mark = self.isolated(tmp)
            env["TABPRO_SHOT_DELAY_MS"] = "800"
            r = subprocess.run([sys.executable, "-B", TOOL, "--force", "wizard", "--screenshot-dir", shots], env=env,
                               capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL, cwd=tmp)
            self.check(r, tmp, mark)


if __name__ == "__main__":
    unittest.main()
