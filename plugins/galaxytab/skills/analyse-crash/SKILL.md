---
name: analyse-crash
description: Find out why a program or the desktop crashed on the Galaxy TabPro S running Fedora. Reads core dumps and the journal only; changes nothing. Use when the user says something crashed, froze, restarted, "disappeared", or asks why the tablet rebooted.
argument-hint: "[program name or time, e.g. gnome-shell or '1 hour ago']"
allowed-tools: Bash(coredumpctl list:*), Bash(coredumpctl info:*), Bash(journalctl:*), Bash(uptime:*), Bash(rpm -q:*), Bash(uname:*)
---

# Analyse a crash

Goal: say what crashed, when, and the most likely cause. Read only. Do not install, restart, or delete anything.

Argument (optional): `$ARGUMENTS`: a program name or a time hint. With none, look at the last boot.

1. **What and when.** `coredumpctl list --no-pager` (add the program name if given). Note the newest entries and their signal (SEGV, ABRT, ...).
2. **Details.** `coredumpctl info <PID or program> --no-pager`: the executable, the package version (`rpm -q <package>`), and the top of the stack.
3. **Context.** `journalctl -b -p warning --no-pager` around the crash time (use `--since`/`--until`). If the tablet restarted, also try `journalctl -b -1 -p err --no-pager` for the previous boot.
4. **Tablet-specific suspects.** Look for lines about the GPU (`i915`), Wi-Fi (`ath10k`), audio (`snd`, `sof`), the touchscreen (`i2c_hid`), and the accelerometer or rotation module; these are where this hardware usually misbehaves.
5. **Report**, in this order: what crashed and when; the likely cause with the evidence line you based it on; whether it has happened before (count in `coredumpctl list`); what to try next. Say plainly if the evidence is not enough.

Never paste personal data (hostname, user name, network names) into anything you are asked to share outside this machine.
