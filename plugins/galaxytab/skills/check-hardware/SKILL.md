---
name: check-hardware
description: Report the hardware, firmware, kernel and key driver state of a Samsung Galaxy TabPro S on Fedora (model, BIOS, RAM, storage, Wi-Fi, audio, touch, sensors). Read only. Use when the user asks what the tablet has, whether a driver is loaded, or before suggesting a fix.
allowed-tools: Bash(cat /sys/class/dmi/id/*), Bash(uname:*), Bash(free:*), Bash(lsblk:*), Bash(lsmod:*), Bash(lspci:*), Bash(lsusb:*), Bash(rpm -q:*), Bash(journalctl:*), Bash(systemctl status:*), Bash(systemctl is-active:*), Bash(nmcli:*)
---

# Check the hardware

Read only. Print a short table, then notes.

1. **Model and firmware:** `/sys/class/dmi/id/{sys_vendor,product_name,bios_version,bios_date}`. The supported models are "Galaxy TabPro S" and "Galaxy TabPro S LTE". Say if the machine is something else.
2. **System:** `uname -r`, `free -h`, `lsblk -o NAME,SIZE,TYPE,MOUNTPOINT`.
3. **Drivers:** `lsmod` for `ath10k_pci`, `snd_sof*`, `i2c_hid*`, `hid_multitouch`, `i915`; `journalctl -b -k -p warning --no-pager | head -50` for firmware or probe errors.
4. **Wi-Fi:** `nmcli -t -f DEVICE,TYPE,STATE device`.
5. **Kernel installs:** `rpm -q kernel-core` (newest first).

Finish with: what looks healthy, what looks wrong, and which tabify fix (`/galaxytab:tabify`) might address it. Do not apply anything from here.
