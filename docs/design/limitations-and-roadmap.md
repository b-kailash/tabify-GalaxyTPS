# Limitations and roadmap

## Limitations

**Hardware (not fixable here):** OLED brightness control, the LTE modem and the cameras (see `docs/KNOWN-LIMITATIONS.md`).

**Software scope**

* Fedora only; `dnf` or `dnf5`. Other distributions are untested; the hardware fixes are portable in principle.
* Fedora releases other than 45 (and 40 in containers) are untested.
* Image-based Fedora: package, module and boot steps are skipped. CoreOS has no desktop, so only the text wizard applies and few steps
  are relevant.
* The window needs GTK 4 and libadwaita; otherwise the text interface is used.
* GNOME-specific steps (keyboard, display, app grid) do nothing on KDE or other desktops.

**Behavioural**

* One password prompt per root step in the window.
* Detection by marker: manual changes made before the wizard show as not applied.
* Reverts of `vlc`, `browsers` and `repos` only remove what the wizard itself installed. A system set up by an older wizard version has
  no marker, so those packages stay on revert.
* The speed-up from planning removals once (one dnf run instead of one per group plus one) is expected, not measured, because the
  root steps have not been timed on the tablet.
* The wizard does not resume itself after a reboot.
* `app-grid` depends on GNOME Shell's behaviour when re-flowing the grid; the step verifies and retries but cannot prevent a later
  re-flow by the shell.
* The keyboard extension needs a log-out and in, and on GNOME newer than it supports relies on an unofficial patch that a later
  extension release may make unnecessary or break.
* Preview for the three hardware fixes only prints the command.
* Screenshot generation is occasionally flaky and may need a repeat.

**Verification gaps** are listed in [testing.md](testing.md): root steps on the real tablet through the wizard, the real extension
install, image-based Fedora, and the non-LTE model.

## Roadmap (ideas, not promises)

1. **End-to-end run on the tablet** of every root step, then fix what that finds. Highest value.
2. **Real Silverblue/Kinoite test**, and `rpm-ostree` equivalents for a few steps (layering VLC and RPM Fusion).
3. **Send the accelerometer ID upstream** to Linux (`docs/kernel-patch/`), then retire the DKMS module. This needs the author's sign-off.
4. **Brightness** on the OLED panel, if a working driver path appears.
5. **Resume after reboot** with an optional one-shot user service.
6. **More desktops**: a KDE variant of the touch steps.
7. **Release engineering**: tagged releases, a changelog, a Copr package (`dnf install` instead of `git clone`), and CI that runs the
   unit tests and the container preview on current Fedora releases.
8. **Localisation** of the wizard text.
9. **Non-LTE (SM-W700) testing** from owners of that model.

## Maintenance notes

* When a Fedora release changes a `dnf` output format, `plan_remove` is the first thing to break; its tests are in the container
  scripts, so run the preview on the new release before announcing support.
* When GNOME changes its shell JavaScript API again, the keyboard patch will need a new rule or may become unnecessary.
* Re-run the screenshot commands after any visual change.

* Measured on the tablet: one `dnf5 remove --assumeno` plan takes about 0.75 s, and the whole wizard preview 13 to 17 s. Planning once
  therefore saves little time; its value is that the undo record matches what is removed.
* Running the app again after setup shows the wizard again (applied steps are detected). `tabify-GalaxyTPS gui` goes straight to the
  fix window.

Roadmap addition: split the program into a package (`tabify/`) with `pyproject.toml` packaging and an entry point. Deferred because it
changes every import path and gives no behaviour gain today.
