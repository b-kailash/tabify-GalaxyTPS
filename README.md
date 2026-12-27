# tabify-GalaxyTPS — Linux setup and fixes for the Samsung Galaxy TabPro S

A small tool that lets you **pick the fixes you want** for a Samsung Galaxy TabPro S (SM-W700 / SM-W707 LTE)
running Linux, and applies them for you — from a **light, touch-friendly window**, an **interactive text menu**,
or the **command line**. Every fix can be undone. A **[setup wizard](docs/WIZARD.md)** also walks a fresh Fedora
install through everything else that makes the tablet pleasant to use.

Built on the community work in **[infernix/samsung_tabpro_s](https://github.com/infernix/samsung_tabpro_s)**
(not a fork — see [UPSTREAM.md](UPSTREAM.md) for exactly what is reused and from which commit).


> ## ⚠️ Warning — use at your own risk
>
> These fixes **write to hardware registers** (the speaker amplifiers), **install kernel modules** and
> **change boot and system configuration**. A bug, a mistake, or a different hardware revision could cause lost
> functionality or lost data and, **in the worst case, leave your device unusable ("bricked")**.
>
> * **There is no warranty of any kind.** You are solely responsible for what you run on your device.
> * **Back up your data first** and make sure you can boot a live USB to recover.
> * Changes like these **may void your warranty**. This project is **not affiliated with or endorsed by Samsung**.
> * Only the Galaxy TabPro S LTE (SM-W707) has been tested. Read each fix's `apply.sh` before running it.
>
> The tool asks you to confirm this warning before it changes anything (`--yes` skips the question in scripts).

> **Tested on:** Galaxy TabPro S **LTE** (SM-W707), Fedora 45, kernel 7.3, GNOME 51 on Wayland, Secure Boot off.
> Other distros and the non-LTE model are untested. These fixes write to hardware registers and install kernel
> modules — read what a fix does before applying it, and use it at your own risk.

## Fixes

| ID | What it fixes | How | Docs |
|---|---|---|---|
| `audio-speakers` | Silent internal speakers (ALC298) | Replays the speaker-amplifier init sequence at every boot (upstream's work; adds the LTE model name) | [read](docs/fixes/audio-speakers.md) |
| `accel-rotation` | Screen never auto-rotates (SMO8A80 accelerometer has no driver) | A tiny DKMS module that binds the chip (ST LIS2HH12) to the kernel's `st_accel` driver, plus a udev mounting-matrix rule | [read](docs/fixes/accel-rotation.md) |
| `wifi-ath10k-firmware` | Qualcomm QCA6174 Wi-Fi firmware (upstream's `ath10k` note) | Downloads upstream's two `hw3.0` files at a pinned commit, checks their SHA-256, backs up what it replaces, deletes nothing. **Usually not needed on current Fedora**, which already ships newer firmware; it is a no-op unless Wi-Fi fails to start with firmware-load errors. Needs a reboot | [read](docs/fixes/wifi-ath10k-firmware.md) |

Not fixable yet (brightness on the OLED, LTE modem, cameras…): see [docs/KNOWN-LIMITATIONS.md](docs/KNOWN-LIMITATIONS.md).

## Setup wizard

Run **`./tabify-GalaxyTPS wizard`** after a fresh Fedora install. It takes you through 19 steps in a sensible order:
a safety snapshot, system updates and extra software sources, the hardware fixes above (with a reboot checkpoint),
speed-ups, optional cleanup of software you do not need, apps (VLC, Chrome, Netflix / Prime Video app windows, games), and
touch settings (on-screen keyboard, text size, a tidy app grid). Every step explains itself, offers **options**,
can be **previewed** without changing anything, can be **skipped**, and can be **undone**.

<table>
  <tr>
    <td align="center"><img src="docs/screenshots/window-step.png" width="330" alt="A step card with its options, the step list on the right and a Next button"><br><sub>One card per step; the list on the right jumps to any step</sub></td>
    <td align="center"><img src="docs/screenshots/window-hardware.png" width="330" alt="A hardware fix as an ordinary step with Skip, Preview and Apply"><br><sub>Hardware fixes are ordinary steps: Skip, Preview, Apply</sub></td>
    <td align="center"><img src="docs/screenshots/window-options.png" width="330" alt="The remove-software step with a switch for every group"><br><sub>Removals are chosen group by group</sub></td>
  </tr>
</table>

* **Version-agnostic.** It detects `dnf5` or `dnf`, never hard-codes a Fedora release, and skips what does not apply.
  Exercised on Fedora 45 and, in a container, Fedora 40; other releases are untested.
* **Safe by design.** Removals are dry-run first and skipped if they would take out the desktop, network stack or kernel;
  everything removed is recorded so it can be reinstalled.
* **Image-based Fedora** (Silverblue, Kinoite, CoreOS): steps that need packages, a kernel module or a writable `/usr`
  are marked not applicable; settings-only steps still work.
* **On-screen keyboard.** You can use GNOME's built-in keyboard or the third-party *GJS OSK* extension. The extension is
  downloaded from extensions.gnome.org at run time (it is not part of this project) and, on GNOME versions newer than it
  lists, gets a small backed-up compatibility patch. Treat that as unofficial.

```sh
./tabify-GalaxyTPS                             # same as: wizard
./tabify-GalaxyTPS wizard                      # graphical wizard on a desktop, text wizard otherwise
./tabify-GalaxyTPS wizard --list               # all steps, their order and options
./tabify-GalaxyTPS wizard --dry-run --cli      # preview everything
./tabify-GalaxyTPS wizard --revert vlc games   # undo steps
./tabify-GalaxyTPS help wizard                 # the full reference (also docs/WIZARD.md)
```

## Documentation

Design documents (architecture, the step contract, safety, testing, decisions): **[docs/design/](docs/design/README.md)**.

Every fix has a detailed page covering the symptom, the cause, exactly what applying changes, how to check and undo it, the risks, and
troubleshooting: **[docs/fixes/](docs/fixes/README.md)**. The same pages are built into the tool:

* **Terminal:** `./tabify-GalaxyTPS help` lists them; `./tabify-GalaxyTPS help audio-speakers` shows one like a manual page (in a pager, with bold
  headings; `--plain` for scripts).
* **Window:** every step card has a **Manual page** button that opens its page, with a link to it on GitHub.
* **Text menu:** `d 1` shows the manual page for fix 1.

## Screenshots

Rendered by the tool itself on a development machine (GNOME, libadwaita 1.10, dark theme), with detection stubbed so the cards show
a mix of applied and not-applied steps. The window follows the system light or dark setting; on a narrow window the step list
collapses behind a header button.

<table>
  <tr>
    <td align="center"><img src="docs/screenshots/window-all-set.png" width="330" alt="The All set page shown to a returning user, with the step list"><br><sub>A returning user lands on All set and resumes where they stopped</sub></td>
    <td align="center"><img src="docs/screenshots/window-finish.png" width="330" alt="The finish page"><br><sub>The finish page lists what happened and offers a reboot when needed</sub></td>
  </tr>
</table>

<details>
<summary>Manual page (the <b>Manual page</b> button on every step card)</summary>

<img src="docs/screenshots/window-manual.png" width="520" alt="Documentation page for a hardware fix, opened from a step card">

</details>

<details>
<summary>Known limitations (menu in the header bar)</summary>

<img src="docs/screenshots/window-limitations.png" width="520" alt="Known limitations page">

</details>

Regenerate them with `./tabify-GalaxyTPS wizard --screenshot-dir docs/screenshots` (run it inside a desktop session; it renders the
window itself and quits). Add `--force` to include the hardware steps on a machine that is not a TabPro S.

## Install

Download `tabify-GalaxyTPS.tar.gz` from the latest release, unpack it and run the installer. It adds an
app-grid entry and a `tabify-GalaxyTPS` command. A clone of the repository is not needed.

```sh
tar xzf tabify-GalaxyTPS.tar.gz && cd tabify-GalaxyTPS
sudo ./install.sh --system    # recommended: root-owned copy in /usr/local, because steps run as root
./install.sh                  # or for this user only (~/.local)
./install.sh --uninstall      # add --system with sudo for a system install
```

`SHA256SUMS` is published next to the tarball: `sha256sum -c SHA256SUMS` in the download folder shows that the file was not corrupted
in transit. It does not prove who built it (a tampered release would carry a matching file), so download from the release page of
this repository only.

> **Distributions:** Fedora only for now (the steps use `dnf`, RPM Fusion and Fedora's kernel tooling).
> **Ubuntu support is to come.**

## Use

```sh
git clone https://github.com/b-kailash/tabify-GalaxyTPS
cd tabify-GalaxyTPS
./tabify-GalaxyTPS            # the setup wizard (same as: wizard); the window on a desktop, text otherwise
./tabify-GalaxyTPS gui        # the same window, opened on the first hardware step
./tabify-GalaxyTPS menu       # just the hardware-fix text menu
```

Requirements: Python 3. The GUI needs GTK 4 and libadwaita (`python3-gobject`; present on Fedora Workstation).
Fixes install what they need (`dkms`, `kernel-devel`, `gcc`, `iio-sensor-proxy`) with `dnf5` if it is missing.

**Window** — one card per step (hardware fixes are steps like the others) and a step list on the right. Press **Skip**,
**Preview** or **Apply**; an applied step offers **Revert**. Root steps ask for your administrator password once, in a box inside
the window (meant to work with the on-screen keyboard; not yet confirmed on the tablet); it is handed to `sudo` and never kept. After a step that needs a reboot the card offers
**Reboot now** or **Reboot later** instead of Apply.

**Text menu** — `./tabify-GalaxyTPS menu`: type numbers to select, `a` to apply, `r` to revert, `d 1` to read the manual page for fix 1.

**Command line**

```sh
./tabify-GalaxyTPS list                       # status of every fix  (--json for scripts)
./tabify-GalaxyTPS apply audio-speakers accel-rotation
./tabify-GalaxyTPS apply --all                # every applicable fix
./tabify-GalaxyTPS apply wifi-ath10k-firmware --dry-run
./tabify-GalaxyTPS revert accel-rotation
./tabify-GalaxyTPS help audio-speakers         # manual page for a fix (./tabify-GalaxyTPS help lists them)
./tabify-GalaxyTPS info                       # known limitations
```

The three hardware fixes refuse to run on anything that is not a Galaxy TabPro S (checked via DMI) unless you pass `--force`. The setup wizard also runs on other Fedora machines, where it leaves the hardware phase out.

## How a fix is built

Each fix is a folder in `fixes/` with:

| File | Purpose |
|---|---|
| `fix.conf` | title, summary, description, whether it needs root |
| `detect.sh` | exit `0` applied · `1` not applied · `2` not applicable on this machine |
| `apply.sh` / `revert.sh` | do / undo the change (run as root, or as your user for session-level fixes) |

Add a folder with those four files and it shows up in every front end. `lib/common.sh` has shared helpers.
Wizard steps are folders under `steps/` built the same way (see [docs/WIZARD.md](docs/WIZARD.md)).
Run the tests with `python3 -m unittest discover -s tests`.

## Claude Code plugin (optional)

`plugins/galaxytab/` is a [Claude Code](https://code.claude.com/docs/en/setup) plugin for admin tasks on the tablet:
`/galaxytab:analyse-crash`, `/galaxytab:check-hardware` and `/galaxytab:tabify`. The skills only read the system or
preview a fix; applying anything is left to you. Install it from this repository:

```
curl -fsSL https://claude.ai/install.sh | bash
claude
/plugin marketplace add b-kailash/tabify-GalaxyTPS
/plugin install galaxytab@tabify-galaxytps
```

The setup wizard also has an optional "Claude Code (optional)" step that installs Claude Code and the plugin for you (not yet tried on the tablet).
It needs a Claude account, and with no keyboard it is easiest to run over SSH from another computer. The plugin files pass
`claude plugin validate`; running them on the tablet is `[⚠️ UNVERIFIED]` until tried there.

## Licensing

* This tool's own code and the audio files from upstream: **public domain** ([Unlicense](LICENSE)).
* `fixes/accel-rotation/module/` is derived from the Linux kernel and stays **GPL-2.0-only**
  (see the SPDX header in `st_accel_i2c_smo8a80.c`).

## Contributing

Issues and pull requests welcome — especially reports from the non-LTE model, other distributions, and anyone who
gets the OLED brightness working on Wayland. If you can, please also send the one-line `SMO8A80` ID to the Linux
kernel (see [UPSTREAM.md](UPSTREAM.md)); once merged, the DKMS module is no longer needed.
