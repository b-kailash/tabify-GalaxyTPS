# Architecture

## Overview

`tabify-GalaxyTPS` is a small Python program that **discovers, describes, runs and undoes** units of system change, where each unit is a
folder of shell scripts. Python owns everything about interaction (windows, prompts, ordering, options, documentation); shell owns
everything about the machine (packages, services, files, settings). The two meet at a narrow, documented contract
([fix-and-step-contract.md](fix-and-step-contract.md)).

```
                          +------------------------------------------+
   you  --touch/keys-->   |  tabify-GalaxyTPS (Python 3)                 |
                          |   GUI (GTK4 + libadwaita)  text menu  CLI |
                          |   wizard.py   (steps, options, state)    |
                          +----+-------------------------------+-----+
                               | builds a command line         | reads
                               v                               v
              [pkexec|sudo] env TABPRO_*=... bash <script>    fixes/*/fix.conf
                               |                              steps/*/step.conf
                               v                              docs/**/*.md
            +------------------+--------------------+
            |  detect.sh   apply.sh   revert.sh     |   lib/common.sh (helpers)
            +--+------+--------+--------+-------+---+
               |      |        |        |       |
             dnf   systemd  gsettings  DKMS   udev / GRUB / files
               |
   (network, only when a step needs it)
   extensions.gnome.org   RPM Fusion   Flathub   dl.google.com   upstream GitHub
```

## Repository layout

```
tabify-GalaxyTPS            the program (Python, executable): commands, GUI, menu, docs viewer
wizard.py               the setup wizard (imported by tabify-GalaxyTPS)
lib/common.sh           shell helpers shared by every script
fixes/<id>/             hardware fixes: fix.conf, detect.sh, apply.sh, revert.sh (+ payload files)
steps/<id>/             wizard steps:   step.conf, detect.sh, apply.sh, revert.sh (+ helpers)
docs/                   user documentation (docs/fixes, WIZARD.md, KNOWN-LIMITATIONS.md, screenshots)
docs/design/            these documents
docs/kernel-patch/      a drafted upstream patch for the accelerometer
tests/                  unit tests (test_frontend.py, test_wizard.py)
UPSTREAM.md             credits and exactly what is reused from where
```

## Components

**`tabify-GalaxyTPS` (core).** Loads fixes, runs `detect`, builds the privileged command line, streams output, and provides the front ends.
It also owns the shared pieces: the risk warning text, the hardware guard (DMI check), the Markdown-subset renderer used for
documentation, and `parse_conf`. Because it has no third-party dependencies (only the GTK stack for the optional window), it runs on a
bare Fedora install.

**`wizard.py`.** Loads steps from `steps/` and wraps the fixes as "hardware" steps, then orders them. It owns the option model, presets,
saved state, the text wizard and the graphical wizard. It receives the core module as a parameter (`core`) instead of importing it,
which keeps one direction of dependency and lets tests pass a fake.

**`lib/common.sh`.** Everything a script needs that is not specific to one change: logging, privilege checks, package-manager
selection (`dnf5` or `dnf`), reading wizard options, preview-aware execution, running commands as the desktop user, reading and writing
GNOME settings, and the protected-removal check.

**Fixes and steps.** Four files each. A *fix* is a repair for something broken on this hardware. A *step* is anything else the wizard
does. They share one contract and one runner; the only differences are the directory, the config file name, and that steps can declare
options.

## Execution model

1. The core builds a command: `[elevator] env TABPRO_*=... bash <script>`. The elevator is `pkexec` in the window and `sudo` in the
   terminal; it is omitted when already root, or when the script does not need root.
2. A script that needs root but is started by root for a user-level job (for example VLC settings) drops back to the user with
   `runuser`, setting `XDG_RUNTIME_DIR` and the session bus address so `gsettings` and `gnome-extensions` reach the right session.
3. Output (stdout and stderr merged) is streamed line by line to the terminal or to a log view; the exit code is the result.
4. `detect.sh` always runs **unprivileged** with a 30 second limit. Detection therefore may not read root-only files. Steps that need
   to remember something (a snapshot list, a removed-package list) write a world-readable marker for `detect.sh` to test.

Exit codes of `detect.sh`: `0` applied, `1` not applied, `2` not applicable here. Anything else is shown as an error.

## Privileges

| Where | Runs as | Why |
|---|---|---|
| Python core, GUI, wizard | your user | never needs root itself |
| `detect.sh` | your user | cheap, safe, repeatable |
| `apply.sh` / `revert.sh` with `root=yes` | root via `pkexec` or `sudo` | packages, services, `/etc`, `/lib` |
| `apply.sh` / `revert.sh` with `root=no` | your user | GNOME settings, extensions, launchers |

Each root step is a separate elevation, so a password is requested per step in the window. This is deliberate: it keeps each grant
scoped to one reviewed script, at the cost of repeated prompts.

## State and where it lives

* **System markers** in `/var/lib/tabify-GalaxyTPS/`: what was removed (`removed-packages.txt`), snapshots taken, services disabled,
  games installed, the previous power profile, a copy of `dnf.conf` before the first edit, and the saved GRUB defaults.
* **User state** in `~/.local/state/tabify-GalaxyTPS/`: previous GNOME setting values, the previous app grid, the previous keyboard setting,
  an unpatched copy of the keyboard extension, and `wizard.json` (the options chosen last time and when each step ran).
* **In-place edits** carry a visible marker (`# tabify-GalaxyTPS begin ... end` in `dnf.conf`, `#tabpro-disabled#` for a parked line) so a
  person reading the file can see what is managed.

A marker's existence is what `detect.sh` uses to answer "applied". That makes detection cheap and unprivileged, and it means a change
made by hand before the wizard existed shows as *not applied* even though the setting is already right. Re-applying is then harmless
because every script is idempotent.

## Concurrency

The window runs each step in a worker thread and posts output back with `GLib.idle_add`; the interface stays responsive and the buttons
are disabled while a step runs. Only one step runs at a time. Nothing else in the program is concurrent.

## Why shell scripts plus Python

* The work is mostly "run this system command"; shell is the honest language for it and is easy for a user to read before running.
* Per-step scripts can be audited one at a time and run by hand.
* The user interface needs structured data (options, ordering, status), toolkits and text rendering, which shell does badly.
* The split also means a front end can change (window, menu, CLI) without touching any system-changing code.
