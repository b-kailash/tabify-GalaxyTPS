# Design documents

How `tabify-GalaxyTPS` is built, why it is built that way, and where its limits are. These are written for someone who wants to
change the code, add a step or a fix, port it to another device, or judge whether it is safe to run.

## Reading order

1. [Architecture](architecture.md): the pieces, how they talk to each other, privileges, where state lives.
2. [Fix and step contract](fix-and-step-contract.md): the exact interface a fix or wizard step must implement, and the shell helpers.
3. [Setup wizard](wizard.md): step order and why, the option model, presets, state, the text and graphical flows, and the design of the harder steps.
4. [Hardware fixes](hardware-fixes.md): the technical design of the speaker, rotation and Wi-Fi fixes.
5. [Front ends](front-ends.md): the window, text menu, command line, documentation viewer, and the screenshot driver.
6. [Safety and security](safety-and-security.md): threat model, guards, protected removals, downloads, privacy, and what can go wrong.
7. [Testing](testing.md): the test levels, what was actually run, results, and the gaps.
8. [Decisions](decisions.md): the choices that shaped the project, with the alternatives that were rejected.
9. [Limitations and roadmap](limitations-and-roadmap.md): what does not work, what is untested, and what could come next.

## Goals

* Make a Samsung Galaxy TabPro S (SM-W700 / SM-W707) usable with Linux, starting with Fedora, **without a keyboard**: everything
  must be reachable by touch.
* Give the user **choices**, not a one-shot script. Each change is optional, previewable and reversible.
* Be **honest about risk**. The fixes touch hardware registers, kernel modules and boot configuration.
* Stay **version-agnostic** across Fedora releases, and degrade gracefully where something cannot work.

## Non-goals

* Supporting other devices. Hardware fixes refuse to run elsewhere (override with `--force`, at your own risk); the wizard's other steps do run on any Fedora machine.
* Supporting other distributions. The package steps assume `dnf`/`dnf5`; the hardware fixes are plain scripts and could be ported.
* Replacing the kernel work. The accelerometer fix is a stopgap for a kernel patch that is drafted in `docs/kernel-patch/`.
* Bundling third-party software. Anything not written for this project is downloaded at run time from its own source, or credited in
  `UPSTREAM.md`.

## Glossary

* **Fix**: a hardware or driver repair in `fixes/` (speakers, rotation, Wi-Fi firmware).
* **Step**: one unit of the setup wizard, in `steps/`. The three fixes also appear in the wizard as steps.
* **Detect / apply / revert**: the three scripts every fix and step has.
* **Preview**: running a step in a mode where it prints what it would do and changes nothing (`TABPRO_DRY_RUN=1`).
* **Image-based Fedora**: Silverblue, Kinoite, CoreOS and similar systems with a read-only `/usr`, managed with `rpm-ostree`.
