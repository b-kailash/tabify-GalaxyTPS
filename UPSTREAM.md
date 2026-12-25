# Upstream and credits

This project builds on **[infernix/samsung_tabpro_s](https://github.com/infernix/samsung_tabpro_s)**,
the community collection of Samsung Galaxy TabPro S Linux quirks and scripts.
It is **not a fork**; it adds a front end, newer-kernel/Fedora 45 findings, and new fixes,
and it points back to the original for everything it reuses.

| What | Where it comes from |
|---|---|
| `fixes/audio-speakers/upstream/*` | Copied **unmodified** from upstream `audio/` at commit [`151ea1d`](https://github.com/infernix/samsung_tabpro_s/commit/151ea1dd1f25632b04e611cf8fd77dc6c5826d7f) (31 Jul 2026, PR #10 "tabpro-s-audio-fix"). Public domain (Unlicense). |
| `fixes/audio-speakers/patched/tabpro-audio-amp-init` | The same upstream file with **one condition changed**, shown in `fixes/audio-speakers/lte-product-name.diff`: it also accepts the product name `Galaxy TabPro S LTE`. All hardware ID checks are unchanged. |
| `fixes/accel-rotation/module/` | Derived from Linux `drivers/iio/accel/st_accel_i2c.c` (v7.3.11, Denis Ciocca, STMicroelectronics), **GPL-2.0-only**. Only the ACPI ID table, driver name and module description were changed. |
| `fixes/wifi-ath10k-firmware/` | Implements upstream's `ath10k` note (README, item 1; files in `ath10k/QCA6174/hw3.0/`, added 11 Sep 2016 for kernel 4.7). **Nothing is vendored**: the two files are downloaded from upstream at commit `151ea1d` and verified against the SHA-256 in `files.sha256`. Deliberately **not** implemented: upstream's advice to delete everything else in `/lib/firmware`, which would break a modern system. The firmware itself is Qualcomm Atheros' (redistributable under the linux-firmware licence). |
| Brightness / dock notes | Upstream's README lists them; see `docs/KNOWN-LIMITATIONS.md` for what was found on a current Fedora/Wayland system. |

## Keeping in sync
To update the audio fix to a newer upstream version, copy upstream's `audio/` directory over
`fixes/audio-speakers/upstream/`, re-apply the one-line change from `lte-product-name.diff` to
`patched/tabpro-audio-amp-init`, and update the commit hash above.

## Suggested upstream contributions
* **Linux kernel:** a ready-made patch is in [`docs/kernel-patch/`](docs/kernel-patch/README.md). It adds `{"SMO8A80", (kernel_ulong_t)LIS2HH12_ACCEL_DEV_NAME}` to
  `st_accel_acpi_match[]` in `drivers/iio/accel/st_accel_i2c.c`. That is all the DKMS module here does,
  so once it is merged the `accel-rotation` module becomes unnecessary (the mounting-matrix rule stays).
* **infernix/samsung_tabpro_s:** the LTE product-name check (`lte-product-name.diff`).

## Third-party software the wizard can download (not bundled)

| Project | Used for | How |
|---|---|---|
| [Vishram1123/gjs-osk](https://github.com/Vishram1123/gjs-osk) (GPL) | Optional touch-friendly on-screen keyboard | Downloaded from extensions.gnome.org only if you choose it in the wizard; never shipped in this repository. On newer GNOME versions the wizard applies a small, backed-up compatibility patch locally. |
| [RPM Fusion](https://rpmfusion.org/), [Flathub](https://flathub.org/) | Codecs, Intel video decoding, more apps | Optional software sources added by the wizard from their own servers. |
| [Google Chrome](https://www.google.com/chrome/) | Netflix / Prime Video app windows | Optional; the official package is downloaded from Google by the wizard. |

