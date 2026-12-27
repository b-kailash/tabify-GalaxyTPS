"""What the window shows about the steps, with no GTK (so it is tested without a display).

Inputs
  steps       the steps in order (objects with .id, .title, .phase)
  saved_done  ids saved as done in the wizard's progress file (the only thing that file records)
  detected    {step id: "applied" | "not applied" | "n/a" | "error"}; an id is missing until its detection has finished
  results     this session's own results {step id: "done" | "skipped" | "failed" | "reverted"}
  reboot      ids of steps that changed something needing a reboot, this session

Rules
  * First run is decided from saved state alone, at window open: detection is asynchronous and cannot decide it.
  * Detection wins for done and not applied. Session markers (skipped, failed) show only while detection says the
    step is not applied. "Needs reboot" stays until the session ends.
  * The resume point is the first step that is not done, not applicable and not skipped. A reverted or failed step
    is not done, so resume stops on it. "reverted" (this session) shows as not applied.
"""
import os
import subprocess
import time
from dataclasses import dataclass

CHECKING, DONE, NOT_APPLIED, NOT_APPLICABLE = "checking", "done", "not applied", "not applicable"
COULD_NOT_CHECK, SKIPPED, FAILED, NEEDS_REBOOT = "could not check", "skipped", "failed", "needs reboot"

ICONS = {
    CHECKING: "content-loading-symbolic",
    DONE: "object-select-symbolic",
    NOT_APPLIED: "radio-symbolic",
    NOT_APPLICABLE: "action-unavailable-symbolic",
    COULD_NOT_CHECK: "dialog-warning-symbolic",
    SKIPPED: "media-skip-forward-symbolic",
    FAILED: "dialog-error-symbolic",
    NEEDS_REBOOT: "system-reboot-symbolic",
}
LABELS = {
    CHECKING: "Checking",
    DONE: "Done",
    NOT_APPLIED: "Not applied",
    NOT_APPLICABLE: "Not applicable",
    COULD_NOT_CHECK: "Could not check",
    SKIPPED: "Skipped",
    FAILED: "Failed",
    NEEDS_REBOOT: "Reboot to finish",
}


@dataclass(frozen=True)
class Row:
    step_id: str
    title: str
    phase: str
    key: str
    label: str
    icon: str


def saved_done_ids(state):
    """Ids the progress file records as done. Anything malformed is ignored."""
    steps = state.get("steps") if isinstance(state, dict) else None
    if not isinstance(steps, dict):
        return set()
    return {sid for sid, entry in steps.items() if isinstance(entry, dict) and entry.get("result") == "done"}


def is_first_run(state):
    return not saved_done_ids(state)


def step_key(step_id, detected, results, reboot):
    seen = detected.get(step_id)
    if step_id in reboot and seen in (None, "applied", "not applied"):
        return NEEDS_REBOOT
    if seen is None:
        return CHECKING
    if seen == "applied":
        return DONE
    if seen == "n/a":
        return NOT_APPLICABLE
    if seen == "error":
        return COULD_NOT_CHECK
    result = results.get(step_id)
    if result == "failed":
        return FAILED
    if result == "skipped":
        return SKIPPED
    return NOT_APPLIED


def rows(steps, detected, results, reboot):
    out = []
    for s in steps:
        key = step_key(s.id, detected, results, reboot)
        out.append(Row(s.id, s.title, s.phase, key, LABELS[key], ICONS[key]))
    return out


def resume_index(steps, detected, results, saved_done=(), reboot=()):
    """Index of the first step still to do, or None when nothing is left.

    Before a step's detection has finished, the saved progress stands in for it. A step waiting for a reboot is
    passed over (detection still reads "not applied" until the machine restarts)."""
    for i, s in enumerate(steps):
        if s.id in reboot:
            continue
        seen = detected.get(s.id)
        if seen is None:
            if s.id in saved_done or results.get(s.id) in ("done", "skipped"):
                continue
            return i
        if seen in ("applied", "n/a"):
            continue
        if results.get(s.id) == "skipped":
            continue
        return i
    return None


def shown_count(steps, detected):
    """The M in "Step N of M": steps not known to be not applicable."""
    return sum(1 for s in steps if detected.get(s.id) != "n/a")


def position(steps, detected, step_id):
    """The N in "Step N of M": the step's place among the steps not known to be not applicable.

    None for a step that is itself not applicable (it has no number), so 1 <= N <= M always holds."""
    n = 0
    for s in steps:
        if detected.get(s.id) == "n/a":
            if s.id == step_id:
                return None
            continue
        n += 1
        if s.id == step_id:
            return n
    return None


# ---- reboot bookkeeping (no GTK, so it is tested without a display) --------------------------------------
BOOT_ID_PATH = "/proc/sys/kernel/random/boot_id"
UPTIME_PATH = "/proc/uptime"


def read_boot_id(path=None):
    """This boot's id, or None when it cannot be read (then no reboot marker is kept)."""
    try:
        with open(path or BOOT_ID_PATH, encoding="ascii") as fh:
            text = fh.read().strip()
    except (OSError, ValueError):
        return None
    return text or None


def pending_from_state(state, step_ids, boot_id):
    """The step ids whose reboot is still pending, from state["reboot_pending"] {step id: boot id}.

    Entries of an earlier boot, unknown step ids, non-string values and a non-dict marker are dropped; an unreadable
    boot id drops everything. The state is cleaned in place so the next save no longer carries them."""
    raw = state.get("reboot_pending") if isinstance(state, dict) else None
    keep = {}
    if boot_id and isinstance(raw, dict):
        keep = {k: v for k, v in raw.items() if isinstance(k, str) and k in step_ids and isinstance(v, str) and v == boot_id}
    if isinstance(state, dict):
        if keep:
            state["reboot_pending"] = keep
        else:
            state.pop("reboot_pending", None)
    return set(keep)


def kernel_install_times(runner=None):
    """Install times (epoch seconds) of every installed kernel-core package, or None when rpm cannot say.

    `runner(cmd)` returns (returncode, stdout) and is replaced in tests; the default runs rpm in the C locale with a
    10 s timeout. No version sort and no comparison with the running kernel: Fedora keeps several kernels."""
    cmd = ["rpm", "-q", "kernel-core", "--qf", "%{INSTALLTIME}\\n"]
    try:
        if runner:
            rc, out = runner(cmd)
        else:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=10, env=dict(os.environ, LC_ALL="C"), check=False)
            rc, out = done.returncode, done.stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    lines = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    if rc != 0 or not lines or not all(ln.isdigit() for ln in lines):
        return None
    return [int(ln) for ln in lines]


def boot_time(path=None, now=None):
    """When this boot started (epoch seconds): now minus the first field of /proc/uptime, or None."""
    try:
        with open(path or UPTIME_PATH, encoding="ascii") as fh:
            up = float(fh.read().split()[0])
    except (OSError, ValueError, IndexError):
        return None
    return (time.time() if now is None else now) - up


def kernel_after_boot(times, boot):
    """True when a kernel was installed after this boot started, False when none was, None when unknown."""
    if not times or boot is None:
        return None
    return any(t > boot for t in times)
