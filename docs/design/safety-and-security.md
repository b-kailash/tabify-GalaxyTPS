# Safety and security

This tool runs as root on a machine the user cares about, and changes hardware registers, kernel modules and boot configuration. The
design therefore favours refusing, previewing and undoing over convenience.

## Threat model

| Risk | Example | Mitigation |
|---|---|---|
| Our own bug | A script removes the wrong packages | Dry-run plans, protected-package list, per-group checks, preview mode, recorded undo |
| Wrong hardware | Register writes on another laptop | DMI and PCI/codec ID checks; `--force` is global and documented as dangerous |
| Tampered download | A firmware file is swapped | Pinned upstream commit and SHA-256 check before install |
| Third-party code | The keyboard extension | Downloaded at run time, never bundled; its origin, licence and the local patch are disclosed |
| Over-broad privilege | One long root session | Each root step is a separate elevation of one reviewed script |
| Leaking personal data | Addresses or accounts in the repository | A test scans for personal patterns; no NAS, `fstab` or account data is in the project |
| Breaking an image-based system | `dnf` on Silverblue | Steps marked not applicable; helpers refuse |

## Guards that run before changing anything

1. **Consent.** The risk text must be accepted (`--yes` for scripts). It says the device could be bricked, that there is no warranty and
   that the project is unaffiliated with Samsung.
2. **Hardware guard.** Fixes check `/sys/class/dmi/id` (a Samsung Galaxy TabPro S) and, for audio, the PCI and codec IDs.
3. **Environment checks.** Package steps need Fedora and a working `dnf`; image-based systems are detected.
4. **Idempotence.** Re-running does not stack changes.

## Protected removals

`plan_remove` asks the package manager what a removal *would* do (`--assumeno`) and refuses if the plan:

* contains any protected package (desktop shell and session, display server, network stack, kernel, boot loader, `systemd`, `dnf`,
  `bash`, `coreutils`, core libraries), or
* is empty, or the package manager errors (an empty plan is how dnf5 reports a refusal, so empty is treated as unsafe).

Each group is checked on its own, so an unsafe group is skipped without blocking the others, and the union is checked once more before
the real removal. Every package removed, including dependencies, is recorded so revert can reinstall it. Container tests confirmed the
guard blocks `bash`, `systemd`, `dnf5` and `coreutils` and allows an ordinary package.

## Downloads

| What | From | Verified how |
|---|---|---|
| Wi-Fi firmware | upstream repository at a pinned commit | SHA-256 of both files |
| Keyboard extension | extensions.gnome.org | HTTPS; archive must contain `metadata.json`; patched copy kept next to an untouched one |
| RPM Fusion, Flathub, Chrome | their own servers, via `dnf` or `flatpak` | the package managers' signature checks |

The extension is community code that will run inside the desktop shell with its full privileges. The wizard says so, offers the built-in
keyboard as the default alternative, and on GNOME versions newer than the extension lists it applies an *unofficial* compatibility patch.

## What the tool never does

* Never deletes files it did not create, and never touches the user's documents or media.
* Never reads or stores passwords, credentials or network shares.
* Never sends data anywhere: there is no telemetry. The only network use is the downloads above.
* Never edits `fstab`, accounts or the firewall.

## Known risks that remain

* **Kernel module and DKMS.** A bad module can fail to load; the system still boots, but rotation would not work. A kernel update can
  break the build until the source is adjusted.
* **Speaker register writes.** Correct on the tested unit; unverified on other revisions of the board.
* **Removing software** can remove something a user wanted. The recorded list makes this recoverable, but a removed package's own data
  (for example a browser profile) is not guaranteed to survive.
* **No automatic rollback.** The snapshot step covers the root volume only; the tool does not roll back on failure by itself.
* **Run order.** Running steps out of order is allowed and mostly harmless, but for example removing software before the update works on
  a stale package set.

## Privacy of the repository

The repository must not contain a person's name, email, hostname, IP address or home path. Commits use the GitHub no-reply address. A
test (`test_frontend.py`) scans tracked files for personal patterns and fails the build if it finds them.
