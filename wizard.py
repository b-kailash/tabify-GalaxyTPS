"""Setup wizard for tabify-GalaxyTPS: walks a fresh Fedora install on a Galaxy TabPro S through
the steps in a sensible order, with options for each one.

This module is imported by the tabify-GalaxyTPS script, which passes itself in as `core`
(detect, run_fix, script_env, confirm_cli, hardware_check, ...).

A *step* is a directory under steps/ with step.conf, detect.sh, apply.sh and revert.sh,
exactly like a fix. The hardware fixes in fixes/ are included as the "hardware" phase.
step.conf keys: title summary description phase order root reboot oneshot recommended minimal
and any number of  option.NAME=Label|choice|default|value:Label,value:Label
                    option.NAME=Label|multi|default,list|value:Label,value:Label
Chosen options reach the scripts as TABPRO_OPT_<NAME>; TABPRO_DRY_RUN=1 means preview only.
"""
import json
import os
import shutil
import subprocess
import sys
import textwrap
import threading
import time

from dialogs import ask_dialog
from textutil import esc

PHASES = [("safety", "Safety"), ("system", "System"), ("hardware", "Hardware fixes"), ("speed", "Speed"),
          ("cleanup", "Cleanup"), ("apps", "Apps"), ("touch", "Touch and display")]
PHASE_NAMES = dict(PHASES)
HARDWARE_PHASE = "hardware"
STATUS_NOTE = {"applied": "Already applied on this system", "not applied": "Not applied yet",
               "n/a": "Not applicable on this machine", "error": "Could not check"}

DONE, SKIPPED, FAILED, ALREADY, NOT_APPLICABLE = "done", "skipped", "failed", "already applied", "not applicable"


# ----------------------------------------------------------------------------
# Steps and options
# ----------------------------------------------------------------------------
class Option:
    def __init__(self, name, spec):
        parts = [p.strip() for p in spec.split("|")]
        parts += [""] * (4 - len(parts))
        self.name = name
        self.label, self.kind, self.default = parts[0], parts[1] or "choice", parts[2]
        self.choices = []
        for item in parts[3].split(","):
            item = item.strip()
            if item:
                value, _, label = item.partition(":")
                self.choices.append((value.strip(), label.strip() or value.strip()))

    @property
    def env_name(self):
        return "TABPRO_OPT_" + self.name.upper().replace("-", "_")

    def label_of(self, value):
        return dict(self.choices).get(value, value)

    def describe(self, value):
        if self.kind == "multi":
            picked = [v for v in value.split(",") if v]
            return ", ".join(self.label_of(v) for v in picked) if picked else "nothing"
        return self.label_of(value)


class Step:
    """One wizard step (or a hardware fix shown as a step)."""

    def __init__(self, sid, path, conf, kind="step"):
        self.id, self.path, self.kind = sid, path, kind
        self.title = conf.get("title", sid)
        self.summary = conf.get("summary", "")
        self.description = conf.get("description", "")
        self.phase = conf.get("phase", "apps")
        self.order = int(conf.get("order", "500"))
        def yes(key, default="no"):
            return conf.get(key, default).lower() == "yes"
        self.root, self.reboot, self.oneshot = yes("root", "yes"), yes("reboot"), yes("oneshot")
        self.recommended, self.minimal = yes("recommended"), yes("minimal")
        self.atomic_ok = conf.get("atomic", "yes").lower() != "no"      # works on rpm-ostree systems?
        self.options = [Option(k[len("option."):], v) for k, v in conf.items() if k.startswith("option.")]
        self.extra_env = {}

    def script(self, name):
        return os.path.join(self.path, name + ".sh")

    def defaults(self):
        return {o.name: o.default for o in self.options}


def load_steps(core, fixes):
    """All wizard steps in the order they run."""
    steps = []
    steps_dir = os.path.join(core.ROOT, "steps")
    if os.path.isdir(steps_dir):
        for name in sorted(os.listdir(steps_dir)):
            conf = os.path.join(steps_dir, name, "step.conf")
            if os.path.isfile(conf):
                steps.append(Step(name, os.path.join(steps_dir, name), core.parse_conf(conf)))
    for n, fix in enumerate(fixes):
        conf = {"title": fix.title, "summary": fix.summary, "description": fix.description, "phase": HARDWARE_PHASE,
                "order": str(50 + n), "root": "yes" if fix.root else "no", "reboot": "yes" if fix.reboot else "no",
                "recommended": "yes", "minimal": "yes", "atomic": "no"}   # kernel module / /lib/firmware / compiler
        steps.append(Step(fix.id, fix.path, conf, kind="fix"))
    phase_rank = {p: i for i, (p, _) in enumerate(PHASES)}
    steps.sort(key=lambda s: (phase_rank.get(s.phase, 99), s.order, s.id))
    return steps


# ----------------------------------------------------------------------------
# Environment, state and running
# ----------------------------------------------------------------------------
def system_summary(core):
    info = {}
    try:
        with open("/etc/os-release", encoding="utf-8") as fh:
            for line in fh:
                k, _, v = line.strip().partition("=")
                info[k] = v.strip('"')
    except OSError:
        pass
    pm = "dnf5" if shutil.which("dnf5") else ("dnf" if shutil.which("dnf") else "none")
    atomic = os.path.exists("/run/ostree-booted")
    session = os.environ.get("XDG_SESSION_TYPE", "unknown")
    return {"os": info.get("PRETTY_NAME", "unknown OS"), "id": info.get("ID", ""), "version": info.get("VERSION_ID", ""),
            "pm": pm, "atomic": atomic, "session": session,
            "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown")}


def state_path(core):
    return os.path.join(core.invoking_user().pw_dir, ".local", "state", "tabify-GalaxyTPS", "wizard.json")


def load_state(core):
    try:
        with open(state_path(core), encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        return {"steps": {}}
    if not isinstance(state, dict) or not isinstance(state.get("steps"), dict):
        return {"steps": {}}
    return state


def save_state(core, state):
    """Write the progress file. Returns False when it could not be written; a failed chown after a
    good write still counts as saved (the file is only owned by root then)."""
    path = state_path(core)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=1)
    except OSError:
        return False
    if os.geteuid() == 0:
        try:
            user = core.invoking_user()
            os.chown(os.path.dirname(path), user.pw_uid, user.pw_gid)
            os.chown(path, user.pw_uid, user.pw_gid)
        except OSError:
            pass
    return True


def persist(core, state):
    """save_state for the text wizard: warn when the progress could not be saved, never stop."""
    ok = save_state(core, state)
    if not ok:
        print("  warning: could not save the wizard's progress (applied steps are still detected next time)", file=sys.stderr)
    return ok


def saved_options(state, step_id):
    entry = state.get("steps", {}).get(step_id)
    return entry.get("options") if isinstance(entry, dict) else None


def clean_values(step, raw, warn=None):
    """Option values for `step` from saved (untrusted) data: anything that is not a declared choice becomes the default.

    The values reach root scripts as environment variables, and the progress file is writable by the user.
    A multi value keeps its valid items (an unknown-only list becomes the default; an empty list is a valid
    "nothing selected"); options the step no longer declares are ignored.
    """
    warn = warn or (lambda msg: print("  note: " + msg, file=sys.stderr))
    values = step.defaults()
    if raw is None:
        return values
    if not isinstance(raw, dict):
        warn(f"saved options for '{step.id}' are not valid; using the defaults")
        return values
    for opt in step.options:
        if opt.name not in raw:
            continue
        value, allowed = raw[opt.name], [v for v, _l in opt.choices]
        if not isinstance(value, str):
            warn(f"saved value of '{step.id}.{opt.name}' is not text; using the default")
        elif opt.kind == "multi":
            items = [v for v in value.split(",") if v]
            kept = [v for v in items if v in allowed]
            if len(kept) != len(items):
                warn(f"ignored unknown choice(s) saved for '{step.id}.{opt.name}'")
            if kept or not items:
                values[opt.name] = ",".join(kept)
        elif value in allowed:
            values[opt.name] = value
        else:
            warn(f"saved value of '{step.id}.{opt.name}' is not a valid choice; using the default")
    return values


def run_step(core, step, values, action="apply", preview=False, elevator="sudo", on_output=None):
    """Run one step's apply/revert script. In preview mode a step's own script prints what it would do."""
    out = on_output or (lambda s: print(s, end=""))
    step.extra_env = {o.env_name: values.get(o.name, o.default) for o in step.options}
    step.extra_env["TABPRO_DRY_RUN"] = "1" if preview else "0"
    if step.kind == "fix" and preview:
        return core.run_fix(step, action, elevator, dry_run=True, on_output=out)
    return core.run_fix(step, action, elevator, dry_run=False, on_output=out)


def image_based():
    """Silverblue, Kinoite, Bazzite, CoreOS ...: / is read-only and packages are layered with rpm-ostree."""
    return os.path.exists("/run/ostree-booted")


def detect_step(core, step):
    """core.detect, but steps that cannot work on an image-based system are not applicable there."""
    if image_based() and not step.atomic_ok:
        return "n/a"
    return core.detect(step)


def has_desktop():
    return bool(shutil.which("gnome-shell"))


def should_run(step, preset, status):
    """Whether a non-interactive preset applies this step."""
    if status in ("n/a", "error"):
        return False
    if status == "applied" and not step.oneshot:
        return False
    return step.recommended if preset == "recommended" else step.minimal


# ----------------------------------------------------------------------------
# Text wizard
# ----------------------------------------------------------------------------
def wrap(text, indent="  ", width=78):
    return textwrap.fill(text, width=width, initial_indent=indent, subsequent_indent=indent)


def ask(prompt, default=""):
    try:
        raw = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(130) from None
    return raw or default


def choose_options_cli(step, values):
    for opt in step.options:
        cur = values.get(opt.name, opt.default)
        print(f"\n  {opt.label}")
        if opt.kind == "multi":
            picked = {v for v in cur.split(",") if v}
            while True:
                for n, (val, label) in enumerate(opt.choices, 1):
                    print("   %s%2d) %s" % ("[x] " if val in picked else "[ ] ", n, label))
                raw = ask("  numbers to toggle, Enter when done: ")
                if not raw:
                    break
                for tok in raw.replace(",", " ").split():
                    if tok.isdigit() and 1 <= int(tok) <= len(opt.choices):
                        picked.symmetric_difference_update({opt.choices[int(tok) - 1][0]})
            values[opt.name] = ",".join(v for v, _ in opt.choices if v in picked)
        else:
            for n, (val, label) in enumerate(opt.choices, 1):
                print("   %s%d) %s" % ("*" if val == cur else " ", n, label))
            raw = ask("  choose a number (Enter keeps the starred one): ")
            if raw.isdigit() and 1 <= int(raw) <= len(opt.choices):
                values[opt.name] = opt.choices[int(raw) - 1][0]
    return values


def show_options(step, values):
    for opt in step.options:
        print(f"    - {opt.label}: {opt.describe(values.get(opt.name, opt.default))}")


def cmd_wizard_cli(core, args, fixes, steps):
    interactive = sys.stdin.isatty() and not args.yes
    preset = args.preset or ("custom" if interactive else None)
    if preset is None:
        sys.exit("not interactive: choose what to apply with --preset recommended|minimal (and --yes)")
    if preset == "custom" and not sys.stdin.isatty():
        sys.exit("--preset custom needs a terminal; use recommended or minimal for unattended runs")
    info = system_summary(core)
    ok, hw = core.hardware_check()
    print("\n=== Galaxy TabPro S setup wizard ===")
    print("  Machine : {}{}".format(hw, "" if ok else "   (NOT a TabPro S; the hardware fixes are left out)"))
    print("  System  : {}   package manager: {}   session: {}".format(info["os"], info["pm"], info["session"]))
    if info["id"] != "fedora":
        print("  note: this is not Fedora; package steps may not work")
    if info["atomic"]:
        print("  note: image-based Fedora (Silverblue / Kinoite / CoreOS...). Steps that need packages, a kernel")
        print("        module or a writable /usr are marked not applicable; settings-only steps still work.")
    if not has_desktop():
        print("  note: GNOME Shell is not installed (CoreOS, server or other desktop?): touch and display steps")
        print("        will be skipped; this wizard is meant for a Fedora Workstation (GNOME) install.")
    if not core.confirm_cli(args):
        print("Cancelled; nothing was changed.")
        return 1
    state = load_state(core)
    elevator = "sudo"
    results, needs_reboot, needs_relogin = {}, False, False
    total = len(steps)
    current_phase = None
    for n, step in enumerate(steps, 1):
        if step.phase != current_phase:
            if current_phase == HARDWARE_PHASE and needs_reboot and not args.dry_run and offer_reboot_cli(interactive):
                return 0
            current_phase = step.phase
            print("\n" + "=" * 70 + f"\n  {PHASE_NAMES.get(step.phase, step.phase)}\n" + "=" * 70)
        status = detect_step(core, step)
        values = clean_values(step, saved_options(state, step.id))
        tag = {"applied": "already applied", "not applied": "not applied", "n/a": "not applicable here", "error": "could not check"}[status]
        print("\n[%d/%d] %s   (%s)" % (n, total, step.title, tag))
        print(wrap(step.summary))
        if status == "n/a":
            results[step.id] = NOT_APPLICABLE
            print("  -> skipped: not applicable on this machine")
            continue
        action = None
        if not interactive:
            action = "apply" if should_run(step, preset, status) else "skip"
            if action == "skip":
                results[step.id] = ALREADY if status == "applied" else SKIPPED
                print("  -> %s" % ("already applied" if status == "applied" else f"not part of the {preset} preset"))
                continue
        default_key = "a" if (step.recommended and status != "applied") else "s"
        while action is None:
            if step.options:
                print("  Options:")
                show_options(step, values)
            keys = "(a)pply  " + ("(c)hange options  " if step.options else "") + "(p)review  (d)etails  (s)kip  (q)uit"
            raw = ask(f"  {keys} [{default_key}]: ", default_key).lower()[:1]
            if raw == "q":
                print("Stopped. Run `tabify-GalaxyTPS wizard` again to continue; applied steps are detected.")
                persist(core, state)
                return 0
            if raw == "d":
                print("\n" + wrap(step.description or step.summary) + "\n")
            elif raw == "c" and step.options:
                choose_options_cli(step, values)
            elif raw == "p":
                print("  -- preview (nothing is changed) --")
                run_step(core, step, values, "apply", preview=True, elevator=elevator)
            elif raw == "s":
                action = "skip"
            elif raw == "a":
                action = "apply"
        if action == "skip":
            results[step.id] = SKIPPED
            continue
        print(f"  -- applying: {step.title} --")
        rc = run_step(core, step, values, "apply", preview=args.dry_run, elevator=elevator)
        results[step.id] = DONE if rc == 0 else FAILED
        if rc != 0:
            print("  !! %s failed (exit code %d). Later steps are unaffected." % (step.id, rc))
        elif not args.dry_run:
            needs_reboot = needs_reboot or step.reboot
            needs_relogin = needs_relogin or step.id == "on-screen-keyboard"
            state.setdefault("steps", {})[step.id] = {"options": values, "time": time.strftime("%Y-%m-%d %H:%M"), "result": DONE}
            persist(core, state)
    print_report(results, steps, needs_reboot, needs_relogin, args.dry_run)
    if needs_reboot and interactive and not args.dry_run:
        offer_reboot_cli(interactive, final=True)
    return 0 if FAILED not in results.values() else 1


def offer_reboot_cli(interactive, final=False):
    print("\nA reboot is needed %s." % ("to finish these changes" if final else "before the hardware fixes take effect"))
    if not interactive:
        print("Reboot when convenient%s." % ("" if final else ", then run `tabify-GalaxyTPS wizard` to continue"))
        return False
    if not final:
        print("The wizard can continue after the reboot: run `tabify-GalaxyTPS wizard` again; applied steps are detected.")
    if ask("Reboot now? [y/N]: ", "n").lower().startswith("y"):
        subprocess.run(["systemctl", "reboot"], check=False)
        return True
    return False


def print_report(results, steps, needs_reboot, needs_relogin, dry):
    print("\n" + "=" * 70 + "\n  Summary%s\n" % (" (preview, nothing was changed)" if dry else "") + "=" * 70)
    for step in steps:
        r = results.get(step.id)
        if r:
            print("  %-16s %s" % (r, step.title))
    failed = [s for s in steps if results.get(s.id) == FAILED]
    if failed:
        print("\n  Failed: {}. Re-run `tabify-GalaxyTPS wizard --only ID` to retry one.".format(", ".join(s.id for s in failed)))
    if not dry:
        if needs_reboot:
            print("\n  Reboot to finish: kernel, boot options or firmware changed.")
        if needs_relogin:
            print("  Log out and back in so GNOME Shell loads the on-screen keyboard.")
        print("  Undo anything: `tabify-GalaxyTPS wizard --revert ID`   Read more: `tabify-GalaxyTPS help wizard`")
        print("  Other tools: `tabify-GalaxyTPS gui` (hardware-fix window), `menu` (text menu), `list` (status of each fix)")


def cmd_wizard_list(core, steps):
    phase = None
    for step in steps:
        if step.phase != phase:
            phase = step.phase
            print(f"\n{PHASE_NAMES.get(phase, phase).upper()}")
        flags = "recommended" if step.recommended else "optional"
        print("  %-20s %s  [%s%s]" % (step.id, step.title, flags, ", reboot" if step.reboot else ""))
        print("  %-20s %s" % ("", step.summary))
        for opt in step.options:
            print("  %-20s   option: %s (default: %s)" % ("", opt.label, opt.describe(opt.default)))
    return 0


def cmd_wizard_revert(core, args, steps):
    by_id = {s.id: s for s in steps}
    bad = [i for i in args.revert if i not in by_id]
    if bad:
        print("unknown step(s): {}\nknown: {}".format(", ".join(bad), ", ".join(by_id)), file=sys.stderr)
        raise SystemExit(2)
    if not core.confirm_cli(args):
        print("Cancelled; nothing was changed.")
        return 1
    worst = 0
    for sid in args.revert:
        step = by_id[sid]
        print(f"== revert {sid}: {step.title}")
        rc = run_step(core, step, step.defaults(), "revert", preview=args.dry_run)
        worst = worst or rc
    return worst


def split_ids(value):
    """--only / --skip values: comma-separated and/or repeated, duplicates dropped, order kept."""
    out = []
    for chunk in ([value] if isinstance(value, str) else (value or [])):
        for item in chunk.split(","):
            item = item.strip()
            if item and item not in out:
                out.append(item)
    return out


def cmd_wizard(core, args, fixes):
    every_step = load_steps(core, fixes)
    known = [s.id for s in every_step]
    only, skip = split_ids(args.only), split_ids(args.skip)
    for flag, given, ids in (("--only", args.only, only), ("--skip", args.skip, skip)):
        if given is not None and not ids:        # an empty shell variable must not mean "every step"
            print(f"{flag} needs at least one step id", file=sys.stderr)
            raise SystemExit(2)
    unknown = [i for i in only + skip if i not in known]
    if unknown:                                  # checked before anything is filtered out
        print("unknown step(s): {}\nknown: {}".format(", ".join(unknown), ", ".join(known)), file=sys.stderr)
        raise SystemExit(2)
    steps = every_step
    if only:
        steps = [s for s in steps if s.id in only]
    if skip:
        steps = [s for s in steps if s.id not in skip]
    if args.list:
        return cmd_wizard_list(core, steps)
    if args.revert:
        return cmd_wizard_revert(core, args, every_step)
    # The wizard is useful on any Fedora machine; only the hardware phase needs a TabPro S.
    left_out = []
    if not args.force and not core.hardware_check()[0]:
        left_out = [s for s in steps if s.phase == HARDWARE_PHASE]
        steps = [s for s in steps if s.phase != HARDWARE_PHASE]
        if left_out:
            print("Not a Galaxy TabPro S: leaving out the hardware step(s) {} (use --force to include them).".format(", ".join(s.id for s in left_out)), file=sys.stderr)
    if not steps:
        if left_out:
            print("Nothing to do on this machine.")
            return 0
        sys.exit("no steps selected")
    graphical = bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))
    if not args.cli and graphical and not args.preset and not args.yes:
        return cmd_wizard_gui(core, args, fixes, steps)
    return cmd_wizard_cli(core, args, fixes, steps)


# ----------------------------------------------------------------------------
# GUI wizard (GTK4 + libadwaita), touch friendly
# ----------------------------------------------------------------------------
def cmd_wizard_gui(core, args, fixes, steps):
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gdk, GLib, Graphene, Gtk
    except (ImportError, ValueError) as exc:
        print(f"GUI not available ({exc}). Using the text wizard.", file=sys.stderr)
        return cmd_wizard_cli(core, args, fixes, steps)

    info = system_summary(core)
    hw_ok, hw_desc = core.hardware_check()
    state = load_state(core)
    CSS = b"""
    button.big { min-height: 52px; min-width: 110px; font-weight: bold; }
    textview.log { font-family: monospace; font-size: 10pt; }
    """

    class Win(Adw.ApplicationWindow):
        def __init__(self, app):
            super().__init__(application=app, title="Galaxy TabPro S setup")
            self.set_default_size(760, 940)
            self.index = -1                      # -1 = intro, len(steps) = finish
            self.values = {s.id: clean_values(s, saved_options(state, s.id)) for s in steps}
            self.results, self.status, self.widgets = {}, {}, {}
            self.preset = "recommended"
            self.selected = {}
            self.busy, self.needs_reboot, self.needs_relogin = False, False, False
            self.status_row = None
            self.connect("close-request", self.on_close_request)

            tv = Adw.ToolbarView()
            tv.add_top_bar(Adw.HeaderBar())
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.progress = Gtk.ProgressBar(margin_start=18, margin_end=18, margin_top=6)
            self.where = Gtk.Label(xalign=0, margin_start=18, margin_end=18, margin_bottom=6)
            self.where.add_css_class("dim-label")
            outer.append(self.progress)
            outer.append(self.where)
            self.scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
            outer.append(self.scroller)
            bar = Gtk.Box(spacing=12, margin_start=18, margin_end=18, margin_top=10, margin_bottom=14, halign=Gtk.Align.CENTER)
            self.btn_back = self.mkbtn("Back", self.on_back)
            self.btn_skip = self.mkbtn("Skip", self.on_skip)
            self.btn_prev = self.mkbtn("Preview", self.on_preview)
            self.btn_go = self.mkbtn("Apply", self.on_go, suggested=True)
            for b in (self.btn_back, self.btn_skip, self.btn_prev, self.btn_go):
                bar.append(b)
            outer.append(bar)
            tv.set_content(outer)
            self.toasts = Adw.ToastOverlay()
            self.toasts.set_child(tv)
            self.set_content(self.toasts)
            self.show_page()

        @staticmethod
        def mkbtn(label, cb, suggested=False):
            b = Gtk.Button(label=label)
            b.add_css_class("big")
            b.add_css_class("pill")
            if suggested:
                b.add_css_class("suggested-action")
            b.connect("clicked", lambda _b: cb())
            return b

        # ---- pages -----------------------------------------------------
        def page(self):
            p = Adw.PreferencesPage()
            self.scroller.set_child(p)
            return p

        def show_page(self):
            n = len(steps)
            self.progress.set_fraction(max(0, self.index) / n if n else 1)
            self.btn_back.set_sensitive(self.index > 0 and not self.busy)
            if self.index < 0:
                self.show_intro()
            elif self.index >= n:
                self.show_finish()
            else:
                self.show_step(steps[self.index])

        def show_intro(self):
            self.where.set_text("Welcome")
            p = self.page()
            g = Adw.PreferencesGroup(title="Set up your Galaxy TabPro S",
                                     description="This wizard takes a fresh Fedora install through the steps that make the tablet usable: "
                                                 "fixes for hardware that does not work out of the box, speed-ups, optional cleanup, "
                                                 "apps, and touch settings. Every step explains itself, offers options, can be previewed "
                                                 "and can be skipped.")
            row = Adw.ActionRow(title="This machine", subtitle=esc("{}{}".format(hw_desc, "" if hw_ok else "   (not a TabPro S: the hardware fixes are left out)")))
            g.add(row)
            g.add(Adw.ActionRow(title="System", subtitle=esc("{}    package manager: {}    session: {}".format(info["os"], info["pm"], info["session"]))))
            p.add(g)
            if info["atomic"]:
                g.add(Adw.ActionRow(title="Image-based Fedora detected", subtitle="Steps that need packages, a kernel module or a writable /usr are skipped here; settings-only steps still work."))
            pg = Adw.PreferencesGroup(title="Which steps should be suggested?",
                                      description="The suggested steps are highlighted. You always decide: every step can be applied or skipped.")
            combo = Adw.ComboRow(title="Preset")
            combo.set_model(Gtk.StringList.new(["Recommended", "Minimal (fixes only)", "Nothing selected (I will choose)"]))
            combo.connect("notify::selected", lambda c, _p: setattr(self, "preset", ("recommended", "minimal", "custom")[c.get_selected()]))
            pg.add(combo)
            p.add(pg)
            wg = Adw.PreferencesGroup(title=esc(core.WARNING_TITLE), description=esc(core.WARNING_BODY))
            p.add(wg)
            self.btn_skip.set_visible(False)
            self.btn_prev.set_visible(False)
            self.btn_go.set_label("I understand, start")
            self.btn_go.set_sensitive(True)

        def show_step(self, step):
            n = len(steps)
            self.where.set_text("Step %d of %d  -  %s" % (self.index + 1, n, PHASE_NAMES.get(step.phase, step.phase)))
            status = detect_step(core, step)
            self.status[step.id] = status
            p = self.page()
            g = Adw.PreferencesGroup(title=esc(step.title), description=esc(step.summary))
            note = STATUS_NOTE[status] + ("  (reboot needed afterwards)" if step.reboot else "")
            self.status_row = Adw.ActionRow(title="Status", subtitle=esc(note))
            g.add(self.status_row)
            more = Adw.ExpanderRow(title="What this does")
            lbl = Gtk.Label(label=step.description or step.summary, wrap=True, xalign=0, margin_top=8, margin_bottom=10,
                            margin_start=14, margin_end=14, selectable=False)
            more.add_row(lbl)
            g.add(more)
            p.add(g)
            self.widgets[step.id] = {}
            if step.options:
                og = Adw.PreferencesGroup(title="Options")
                for opt in step.options:
                    cur = self.values[step.id].get(opt.name, opt.default)
                    if opt.kind == "multi":
                        ex = Adw.ExpanderRow(title=esc(opt.label), subtitle=esc(opt.describe(cur)), expanded=True)
                        sw_map = {}
                        for val, label in opt.choices:
                            sw = Adw.SwitchRow(title=esc(label))
                            sw.set_active(val in cur.split(","))
                            sw.connect("notify::active", lambda _s, _p, st=step, o=opt, m=sw_map, e=ex: self.multi_changed(st, o, m, e))
                            ex.add_row(sw)
                            sw_map[val] = sw
                        og.add(ex)
                        self.widgets[step.id][opt.name] = sw_map
                    else:
                        combo = Adw.ComboRow(title=esc(opt.label))
                        combo.set_model(Gtk.StringList.new([label for _v, label in opt.choices]))
                        vals = [v for v, _l in opt.choices]
                        combo.set_selected(vals.index(cur) if cur in vals else 0)
                        combo.connect("notify::selected", lambda c, _p, st=step, o=opt, vs=vals: self.values[st.id].__setitem__(o.name, vs[c.get_selected()]))
                        og.add(combo)
                p.add(og)
            lg = Adw.PreferencesGroup(title="Output")
            self.log = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.log.add_css_class("log")
            sc = Gtk.ScrolledWindow(min_content_height=170)
            sc.set_child(self.log)
            lg.add(sc)
            p.add(lg)
            self.log_group = lg
            lg.set_visible(False)
            usable = status in ("applied", "not applied") and (hw_ok or step.kind != "fix" or args.force)
            self.btn_skip.set_visible(True)
            self.btn_prev.set_visible(True)
            self.btn_prev.set_sensitive(usable and not self.busy)
            self.btn_skip.set_sensitive(not self.busy)
            if step.id in self.results:
                self.btn_go.set_label("Next")
            else:
                self.btn_go.set_label("Apply again" if status == "applied" else ("Apply" if usable else "Next"))
            self.btn_go.set_sensitive(not self.busy)
            preselect = (self.preset == "recommended" and step.recommended) or (self.preset == "minimal" and step.minimal)
            self.suggest = usable and status != "applied" and preselect
            if self.suggest:
                self.btn_go.add_css_class("suggested-action")
            else:
                self.btn_go.remove_css_class("suggested-action")

        def multi_changed(self, step, opt, sw_map, expander):
            picked = [v for v, sw in sw_map.items() if sw.get_active()]
            self.values[step.id][opt.name] = ",".join(picked)
            expander.set_subtitle(esc(opt.describe(",".join(picked))))

        def show_finish(self):
            self.where.set_text("All done")
            self.progress.set_fraction(1.0)
            p = self.page()
            g = Adw.PreferencesGroup(title="Summary", description="What happened in this session.")
            for s in steps:
                r = self.results.get(s.id) or ("not applicable" if self.status.get(s.id) == "n/a" else "not visited")
                g.add(Adw.ActionRow(title=esc(s.title), subtitle=esc(r)))
            p.add(g)
            tips = []
            if self.needs_reboot:
                tips.append("Reboot to finish: kernel, boot options or firmware changed.")
            if self.needs_relogin:
                tips.append("Log out and back in so GNOME Shell loads the on-screen keyboard.")
            tips.append("Undo a step from a terminal with: tabify-GalaxyTPS wizard --revert STEP-ID")
            tips.append("Other tools: tabify-GalaxyTPS gui (hardware-fix window), menu (text menu), list (status of each fix)")
            p.add(Adw.PreferencesGroup(title="Next", description=esc("\n".join(tips))))
            self.btn_skip.set_visible(False)
            self.btn_prev.set_visible(False)
            self.btn_go.set_label("Reboot now" if self.needs_reboot else "Close")
            self.btn_go.set_sensitive(True)

        # ---- navigation and actions -----------------------------------
        def goto(self, i):
            self.index = max(-1, min(len(steps), i))
            self.show_page()

        def on_back(self):
            if not self.busy:
                self.goto(self.index - 1)

        def on_skip(self):
            if self.busy or not (0 <= self.index < len(steps)):
                return
            self.results.setdefault(steps[self.index].id, SKIPPED)
            self.goto(self.index + 1)

        def on_preview(self):
            self.start(preview=True)

        def on_go(self):
            if self.busy:
                return
            if self.index < 0:
                self.goto(0)
            elif self.index >= len(steps):
                if self.needs_reboot:
                    subprocess.run(["systemctl", "reboot"], check=False)
                self.get_application().quit()
            else:
                step = steps[self.index]
                if step.id in self.results or self.status.get(step.id) not in ("applied", "not applied"):
                    self.goto(self.index + 1)
                else:
                    self.start(preview=False)

        def append(self, text):
            def _do():
                buf = self.log.get_buffer()
                buf.insert(buf.get_end_iter(), text)
                # one persistent mark at the end, moved each time (a new mark per line would pile up)
                mark = buf.get_mark("end")
                if mark is None:
                    mark = buf.create_mark("end", buf.get_end_iter(), False)
                else:
                    buf.move_mark(mark, buf.get_end_iter())
                self.log.scroll_to_mark(mark, 0, False, 0, 0)
                return False
            GLib.idle_add(_do)

        def on_close_request(self, _w):
            """Closing while a root step runs would leave a package transaction running unattended."""
            if not self.busy or getattr(self, "close_confirmed", False):
                return False
            ask_dialog(Adw, self, "A step is still running",
                       "Closing now leaves the running change unattended. It will carry on in the background "
                       "and you will not see whether it finishes. Wait for it unless you must stop.",
                       [("wait", "Keep waiting"), ("close", "Close anyway")], "wait", destructive="close",
                       on_response=lambda r: (setattr(self, "close_confirmed", True), self.close()) if r == "close" else None)
            return True

        def start(self, preview):
            step = steps[self.index]
            self.busy = True
            for b in (self.btn_back, self.btn_skip, self.btn_prev, self.btn_go):
                b.set_sensitive(False)
            self.log_group.set_visible(True)
            self.log.get_buffer().set_text("")
            values = dict(self.values[step.id])
            threading.Thread(target=self.worker, args=(step, values, preview), daemon=True).start()

        def worker(self, step, values, preview):
            rc, new_status = 1, None
            try:
                self.append("-- {}: {} --\n".format("preview" if preview else "applying", step.title))
                rc = run_step(core, step, values, "apply", preview=preview, elevator="pkexec", on_output=self.append)
                if rc == 0 and not preview:
                    new_status = detect_step(core, step)          # off the UI thread; refreshes the status row
            except Exception as exc:                              # never leave the window stuck in "busy"
                self.append(f"!! unexpected error: {exc}\n")
                rc = 1

            def done():
                try:
                    if preview:
                        self.append("-- preview finished; nothing was changed --\n" if rc == 0 else "!! preview failed (exit code %d) --\n" % rc)
                    else:
                        self.results[step.id] = DONE if rc == 0 else FAILED
                        if rc == 0:
                            self.needs_reboot = self.needs_reboot or step.reboot
                            self.needs_relogin = self.needs_relogin or step.id == "on-screen-keyboard"
                            state.setdefault("steps", {})[step.id] = {"options": values, "time": time.strftime("%Y-%m-%d %H:%M"), "result": DONE}
                            if not save_state(core, state):
                                self.toasts.add_toast(Adw.Toast(title="Could not save the wizard's progress"))
                            if new_status:
                                self.status[step.id] = new_status
                                if self.status_row is not None:
                                    self.status_row.set_subtitle(esc(STATUS_NOTE[new_status]))
                            self.append("-- finished OK --\n")
                        else:
                            self.append("!! failed (exit code %d). You can fix the problem and apply again, or skip. --\n" % rc)
                        self.btn_go.set_label("Next" if rc == 0 else "Apply again")
                finally:
                    self.busy = False
                    for b in (self.btn_back, self.btn_skip, self.btn_prev, self.btn_go):
                        b.set_sensitive(True)
                return False
            GLib.idle_add(done)

        # ---- screenshots for the README (tabify-GalaxyTPS wizard --screenshot-dir DIR) ----
        @staticmethod
        def snap(widget, path, scale=2):
            w, h = widget.get_width(), widget.get_height()
            snapshot = Gtk.Snapshot.new()
            snapshot.scale(scale, scale)
            Gtk.WidgetPaintable.new(widget).snapshot(snapshot, w, h)
            node = snapshot.to_node()
            area = Graphene.Rect().init(0, 0, w * scale, h * scale)
            widget.get_native().get_renderer().render_texture(node, area).save_to_png(path)

        def run_shots(self, outdir, ids):
            os.makedirs(outdir, exist_ok=True)
            seq = [lambda: self.snap(self, os.path.join(outdir, "wizard-intro.png"))]
            for sid in ids:
                idx = next((i for i, s in enumerate(steps) if s.id == sid), None)
                if idx is None:
                    continue
                seq.append(lambda i=idx: self.goto(i))
                seq.append(lambda s=sid: self.snap(self, os.path.join(outdir, f"wizard-{s}.png")))
            seq.append(lambda: self.get_application().quit())
            delay = int(os.environ.get("TABPRO_SHOT_DELAY_MS", "2500"))

            tries = {}

            def run(i):
                try:
                    seq[i]()
                except Exception as exc:             # a page not rendered yet: look again a few times
                    tries[i] = tries.get(i, 0) + 1
                    if tries[i] < 4:
                        GLib.timeout_add(delay, run, i)
                        return False
                    print("screenshot step %d failed: %s" % (i, exc), file=sys.stderr)
                if i + 1 < len(seq):
                    GLib.timeout_add(delay, run, i + 1)
                return False
            run(0)

    class App(Adw.Application):
        def __init__(self):
            super().__init__(application_id="io.github.tabify_GalaxyTPS.wizard" + (".screenshots" if args.screenshot_dir else ""))

        def do_activate(self):
            provider = Gtk.CssProvider()
            if hasattr(provider, "load_from_string"):
                provider.load_from_string(CSS.decode())
            else:
                provider.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = Win(self)
            win.present()
            if args.screenshot_dir:
                GLib.timeout_add(2500, lambda: (win.run_shots(args.screenshot_dir, ["repos", "remove-software", "on-screen-keyboard"]), False)[1])

    return App().run([sys.argv[0]])
