import importlib.machinery
import importlib.util
import os
import pathlib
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
                self.assertIn(opt.kind, ("choice", "multi"), f"{step.id}.{opt.name}")
                self.assertTrue(opt.choices, f"{step.id}.{opt.name} has no choices")
                values = [v for v, _ in opt.choices]
                if opt.kind == "choice":
                    self.assertIn(opt.default, values, f"{step.id}.{opt.name} default")
                else:
                    for d in filter(None, opt.default.split(",")):
                        self.assertIn(d, values, f"{step.id}.{opt.name} default {d}")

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
                        text = read(os.path.join(dirpath, f))
                        self.assertIsNone(pat.search(text), f"{f} hardcodes a Fedora release")

    def test_keyboard_extension_is_downloaded_not_bundled(self):
        for dirpath, _d, files in os.walk(ROOT):
            if ".git" in dirpath.split(os.sep):
                continue
            for f in files:
                self.assertNotIn("gjsosk", f.lower(), "the keyboard extension must not be vendored")
        text = read(os.path.join(STEPS, "on-screen-keyboard", "apply.sh"))
        self.assertIn("extensions.gnome.org", text)

    def test_destructive_steps_use_the_safety_check(self):
        text = read(os.path.join(STEPS, "remove-software", "apply.sh"))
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
        text = read(os.path.join(ROOT, "lib", "common.sh"))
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
        text = read(os.path.join(ROOT, "docs", "WIZARD.md"))
        for s in all_steps():
            self.assertIn(f"`{s.id}`", text, f"docs/WIZARD.md does not mention {s.id}")

    def test_help_topic_exists(self):
        r = self.run_tool("help", "wizard", "--plain")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WIZARD", r.stdout.upper())


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def make_fake_path(tmp, scripts):
    """A PATH holding only basic tools plus the given fake commands (name -> sh body), so that
    btrfs, curl, vlc, sudo ... count as 'not installed' even if this machine has them."""
    import shutil
    fake = os.path.join(tmp, "bin")
    os.mkdir(fake)
    for name, body in scripts.items():
        path = os.path.join(fake, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(path, 0o755)
    for tool in ("bash", "sh", "env", "sed", "grep", "tr", "cat", "uname", "sort", "date", "mktemp", "rm", "mkdir",
                 "touch", "dirname", "basename", "head", "tail", "cut", "wc", "uniq", "tee", "true", "false", "timeout",
                 "printf", "chmod", "sleep"):
        path = shutil.which(tool)
        if path and not os.path.exists(os.path.join(fake, tool)):
            os.symlink(path, os.path.join(fake, tool))
    return fake


class PreviewSafetyTests(unittest.TestCase):
    """Preview must never change the machine (design: fix-and-step-contract.md, 'Preview safety')."""

    def test_no_step_calls_the_package_manager_outside_run_or_the_helpers(self):
        raw = re.compile(r'"\$PM"\s+(install|remove)\b(?!\s+--assumeno)')
        bad = []
        for base in (STEPS, os.path.join(ROOT, "fixes")):
            for dirpath, _d, files in os.walk(base):
                for f in files:
                    if not f.endswith(".sh"):
                        continue
                    for n, line in enumerate(read(os.path.join(dirpath, f)).splitlines(), 1):
                        if raw.search(line) and 'run "$PM"' not in line:
                            bad.append("%s:%d: %s" % (os.path.relpath(os.path.join(dirpath, f), ROOT), n, line.strip()))
        self.assertEqual(bad, [], "use run \"$PM\" ... or pkg_install/pkg_remove so preview stays read-only")

    def test_previewing_package_steps_never_installs_or_removes(self):
        if os.uname().machine != "x86_64":
            self.skipTest("browsers step refuses on other architectures")
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "calls.log")
            fake = make_fake_path(tmp, {
                "id": 'echo 0',
                "dnf5": f'echo "$*" >> "{log}"; exit 0',
                "rpm": 'case "$1" in -E) echo 45;; *) exit 1;; esac',
                "findmnt": 'case "$*" in *FSTYPE*) echo btrfs;; *SOURCE*) echo /dev/fake;; *FSROOT*) echo /root;; esac',
                "pgrep": "exit 1",
            })
            pathlib.Path(log).write_text("", encoding="utf-8")
            env = {"PATH": fake, "TABPRO_LIB": os.path.join(ROOT, "lib"), "TABPRO_DRY_RUN": "1",
                   "TABPRO_HOME": tmp, "TABPRO_USER": "nobody", "HOME": tmp}
            for step in ("snapshot", "browsers", "vlc", "games"):
                r = subprocess.run(["bash", os.path.join(STEPS, step, "apply.sh")], env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"{step}: {r.stdout}{r.stderr}")
            calls = [c for c in read(log).splitlines() if not c.startswith("remove --assumeno")]
            self.assertEqual(calls, [], f"preview called the package manager: {calls}")


FAKE_DNF = r"""
# fake dnf5: rules in $FAKE_RULES, one per line:  contains:PKG => REFUSE | PROTECT:name
#                                                 all:PKG,PKG => REFUSE | PROTECT:name
echo "$*" >> "$FAKE_LOG"
[ "$1" = remove ] || exit 0
shift
case "$1" in --assumeno) shift ;; *) exit 0 ;; esac    # a real "remove -y" is only logged
plan="$*"; action=""
while IFS= read -r line; do
    [ -n "$line" ] || continue
    cond=${line%% =>*}; act=${line#*=> }
    case "$cond" in
        contains:*) case " $plan " in *" ${cond#contains:} "*) action=$act; break ;; esac ;;
        all:*) ok=1; for p in $(echo "${cond#all:}" | tr ',' ' '); do case " $plan " in *" $p "*) ;; *) ok=0 ;; esac; done
               [ "$ok" = 1 ] && { action=$act; break; } ;;
    esac
done < "$FAKE_RULES"
case "$action" in
    REFUSE) printf 'Failed to resolve the transaction:\nProblem: problem with installed package foo\n  - installed package foo requires bar, but none of the providers can be installed\n'; exit 1 ;;
    PROTECT:*) for p in $plan ${action#PROTECT:}; do printf ' %s x86_64 1.0 @System 1 B\n' "$p"; done; exit 1 ;;
    *) for p in $plan; do printf ' %s x86_64 1.0 @System 1 B\n' "$p"; done; exit 1 ;;
esac
"""


class RemoveSoftwareFakeDnfTests(unittest.TestCase):
    """remove-software with a fake dnf: nothing real is removed."""
    INSTALLED = ["mcelog", "iscsi-initiator-utils", "libreport-filesystem"]

    def run_step(self, groups, rules, installed=None, dnf=FAKE_DNF, extra_env=None):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log, rule_file = os.path.join(tmp, "dnf.log"), os.path.join(tmp, "rules")
            with open(rule_file, "w", encoding="utf-8") as fh:
                fh.write("\n".join(rules) + "\n")
            pathlib.Path(log).write_text("", encoding="utf-8")
            fake = make_fake_path(tmp, {
                "id": "echo 0",
                "dnf5": dnf,
                "rpm": 'case "$1" in -qa) printf "%s\\n" ' + " ".join(installed or self.INSTALLED) + '; ;; *) exit 1;; esac',
            })
            env = {"PATH": fake, "TABPRO_LIB": os.path.join(ROOT, "lib"), "TABPRO_HOME": tmp, "TABPRO_USER": "nobody",
                   "HOME": tmp, "TABPRO_OPT_GROUPS": groups, "TABPRO_OPT_FLATPAK_UNUSED": "no",
                   "FAKE_LOG": log, "FAKE_RULES": rule_file, "TABPRO_STATE_DIR": tmp, **(extra_env or {})}
            r = subprocess.run(["bash", os.path.join(STEPS, "remove-software", "apply.sh")], env=env, capture_output=True, text=True)
            return r, [c for c in read(log).splitlines() if c.startswith("remove -y")]

    def test_clean_selection_is_planned_once_and_removed(self):
        r, removed = self.run_step("storage", [])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, ["remove -y iscsi-initiator-utils mcelog"])

    def test_dependency_block_leaves_out_only_the_blocked_package(self):
        r, removed = self.run_step("crash,storage", ["contains:libreport-filesystem => REFUSE"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, ["remove -y iscsi-initiator-utils mcelog"])
        self.assertIn("libreport-filesystem left out", r.stderr)
        self.assertIn("cannot remove it on its own", r.stderr)

    def test_protected_block_skips_the_unsafe_group(self):
        r, removed = self.run_step("crash,storage", ["contains:iscsi-initiator-utils => PROTECT:systemd"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, ["remove -y libreport-filesystem"])
        self.assertIn("protected software", r.stderr)

    def test_mixed_refusal_and_protection(self):
        r, removed = self.run_step("crash,storage", ["contains:libreport-filesystem => REFUSE",
                                                     "contains:iscsi-initiator-utils => PROTECT:systemd"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, ["remove -y mcelog"])

    def test_everything_dropped_removes_nothing(self):
        r, removed = self.run_step("storage", ["contains:mcelog => REFUSE", "contains:iscsi-initiator-utils => REFUSE"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, [])
        self.assertIn("nothing can be removed safely", r.stdout)

    def test_replan_blocked_by_protected_removes_nothing(self):
        r, removed = self.run_step("crash,storage", ["contains:libreport-filesystem => REFUSE",
                                                     "all:iscsi-initiator-utils,mcelog => PROTECT:systemd"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, [])

    def test_probe_limit_leaves_the_rest_out(self):
        names = ["abrt%02d" % n for n in range(1, 16)]
        r, removed = self.run_step("crash", ["contains:abrt01 => REFUSE"], installed=names)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, ["remove -y " + " ".join(names[1:12])])      # 12 probed, the first one refused
        for left_out in names[12:]:
            self.assertIn(left_out + " left out: probe limit reached", r.stderr)

    def test_replan_refused_removes_nothing(self):
        r, removed = self.run_step("crash,storage", ["contains:libreport-filesystem => REFUSE",
                                                     "all:iscsi-initiator-utils,mcelog => REFUSE"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, [])
        self.assertIn("removing nothing", r.stderr)

    def test_a_plan_that_times_out_counts_as_refused(self):
        r, removed = self.run_step("storage", [], dnf="sleep 5", extra_env={"TABPRO_PLAN_TIMEOUT": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(removed, [])
        self.assertIn("nothing can be removed safely", r.stdout)

    def plan_rc(self, dnf_body):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            fake = make_fake_path(tmp, {"id": "echo 0", "dnf": dnf_body, "rpm": "exit 1"})
            env = {"PATH": fake, "TABPRO_LIB": os.path.join(ROOT, "lib"), "TABPRO_STATE_DIR": tmp, "HOME": tmp}
            r = subprocess.run(["bash", "-c", '. "$TABPRO_LIB/common.sh"; set +e; plan_remove foo; echo "rc=$?"'], env=env, capture_output=True, text=True)
            return r.stdout.strip().splitlines()[-1], r.stderr

    def test_dnf4_error_form_counts_as_refused(self):
        # text captured from dnf 4.23 on Fedora 40 when a removal would take out a protected package
        rc, err = self.plan_rc("printf 'Error: \\n Problem: The operation would result in removing the following protected packages: dnf\\n'; exit 1")
        self.assertEqual(rc, "rc=2")
        self.assertIn("REFUSED:", err)

    def test_dnf4_plan_and_empty_result(self):
        rc, _ = self.plan_rc("printf 'Removing:\\n foo x86_64 1.0 @System 1 B\\n\\nRemove  1 Package\\n\\nOperation aborted.\\n'; exit 1")
        self.assertEqual(rc, "rc=0")
        rc, err = self.plan_rc("printf 'No packages marked for removal.\\nNothing to do.\\nComplete!\\n'")
        self.assertEqual(rc, "rc=2")
        self.assertIn("no plan", err)


class ProtectedPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["bash", "-c", '. "{}"; printf %s "$PROTECTED_RE"'.format(os.path.join(ROOT, "lib", "common.sh"))],
                             capture_output=True, text=True, check=True)
        cls.rx = re.compile(out.stdout)

    def test_subpackages_of_protected_families_are_blocked(self):
        for name in ("NetworkManager-wifi", "systemd-udev", "glibc-common", "kernel-modules-core", "gnome-shell",
                     "gdm", "mutter", "pipewire-pulseaudio", "wireplumber", "grub2-efi-x64", "sudo", "dnf5", "dnf-data", "libdnf", "python3-rpm", "rpm-libs", "dbus-broker", "polkit"):
            self.assertTrue(self.rx.fullmatch(name), name + " should be protected")

    def test_ordinary_packages_are_allowed(self):
        for name in ("vlc", "gnome-software", "abrt", "libreport-plugin-bugzilla", "hplip-gui", "evince", "python3-libs",
                     "gnome-weather", "totem", "nvidia-gpu-firmware", "rpmfusion-free-release"):
            self.assertFalse(self.rx.fullmatch(name), name + " should be removable")


class GeneratedDocsTests(unittest.TestCase):
    def test_wizard_doc_is_up_to_date(self):
        r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "tools", "gen-wizard-doc.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "docs/WIZARD.md is out of date; run: python3 tools/gen-wizard-doc.py")


class NonTabProMachineTests(unittest.TestCase):
    def test_wizard_list_works_on_any_machine(self):
        r = subprocess.run([sys.executable, "-B", TOOL, "wizard", "--list"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
