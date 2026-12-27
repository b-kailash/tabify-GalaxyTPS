# The setup wizard

A fresh Fedora install on the Galaxy TabPro S needs a handful of fixes and settings before it is pleasant to use. The wizard walks through them in a sensible order. Every step explains itself, has options, can be previewed without changing anything, can be skipped, and can be undone later.

## Starting it

```
tabify-GalaxyTPS                              # same as: wizard
tabify-GalaxyTPS wizard                       # graphical wizard on a desktop, text wizard otherwise
tabify-GalaxyTPS wizard --cli                 # force the text wizard
tabify-GalaxyTPS wizard --list                # every step, its order and its options
tabify-GalaxyTPS wizard --dry-run             # preview every step, change nothing
tabify-GalaxyTPS --force wizard --yes --preset recommended   # unattended
tabify-GalaxyTPS wizard --only repos,vlc      # just these steps
tabify-GalaxyTPS wizard --skip remove-software
tabify-GalaxyTPS wizard --revert vlc games    # undo steps
```

Run it as your normal user. Steps that need root ask for your password with `pkexec` (graphical) or `sudo` (text). It is safe to stop and start again: steps that are already in place are detected and shown as such, and the options you chose last time are remembered.

## Presets

- **Recommended** suggests every step marked recommended below, with its default options.
- **Minimal** suggests only the safety snapshot, the update and the hardware fixes.
- **Custom** suggests nothing; you pick each step.

In the graphical wizard a preset only highlights the suggested steps; you still press Apply or Skip on each one. Unattended runs (`--preset` with `--yes`) apply the suggested steps with their default options.

## The order, and why

1. **Safety** first, so there is something to go back to.
2. **System**: package-manager settings, extra software sources, then a full update. Later steps install from these sources, and the hardware fixes need the current kernel.
3. **Hardware fixes**, then a reboot checkpoint, because the fixes only take effect on the next boot. The wizard offers to reboot and can be started again afterwards.
4. **Speed**: power profile, file indexing and the CPU threads.
5. **Cleanup**: remove software you do not need and turn off unneeded services. This is after the update, so it works on the current package set.
6. **Apps**: browsers, then VLC, then the streaming launchers, then games, then the optional Claude Code step.
7. **Touch and display**: keyboard, text size, then the app grid last, so it includes everything just installed.

## Other Fedora versions and desktops

The wizard never hard-codes a Fedora release. It detects `dnf5` or `dnf` (older releases), asks `rpm` which packages are really installed, looks up the RPM Fusion packages for your release, and skips settings that your GNOME does not have. It has been exercised on Fedora 45 and, in containers, on Fedora 40 (dnf4); other releases are expected to work but are untested. On a machine that is not a Galaxy TabPro S the hardware phase is left out (use `--force` to keep it).

**Image-based Fedora (Silverblue, Kinoite, Bazzite, CoreOS).** `/usr` is read-only and software is layered with `rpm-ostree`, so any step that installs packages, builds a kernel module, edits boot arguments or writes to `/lib/firmware` is marked not applicable there. Steps that only change your user settings or systemd units still work: power profile, services, indexing, display, keyboard and the app grid. The hardware fixes are therefore not offered on these systems. CoreOS has no desktop at all, so the touch steps are skipped; the wizard is meant for Fedora Workstation.

## Safety

- A use-at-your-own-risk confirmation is required before anything changes.
- **Preview** shows exactly what a step would do. Nothing is changed.
- Removals are checked with a dry run first, and skipped if they would remove the desktop, network stack, kernel or other protected software. An empty or refused plan counts as unsafe.
- Every change is recorded, so each step has a Revert.
- The keyboard extension is downloaded from extensions.gnome.org when you choose it; it is not part of this project.

## Steps


### Safety

#### `snapshot` - Safety snapshot (Btrfs)

Suggested by the recommended preset, needs root, not available on image-based fedora.

Creates a read-only Btrfs snapshot of the root subvolume (named root-tabpro-wizard-DATE) at the top level of the filesystem. Fedora Workstation uses Btrfs by default. It only covers the system subvolume, not /home, so it does not replace a backup of your files. Old snapshots take extra space as the system changes; delete them with Revert once you are happy.

Undo: Revert deletes the snapshots this step created.


### System

#### `dnf-settings` - Package manager settings

Suggested by the recommended preset, needs root, not available on image-based fedora.

Adds a clearly marked block to /etc/dnf/dnf.conf. Forcing IPv4 fixes the common "mirror unreachable" failures on networks with broken IPv6, which this tablet hit during the Fedora upgrade. Keeping 2 kernels instead of the default 3 saves boot-partition space; at least one older kernel stays as a fallback. Revert removes the block and restores the defaults.

Options:

- **Download over**. Default: IPv4 only (fixes mirror timeouts). Choices: Leave as it is; IPv4 only (fixes mirror timeouts); IPv6 only.
- **Old kernels to keep**. Default: Keep 2 kernels. Choices: Leave as it is; Keep 2 kernels; Keep 3 kernels.

Undo: Revert removes the marked block and restores any line it had parked.

#### `repos` - Extra software sources (RPM Fusion, Flathub)

Suggested by the recommended preset, needs root, not available on image-based fedora.

RPM Fusion is the community repository that carries the patent-encumbered codecs and the Intel media driver Fedora cannot ship; VLC and hardware video decoding on this tablet need it. Flathub is the main store of Flatpak apps. Both are widely used, third-party sources and the release packages are installed from RPM Fusion's own mirror for your Fedora version. Revert removes the release packages and the Flathub remote (if no Flathub apps are installed).

Options:

- **RPM Fusion**. Default: Free and Non-free (Intel video driver). Choices: Do not add; Free only; Free and Non-free (Intel video driver).
- **Flathub**. Default: Add Flathub. Choices: Add Flathub; Do not add.

Undo: Revert removes the RPM Fusion release packages and the Flathub remote that this step added (not ones that were already there; Flathub is kept if Flathub apps are installed).

#### `system-update` - Update the system

Suggested by the recommended preset, needs root, reboot needed, not available on image-based fedora.

Runs a full package upgrade with a metadata refresh. A fresh Fedora install is usually behind by dozens of packages, and some tablet fixes need the current kernel and its matching headers. This can take a while and a reboot is advised if the kernel changed. It never upgrades to a new Fedora release.

Undo: Updates cannot be undone by this tool; use `dnf history` to roll back a transaction.


### Hardware fixes

#### `accel-rotation` - Auto-rotate (accelerometer driver)

Suggested by the recommended preset, needs root, not available on image-based fedora.

Builds a small DKMS module that binds the chip (an ST LIS2HH12) to the kernel's st_accel driver, and adds a udev rule that sets the correct mounting orientation. Rebuilds automatically on kernel updates.

Undo: see the fix's own page (`tabify-GalaxyTPS help accel-rotation`).

#### `audio-speakers` - Internal speakers (ALC298 amplifier init)

Suggested by the recommended preset, needs root, not available on image-based fedora.

Replays the 280-write amplifier initialisation sequence at every boot (upstream work, see UPSTREAM.md). Accepts the LTE model's product name. Refuses to run unless the audio PCI and codec IDs match.

Undo: see the fix's own page (`tabify-GalaxyTPS help audio-speakers`).

#### `wifi-ath10k-firmware` - Wi-Fi firmware (Qualcomm QCA6174 / ath10k)

Suggested by the recommended preset, needs root, reboot needed, not available on image-based fedora.

Installs the two ath10k QCA6174 hw3.0 files (board.bin and firmware-4.bin) recommended by infernix/samsung_tabpro_s into /lib/firmware, downloaded from that repository at a pinned commit and checked against a SHA-256 before use. Existing copies are backed up and restored on revert. Nothing else in /lib/firmware is touched (upstream's note to delete everything else dates from kernel 4.7 and would break a modern system). Current kernels prefer the newer firmware-6 and board-2 files shipped by linux-firmware, so on Fedora 45 this is normally a harmless no-op; use it only if Wi-Fi fails to start with firmware-load errors. Takes effect at next boot.

Undo: see the fix's own page (`tabify-GalaxyTPS help wifi-ath10k-firmware`).


### Speed

#### `power-profile` - Power profile

Suggested by the recommended preset, needs root, works on image-based fedora.

Fedora's server-oriented "throughput-performance" tuned profile keeps the CPU clocked up and runs warm; "balanced" lets it idle and boost on demand. Works with tuned (tuned-adm) or power-profiles-daemon (powerprofilesctl), whichever is installed. The previous profile is saved and put back on Revert.

Options:

- **Profile**. Default: Balanced (recommended). Choices: Balanced (recommended); Power saver (cooler; slower); Performance (warmer; faster).

Undo: Revert restores the profile that was active before.

#### `indexing` - File indexing (search)

Suggested by the recommended preset, runs as you, works on image-based fedora.

GNOME's file indexer (Tracker / LocalSearch) can index your entire home folder, including caches and downloads. This limits it to Desktop, Documents, Music, Pictures and Videos and stops it indexing on battery, or turns indexing off. Search in the Activities overview still finds apps and settings. The previous values are saved for Revert.

Options:

- **Indexing**. Default: Main folders only (recommended). Choices: Main folders only (recommended); Turn indexing off; Leave as it is.

Undo: Revert restores the saved indexer settings.

#### `smt` - Use all CPU threads (remove "nosmt")

Suggested by the recommended preset, needs root, reboot needed, not available on image-based fedora.

Some installs boot with the nosmt option, which turns off hyper-threading. On this tablet's Core m3 that halves the logical CPUs from 4 to 2. nosmt is a deliberate security hardening against certain side-channel attacks, so removing it is a trade-off: the tablet gets noticeably more responsive, and runs a little warmer under heavy load, but loses that mitigation. The step only appears if nosmt is actually set. Revert puts the option back. Takes effect at next boot.

Undo: Revert puts `nosmt` back on every boot entry and in the GRUB defaults, without touching other lines of the GRUB file.


### Cleanup

#### `remove-software` - Remove software you do not need

Suggested by the recommended preset, needs root, not available on image-based fedora.

Fedora installs a lot that a tablet never uses. The first five groups are safe leftovers (virtual-machine tools, installer leftovers, crash reporting, enterprise storage tools, GPU firmware for cards this tablet does not have). The last groups are apps and services you may or may not want: GNOME Software (the graphical app store; updates then happen with dnf), remote-desktop sharing, the typing-booster input engine, and a set of GNOME and media apps. Before anything is removed, dnf shows its plan; a group is skipped if the plan would remove a protected package such as the desktop, the network stack or the kernel. Everything removed is recorded so Revert can reinstall it. Packages that are not installed on your system are ignored, so this works on every Fedora release.

Options:

- **Groups to remove** (pick any). Default: Virtual-machine guest tools, Live-installer leftovers (Anaconda), Crash reporting (ABRT), Enterprise storage tools (iSCSI / Stratis), Firmware for NVIDIA and AMD graphics. Choices: Virtual-machine guest tools; Live-installer leftovers (Anaconda); Crash reporting (ABRT); Enterprise storage tools (iSCSI / Stratis); Firmware for NVIDIA and AMD graphics; GNOME Software app store; Remote desktop sharing; Typing-booster input engine; Extra media apps (Rhythmbox / Totem / Decibels / Rygel); Extra GNOME apps (Weather / Clocks / Calendar / Contacts / Help / Parental Controls); Old document viewer (Evince) and printer GUI.
- **Unused Flatpak runtimes**. Default: Remove them. Choices: Remove them; Keep them.

Undo: Every package removed, including dependencies, is recorded from the plan that was executed; Revert reinstalls exactly that list.

#### `disable-services` - Turn off services you do not need

Suggested by the recommended preset, needs root, works on image-based fedora.

Disabling is reversible and leaves the packages installed. "Wait for network" stops boot waiting for Wi-Fi to come up. RAID monitoring has no purpose without RAID arrays (the mdadm package cannot be removed because the desktop depends on it indirectly). The mobile-broadband service is only needed for an LTE modem, which does not work on this tablet under Linux yet; leave it on if you plan to use LTE later. Revert re-enables what was turned off.

Options:

- **Services to turn off** (pick any). Default: Wait for network at boot (NetworkManager-wait-online), RAID monitoring (mdmonitor and raid-check). Choices: Wait for network at boot (NetworkManager-wait-online); RAID monitoring (mdmonitor and raid-check); Mobile broadband (ModemManager).

Undo: Revert re-enables the services that were turned off.


### Apps

#### `browsers` - Web browsers

Optional, needs root, not available on image-based fedora.

Fedora ships Firefox. Netflix and Prime Video play most reliably in Chrome, which includes the Widevine DRM component; Chrome is not in Fedora's repositories, so the official package is downloaded from Google and its signing key is imported. Removing Firefox is optional and only offered if you have another browser installed. Revert removes Chrome (and re-installs Firefox if the wizard removed it).

Options:

- **Google Chrome**. Default: Install Google Chrome. Choices: Install Google Chrome; Do not install.
- **Firefox**. Default: Keep Firefox. Choices: Keep Firefox; Remove Firefox (only if Chrome is installed).

Undo: Revert removes Chrome only if this step installed it, and reinstalls Firefox if this step removed it.

#### `vlc` - VLC media player, tuned

Suggested by the recommended preset, needs root, not available on image-based fedora.

Installs VLC from Fedora, plus the full-codec packages from RPM Fusion when that repository is enabled (H.264 / HEVC / AAC). Two VLC settings are then adjusted in ~/.config/vlc/vlcrc: the network cache (the buffer used for streams; the default 1000 ms is tiny for Wi-Fi) and HTTP auto-reconnect. Hardware decoding is already automatic in VLC and works with the Intel media driver. VLC must be closed while settings are written; if it is open the settings are skipped. The old vlcrc is saved as vlcrc.bak-wizard.

Options:

- **Network cache**. Default: 3000 ms (recommended). Choices: Leave at VLC default (1000 ms); 3000 ms (recommended); 5000 ms (shaky Wi-Fi).
- **HTTP auto-reconnect**. Default: On. Choices: On; Leave as it is.

Undo: Revert restores the saved vlcrc and removes VLC only if this step installed it.

#### `streaming` - Netflix and Prime Video app windows

Optional, runs as you, works on image-based fedora.

There are no official Netflix or Prime Video apps for Linux. This creates app-style launchers (a Chrome "--app" window with its own icon) for each site, which suits a touch screen. It needs Google Chrome or another Chromium-based browser installed; Chrome has the Widevine DRM component the services need, plain Chromium on Fedora usually does not. Video quality on Linux is limited by the services themselves. Revert removes the launchers.

Options:

- **Launchers** (pick any). Default: Netflix, Prime Video. Choices: Netflix; Prime Video.

Undo: Revert deletes the two launchers and their icons.

#### `games` - Games

Optional, needs root, not available on image-based fedora.

Installs the chosen games from Fedora's repositories, as normal packages (much smaller than the Flatpak versions). Games that are not available in your Fedora release are skipped. Revert removes the ones this step installed.

Options:

- **Games** (pick any). Default: Sudoku, Mahjongg. Choices: Sudoku; Mahjongg; Minesweeper; Chess; Solitaire (AisleRiot); Lights Off; Quadrapassel (Tetris-like); 2048.

Undo: Revert removes the games this step installed.

#### `claude-code` - Claude Code (optional)

Optional, runs as you, works on image-based fedora.

Downloads Anthropic's installer from https://claude.ai/install.sh and runs it as you, never as root; Claude Code goes into your home folder and updates itself. It needs a Claude account and the network, and it cannot sign you in: run claude once afterwards. The tablet has 3.9 GB of RAM, slightly under the vendor's stated 4 GB minimum, so expect it to be slow and to compete with the desktop; it is easiest to use from another computer over SSH. If claude is already installed this step shows as applied, and Run again adds the plugin. The galaxytab plugin only reads the system or previews a fix; a plugin added to a Claude Code that was already installed is left in place by Revert. Revert removes the plugin and Claude Code, and the installer's download cache in ~/.claude/downloads, only if this step installed them; the rest of ~/.claude is kept, and changes the installer may have made to shell startup files or ~/.claude.json are not undone. Not yet tried on the tablet.

Options:

- **galaxytab plugin**. Default: Install the galaxytab plugin. Choices: Install the galaxytab plugin; Do not install the plugin.

Undo: Revert removes the plugin and Claude Code, with the installer's download cache in `~/.claude/downloads`, only if this step installed them; the rest of `~/.claude` is kept, and a plugin added to a Claude Code that was already installed is left in place. Changes the installer may have made to shell startup files or `~/.claude.json` are not undone.


### Touch and display

#### `on-screen-keyboard` - On-screen keyboard

Suggested by the recommended preset, runs as you, works on image-based fedora.

GNOME has a built-in on-screen keyboard (Settings > Accessibility > Typing). The third-party GJS OSK extension (by Vishram1123, from extensions.gnome.org, GPL) is a more tablet-friendly keyboard that appears when you tap a text field. It is downloaded at run time from extensions.gnome.org and is NOT bundled with this project. The extension's listed support stops at GNOME 50; on newer GNOME this step applies a small, backed-up compatibility patch (Clutter.get_default_backend() was removed) and adds your GNOME version to its metadata, so treat it as unofficial. Log out and back in afterwards so GNOME Shell loads it. Revert removes the extension and restores the previous built-in setting. Neither keyboard appears on the login screen.

Options:

- **Keyboard**. Default: GJS OSK extension (third-party). Choices: GNOME built-in keyboard; GJS OSK extension (third-party); Leave as it is.

Undo: Revert removes the extension and puts the built-in keyboard setting back as it was.

#### `display` - Text, cursor and animations

Suggested by the recommended preset, runs as you, works on image-based fedora.

Adjusts GNOME's text scaling factor, cursor size, window animations, Files folder icon size and, if Dash to Dock is installed, the dock icon size. The tablet's 2160x1440 screen is dense, so a text scale of 1.25 to 1.5 is usually more comfortable. Turning animations off makes a small CPU feel faster. All previous values are saved and restored on Revert.

Options:

- **Text size**. Default: Large (1.25). Choices: Leave as it is; Normal (1.0); Large (1.25); Extra large (1.5).
- **Cursor size**. Default: Large (32). Choices: Leave as it is; Normal (24); Large (32); Extra large (48).
- **Animations**. Default: Turn off (faster). Choices: Leave as it is; Turn off (faster); Turn on.
- **Icons in Files**. Default: Large. Choices: Leave as it is; Large.
- **Dock icon size**. Default: Leave as it is. Choices: Leave as it is; Normal (48); Large (64).

Undo: Revert restores every value that was changed.

#### `app-grid` - Tidy the app grid

Suggested by the recommended preset, runs as you, works on image-based fedora.

GNOME's Activities app grid spreads apps over several pages alphabetically. This arranges what is installed right now: browsers, Files, Settings, Terminal and similar stay on the front page; media apps, games, small tools and system utilities go into folders. Run it last, after installing apps, so they are included. Your previous layout is saved and restored on Revert. You can still rearrange the grid by hand afterwards.

Options:

- **Layout**. Default: Front page plus folders. Choices: Front page plus folders; Leave as it is.

Undo: Revert restores the saved layout and folders exactly.

## Adding a step

A step is a folder under `steps/` with `step.conf`, `detect.sh`, `apply.sh` and `revert.sh`. `step.conf` holds `title`, `summary`, `description`, `phase`, `order`, `root`, `reboot`, `recommended`, `minimal`, `atomic=no` for steps that cannot work on image-based systems, and `option.NAME=Label|choice|default|value:Label,...` (or `multi`) lines. Options reach the scripts as `TABPRO_OPT_NAME`; `TABPRO_DRY_RUN=1` means preview. `detect.sh` exits 0 when applied, 1 when not, 2 when not applicable. The helpers in `lib/common.sh` (`opt`, `run`, `plan_remove`, `as_user`, `gs_set`, ...) handle options, previews, protected removals and user settings.
