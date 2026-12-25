# Known limitations (no fix available)

Findings from a Galaxy TabPro S LTE (SM-W707) on Fedora 45, kernel 7.3, GNOME 51 on Wayland.

## Screen brightness (OLED)
The brightness slider changes `intel_backlight`, but the panel does not respond.
* The panel does advertise eDP AUX brightness control, and accepts writes to its DPCD brightness registers (0x722/0x723) and backlight mode/enable (0x720/0x721) - but the picture did not change in a staged test (75% then 25%).
* `i915.enable_dpcd_backlight=2` did not change the registers either.
* Upstream's old `oledbrightness` script uses `xrandr --brightness` (software gamma). That was written for X11; whether it works on GNOME/Wayland is untested here. A software gamma dim would not save power on an OLED anyway.

## LTE modem
`mmcli -L` reports no modems. The Intel XMM 7360 modem is not supported by the mainline kernel. No fix.

## Cameras
The IPU3 sensors do not enumerate (`int3472-tps68470: No board-data found for this model`). No fix.

## One-off SATA link stall
On the first boot after the Fedora 45 upgrade, the SSD (a LITEON CV1-8B128) logged `ata2: SError: CommWake` / NCQ timeouts once, ~2 minutes after boot; the link was reset and the read retried. SMART and Btrfs were clean and it did not repeat over several later boots. If it recurs, try a less aggressive SATA link power policy (kernel parameter `ahci.mobile_lpm_policy=3`); this has **not** been tested here, so it is not offered as a fix.

## Dock / keyboard cover
After reconnecting the keyboard dock the touchpad can stop working (upstream TODO, not investigated).

## Login-screen keyboard
This project does not change the login screen. If you log in manually on a keyboard-less tablet, make sure automatic login is enabled (or the GDM greeter's on-screen keyboard is on) so you are never stuck at the password prompt.
