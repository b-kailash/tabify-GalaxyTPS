# Setup wizard

The wizard turns a list of independent steps into a guided session. Its job is **ordering, choice and safety**; the changes themselves
are made by the step scripts.

## Step inventory

| Phase | Step id | Root | Reboot | Image-based | Suggested |
|---|---|---|---|---|---|
| Safety | `snapshot` | yes | no | no | yes (also Minimal) |
| System | `dnf-settings` | yes | no | no | yes |
| System | `repos` | yes | no | no | yes |
| System | `system-update` | yes | yes | no | yes (also Minimal) |
| Hardware | `accel-rotation`, `audio-speakers`, `wifi-ath10k-firmware` | yes | wifi only | no | yes (also Minimal) |
| Speed | `power-profile` | yes | no | yes | yes |
| Speed | `indexing` | no | no | yes | yes |
| Speed | `smt` | yes | yes | no | yes |
| Cleanup | `remove-software` | yes | no | no | yes |
| Cleanup | `disable-services` | yes | no | yes | yes |
| Apps | `browsers` | yes | no | no | no |
| Apps | `vlc` | yes | no | no | yes |
| Apps | `streaming` | no | no | yes | no |
| Apps | `games` | yes | no | no | no |
| Touch | `on-screen-keyboard` | no | no | yes | yes |
| Touch | `display` | no | no | yes | yes |
| Touch | `app-grid` | no | no | yes | yes |

## Order and the reasons for it

The order is a list of dependencies, not taste.

1. **Snapshot first.** Everything after it can be rolled back at the system level, at least in principle.
2. **Package-manager settings, then software sources, then the update.** Settings such as forcing IPv4 fix download failures that would
   otherwise break the update. The update comes after the sources are added so one refresh sees everything. The hardware fixes need the
   *current* kernel and its matching headers; updating first avoids building a module for a kernel that is about to be replaced.
3. **Hardware fixes, then a reboot checkpoint.** The tablet is hard to use with silent speakers and no rotation, and the new kernel and
   firmware only take effect on a reboot. The wizard offers to reboot here and can be started again; steps already in place are
   detected.
4. **Speed before cleanup.** Power profile, indexing and CPU threads change behaviour without removing anything.
5. **Cleanup after the update**, so removal plans are computed against the final package set, and **before** installing apps, so
   a removed group cannot take a just-installed app with it.
6. **Browser before the streaming launchers** (they need a Chromium-based browser); **VLC after the sources** (codecs come from RPM
   Fusion); **games** last among apps.
7. **Touch settings last.** The app grid must be arranged after every app has been installed, or the new apps land on a second page.
   The keyboard is in this phase because it needs a log-out to take effect, which is easiest at the end.

## Option model

Options are declared in `step.conf` (see the contract). They exist so that nearly every decision is the user's:

* The text wizard shows the current value of each option and lets you change it (`c`).
* The window shows a combo row per `choice` and an expander of switches per `multi`.
* The chosen values are passed to the script as `TABPRO_OPT_*` and saved in `wizard.json`, so a second run starts from the last choice.
* Defaults are the recommended values. Dangerous or opinionated groups (GNOME Software, remote desktop, the extra apps) default to *off*.

## Presets

| Preset | Suggests |
|---|---|
| Recommended | every step with `recommended=yes`, default options |
| Minimal | steps with `minimal=yes`: snapshot, update, hardware fixes |
| Custom | nothing; the user decides each step |

In the window a preset only highlights the suggested steps; the user always presses Apply or Skip. Unattended runs
(`--preset` with `--yes`) apply the suggested steps with default options, skip anything already applied (except one-shot steps such as
the update), and report a summary. Non-interactive runs without `--yes` stop, because consent is mandatory.

## Preview mode

`Preview` (and `--dry-run`) runs the step's own `apply.sh` with `TABPRO_DRY_RUN=1`. The script performs its read-only checks for real
(for example the dnf removal plan, or the lookup on extensions.gnome.org) and prints what it would change. This is more useful than
echoing a command line, because the preview reflects the real state of the machine. The three hardware fixes predate preview support,
so for them preview prints the command that would run.

**Preview never changes the machine.** The package helpers return early in preview and state directories are not created, so a
preview is safe to run on a machine you care about. A test enforces this for every step script.

## State and resumption

`wizard.json` records, per step, the options used, the time and the result. It is advisory: detection decides what is applied. A
second run therefore never repeats finished work, restores the options you chose, and offers anything that was skipped or failed.
There is no automatic restart after the reboot checkpoint; the user runs the wizard again (it prints the command).

## Text wizard flow

For each step: heading with phase and status, the summary, the options, then a prompt:
`(a)pply  (c)hange options  (p)review  (d)etails  (s)kip  (q)uit`. The default key is Apply for recommended steps that are not yet applied,
otherwise Skip. After the hardware phase it offers to reboot. At the end it prints a summary and which follow-ups are needed
(reboot, log out and in).

## Window flow

A welcome page on first run (machine, system, preset, the not-a-TabPro notice), one card per step, a step list on the right, an All set
page for returning users, and a finish page. A card holds the title and summary, a status row, the options, a "More about this step"
expander (description, output log, Manual page button) and the buttons at the bottom: **Skip, Preview, Apply** for a step not yet applied;
**Next, Revert, Run again** for an applied one; **Check again** when the state could not be read; only **Next** for a step that is not
applicable. The buttons follow detection only. Revert asks first, runs with the default options and clears the saved entry. The saved
progress file is the only thing that decides first run versus returning, so a machine with steps applied outside the wizard still sees
the welcome page once. `TABPRO_WIZARD_STATE` points the window at another progress file (tests); it is ignored when running as root.

## Version-agnostic design

* No Fedora release number appears in a step; a test greps for them. RPM Fusion URLs are built from `rpm -E %fedora`.
* The package manager is chosen at run time (`dnf5`, else `dnf`); the "skip unavailable" flag differs between them and is held in
  `PM_SKIP`. Plans are parsed from output that is the same shape in both.
* Packages are looked up with `rpm -qa` and removed only if present, so a package renamed or dropped in some release is simply ignored.
* GNOME settings are written only if the schema and key exist (`gs_has`). The dock's schema is searched in the user's extension folder,
  the system extension folder and the global schema directory.
* The GNOME Shell major version is read from `gnome-shell --version`; the keyboard extension step compares it against the list of
  versions the extension declares and warns when it is outside the list.
* Tools are detected, not assumed: tuned versus power-profiles-daemon, `grubby`, `btrfs`, `flatpak`, `gnome-extensions`.

## Machines that are not a TabPro S

The wizard is useful on any Fedora tablet or laptop (updates, repositories, debloat, VLC, display settings), so it does not refuse to
start elsewhere. When the machine is not a Galaxy TabPro S the **hardware phase is left out** (the three fixes write hardware
registers and a kernel module) and the window and text wizard say so. `--force` keeps the hardware phase on regardless. The separate
fix commands (`apply`, `revert`, the fix window) still refuse on other machines without `--force`.

## Image-based Fedora and systems without GNOME

`/run/ostree-booted` marks an image-based system. Steps with `atomic=no` (and the three hardware fixes) are reported as not applicable
there; package helpers also refuse with a message, as a second line of defence. Steps that only write user settings or systemd units
still run. Without GNOME Shell the user-level GNOME steps report not applicable on their own, and the text wizard prints a note.

## Design of the harder steps

### `remove-software`

1. Map each chosen group to package names or `^regex` patterns and keep only those that are installed.
2. Run `dnf remove --assumeno` **once** on everything chosen and parse the plan (package names are the first column in both dnf versions).
3. If that plan is safe, it is the plan: it is recorded and executed. This is the common case and costs a single dnf run.
4. If the plan contains a **protected** package or family (see [safety-and-security.md](safety-and-security.md)), or dnf refuses, or
   the plan is empty, fall back: plan each group on its own, **skip** the unsafe groups with the reason, then plan the survivors
   together once more and abort if that is still unsafe.
5. Mark a few useful tools as user-installed so unused-dependency cleanup does not take them (`smartmontools`, `nm-connection-editor`, `tmux`).
6. Record every package in the plan (including dependencies) in `removed-packages.txt`, then remove. `revert.sh` reinstalls that exact list.

Why plan the combination first: the record must match what is really removed. Planning groups separately and merging the results can
miss a dependency that only becomes unused when two groups go together, so revert would not bring it back. Why keep the per-group
fallback: one combined plan only says "no" for everything when one group is unsafe, and one storage package cannot be removed
because the desktop depends on it indirectly.

### `on-screen-keyboard`

* **Built-in:** set `screen-keyboard-enabled`.
* **Extension:** ask extensions.gnome.org for the download for this shell version; confirm the download is a zip containing
  `metadata.json`; install it with `gnome-extensions install`; if the code calls `Clutter.get_default_backend()` (removed in recent
  GNOME), save an untouched copy and replace those calls with an expression that tries the new API first and falls back to the old one;
  add the running GNOME version to `shell-version` in `metadata.json`; add the extension to `enabled-extensions` (needed because a
  shell does not see a newly installed extension until the next login). The user must log out and in. The extension itself is never
  stored in the repository (a test enforces that).
* **Revert:** remove the extension, take it out of `enabled-extensions`, and restore the saved built-in setting.

### `app-grid`

GNOME stores the grid as a list of pages, each mapping an app or folder id to a position. The step classifies installed, visible apps by
id fragments into the front page, `Accessories`, `Games`, `TV & Streaming`, and `Utilities`, creates folders only when they would hold
at least two apps, and writes one page. Two traps shaped the code:

* The value must be built with the exact shape GNOME uses (an array of dictionaries whose values are boxed dictionaries); a plain
  nested dict is rejected.
* GNOME Shell re-validates the layout when folders change, sometimes **after** the step wrote it. The step therefore sets the value,
  waits for the shell, reads it back and retries, and reports honestly if the shell re-flowed it. Both apply and revert go through
  this. The saved layout is restored exactly.

The step must set `XDG_CURRENT_DESKTOP=GNOME` itself, otherwise apps marked "only show in GNOME" (Settings) are missing when the step is
started from a non-desktop shell.

### `dnf-settings`

Writes a marked block right after `[main]` in `dnf.conf`. Because the last occurrence of a key wins, any existing line for a key being
set is **parked** with a `#tabpro-disabled#` prefix and restored on revert. The first edit saves a copy of the original file.

### `snapshot`

Finds the device and subvolume of `/`, mounts the Btrfs top level, creates a read-only snapshot named
`root-tabpro-wizard-<date>`, unmounts, and records it. `detect.sh` reads the record because listing subvolumes needs root. It covers
the root subvolume only, not `/home`; it is a rollback aid, not a backup.

### `vlc`

Installs VLC and, when RPM Fusion is enabled, the "freeworld" codec packages, in one transaction (the codec packages are optional, so
they use the package manager's skip option), then sets `network-caching` and
`http-reconnect` in `vlcrc` by editing the existing keys. If VLC has never run there is no `vlcrc`; the step runs VLC once headless
to create it. It refuses to edit while VLC is open, because VLC rewrites the file when it quits.

### `streaming`

Writes two `.desktop` files that start a Chromium-based browser with `--app=<url>`, plus simple vector icons. It picks the first
Chromium-family browser it finds and warns that plain Chromium on Fedora usually lacks the DRM component.

## Choosing steps

`--only` and `--skip` take comma-separated and repeated ids. Ids are checked against the full list of steps before anything is
filtered, so a typo is an error (exit status 2, "unknown step(s) ... known: ...") on every machine. `--only` is applied first, then
`--skip`; duplicates are ignored. On a machine that is not a TabPro S the hardware steps are then left out and named in a notice; a
selection made only of hardware steps runs nothing and exits 0.

## Default command

Running `tabify-GalaxyTPS` with no command starts the wizard (the window on a desktop, the text wizard otherwise). Options given
without a command, for example `--dry-run`, are treated as options of `wizard`. With neither a display nor a terminal there is nobody to
ask (unless `--cli`, `--dry-run`, `--yes`, `--preset`, `--list` or `--revert` is given, which is an explicit request), so it prints the usage text to stderr and exits 2. `gui` opens the same window on the first hardware step; the text menu stays available as `menu`.
