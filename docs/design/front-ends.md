# Front ends

All front ends sit on the same core: `load_fixes()`, `detect()`, `run_fix()`. None contains system-changing logic.

| Front end | Command | Best for |
|---|---|---|
| Window | `tabify-GalaxyTPS` (default), `wizard`, `gui` | guided setup on the tablet itself; `gui` opens the same window on the first hardware step |
| Text menu | `tabify-GalaxyTPS menu` | a terminal or SSH session |
| Text wizard | `tabify-GalaxyTPS wizard --cli` | guided setup without a desktop |
| Command line | `list`, `apply`, `revert`, `info`, `help` | scripts and automation |

## Window

GTK 4 with libadwaita, written for touch: large rows, large buttons, and layouts that survive the desktop text scale of 1.5 used on the
tablet. Elevation uses `pkexec`, so the system's own password dialog appears (it works with the on-screen keyboard). Steps run in a worker
thread; output is posted back with `GLib.idle_add`. A risk dialog must be accepted before anything changes. If GTK 4 or libadwaita is
missing, the program falls back to the text menu and says why.

The worker function wraps its work in `try/except/finally`: an unexpected exception is logged and shown as a failure, and the finally
block always re-enables the buttons. Closing the window during a root step asks for confirmation first. The log view keeps one
persistent end mark and moves it, rather than creating a mark per output line, so a long `dnf` log stays cheap. After a successful
apply the status row is re-detected, so it shows "Already applied" without leaving the page.

There is one window (`ui_window.py`): a welcome page on first run, one card per step (hardware fixes are ordinary steps), a step list on
the right (hidden on the welcome page, collapsed behind a header button on narrow windows), an All set page for returning users and a
finish page. The earlier switch-style fix window and its pending-changes summary were retired on purpose; the command line (`apply`,
`revert`, `list`) covers scripted use. See [ui-redesign.md](ui-redesign.md). Pure logic (row states, resume point) is in `step_model.py` and
tested without a display.

## Text menu and wizard

Plain `input()` loops with no dependencies. Numbers select, letters act (`a` apply, `r` revert, `d N` details). The text wizard prompts per
step; non-interactive runs require `--yes` because the risk confirmation cannot be skipped silently.

## Documentation viewer

Per-fix pages in `docs/fixes/*.md` and the wizard reference `docs/WIZARD.md` are shown by one small Markdown-subset renderer
(headings, lists, code blocks, inline code, bold, links, tables as text). In the terminal it uses a pager with bold headings
(`--plain` for scripts); in the window it uses a text view with the same tags. Supporting only the subset the docs use keeps the viewer
dependency-free; a test checks that every fix has a page and the wizard page names every step.

## Screenshots

`wizard --screenshot-dir` (and `gui --screenshot-dir`) build the window, walk through a fixed sequence of pages and render each to a PNG
with `Gtk.Snapshot`, then quit. This avoids a screen-capture tool and works on Wayland. Rendering races a freshly shown page, so each
page is retried a few times; even so, an occasional page is missed and the run must be repeated (observed once in four runs). The
screenshots in the README and on the project page were rendered this way on a development machine, not on the tablet, so
fonts and the exact pixel size can differ there.

## Accessibility and touch notes

* Minimum row height about 52 px, buttons at least 52 px high, and no hover-only controls.
* No information is carried by colour alone: statuses are words ("Already applied", "Not applicable").
* Text uses the system font and scale; nothing is hard-coded in pixels except button heights.

## Default, dialogs and warnings

No command means the wizard (see [wizard.md](wizard.md)); `gui` and `menu` are unchanged.

Dialogs go through one function, `dialogs.ask_dialog`, which uses `Adw.AlertDialog` (libadwaita 1.5 and newer) and falls back to
`Adw.MessageDialog` where it is missing, so the risk dialog and the close guard exist once. The fallback was run for real in a
Fedora 39 container (libadwaita 1.4.8, no `AlertDialog`, Xvfb): the window smoke tests, including the risk dialog and close
guard, pass there. Text that comes from data is passed through `textutil.esc()` once, at the widget, because the libadwaita
title, subtitle and description widgets parse markup (a raw `&` in a step summary produced a Gtk warning). `AlertDialog` heading and
body are plain text and are not escaped.

Per-fix detection in the fix window runs in worker threads. A small GTK-free class (`detect_pool.DetectPool`) numbers each request per
fix so the newest result wins, drops results after the window is closed and swallows errors raised after that. It has run in real
Wayland sessions on a development machine and on the tablet (the window smoke tests, including a close while detection is in
flight).

A failed save of the wizard's progress is reported (a toast in the window, a warning in the text wizard) and never stops a step.
The windows must start and close without warnings. The only accepted stderr line is GTK's own `gdk_frame_timings_presented` notice; the
smoke test fails on anything else. (PyGObject prints `asyncio` deprecation notices only when Python runs with `-W always`; the
tests do not, so they are not allowlisted.)
