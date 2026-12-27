#!/usr/bin/env python3
"""Regenerate docs/WIZARD.md from the step definitions in steps/.

    python3 tools/gen-wizard-doc.py            write docs/WIZARD.md
    python3 tools/gen-wizard-doc.py --check    exit 1 if docs/WIZARD.md is out of date (used by the tests)
"""
import importlib.machinery
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("core", os.path.join(ROOT, "tabify-GalaxyTPS"))
spec = importlib.util.spec_from_loader("core", loader)
core = importlib.util.module_from_spec(spec)
sys.modules["core"] = core
loader.exec_module(core)
import wizard

steps = wizard.load_steps(core, core.load_fixes())
UNDO = {
 "snapshot": "Revert deletes the snapshots this step created.",
 "dnf-settings": "Revert removes the marked block and restores any line it had parked.",
 "repos": "Revert removes the RPM Fusion release packages and the Flathub remote that this step added (not ones that were already there; Flathub is kept if Flathub apps are installed).",
 "system-update": "Updates cannot be undone by this tool; use `dnf history` to roll back a transaction.",
 "power-profile": "Revert restores the profile that was active before.",
 "indexing": "Revert restores the saved indexer settings.",
 "smt": "Revert puts `nosmt` back on every boot entry and in the GRUB defaults, without touching other lines of the GRUB file.",
 "disable-services": "Revert re-enables the services that were turned off.",
 "remove-software": "Every package removed, including dependencies, is recorded from the plan that was executed; Revert reinstalls exactly that list.",
 "browsers": "Revert removes Chrome only if this step installed it, and reinstalls Firefox if this step removed it.",
 "vlc": "Revert restores the saved vlcrc and removes VLC only if this step installed it.",
 "streaming": "Revert deletes the two launchers and their icons.",
 "games": "Revert removes the games this step installed.",
 "claude-code": "Revert removes the plugin and Claude Code, with the installer's download cache in `~/.claude/downloads`, only if this step installed them; the rest of `~/.claude` is kept, and a plugin added to a Claude Code that was already installed is left in place. Changes the installer may have made to shell startup files or `~/.claude.json` are not undone.",
 "on-screen-keyboard": "Revert removes the extension and puts the built-in keyboard setting back as it was.",
 "display": "Revert restores every value that was changed.",
 "app-grid": "Revert restores the saved layout and folders exactly.",
}
out = []
w = out.append
w("# The setup wizard\n")
w("A fresh Fedora install on the Galaxy TabPro S needs a handful of fixes and settings before it is pleasant to use. The wizard walks through them in a sensible order. Every step explains itself, has options, can be previewed without changing anything, can be skipped, and can be undone later.\n")
w("## Starting it\n")
w("```\ntabify-GalaxyTPS                              # same as: wizard\ntabify-GalaxyTPS wizard                       # graphical wizard on a desktop, text wizard otherwise\ntabify-GalaxyTPS wizard --cli                 # force the text wizard\ntabify-GalaxyTPS wizard --list                # every step, its order and its options\ntabify-GalaxyTPS wizard --dry-run             # preview every step, change nothing\ntabify-GalaxyTPS --force wizard --yes --preset recommended   # unattended\ntabify-GalaxyTPS wizard --only repos,vlc      # just these steps\ntabify-GalaxyTPS wizard --skip remove-software\ntabify-GalaxyTPS wizard --revert vlc games    # undo steps\n```\n")
w("Run it as your normal user. Steps that need root ask for your password with `pkexec` (graphical) or `sudo` (text). It is safe to stop and start again: steps that are already in place are detected and shown as such, and the options you chose last time are remembered.\n")
w("## Presets\n")
w("- **Recommended** suggests every step marked recommended below, with its default options.\n- **Minimal** suggests only the safety snapshot, the update and the hardware fixes.\n- **Custom** suggests nothing; you pick each step.\n")
w("In the graphical wizard a preset only highlights the suggested steps; you still press Apply or Skip on each one. Unattended runs (`--preset` with `--yes`) apply the suggested steps with their default options.\n")
w("## The order, and why\n")
w("1. **Safety** first, so there is something to go back to.\n2. **System**: package-manager settings, extra software sources, then a full update. Later steps install from these sources, and the hardware fixes need the current kernel.\n3. **Hardware fixes**, then a reboot checkpoint, because the fixes only take effect on the next boot. The wizard offers to reboot and can be started again afterwards.\n4. **Speed**: power profile, file indexing and the CPU threads.\n5. **Cleanup**: remove software you do not need and turn off unneeded services. This is after the update, so it works on the current package set.\n6. **Apps**: browsers, then VLC, then the streaming launchers, then games, then the optional Claude Code step.\n7. **Touch and display**: keyboard, text size, then the app grid last, so it includes everything just installed.\n")
w("## Other Fedora versions and desktops\n")
w("The wizard never hard-codes a Fedora release. It detects `dnf5` or `dnf` (older releases), asks `rpm` which packages are really installed, looks up the RPM Fusion packages for your release, and skips settings that your GNOME does not have. It has been exercised on Fedora 45 and, in containers, on Fedora 40 (dnf4); other releases are expected to work but are untested. On a machine that is not a Galaxy TabPro S the hardware phase is left out (use `--force` to keep it).\n")
w("**Image-based Fedora (Silverblue, Kinoite, Bazzite, CoreOS).** `/usr` is read-only and software is layered with `rpm-ostree`, so any step that installs packages, builds a kernel module, edits boot arguments or writes to `/lib/firmware` is marked not applicable there. Steps that only change your user settings or systemd units still work: power profile, services, indexing, display, keyboard and the app grid. The hardware fixes are therefore not offered on these systems. CoreOS has no desktop at all, so the touch steps are skipped; the wizard is meant for Fedora Workstation.\n")
w("## Safety\n")
w("- A use-at-your-own-risk confirmation is required before anything changes.\n- **Preview** shows exactly what a step would do. Nothing is changed.\n- Removals are checked with a dry run first, and skipped if they would remove the desktop, network stack, kernel or other protected software. An empty or refused plan counts as unsafe.\n- Every change is recorded, so each step has a Revert.\n- The keyboard extension is downloaded from extensions.gnome.org when you choose it; it is not part of this project.\n")
w("## Steps\n")
cur = None
for s in steps:
    if s.phase != cur:
        cur = s.phase
        w(f"\n### {wizard.PHASE_NAMES.get(cur, cur)}\n")
    w(f"#### `{s.id}` - {s.title}\n")
    flags = ["suggested by the Recommended preset" if s.recommended else "optional", "needs root" if s.root else "runs as you"]
    if s.reboot:
        flags.append("reboot needed")
    flags.append("works on image-based Fedora" if s.atomic_ok else "not available on image-based Fedora")
    w("{}.\n".format(", ".join(flags).capitalize()))
    w(s.description + "\n")
    if s.options:
        w("Options:\n")
        for o in s.options:
            if o.kind == "multi":
                w("- **{}** (pick any). Default: {}. Choices: {}.".format(o.label, o.describe(o.default), "; ".join(label for _v, label in o.choices)))
            else:
                w("- **{}**. Default: {}. Choices: {}.".format(o.label, o.describe(o.default), "; ".join(label for _v, label in o.choices)))
        w("")
    if s.id in UNDO:
        w("Undo: " + UNDO[s.id] + "\n")
    else:
        w(f"Undo: see the fix's own page (`tabify-GalaxyTPS help {s.id}`).\n")
w("## Adding a step\n")
w("A step is a folder under `steps/` with `step.conf`, `detect.sh`, `apply.sh` and `revert.sh`. `step.conf` holds `title`, `summary`, `description`, `phase`, `order`, `root`, `reboot`, `recommended`, `minimal`, `atomic=no` for steps that cannot work on image-based systems, and `option.NAME=Label|choice|default|value:Label,...` (or `multi`) lines. Options reach the scripts as `TABPRO_OPT_NAME`; `TABPRO_DRY_RUN=1` means preview. `detect.sh` exits 0 when applied, 1 when not, 2 when not applicable. The helpers in `lib/common.sh` (`opt`, `run`, `plan_remove`, `as_user`, `gs_set`, ...) handle options, previews, protected removals and user settings.\n")
text = "\n".join(out)
path = os.path.join(ROOT, "docs", "WIZARD.md")
if "--check" in sys.argv:
    with open(path, encoding="utf-8") as fh:
        sys.exit(0 if fh.read() == text else 1)
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("wrote docs/WIZARD.md,", len(steps), "steps")
