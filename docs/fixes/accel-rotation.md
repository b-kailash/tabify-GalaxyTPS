# Auto-rotate (accelerometer driver)

Fix ID: `accel-rotation`

## At a glance

* **Fixes:** the screen never rotates when you turn the tablet.
* **Needs root:** yes.
* **Reboot needed:** no. Rotation works as soon as it finishes.
* **Category:** hardware.
* **Reversible:** yes (`tabify-GalaxyTPS revert accel-rotation`).
* **Tested on:** Galaxy TabPro S LTE (SM-W707), Fedora 45, kernel 7.3, GNOME 51 on Wayland, Secure Boot off.
* **Temporary:** a ready-made kernel patch exists in `docs/kernel-patch/`. Once Linux merges it, this fix is no longer needed.

## The problem

The tablet has a motion sensor, but GNOME never receives orientation changes, so auto-rotate does nothing.

## The cause

Two separate problems:

1. **No driver is bound.** The sensor shows up in firmware as an ACPI device named `SMO8A80`, on I2C bus 5 at address `0x1d`. Reading
   its identification register (`0x0F`) returns `0x41`, which is the ID of the STMicroelectronics LIS2HH12, a chip the kernel already
   supports. But the kernel's `st_accel_i2c` driver only recognises the ACPI names `SMO8840` and `SMO8A90`, so it never claims this
   device. Without a driver, `iio-sensor-proxy` (which GNOME uses) finds no accelerometer.
2. **The chip is mounted rotated.** It sits 180 degrees off the screen's orientation. Without a correction, even a working sensor makes
   the picture appear upside down.

## What applying does

1. Confirms the `SMO8A80` device exists. Otherwise it stops.
2. Installs missing prerequisites with `dnf5`: `dkms`, `kernel-devel` for the running kernel, `gcc` and `make`, and `iio-sensor-proxy`.
3. Removes any earlier copy of this module, then copies the module source to `/usr/src/st-accel-i2c-smo8a80-1.0`.
4. Builds and installs it with DKMS. The module is set to auto-install, so DKMS rebuilds it after kernel updates.
5. Installs the orientation rule `/etc/udev/hwdb.d/61-sensor-tabpro.hwdb` and refreshes the hardware database. If an older hand-made
   `/etc/udev/hwdb.d/61-sensor-local.hwdb` mentioning `SMO8A80` exists, it is removed, because this fix replaces it.
6. Loads the module, re-triggers udev for the sensor, and restarts `iio-sensor-proxy`.

## The module

`st_accel_i2c_smo8a80.ko` is a copy of the kernel's own `drivers/iio/accel/st_accel_i2c.c` (from Linux 7.3.11, licence GPL-2.0-only)
reduced to one job. It keeps only an ACPI table with the single entry `SMO8A80`, mapped to the LIS2HH12, and registers under the
driver name `st-accel-i2c-smo8a80`. All real work is done by the kernel's existing `st_accel` code, which this module loads.

## The orientation rule

```
sensor:modalias:acpi:SMO8A80*:dmi:*:svnSAMSUNG*:pnGalaxyTabProS*
 ACCEL_MOUNT_MATRIX=-1, 0, 0; 0, -1, 0; 0, 0, 1
```

It negates the X and Y axes. It only matches a Samsung "Galaxy TabPro S..." machine. It was verified on the SM-W707. The original
SM-W700 uses the same chip but has not been tested here.

## Files and system changes

* `/usr/src/st-accel-i2c-smo8a80-1.0/`: module source for DKMS.
* The built module, installed by DKMS under the kernel's `updates` directory for each kernel.
* `/etc/udev/hwdb.d/61-sensor-tabpro.hwdb`: the orientation rule.
* Packages that may be installed: `dkms`, `kernel-devel`, `gcc`, `make`, `iio-sensor-proxy`.

## How the tool decides it is applied

The fix counts as applied when the `SMO8A80` ACPI device exists, the module `st_accel_i2c_smo8a80` can be found by `modinfo`, and
the orientation rule file exists. With no `SMO8A80` device it shows "not applicable".

## Removing it

`tabify-GalaxyTPS revert accel-rotation` unloads the module, removes it from DKMS, deletes the source directory and the orientation rule,
refreshes the hardware database and restarts `iio-sensor-proxy`. The packages it installed are left in place, since other software may
use them.

## Checking that it works

```
lsmod | grep st_accel
cat /sys/bus/iio/devices/iio:device*/name        # one line should read lis2hh12
dkms status                                       # st-accel-i2c-smo8a80 should be "installed"
monitor-sensor                                    # turn the tablet and watch the orientation change
```

Make sure rotation lock is off in the GNOME quick settings.

## Risks and limits

* This is an out-of-tree kernel module. A bug in any kernel module can crash the machine. This one is tiny and mostly the kernel's own code.
* **Secure Boot:** with Secure Boot on, the kernel refuses unsigned modules and loading will fail unless you sign it. The tested tablet has
  Secure Boot off.
* The first build downloads packages, so you need a working network and package repositories.
* DKMS rebuilds the module after kernel updates. If a very new kernel breaks the build, rotation stops until the source is updated.

## Troubleshooting

* **Build fails with a missing build directory:** `kernel-devel` for the running kernel is not installed (`uname -r` must match).
* **The module loads but nothing rotates:** check `systemctl status iio-sensor-proxy`, and that rotation lock is off.
* **Rotation works but the picture is upside down or sideways:** edit the matrix in `/etc/udev/hwdb.d/61-sensor-tabpro.hwdb`, then run
  `sudo systemd-hwdb update && sudo udevadm trigger --subsystem-match=iio`.
* **Rotation stopped after a kernel update:** run `dkms status` and `sudo dkms autoinstall`.

## Credits and sources

Upstream's [infernix/samsung_tabpro_s](https://github.com/infernix/samsung_tabpro_s) notes the `SMO8A80` accelerometer as a to-do item.
The module is derived from Linux `st_accel_i2c.c` (Denis Ciocca, STMicroelectronics). The mainline fix is the patch in
[docs/kernel-patch](../kernel-patch/README.md). See [UPSTREAM.md](../../UPSTREAM.md).
