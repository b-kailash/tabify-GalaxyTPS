---
name: tabify
description: Explain and preview the tabify-GalaxyTPS fixes (speakers, auto-rotate, Wi-Fi firmware) and the setup wizard on the Galaxy TabPro S. Lists and dry-runs only; applying a fix needs the user's explicit go-ahead. Use when the user asks what the fixes are, which are applied, or wants to apply or undo one.
argument-hint: "[fix id, e.g. audio-speakers]"
allowed-tools: Bash(tabify-GalaxyTPS list:*), Bash(tabify-GalaxyTPS help:*), Bash(tabify-GalaxyTPS info:*), Bash(tabify-GalaxyTPS apply --dry-run:*)
---

# The tabify fixes

The `tabify-GalaxyTPS` command ships with this project (installed by `install.sh`). If it is not found, say so and point to the install section of the project page; do not install it yourself.

Argument (optional): `$ARGUMENTS`: a fix id.

- **What exists and what is applied:** `tabify-GalaxyTPS list`.
- **What a fix does:** `tabify-GalaxyTPS help <id>`; known limits: `tabify-GalaxyTPS info`.
- **Preview:** `tabify-GalaxyTPS apply --dry-run <id>`. Changes nothing. Show the user what it would do.
- **Apply or revert:** these write to hardware registers, install kernel modules or change system configuration, and need root. Only after the user has seen the preview and says yes in this conversation, tell them to run `tabify-GalaxyTPS apply <id>` (or `revert <id>`) themselves, or to use the setup window (`tabify-GalaxyTPS gui`), which asks for the password itself. Do not run `sudo` and never ask for or type their password.
- Never run the steps `remove-software` or `smt` on the user's behalf.
- After a step that needs a reboot, say so and let the user choose when to reboot.
