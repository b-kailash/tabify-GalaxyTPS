# Internal speakers (ALC298 amplifier init)

Fix ID: `audio-speakers`

## At a glance

* **Fixes:** the internal speakers are completely silent, even though sound settings show a working output.
* **Needs root:** yes (the tool asks for your password).
* **Reboot needed:** no. The speakers work as soon as the service has started, and again after every boot.
* **Category:** hardware.
* **Reversible:** yes (`tabify-GalaxyTPS revert audio-speakers`).
* **Tested on:** Galaxy TabPro S LTE (SM-W707), Fedora 45, kernel 7.3, PipeWire.
* **Credit:** the sequence, the helper and the installer are the work of the people behind infernix/samsung_tabpro_s (see Credits).

## The problem

On Linux the tablet shows an apparently healthy audio output. Volume bars move, applications play, no errors appear, yet nothing
comes out of the speakers. That points at the speaker hardware path rather than at sound settings.

## The cause

The tablet's sound chip is a Realtek ALC298 codec (PCI audio controller 8086:9d70, subsystem 144d:c135). The two speakers are driven
by two separate external amplifier chips that the codec talks to over its internal control interface, at addresses `0x31` and `0x34`.

Those amplifiers power up unconfigured. The Windows driver configures them with a block of vendor-specific register writes at start-up.
The Linux kernel does not know about this board, so it never sends them. The amplifiers stay silent. This is tracked in the kernel
bug tracker as bug 188411.

## What applying does

1. **Checks the hardware.** The tool refuses to continue unless this is a Samsung Galaxy TabPro S (the "LTE" product name is accepted),
   the audio controller is 8086:9d70 with subsystem 144d:c135, and the codec is the Realtek ALC298 with the same subsystem ID.
   Register values are specific to one board, so these checks must not be bypassed.
2. **Installs a C compiler** (`gcc`) with `dnf5` if one is missing.
3. **Builds a small helper** (`tabpro-hda-coef-replay`) from its C source, with warnings treated as errors.
4. **Installs four files** (listed below).
5. **Enables and starts a systemd service** that replays the amplifier set-up once at every boot, after the sound system is up.

The replayed sequence is 280 coefficient writes (entries 33 to 312 of a capture of the Windows driver). It contains only the blocks
that initialise the two speaker amplifiers. It is sent through the codec's hardware-dependent device (for example `/dev/snd/hwC0D0`).
No Samsung program or driver is distributed.

## Files installed

* `/usr/local/libexec/tabpro-hda-coef-replay`: the compiled helper.
* `/usr/local/libexec/tabpro-audio-amp-init`: the script that checks the hardware again and runs the helper.
* `/usr/local/share/tabpro-audio/alc298-smw700-amp.tsv`: the table of 280 register writes.
* `/etc/systemd/system/tabpro-audio-amp.service`: a oneshot service, enabled for the multi-user target.

Nothing else is modified. In particular the tool does **not** change which kernel audio driver is used.

## The one change from upstream

Upstream's script only accepted the product name `Galaxy TabPro S`. The LTE model reports `Galaxy TabPro S LTE`, so the check refused
to run. This project ships upstream's files unchanged plus one patched copy of the init script that also accepts the LTE name. The
difference is the single condition shown in `fixes/audio-speakers/lte-product-name.diff`. All hardware ID checks are unchanged.

## How the tool decides it is applied

The fix counts as applied when the audio controller 8086:9d70 / 144d:c135 is present, `/usr/local/libexec/tabpro-audio-amp-init`
exists and is executable, and the `tabpro-audio-amp.service` unit is enabled. If the PCI ID is absent the fix shows as "not applicable".

## Removing it

`tabify-GalaxyTPS revert audio-speakers` stops and disables the service, deletes the four files above, and reloads systemd. The speakers
are expected to go silent again after the next reboot, as they were before. Nothing else is changed.

## Checking that it works

```
systemctl status tabpro-audio-amp.service
journalctl -u tabpro-audio-amp.service -b
```

A successful run logs: `Applied 280 coefficient writes from sequence 33 through 312.` Then play any sound.

## Risks and limits

* This writes raw coefficient values to audio hardware. They are correct for this board and meaningless, possibly harmful, on another.
  That is why the checks exist. Do not copy the table to a different machine or remove the guards.
* It fixes the internal speakers only. Microphones, the headset jack and behaviour after suspend/resume were not validated upstream.
  If the speakers go silent after resuming from sleep, try `sudo systemctl restart tabpro-audio-amp.service`.
* It is a user-space workaround. The proper fix is a kernel quirk for this board.
* If your system has no ALC298 sound device at all, the kernel's audio driver selection may need to change first. Upstream describes an
  optional setting (`options snd_intel_dspcfg dsp_driver=4`) for kernels that include the AVS driver. This tool does not apply it,
  because changing the audio driver is a separate decision.

## Troubleshooting

* **"not a Galaxy TabPro S; refusing to write amplifier registers":** the hardware check failed. Run `tabify-GalaxyTPS info` to see what
  was detected. Do not use `--force` unless you are certain this is the right board.
* **Service failed:** read `journalctl -u tabpro-audio-amp.service -b`. A missing `/dev/snd/hwC0D0` means the codec did not come up.
* **Silent after an update:** run `tabify-GalaxyTPS list`. If it shows "applied", restart the service as above.

## Credits and sources

The helper, the coefficient table and the installer come from `audio/` in
[infernix/samsung_tabpro_s](https://github.com/infernix/samsung_tabpro_s) (contributed there in pull request 10), copied unmodified at
commit 151ea1d, under the Unlicense (public domain). The kernel report is
[bug 188411](https://bugzilla.kernel.org/show_bug.cgi?id=188411). See [UPSTREAM.md](../../UPSTREAM.md).
