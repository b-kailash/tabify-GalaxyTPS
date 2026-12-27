"""Getting root for the window, with no GTK: sudo checks, the one password prime, and the failure texts.

The window asks for the password in its own dialog because the polkit dialog of the desktop cannot take input from
the on-screen keyboard. The password is handed to `sudo -S -v` once (that starts sudo's timestamp) and is never kept:
not in argv, the environment, a log line, the saved state or an exception. Every sudo call has a timeout and none runs
on the main thread (callers use a worker). Design: docs/design/ui-redesign.md, "How the window gets root".
"""
import contextlib
import os
import shutil
import signal
import subprocess
import sys
import threading
from collections import namedtuple

CHECK_TIMEOUT = 10        # seconds
PRIME_TIMEOUT = 20

OK, NEEDS_PASSWORD, NOT_ALLOWED, LOCKED = "ok", "needs_password", "not_allowed", "locked"
UNUSABLE, WRONG_PASSWORD, TIMEOUT = "unusable", "wrong_password", "timeout"

INTERNAL_ERROR = "internal error"       # the fixed text of a result made by a guard: never an exception's own text

Result = namedtuple("Result", "code text")      # code is one of the names above; text is the raw sudo output

# Own process group (so a kill reaches sudo and anything it started) but NOT a new session: measured with real sudo
# (tools/sudo-matrix.sh), a sudo in its own session never finds the timestamp that the prime wrote.
_GROUP = {"process_group": 0} if sys.version_info >= (3, 11) else {}

_lock = threading.Lock()
_child = None                                   # the running prime, so a window close can kill it


def elevator():
    """None when already root, ["sudo", "-n"] when sudo exists, else "pkexec" (the earlier behaviour)."""
    if os.geteuid() == 0:
        return None
    if shutil.which("sudo"):
        return ["sudo", "-n"]
    return "pkexec"


def _env():
    env = dict(os.environ)
    env.update(LC_ALL="C", LANGUAGE="C")
    return env


def _refused(low):
    """sudo's refusal lines carry the host name, so they are tested before any other wording."""
    return "not in the sudoers file" in low or "may not run sudo" in low or "is not allowed to" in low


def _lockout(low):
    return "account is locked" in low or "account locked" in low or "locked due to" in low     # [⚠️ UNVERIFIED] real faillock wording


def _classify(text):
    low = text.lower()
    if _refused(low):                       # before the lockout wording: a host may be called "unlocked-1"
        return NOT_ALLOWED
    if "a password is required" in low:
        return NEEDS_PASSWORD
    if _lockout(low):
        return LOCKED
    return UNUSABLE


def _sudo(args, stdin=None, timeout=CHECK_TIMEOUT, keep=False):
    """Run sudo with the C locale. Returns (returncode, output) or (None, reason) on a timeout or a start failure."""
    global _child
    try:
        proc = subprocess.Popen(["sudo"] + args, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=_env(), **_GROUP)
    except OSError as exc:
        return None, str(exc.strerror or exc)
    if keep:
        with _lock:
            _child = proc
    try:
        out, _ = proc.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(proc)
        return None, "timeout"
    except (ValueError, OSError):
        _kill(proc)
        return None, "cancelled"
    finally:
        if keep:
            with _lock:
                _child = None
    return proc.returncode, out.decode("utf-8", "replace").strip()


def _signal(proc):
    """SIGKILL for the process group when it has one of its own, else for the process."""
    try:
        if _GROUP:
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except OSError:
        pass


def _kill(proc):
    """Kill the whole process group (sudo and anything it started), then reap it and close its pipes."""
    _signal(proc)
    with contextlib.suppress(subprocess.TimeoutExpired, OSError, ValueError):
        proc.communicate(timeout=5)
    for pipe in (proc.stdin, proc.stdout):
        with contextlib.suppress(OSError):
            if pipe:
                pipe.close()
    proc.wait()


def cancel():
    """Kill and reap a running prime (the window is closing)."""
    with _lock:                             # held while signalling: narrows the pid-reuse window (the process group outlives its leader)
        proc = _child
        if proc is not None and proc.poll() is None:    # only kill: the thread that started it reaps it
            _signal(proc)


def _no_answer(text):
    """The Result for a sudo call that gave no exit code: a timeout, or the reason it could not run."""
    return Result(TIMEOUT, "sudo did not answer in time") if text == "timeout" else Result(UNUSABLE, text)


def check():
    """May the window run root steps without asking for a password now?

    `sudo -n -v` first; when that is fine, `sudo -n -l env` (the exact form the steps use) so a rule that only allows
    some commands is caught before a step starts. Output that is not recognised is `unusable` with the raw text."""
    rc, text = _sudo(["-n", "-v"])
    if rc is None:
        return _no_answer(text)
    if rc != 0:
        return Result(_classify(text), text)
    rc, text = _sudo(["-n", "-l", "env"])
    if rc is None:
        return _no_answer(text)
    if rc != 0:
        code = _classify(text)
        return Result(NOT_ALLOWED if code in (UNUSABLE, NOT_ALLOWED) else code, text)
    return Result(OK, "")


def prime(password):
    """Give sudo the password once (`sudo -S -p '' -v`). `password` is a str; it is encoded in the locale encoding.

    Returns a Result: ok, wrong_password, not_allowed, locked, unusable or timeout. A password with a NUL or a newline
    is refused before sudo is called. A prime that works while the following check() fails is the caller's to report."""
    if "\0" in password or "\n" in password or "\r" in password:
        return Result(UNUSABLE, "That password contains a character that cannot be sent to sudo.")
    try:
        data = os.fsencode(password) + b"\n"
    except UnicodeError:                    # its message would name the character: say it in fixed words
        return Result(UNUSABLE, "That password contains a character that cannot be sent to sudo.")
    rc, text = _sudo(["-S", "-p", "", "-v"], stdin=data, timeout=PRIME_TIMEOUT, keep=True)
    del data
    if rc is None:
        return _no_answer(text)
    if rc == 0:
        return Result(OK, "")
    low = text.lower()
    if _refused(low):
        return Result(NOT_ALLOWED, text)
    if _lockout(low):                       # wins over "Sorry, try again" printed in the same output
        return Result(LOCKED, text)
    if "sorry, try again" in low or "incorrect password" in low or "authentication failure" in low:
        return Result(WRONG_PASSWORD, text)
    code = _classify(text)
    return Result(code, text)


def is_expiry(rc, output):
    """True only when a step died because the sudo timestamp ran out: exit 1 and the whole output is sudo's one
    "a password is required" line. A step that prints that text after other output or side effects is an ordinary failure."""
    if rc != 1:
        return False
    lines = [ln for ln in output.strip().splitlines() if ln.strip()]
    return len(lines) == 1 and lines[0].strip().lower() in ("sudo: a password is required", "a password is required")


class OutputHead:
    """The start of a step's output, just enough for is_expiry: it stops growing once two non-blank lines are seen,
    so a multi-megabyte dnf log costs nothing. Lines are counted on the joined text, never per chunk."""

    def __init__(self):
        self.parts, self.full = [], False

    def add(self, text):
        if self.full:
            return
        self.parts.append(text)
        if len([ln for ln in "".join(self.parts).splitlines() if ln.strip()]) >= 2:
            self.full = True

    def text(self):
        return "".join(self.parts)


_AUTH_FAILURES = ("interactive authentication required", "access denied", "authentication is required", "not authorized",
                  "authorization")


def is_auth_error(text):
    """Whether `systemctl reboot --no-ask-password` failed because it may not reboot without a password."""
    low = text.lower()
    return any(s in low for s in _AUTH_FAILURES)
