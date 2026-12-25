import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True   # keep the tree free of .pyc files (they embed local paths)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tabify-GalaxyTPS")
STEPS = os.path.join(ROOT, "steps")
sys.path.insert(0, ROOT)


def load_core():
    loader = importlib.machinery.SourceFileLoader("tabify_core", TOOL)
    spec = importlib.util.spec_from_loader("tabify_core", loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tabify_core"] = mod
    loader.exec_module(mod)
    return mod


core = load_core()
import wizard  # noqa: E402


def all_steps():
    return wizard.load_steps(core, core.load_fixes())


class StepDefinitionTests(unittest.TestCase):
    def test_every_step_is_complete_and_valid_shell(self):
        ids = [d for d in os.listdir(STEPS) if os.path.isfile(os.path.join(STEPS, d, "step.conf"))]
        self.assertGreaterEqual(len(ids), 15)
        for sid in ids:
            for name in ("detect.sh", "apply.sh", "revert.sh"):
                path = os.path.join(STEPS, sid, name)
                self.assertTrue(os.path.isfile(path), path)
                self.assertTrue(os.access(path, os.X_OK), path + " is not executable")
                self.assertEqual(subprocess.run(["bash", "-n", path]).returncode, 0, path)

    def test_conf_keys(self):
        phases = {p for p, _ in wizard.PHASES}
        for step in all_steps():
            self.assertTrue(step.title and step.summary and step.description, step.id)
            self.assertIn(step.phase, phases, step.id)

    def test_options_are_well_formed(self):
        for step in all_steps():
            names = set()
            for opt in step.options:
                self.assertNotIn(opt.name, names)
                names.add(opt.name)
                self.assertIn(opt.kind, ("choice", "multi"), "%s.%s" % (step.id, opt.name))
                self.assertTrue(opt.choices, "%s.%s has no choices" % (step.id, opt.name))
                values = [v for v, _ in opt.choices]
                if opt.kind == "choice":
                    self.assertIn(opt.default, values, "%s.%s default" % (step.id, opt.name))
                else:
                    for d in filter(None, opt.default.split(",")):
                        self.assertIn(d, values, "%s.%s default %s" % (step.id, opt.name, d))

    def test_order_is_sensible(self):
        steps = all_steps()
        ids = [s.id for s in steps]
        self.assertEqual(len(ids), len(set(ids)), "duplicate step ids")
        rank = {p: i for i, (p, _) in enumerate(wizard.PHASES)}
        self.assertEqual([rank[s.phase] for s in steps], sorted(rank[s.phase] for s in steps))
        pos = {s.id: i for i, s in enumerate(steps)}
        # snapshot first, repositories before anything that installs from them, hardware fixes before cleanup,
        # apps before the app grid is arranged
        self.assertLess(pos["snapshot"], pos["system-update"])
        self.assertLess(pos["repos"], pos["vlc"])
        self.assertLess(pos["system-update"], pos["accel-rotation"])
        self.assertLess(pos["accel-rotation"], pos["remove-software"])
        for app in ("vlc", "streaming", "games"):
            self.assertLess(pos[app], pos["app-grid"])
        self.assertLess(pos["browsers"], pos["streaming"])

    def test_no_hardcoded_fedora_release(self):
        pat = re.compile(r"(fc\d{2}\b|fedora[-/ ]?\d{2}\b|release-\d{2}\b|\bf\d{2}\b)", re.I)
        for base in (STEPS, os.path.join(ROOT, "lib")):
            for dirpath, _d, files in os.walk(base):
                for f in files:
                    if f.endswith((".sh", ".conf", ".py")):
                        text = open(os.path.join(dirpath, f), encoding="utf-8").read()
                        self.assertIsNone(pat.search(text), "%s hardcodes a Fedora release" % f)

    def test_keyboard_extension_is_downloaded_not_bundled(self):
        for dirpath, _d, files in os.walk(ROOT):
            if ".git" in dirpath.split(os.sep):
                continue
            for f in files:
                self.assertNotIn("gjsosk", f.lower(), "the keyboard extension must not be vendored")
        text = open(os.path.join(STEPS, "on-screen-keyboard", "apply.sh"), encoding="utf-8").read()
        self.assertIn("extensions.gnome.org", text)

    def test_destructive_steps_use_the_safety_check(self):
        text = open(os.path.join(STEPS, "remove-software", "apply.sh"), encoding="utf-8").read()
        self.assertIn("plan_remove", text)
        self.assertIn("removed-packages.txt", text)       # recorded, so revert can reinstall


class OptionEnvironmentTests(unittest.TestCase):
    def test_options_reach_scripts_as_env_and_preview_flag(self):
        step = next(s for s in all_steps() if s.id == "dnf-settings")
        seen = {}

        class FakeCore:
            def run_fix(self, st, action, elevator, dry_run=False, on_output=None):
                seen.update(st.extra_env)
                return 0
        wizard.run_step(FakeCore(), step, {"ip_resolve": "6", "installonly": "3"}, "apply", preview=True)
        self.assertEqual(seen["TABPRO_OPT_IP_RESOLVE"], "6")
        self.assertEqual(seen["TABPRO_OPT_INSTALLONLY"], "3")
        self.assertEqual(seen["TABPRO_DRY_RUN"], "1")

    def test_core_script_env_includes_extra_env(self):
        step = next(s for s in all_steps() if s.id == "display")
        step.extra_env = {"TABPRO_OPT_TEXT_SCALE": "1.5"}
        env = core.script_env(step)
        self.assertEqual(env["TABPRO_OPT_TEXT_SCALE"], "1.5")
        self.assertEqual(env["TABPRO_FIX_DIR"], step.path)

    def test_multi_option_describe(self):
        step = next(s for s in all_steps() if s.id == "games")
        opt = step.options[0]
        self.assertIn("Sudoku", opt.describe("gnome-sudoku"))
        self.assertEqual(opt.describe(""), "nothing")


class ImageBasedFedoraTests(unittest.TestCase):
    def test_steps_that_cannot_work_are_not_applicable_on_atomic(self):
        class FakeCore:
            @staticmethod
            def detect(step):
                return "not applied"
        original = wizard.image_based
        try:
            wizard.image_based = lambda: True
            statuses = {s.id: wizard.detect_step(FakeCore, s) for s in all_steps()}
        finally:
            wizard.image_based = original
        for sid in ("remove-software", "vlc", "repos", "system-update", "accel-rotation", "wifi-ath10k-firmware", "smt"):
            self.assertEqual(statuses[sid], "n/a", sid)
        for sid in ("display", "indexing", "app-grid", "on-screen-keyboard", "power-profile"):
            self.assertEqual(statuses[sid], "not applied", sid)

    def test_package_scripts_refuse_on_atomic(self):
        text = open(os.path.join(ROOT, "lib", "common.sh"), encoding="utf-8").read()
        self.assertIn("/run/ostree-booted", text)
        self.assertIn("pm_require", text)


class CommandLineTests(unittest.TestCase):
    @staticmethod
    def run_tool(*args):
        return subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True)

    def test_list_shows_every_step(self):
        r = self.run_tool("wizard", "--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        for s in all_steps():
            self.assertIn(s.id, r.stdout)

    def test_unattended_run_requires_consent(self):
        r = self.run_tool("--force", "wizard", "--cli", "--preset", "minimal", "--only", "display")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--yes", r.stdout + r.stderr)

    def test_wizard_documentation_covers_every_step(self):
        text = open(os.path.join(ROOT, "docs", "WIZARD.md"), encoding="utf-8").read()
        for s in all_steps():
            self.assertIn("`%s`" % s.id, text, "docs/WIZARD.md does not mention %s" % s.id)

    def test_help_topic_exists(self):
        r = self.run_tool("help", "wizard", "--plain")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WIZARD", r.stdout.upper())


if __name__ == "__main__":
    unittest.main()
