# Wi-Fi firmware (Qualcomm QCA6174 / ath10k)

Fix ID: `wifi-ath10k-firmware`

## At a glance

* **Fixes:** Wi-Fi that does not start or is unreliable because the wrong firmware files are loaded.
* **Usually not needed on current Fedora.** See "Do you need this?" below.
* **Needs root:** yes.
* **Reboot needed:** yes. The firmware is read when the Wi-Fi driver starts.
* **Needs network:** yes, to download two files.
* **Category:** hardware.
* **Reversible:** yes (`tabify-GalaxyTPS revert wifi-ath10k-firmware`).

## Do you need this?

Probably not. On the tested tablet (Fedora 45, kernel 7.3, `linux-firmware` 20261124) Wi-Fi already worked at 5 GHz with an 80 MHz
channel before this fix, using the newer `firmware-6` and `board-2` files that Fedora ships. The driver prefers those over the older
files this fix installs, so on such a system the fix changes nothing you can see. Apply it only if Wi-Fi fails to start and the kernel
log (`journalctl -k | grep ath10k`) shows firmware-loading errors.

## The problem

The tablet's Wi-Fi chip is a Qualcomm Atheros QCA6174 (PCI 168c:003e). Upstream's 2016 note says its firmware support was
"rather messy" and that the wrong set of files would break it.

## The cause

Upstream's note (for kernel 4.7) says: put the contents of `ath10k/QCA6174/hw3.0` into `/lib/firmware` and remove anything else, which
then gave about 30 MB/s on 5 GHz. The files are the `board.bin` calibration data and the `firmware-4.bin` firmware image for the
hardware revision 3.0.

## What applying does

1. Confirms a QCA6174 (168c:003e) is present. Otherwise it stops.
2. Installs `curl` with `dnf5` if missing.
3. Downloads `board.bin` and `firmware-4.bin` from upstream's repository at a pinned commit (151ea1d).
4. Checks both against stored SHA-256 sums (`fixes/wifi-ath10k-firmware/files.sha256`). On any mismatch it stops and changes nothing.
5. For each file already present but different, saves a copy in `/var/lib/tabify-GalaxyTPS/ath10k-backup/`. A file that already matches
   is left alone (for example if you installed it by hand earlier).
6. Installs the files into `/lib/firmware/ath10k/QCA6174/hw3.0/` with mode 0644.

The binary files are not stored in this repository.

## What it deliberately does not do

Upstream's note also says to delete everything else in the firmware directory. This tool does **not** do that. Doing so on a modern
system would remove the firmware for every other device and the files Fedora's package manager expects. Only the two files above are
touched.

## How the tool decides it is applied

Applied means both files exist in the directory above and both match the expected SHA-256 sums. If no QCA6174 is present the fix is "not
applicable".

## Removing it

`tabify-GalaxyTPS revert wifi-ath10k-firmware` puts back any file it had backed up and removes the other. Fedora's own firmware files
(the compressed `.xz` files, including `firmware-6.bin.xz` and `board-2.bin.xz`) are never touched, so Wi-Fi keeps working on them.

## Checking that it works

```
cd /lib/firmware/ath10k/QCA6174/hw3.0 && sha256sum -c <path-to-this-repo>/fixes/wifi-ath10k-firmware/files.sha256
journalctl -k -b | grep -i ath10k                      # after rebooting: shows which firmware was loaded
nmcli dev wifi
```

The kernel log line `firmware ver ... api N` shows which file was used. A line ending in `api 6` means Fedora's `firmware-6` was used,
not the files from this fix.

## Risks and limits

* It installs firmware that runs on the Wi-Fi chip. The files are checked against a known checksum, but they are old (2016).
* If Wi-Fi works for you now, this fix gives no benefit.
* You will see harmless "PCIe Bus Error ... Correctable ... BadDLLP" lines in the kernel log on this tablet. They are corrected by the
  hardware and are unrelated to firmware.

## Troubleshooting

* **"checksum mismatch; nothing was changed":** the download was corrupted or the upstream file changed. Try again; nothing was installed.
* **Download failed:** check the network and that GitHub is reachable.
* **Wi-Fi broken after applying:** run `tabify-GalaxyTPS revert wifi-ath10k-firmware` and reboot.

## Credits and sources

The recommendation and the two files come from `ath10k/QCA6174/hw3.0` in
[infernix/samsung_tabpro_s](https://github.com/infernix/samsung_tabpro_s) (added September 2016). The firmware is Qualcomm Atheros'
and is distributed with `linux-firmware`. See [UPSTREAM.md](../../UPSTREAM.md).
