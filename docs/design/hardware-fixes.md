# Hardware fixes

Three fixes address things that do not work on a Galaxy TabPro S under Linux. All three refuse to run on other hardware, are idempotent
and are reversible. Per-fix user documentation is in `docs/fixes/`; this page records the design.

## Internal speakers (`audio-speakers`)

**Problem.** Audio output looks healthy but the speakers are silent.

**Cause.** The speakers are driven by two external amplifier chips behind a Realtek ALC298 codec (controller `8086:9d70`, subsystem
`144d:c135`). They power up unconfigured. Windows configures them with vendor-specific register writes; Linux has no quirk for this
board (kernel bug 188411).

**Design.** The fix replays a captured initialisation sequence at every boot:

* a small C helper (`tabpro-hda-coef-replay`, from upstream) sends the codec "coefficient" writes through the codec's hwdep device;
* a data file lists the 280 writes that initialise the amplifiers;
* an init script checks the exact hardware IDs, waits for the sound system, then runs the helper;
* a systemd unit runs the script once per boot after the sound system is up.

`apply.sh` verifies the board before doing anything (register values are board-specific), compiles the helper with warnings as errors,
installs the four files under `/usr/local` and `/etc`, and enables the unit. The initialisation script is the upstream one plus a
small patch that accepts the "LTE" product name. The upstream tree is vendored unmodified under `fixes/audio-speakers/upstream/` with
its licence, and the patched script sits beside it so the difference is visible.

**Risk.** It writes hardware registers. The checks make a mismatch a refusal rather than a bad write. A wrong sequence on a different
board could damage speakers; that is why the guard exists and why `--force` is documented as dangerous.

## Auto-rotate (`accel-rotation`)

**Problem.** The screen never rotates.

**Cause.** Two independent faults. The accelerometer appears in firmware as ACPI device `SMO8A80`, which the kernel's `st_accel_i2c`
driver does not list, although the chip answers as an ST LIS2HH12 (ID register `0x0F` returns `0x41`), which the same driver
supports. And the chip is mounted rotated 180 degrees relative to the screen.

**Design.**

* A one-file DKMS kernel module, a copy of the kernel's own `st_accel_i2c.c` reduced to a single ACPI table entry (`SMO8A80` to the
  LIS2HH12). It reuses the kernel's `st_accel` core, so no sensor logic is duplicated. It stays GPL-2.0-only.
* DKMS rebuilds it for each new kernel, which is why `kernel-devel`, `gcc` and `dkms` are prerequisites.
* A udev hwdb rule sets `ACCEL_MOUNT_MATRIX` to negate X and Y, matched on the ACPI id and the Samsung "Galaxy TabPro S" DMI strings,
  so the orientation is right in `iio-sensor-proxy` and therefore in GNOME.
* `apply.sh` removes any earlier copy of the module, installs source under `/usr/src`, builds and installs through DKMS, installs the
  rule, refreshes the hwdb, loads the module and restarts `iio-sensor-proxy`. No reboot is needed.

**Lifetime.** Temporary by design. A one-line upstream patch adding the ACPI id is drafted in `docs/kernel-patch/`; once Linux merges
it, this fix is obsolete. It has **not** been sent: the author's sign-off is required and the kernel's policy on AI-assisted patches
must be checked.

**Risk.** A kernel module is installed. A build failure leaves the system unchanged. The module only binds the one device.

## Wi-Fi firmware (`wifi-ath10k-firmware`)

**Problem.** Upstream's 2016 note says the QCA6174 (`168c:003e`) needs a specific set of `hw3.0` firmware files.

**Reality today.** Current Fedora ships newer `firmware-6` and `board-2` files that the driver prefers, so on the tested system Wi-Fi
already worked and this fix changes nothing visible. It is kept because the note is part of the upstream community knowledge and may
matter on other releases; the documentation says plainly that it is usually unnecessary.

**Design.**

* Download two files from the upstream repository at a **pinned commit** (not a branch), so the bytes cannot change silently.
* Verify both against SHA-256 values stored in the repository; any mismatch aborts with nothing changed.
* Back up any differing existing file to a project-owned folder, install the new ones, and leave everything else in `/lib/firmware`
  alone. Upstream's advice to delete all other firmware dates from kernel 4.7 and would break a modern system, so it is deliberately
  not followed.
* `revert.sh` restores the backups.

**Risk.** Low. A reboot is needed for the driver to read the files.

## What is deliberately not fixed

OLED brightness control, the LTE modem and the cameras have no working fix; the attempts and findings are in
`docs/KNOWN-LIMITATIONS.md`. The wizard does not offer them.
