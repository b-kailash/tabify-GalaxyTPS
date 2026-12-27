# Testing

Testing has four levels, because the changes cannot all be tried safely on the machine they target.

## 1. Unit tests (`python3 -m unittest discover -s tests`)

36 tests, about 2 seconds, no root and no network.

* `tests/test_frontend.py` (14): fix discovery and metadata, `parse_conf`, the command line, dry runs, help pages, the Markdown renderer,
  the risk warning, and a privacy scan of tracked files.
* `tests/test_wizard.py` (16): every step has its four files and they pass `bash -n`; config keys and option syntax; phases and order;
  **no hard-coded Fedora release numbers**; the keyboard extension is never stored in the repository; `remove-software` uses
  `plan_remove` and records what it removes; options and preview reach scripts as environment variables; image-based handling; `wizard
  --list` shows every step; unattended runs require `--yes`; `docs/WIZARD.md` names every step; `help wizard` works.

Added with the bug-fix round: a static test that no step script calls the package manager outside `run` or the preview-aware helpers;
a behaviour test that previewing `snapshot` and `browsers` with a fake package manager records no call; tests for the protected
families in `PROTECTED_RE` (`NetworkManager-wifi`, `systemd-udev`, `glibc-common`, `kernel-modules-core` are blocked; an ordinary
package is not); and a test that `docs/WIZARD.md` equals the output of `tools/gen-wizard-doc.py`.

These tests check structure and contracts, not the effects of the scripts.

## 2. Container tests (Podman, Fedora 45 with `dnf5` and Fedora 40 with `dnf4`)

Used for everything that needs root, because the tablet's passwordless sudo was temporary.

* `dnf-settings`: apply and revert, including a pre-existing conflicting line.
* `repos`: a real install and revert of the RPM Fusion release package.
* `remove-software`: a real removal of two packages, recorded, then reinstalled by revert; the protected-package guard on four core
  packages and one ordinary package.
* The full wizard in preview mode (`--yes --preset recommended --dry-run`) on both releases, with every step reporting a sensible state
  (steps that need a device, a desktop or Btrfs report "not applicable").

Containers cannot test the kernel module, services, GRUB, Btrfs snapshots or a desktop session.

## 3. On the tablet (user-level steps)

Run as the normal user in a real GNOME 51 Wayland session: previews of `indexing`, `display`, `app-grid`, `on-screen-keyboard` and
`streaming`; status detection for every step; and a **real** apply and revert of `app-grid`, which left the layout, the folders and their
contents identical to before. The window wizard was rendered and its screenshots reviewed.

## 4. Results and honest gaps

| Area | Status |
|---|---|
| Unit tests | 36 of 36 pass |
| Wizard preview, Fedora 45 and 40 containers | pass |
| Root steps, containers | `dnf-settings`, `repos`, `remove-software` (combined plan, blocked-plan fallback, revert, on dnf5 and dnf4) verified for real |
| Root steps, on the tablet through the wizard | **not run end to end** (they were done by hand earlier in a prior session) |
| `snapshot`, `smt`, `power-profile`, `disable-services`, `browsers`, `vlc`, `games` | preview and code review only |
| Keyboard extension, real install through the wizard | **not exercised**; the preview contacted the download site and warned correctly |
| Fedora releases other than 45 and 40 | untested |
| Image-based Fedora | logic tested with a fake; **never run on a real Silverblue or Kinoite** |
| Non-LTE model SM-W700 | untested |

## Adding tests

Put a case in `tests/test_wizard.py` for any new contract rule. Test the shell with a container where possible: mount the repository
read-only, copy it, and run the script with `TABPRO_*` variables set. Prefer asserting on the recorded state (marker files, package
lists) rather than on log text.

Added in the second bug-fix round: a git-index test that every script is stored executable; option-validation tests (tampered, stale,
wrong-typed, empty, removed); fake-`dnf` tests for `remove-software` (clean, dependency block, protected block, mixed, everything
dropped, re-plan blocked); a missing-elevator test; step-selection tests; a no-command dispatch test; `esc()` tests plus a static test
that data-derived widget text is escaped; a GTK-free test of `DetectPool`; and a window smoke test in a subprocess with a temporary home
that fails on any unallowlisted `Warning`, `Gtk-`, `Gdk-` or `Adwaita-` line (skipped without PyGObject or a display). CI
(`.github/workflows/ci.yml`) runs the unit tests, ruff and shellcheck in a Fedora container. It targets GitHub only.

## Window tests (UI redesign)

`tests/test_step_model.py` needs no display (first run, resume point, row states, the "Step N of M" numbers, no `gi` import).
`tests/test_round2.py` `WindowSmokeTests` run the real window in a subprocess with a controllable fake detect (a per-step status map, a
slow switch and a release gate), `TABPRO_WIZARD_STATE` pointing into a temp directory (the override is ignored as root), marker `sudo`
and `pkexec` scripts, and a step hook in place of `run_step`. They cover the busy rule, apply, revert and preview, Skip after a failure,
a raising hook, the button table, Check again, Next and Finish, Close anyway still saving the result, the reboot paths (ok, failed,
missing, timed out), the second launch while busy, and the collapsed sidebar. `MarkupTableTests` asserts which libadwaita widgets
read their text as markup; the static `esc()` rule follows that table. The narrow-layout cases skip unless the window really gets
the requested width (a tiling compositor ignores it), so they run in the Fedora containers:

    podman run --rm -v REPO:/src:ro -v SCRIPTS:/s:ro registry.fedoraproject.org/fedora:39 bash /s/run.sh

where `run.sh` installs `python3 python3-gobject gtk4 libadwaita xorg-x11-server-Xvfb dbus-daemon git adwaita-icon-theme
mesa-dri-drivers`, exports `GDK_BACKEND=x11 GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1 NO_AT_BRIDGE=1`, allows the GL noise lines
(`libEGL`, `MESA`, `glx:`, `zink`) in `ALLOWED` for the container copy only, and runs the tests under
`xvfb-run -a dbus-run-session --`. Use Fedora 39 (libadwaita 1.4.8) and 40 (1.5).

## Root rights (sudo) tests

`tests/test_elevate.py` (no display) and the `gated(...)` window tests use a **fake `sudo` and `systemctl`** (`tests/fakesudo.py`,
shell scripts first on `PATH`). The fake models `-n -v`, `-n -l env`, `-S -p '' -v` (one password line on stdin), a timestamp keyed to
the parent process, a wrong-password tally with a lockout (`deny`), a command-restricted rule, an unknown message, a hung prime, a
prime that leaves no timestamp, and running a command after `-n`; it exits 99 and writes a `leak` file if the password appears in its
argv or environment, and the tests assert that file stays empty (the fake's own loud failure is the reliable check; the window tests also search
the saved state, the step log, the subtitle, stdout and stderr for the password; nothing samples `/proc`). It does **not** model sudoers parsing, `requiretty`/`use_pty`/`visiblepw`, a real PAM stack or sudo-rs wording.

`tools/sudo-matrix.sh` measures the real thing (Fedora container, sudo 1.9.17p2, run as root in a throwaway container). Results:

```
sudo: Sudo version 1.9.17p2
== default wheel rule
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   We trust you have received the usual lecture from the local System|Administrator. It usually boils down to these three things:
  check (sudo -n -v)           exit 1   sudo: a password is required
  sudo -n -l env               exit 1   sudo: a password is required
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
== timestamp_timeout=0
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 1   sudo: a password is required
  sudo -n -l env               exit 1   sudo: a password is required
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 1   sudo: a password is required
  sudo -n -l env               exit 1   sudo: a password is required
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 1   sudo: a password is required
  sudo -n -l env               exit 1   sudo: a password is required
  step env (sudo -n env)       exit 1   sudo: a password is required
== requiretty
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  prime (sudo -S -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  check (sudo -n -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  sudo -n -l env               exit 1   sudo: sorry, you must have a tty to run sudo
  step env (sudo -n env)       exit 1   sudo: sorry, you must have a tty to run sudo
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  prime (sudo -S -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  check (sudo -n -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  sudo -n -l env               exit 1   sudo: sorry, you must have a tty to run sudo
  step env (sudo -n env)       exit 1   sudo: sorry, you must have a tty to run sudo
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  prime (sudo -S -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  check (sudo -n -v)           exit 1   sudo: sorry, you must have a tty to run sudo
  sudo -n -l env               exit 1   sudo: sorry, you must have a tty to run sudo
  step env (sudo -n env)       exit 1   sudo: sorry, you must have a tty to run sudo
== use_pty
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 1   sudo: a password is required
  sudo -n -l env               exit 1   sudo: a password is required
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
== !visiblepw
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 1   sudo: a password is required
  sudo -n -l env               exit 1   sudo: a password is required
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
== timestamp_type=global
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   sudo: a password is required
  prime (sudo -S -v)           exit 0   
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 0   /usr/sbin/env
  step env (sudo -n env)       exit 0   1 tabtest
== NOPASSWD limited to one command (no wheel)
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 1   
  prime (sudo -S -v)           exit 0   
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 1   
  prime (sudo -S -v)           exit 0   
  step env (sudo -n env)       exit 1   sudo: a password is required
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 0   
  sudo -n -l env               exit 1   
  prime (sudo -S -v)           exit 0   
  step env (sudo -n env)       exit 1   sudo: a password is required
== user outside sudoers
  -- sudo in its own session (start_new_session=True)
  check (sudo -n -v)           exit 1   Sorry, user tabtest may not run sudo on 50186dc0d047.
  prime (sudo -S -v)           exit 1   Sorry, user tabtest may not run sudo on 50186dc0d047.
  -- sudo in its own process group (process_group=0; what elevate.py uses)
  check (sudo -n -v)           exit 1   Sorry, user tabtest may not run sudo on 50186dc0d047.
  prime (sudo -S -v)           exit 1   Sorry, user tabtest may not run sudo on 50186dc0d047.
  -- sudo in the caller's process group and session
  check (sudo -n -v)           exit 1   Sorry, user tabtest may not run sudo on 50186dc0d047.
  prime (sudo -S -v)           exit 1   Sorry, user tabtest may not run sudo on 50186dc0d047.
== pam_faillock (deny=3 is Fedora's default when faillock is enabled): wrong passwords, then the tally
  prime, wrong password        exit 1   Sorry, try again.|
  prime, wrong password        exit 1   Sorry, try again.|
  prime, wrong password        exit 1   Sorry, try again.|
  prime, wrong password        exit 1   Sorry, try again.|
  prime (sudo -S -v)           exit 0   
    faillock tally after the run:
      tabtest:
      When                Type  Source                                           Valid
(done; the throwaway user tabtest and its home are left in this container)
EXIT 0
```

What this settled: with the default rule the timestamp is found only when sudo runs in the **same session** as the prime, so
`elevate.py` uses its own process group but no new session; `timestamp_timeout=0` and `requiretty` leave the window with an
`unusable` message that carries sudo's text; a `NOPASSWD` rule for one command passes `sudo -n -v` but fails `sudo -n -l env`
(why `check()` runs both); a user outside sudoers gets "may not run sudo". `[⚠️ UNVERIFIED]` Fedora 45 on the tablet itself, and
`pam_faillock`: the container's PAM stack recorded no tally (the empty tally block above is the result as it came), so the lockout count
(and that one wrong prime adds exactly one entry) still needs the tablet or a VM. `[⚠️ UNVERIFIED]` that the `gjsosk` keyboard types into the dialog and that plain
`systemctl reboot --no-ask-password` is allowed on the tablet: both are checked with the owner on the tablet.
