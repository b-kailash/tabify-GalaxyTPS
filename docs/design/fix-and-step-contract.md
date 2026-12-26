# Fix and step contract

A **fix** (`fixes/<id>/`) and a **step** (`steps/<id>/`) are the same kind of thing and follow the same contract. The only
differences: a fix's config file is `fix.conf` and has no options; a step's is `step.conf` and may declare options and a phase.

## Files

| File | Required | Purpose |
|---|---|---|
| `fix.conf` / `step.conf` | yes | metadata (below) |
| `detect.sh` | yes | report whether the change is in place |
| `apply.sh` | yes | make the change |
| `revert.sh` | yes | undo it |
| anything else | no | payload: source, config, icons, helper scripts |

Scripts must be executable (`git update-index --chmod=+x`); a test enforces this. Data files must **not** be executable.

## Configuration keys

Lines of `key=value`; `#` starts a comment; the value is everything after the first `=`.

| Key | Meaning | Default |
|---|---|---|
| `title` | name shown everywhere | the id |
| `summary` | one sentence for lists and subtitles | empty |
| `description` | the longer "what this does" text | empty |
| `root` | `yes` if apply/revert need root | `yes` |
| `reboot` | `yes` if a reboot is needed afterwards | `no` |
| `category` | fixes only: grouping label | `general` |
| `phase` | steps only: `safety system hardware speed cleanup apps touch` | `apps` |
| `order` | steps only: position inside the phase | `500` |
| `recommended` | steps only: suggested by the Recommended preset | `no` |
| `minimal` | steps only: suggested by the Minimal preset | `no` |
| `oneshot` | steps only: has no lasting state, so it never shows as applied (for example a system update) | `no` |
| `atomic` | steps only: `no` if it cannot work on image-based Fedora | `yes` |
| `option.NAME` | steps only: see below | none |

### Options

```
option.NAME=Label|choice|default|value:Label,value:Label,...
option.NAME=Label|multi|default1,default2|value:Label,value:Label,...
```

* `choice` is one value from the list; `multi` is any subset, stored as a comma-separated string.
* `default` must be one of the values (every default value, for `multi`). A test enforces this.
* Labels must not contain commas or `|`; values must not contain `:` or `,`.

## `detect.sh`

Runs unprivileged, quickly, with no side effects.

* exit `0`: applied
* exit `1`: not applied
* exit `2`: not applicable on this machine (wrong hardware, missing package manager, image-based system, no GNOME ...)

It must not prompt, download, or write.

## `apply.sh` and `revert.sh`

* **Idempotent.** Applying twice, or reverting something that is not applied, must be harmless. The `apply` and `revert` commands already skip a
  fix that detect says is in the wanted state (unless `--force`); the wizard lets you re-apply a step deliberately. Scripts must not rely on the skip.
* **Restorable.** Before changing something that existed, save the old value or file, once (never overwrite a saved original with a
  later, already-modified copy).
* **Narrow.** Touch only what the description says. Never delete files the project did not create.
* **Loud about failure.** `set -euo pipefail` is on (via `common.sh`); use `die` for a clear message. A non-zero exit marks the step as
  failed but does not stop later steps.
* **Preview-aware** (steps): do not change anything when `TABPRO_DRY_RUN=1`; print `[preview] ...` lines instead. The `run`, `gs_set`
  and similar helpers do this automatically.
* **Quiet by default, informative on stderr.** Lines are shown to the user as they arrive; keep them short and plain.

## Environment passed to every script

| Variable | Meaning |
|---|---|
| `TABPRO_FIX_DIR` | the fix or step directory (payload files live here) |
| `TABPRO_LIB` | the `lib/` directory |
| `TABPRO_USER`, `TABPRO_UID`, `TABPRO_HOME` | the desktop user, even when the script runs as root |
| `TABPRO_OPT_<NAME>` | the chosen value of option `NAME` (upper case, `-` becomes `_`) |
| `TABPRO_DRY_RUN` | `1` in preview mode, else `0` |

## Helpers in `lib/common.sh`

Source it with `. "$TABPRO_LIB/common.sh"`. It enables `set -euo pipefail`.

* **Output and control:** `log`, `warn`, `die`, `need_root`, `have CMD`.
* **Distribution:** `is_fedora`, `is_atomic`, `FEDORA_VERSION`, `PM` (`dnf5` or `dnf`), `PM_SKIP` (the right "skip unavailable" flag),
  `pm_ready`, `pm_require`, `pkg_installed`, `pkg_install`, `pkg_remove`, `pkg_mark_user`.
* **Options and preview:** `opt NAME DEFAULT`, `has_item "a,b" a`, `run CMD...` (executes or prints), `DRY`.
* **Desktop session:** `as_user CMD...`, `gs_has SCHEMA KEY`, `gs_get`, `gs_set`, `gnome_shell_major`, `user_state_dir`, `SYS_STATE`.
* **Safe removal:** `plan_remove PKG...` prints the packages dnf would remove and returns non-zero if the plan touches a protected
  package or is empty. `PROTECTED_RE` lists the protected names and package families (see
  [safety-and-security.md](safety-and-security.md)).
* **Hardware:** `is_tabpro_s`.

### Preview safety (rule)

In preview (`DRY=1`) a step may read the system, but must not change it. That includes installing a helper package or creating a
state directory. The helpers enforce this so a script cannot forget:

* `pkg_install`, `pkg_remove` and `pkg_mark_user` print `[preview] ...` and return without calling the package manager.
* Any other mutating command goes through `run`.
* Directories under `SYS_STATE` are created with `ensure_state`, which does nothing in preview.
* `tests/test_wizard.py` fails if a step script calls `"$PM" install` or `"$PM" remove` directly outside `run`.

### Undo rule: only remove what the wizard installed

A revert must not remove software that was on the machine before the step ran. A step that installs a package records a marker
under `SYS_STATE` only when the package was **not** installed beforehand (`vlc.installed`, `chrome.installed`, `repos.installed`,
`games.installed`, `firefox.removed`). Revert acts on the marker, not on the package's presence. Machines that ran an older version of
the wizard have no marker for `vlc`, Chrome or the repositories, so a revert there leaves those packages alone; the user can remove them
by hand. This was chosen over guessing, because wrongly removing a user's own software is worse than leaving a package behind.

## Writing a new step: checklist

1. Create `steps/<id>/` with the four files; set `phase` and `order`.
2. Write `detect.sh` so it can be answered without root. Record a marker in `apply.sh` if there is nothing else to look at.
3. Make `apply.sh` honour preview and save originals; make `revert.sh` the exact inverse.
4. Mark `atomic=no` if it installs packages, builds modules, edits boot arguments or writes under `/usr` or `/lib`.
5. Add an entry to the undo table in `tools/gen-wizard-doc.py`, regenerate `docs/WIZARD.md` with `python3 tools/gen-wizard-doc.py`, and run
   `python3 -m unittest discover -s tests` (a test fails when `WIZARD.md` is out of date).
6. Test it in a Fedora container (preview and real) and, for user-level steps, on a real session.

## Option values are untrusted input

Option values reach root scripts as `TABPRO_OPT_*`, and they can come from `wizard.json` in the user's home, which any process of that
user can edit. `wizard.clean_values(step, raw)` is the single place that checks them, for the text wizard, the window and the state
load alike:

* a value that is not one of the option's declared choices is replaced by the default;
* a wrong type (null, a number, a string where a list is expected) is replaced by the default;
* for a `multi` option unknown items are dropped; if only unknown items were saved the default is used, and a saved empty value means "nothing selected" and is kept;
* a value for an option the step no longer declares is ignored;
* each correction is reported once per load on stderr. The file is not rewritten on load: a corrected value reaches the file only for
  a step that is applied, at the next save, so the same warnings repeat on each load until then.

## Scripts are stored executable

The scripts are run with `bash script`, so the execute bit is not needed to run them, but a clone should have them executable. The
repository may live on a filesystem that ignores modes (CIFS, `core.fileMode=false`), so the mode is set in the git index with
`git update-index --chmod=+x`. `tests/test_round2.py` reads only `git ls-files -s` (never the working-tree bit) and fails when a script
is stored as 100644; it skips with a message when there is no git checkout. `[⚠️ UNVERIFIED]` That a fresh clone on the
tablet's filesystem shows 100755 is confirmed only after the first push (VER4).
