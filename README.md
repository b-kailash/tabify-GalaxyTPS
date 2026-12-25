# Samsung Galaxy TabPro S — Linux fixes

A small tool that lets you **pick the fixes you want** for a Samsung Galaxy TabPro S (SM-W700 / SM-W707 LTE)
running Linux, and applies them for you — from a **touch-friendly window**, an **interactive text menu**,
or the **command line**. Every fix can be undone.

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

## Documentation

Every fix has a detailed page covering the symptom, the cause, exactly what applying changes, how to check and undo it, the risks, and
troubleshooting: **[docs/fixes/](docs/fixes/README.md)**. The same pages are built into the tool:

* **Terminal:** `./tabpro-fixes help` lists them; `./tabpro-fixes help audio-speakers` shows one like a manual page (in a pager, with bold
  headings; `--plain` for scripts).
* **Window:** each fix has a **Details** button that opens its page, with a link to it on GitHub.
* **Text menu:** `d 1` shows the manual page for fix 1.

## Screenshots

Captured on a Galaxy TabPro S LTE (Fedora 45, GNOME 51, dark theme).

<table>
  <tr>
    <td align="center"><img src="docs/screenshots/main.png" width="260" alt="Main window listing the three fixes, all applied"><br><sub>Every fix has a switch showing its state</sub></td>
    <td align="center"><img src="docs/screenshots/pending.png" width="260" alt="Main window with one fix switched off and the button reading Apply 1 change"><br><sub>Flip a switch, then tap <b>Apply 1 change</b></sub></td>
    <td align="center"><img src="docs/screenshots/warning.png" width="170" alt="Use at your own risk confirmation dialog"><br><sub>You must accept the risk warning first</sub></td>
  </tr>
</table>

<details>
<summary>Fix documentation (the <b>Details</b> button next to each fix)</summary>

<img src="docs/screenshots/details.png" width="420" alt="Documentation page for a fix, opened from the Details button">

</details>

<details>
<summary>Known limitations dialog (the <b>ⓘ</b> button)</summary>

<img src="docs/screenshots/limitations.png" width="420" alt="Known limitations dialog">

</details>

Regenerate them with `./tabpro-fixes gui --screenshot-dir docs/screenshots` (run it inside a desktop session;
it renders the windows itself and quits).

## Use

```sh
git clone https://github.com/b-kailash/samsung-tabpro-s-linux-fixes
cd samsung-tabpro-s-linux-fixes
./tabpro-fixes            # GUI on a desktop session, text menu otherwise
```

Requirements: Python 3. The GUI needs GTK 4 and libadwaita (`python3-gobject`; present on Fedora Workstation).
Fixes install what they need (`dkms`, `kernel-devel`, `gcc`, `iio-sensor-proxy`) with `dnf5` if it is missing.

**GUI** — a switch per fix (on = applied). Flip the ones you want, tap **Apply changes**. Root steps ask for your
password through the standard system prompt (usable with the on-screen keyboard).

**Text menu** — `./tabpro-fixes menu`: type numbers to select, `a` to apply, `r` to revert, `d 1` to read the manual page for fix 1.

**Command line**

```sh
./tabpro-fixes list                       # status of every fix  (--json for scripts)
./tabpro-fixes apply audio-speakers accel-rotation
./tabpro-fixes apply --all                # every applicable fix
./tabpro-fixes apply wifi-ath10k-firmware --dry-run
./tabpro-fixes revert accel-rotation
./tabpro-fixes help audio-speakers         # manual page for a fix (./tabpro-fixes help lists them)
./tabpro-fixes info                       # known limitations
```

The tool refuses to run on anything that is not a Galaxy TabPro S (checked via DMI) unless you pass `--force`.

## How a fix is built

Each fix is a folder in `fixes/` with:

| File | Purpose |
|---|---|
| `fix.conf` | title, summary, description, whether it needs root |
| `detect.sh` | exit `0` applied · `1` not applied · `2` not applicable on this machine |
| `apply.sh` / `revert.sh` | do / undo the change (run as root, or as your user for session-level fixes) |

Add a folder with those four files and it shows up in every front end. `lib/common.sh` has shared helpers.
Run the tests with `python3 -I tests/test_frontend.py`.

## Licensing

* This tool's own code and the audio files from upstream: **public domain** ([Unlicense](LICENSE)).
* `fixes/accel-rotation/module/` is derived from the Linux kernel and stays **GPL-2.0-only**
  (see the SPDX header in `st_accel_i2c_smo8a80.c`).

## Contributing

Issues and pull requests welcome — especially reports from the non-LTE model, other distributions, and anyone who
gets the OLED brightness working on Wayland. If you can, please also send the one-line `SMO8A80` ID to the Linux
kernel (see [UPSTREAM.md](UPSTREAM.md)); once merged, the DKMS module is no longer needed.
