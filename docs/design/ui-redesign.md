# UI redesign: one light, airy window (proposal)

Status: **accepted and implemented** (`ui_window.py`, `step_model.py`). Decisions came from the owner: merge the two windows into one app, a light and airy
style (no glass effects), one focused card per step, follow the system light/dark setting with a blue-teal accent.

## Why

The current windows are dense: long pages of groups and rows, a log always on screen, two separate windows (`gui` for the hardware
fixes and `wizard`) with different looks, and text that is small for a touch screen.

## What "glass" can and cannot be here

GTK4 on GNOME cannot blur the desktop behind a window, so real frosted glass is not available. The chosen reading is *light and airy*:
generous white space, large type, flat soft surfaces, thin dividers instead of boxes, and motion kept short. No translucency tricks.

## One window, no separate fixes screen

```
 ┌──────────────────────────────────────────────┐
 │  ‹ Back        Set up your tablet     ⋮      │  header bar, title = where you are
 ├──────────────────────────────────────────────┤
 │   ● ● ○ ○ ○ ○ ○ ○     Step 3 of 19           │  slim progress, no step list
 │                                              │
 │          [ icon ]                            │
 │          Update the system                   │  large title
 │          Bring Fedora up to date…            │  one-line summary
 │                                              │
 │   ┌ Option ───────────────────────────┐      │
 │   │ Network cache      3000 ms   ▾    │      │  options as large rows (touch height)
 │   └───────────────────────────────────┘      │
 │          More about this step  ▸             │  details and output log collapsed
 │                                              │
 │      [ Skip ]            [  Apply  ]         │  one primary button
 └──────────────────────────────────────────────┘
```

* **Welcome**: what this does, the machine summary in two lines, the use-at-your-own-risk notice as a required confirmation dialog
  (not a paragraph), preset choice as three large buttons.
* **Steps**: one card per step as above. Status is an icon plus a word ("Done", "Not applied", "Needs a reboot"), not a sentence.
  Preview is a secondary button; the output opens in the collapsed "More" area and a spinner shows while a step runs.
* **Hardware fixes are ordinary steps** (decided by the owner). They already are steps in the wizard's hardware phase, so the
  separate switch screen goes away: one card each, with the same Apply / Preview / Revert buttons and status as every other step.
  Detection of their status still runs in the background (`DetectPool`). On a machine that is not a TabPro S the hardware steps
  are left out, as today.
* **Finish**: an `Adw.StatusPage` (icon, headline, what changed, reboot button if needed, names `list`, `menu`, `revert`).

## The step list pane (right)

* `Adw.OverlaySplitView` (libadwaita 1.4+) with the sidebar at the end. On a wide window (the tablet in landscape) the list is always
  shown, about 300 px wide; on a narrow window it collapses and a header-bar button opens it over the card.
* The list is hidden on the welcome page (first run) and appears, on wide windows, once the first step is opened. For a returning user the
  All set summary shows it from the start.
* One row per step: status icon (done, not applied, needs a reboot, not applicable, failed), title, one-word status; the current step
  is highlighted; phases are shown as small group headings (Safety, System, Hardware, Speed, Cleanup, Apps, Touch).
* Tapping a row opens that step's card. Jumping is always allowed: every step detects its own state, so order is advice, not a lock.
  There is no "reboot first" gate on a card: a step that needs a reboot shows "reboot to finish" on its card and row for the rest of the session, and the Finish page offers Reboot now.
* Status icons refresh in the background (`DetectPool`) after every apply, so the list never shows stale state.
* Keyboard and screen reader: the list is one labelled list box; arrow keys move, Enter opens.

## Visual rules

* Spacing scale 6 / 12 / 18 / 24 px; card padding 24 px; row minimum height 56 px (touch).
* Type: title 1.6em bold, summary 1.1em, body at the system size; no text below the system size.
* Colour: libadwaita colour variables only, so light and dark both work; accent set once to a blue-teal; no hard-coded greys.
* Surfaces: one level of cards (`.card` style), soft shadow in light mode only; dividers rather than nested boxes.
* Motion: libadwaita defaults (page slide between steps, 200 ms); nothing animated while a step runs except the spinner.
* Accessibility: every control has a label; keyboard order follows reading order; contrast checked in both themes.

## How it fits the code

* One `Adw.Application` (`io.github.tabify_GalaxyTPS`), one `Adw.ApplicationWindow` with an `Adw.NavigationView` (libadwaita 1.4+),
  pages built from small classes (`WelcomePage`, `StepPage`, `FinishPage`; fix steps reuse `StepPage`) in a new module so the 1000-line main script
  stops growing.
* The core stays GTK-free: `wizard.py` state, `clean_values`, `detect_pool.DetectPool`, `textutil.esc` and `dialogs.ask_dialog` are reused as they are.
  Text from data still goes through `esc()` at the widget; the static test keeps enforcing it.
* `gui` opens the same window, through the same step selection as `wizard` (`--only`, `--skip`, hardware steps left out on other machines unless `--force`), on the first hardware step (a notice banner on that card when hardware steps were left out); a second `gui` launch hands over to the running window and carries only the start page (ignored with a toast while a step runs or a dialog is open). `menu`, `list`,
  `apply`, `revert` and the rest of the command line are unchanged, so the switch-style fix window and its pending-changes summary
  are retired, not ported. Going back to one fix later is: open the app, jump to that step, press Revert.
* The screenshot driver (`--screenshot-dir`) is rewritten for the new pages; the window smoke tests keep their rules (no warnings,
  no state written, no root step started).
* Baseline: libadwaita 1.4 (Fedora 39): `Adw.OverlaySplitView`, `Adw.Breakpoint`, `NavigationView`; `Adw.AlertDialog` (1.5) with a `MessageDialog` fallback in `dialogs.py`; the tablet has 1.10.
* Module layout: `step_model.py` (GTK-free: row states, resume point, first run), `ui_window.py` (the window; GTK imported lazily), `wizard.py` (steps, state, text wizard, `cmd_wizard_gui` entry point), `tabify-GalaxyTPS` (`cmd_gui` entry point, docs helpers).
* First run versus returning is decided from the saved progress file only, at window open (`TABPRO_WIZARD_STATE` overrides its path for tests, never as root); a returning user gets the All set page and resumes at the first step that is not done, not applicable and not skipped.
* Busy rule: while a step runs the list, Back, Skip, Preview, Apply, Revert, presets, Manual page and Known limitations are disabled; Quit and closing go through the close guard ("Close anyway" keeps the process alive until the step's result is saved).
* Revert: confirmation, default options, clears the saved entry; Run again for oneshot or option steps. Buttons follow detection only (checking, error with Check again, not applicable, applied, not applied).
* Docs: a Manual page button on every card opens the step's page (hardware fixes) or its heading in `docs/WIZARD.md`, and the menu has Known limitations.

## Out of scope

Real blur or translucency, a custom theme engine, animations beyond the defaults, an AppStream/desktop entry (separate task), and any
change to what the steps do.

## Decisions (owner)

1. Merge the two windows into one app; hardware fixes are ordinary steps, not a separate screen.
2. Light and airy; no glass or translucency effects. Follow the system light/dark setting, blue-teal accent.
3. One focused card per step.
4. Skip, Preview and Apply sit at the bottom of the card (Preview as a quiet text button).
5. *(Revised.)* A **step list sits on the right**, in its own pane beside the card, so any step can be opened at any time. The header
   still shows a counter and dots; Back and Skip move one step at a time.
6. **Returning users** (setup already done) see an "All set" summary in the main pane instead of the welcome page; the right-hand list
   is the same one, so a step (or a single fix to revert) is one tap away. The welcome page is shown on first run only.

7. The All set page replaces the welcome page whenever any wizard progress is saved. A half-finished setup resumes at the first step
   not yet done; the page still lists every step so any can be opened.

## Still open

Nothing. Next: an execution checklist (egm-lite `checklist`), then implementation.
