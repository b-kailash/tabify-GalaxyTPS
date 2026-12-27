# Decisions

Each entry: the choice, the reason, and what was rejected.

**1. A new repository instead of a fork of the upstream work.** Upstream is a 2016 snapshot of a personal fix. The owner wanted their
own project that credits upstream (`UPSTREAM.md` lists exactly what is reused and at which commit). *Rejected:* a fork, because the
history and scope are different.

**2. Fixes as folders of shell scripts behind one contract.** Easy to read, audit and run by hand; any front end can drive them.
*Rejected:* one monolithic installer (no choice) and Python for system changes (harder for users to audit).

**3. Detection by marker, unprivileged.** `detect.sh` runs as the user, so state lives in readable markers. *Cost:* a change made by hand
shows as not applied. *Accepted* because re-applying is idempotent.

**4. The wizard is built on the same contract.** Steps are the same shape as fixes, with options and a phase added. One runner, one set
of docs tooling, one test style. *Rejected:* a separate wizard engine.

**5. Version-agnostic by detection, not tables.** The package manager, GNOME version, available schemas and tools are detected at run
time; no release numbers appear in steps (a test enforces it). *Rejected:* a per-release compatibility matrix, which would rot.

**6. Preview is the step's own code in a no-change mode.** More honest than printing a command line. *Cost:* every script must honour
`TABPRO_DRY_RUN`; helpers do most of it.

**7. Every removal is dry-run planned, grouped and recorded.** Chosen after finding that one unsafe package would otherwise veto the
whole removal. Revert reinstalls the recorded list.

**8. The third-party keyboard is offered but never bundled.** First the project excluded it (it did not work on GNOME 51). After the
owner got it working with a small patch, it was added as an *option*, downloaded at run time from its official source, with the patch
applied locally and clearly flagged unofficial. *Rejected:* vendoring it (licence and maintenance burden) and making it the default.

**9. Leave device-specific system configuration out.** The author's NAS mount and `fstab` entry, account setup and streaming-channel
lists are personal; they are not in the project. Live TV playlists were excluded deliberately.

**10. A global `--force` for the hardware guard.** Placed before the subcommand so it cannot be passed by accident inside a step.

**11. No telemetry, no accounts, no network except downloads.** Matches the safety goal and the privacy rules.

**12. The Wi-Fi fix is kept though usually unnecessary.** It preserves the upstream note and may matter on other releases; the page says
so plainly. Upstream's "delete everything else in `/lib/firmware`" advice is not followed.

**13. Name.** The project was called `tabpro-fixes`. It is now `tabify-GalaxyTPS`. Files installed on a tablet by earlier versions
(`tabpro-audio-amp.service`, `tabpro-hda-coef-replay`, the hwdb rule) kept their names, so existing installs remain detectable and
revertable. Internal `TABPRO_*` variables also kept their names.

**14. No automatic reboot continuation.** The wizard offers a reboot and the user starts it again. A resume-after-login service would add
a persistent system change for a one-off convenience.

**15. Preview is enforced by the helpers, not by each script.** `pkg_install`, `pkg_remove` and `pkg_mark_user` return early in preview.
Alternatives were to fix the two known scripts only (leaves the trap for the next step) or to run steps in a sandbox (heavy, and
read-only checks need the real system). A static test guards the remaining raw calls.

**16. Plan removals once, fall back per group.** The recorded undo list must equal what dnf removes. The combined plan is
authoritative; per-group planning remains only as the recovery path when the combined plan is blocked. Alternative: keep per-group
planning and union the results (the previous design), which can miss combination-only dependencies.

**17. Protect package families by prefix.** Exact names miss subpackages. The cost is occasional over-blocking (a removal that touches
`systemd-networkd` is refused); a refused group is skipped with a message, which is the safe failure.

**18. The wizard runs on any Fedora; the hardware phase needs a TabPro S.** This makes the version-agnostic goal reachable on other
machines. The hardware fixes themselves keep their own DMI checks as a second guard.

**19. Revert acts on markers, not on presence.** See the undo rule in [fix-and-step-contract.md](fix-and-step-contract.md).

**20. Option values are validated where they are loaded.** One helper (`clean_values`) replaces anything that is not a declared
choice. Validating inside every script was rejected because the next step would forget it.

**21. Modernise, do not restructure.** Lint-clean code, f-strings, `AlertDialog`, a ruff and shellcheck configuration and a CI workflow
are in. Splitting the program into a package is out: it would break the tests' loader, the docs generator and every path in the docs
for no behaviour gain. It stays on the roadmap.

**22. `--only` and `--skip` validate before filtering.** A typo is an error everywhere, and a hardware-only selection on another
machine is a notice, not an error.

**23. CI is GitHub only.** The repository's remote is GitHub.

**24. The wizard is the default command.** It is the intended first-run path; `gui` and `menu` keep the older entry points.

**25. One window; hardware fixes are steps; light and airy.** The dense wizard window and the switch-style fix window are replaced by one
window (`ui_window.py`): a card per step, a step list on the right, large rows, system light or dark with a blue-teal accent, no blur
(GTK 4 cannot blur the desktop behind a window). *Why:* two windows to keep in step, small text and long pages on a touch screen.
*Given up:* the fix window's pending-changes summary; one fix is undone by opening its step and pressing Revert, and `apply`, `revert`
and `list` cover scripts. `gui` opens the same window on the first hardware step. The look is the owner's call and may need spacing
and colour rounds. Details: [ui-redesign.md](ui-redesign.md).

**26. The window asks for the password itself and uses `sudo`.** *Why:* the polkit dialog of GNOME Shell cannot take input from the on-screen keyboard, so a tablet with no keyboard could not authenticate. *How:* a dialog in the window, `sudo -S -v` once, `sudo -n` for every step, two wrong passwords per window at most, lifted after 10 minutes (Fedora locks after three, for about 10 minutes: both `[⚠️ UNVERIFIED]` on the tablet), sudo in its own process group but not its own session (measured). *Given up:* polkit's remembered authorisation and its lock-screen integration; without `sudo` installed the window still uses `pkexec`. See [ui-redesign.md](ui-redesign.md).

**27. A step that needs a reboot offers Reboot now or Reboot later.** *Why:* detection still says "not applied" until the restart, so Apply stayed on a finished step. The pending set is saved with the boot id; `system-update` only counts when a kernel package was installed after this boot started (its install time from `rpm`, recorded when the step finishes); an unknown answer counts as needed.
