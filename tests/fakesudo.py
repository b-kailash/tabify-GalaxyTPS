"""A fake `sudo` and `systemctl` for the tests (shell scripts in a temp folder, put first on PATH).

The fake sudo models only what the window relies on: `-n -v`, `-n -l env`, `-S -p '' -v` (one password line on stdin),
a timestamp keyed to the parent process id, a wrong-password tally with a lockout, and running a command after `-n`.
It fails loudly (exit 99 and a `leak` file) if the password shows up in its argv or its environment.
It does NOT model: real sudoers parsing, requiretty / use_pty / visiblepw, a real PAM stack, sudo-rs wording.
The real thing is checked by tools/sudo-matrix.sh.
"""
import os
import stat
import tempfile

SUDO = r'''#!/bin/bash
D="${FAKE_DIR:?}"
pw=$(cat "$D/password" 2>/dev/null)
mode=$(cat "$D/mode" 2>/dev/null || echo normal)
deny=$(cat "$D/deny" 2>/dev/null || echo 3)
echo "$*" >> "$D/calls"
if [ -n "$pw" ]; then
    for a in "$@"; do case "$a" in *"$pw"*) echo leak-argv >> "$D/leak"; exit 99;; esac; done
    if env | grep -v '^FAKE_DIR=' | grep -qF -- "$pw"; then echo leak-env >> "$D/leak"; exit 99; fi
fi
tally=$(cat "$D/tally" 2>/dev/null || echo 0)
stamp_ok() { [ -f "$D/stamp" ] && [ "$(cat "$D/stamp")" = "$PPID" ]; }
case "$mode" in
    notallowed) echo "alice is not in the sudoers file." >&2; exit 1;;
    weird) echo "frobnicated the widget" >&2; exit 1;;
    hang) sleep 60; exit 1;;
esac
if [ "$1" = "-n" ] && [ "$2" = "-v" ]; then
    if stamp_ok; then [ "$mode" = expire ] && rm -f "$D/stamp"; exit 0; fi
    echo "sudo: a password is required" >&2; exit 1
fi
if [ "$1" = "-n" ] && [ "$2" = "-l" ]; then
    if [ "$mode" = restricted ]; then echo "Sorry, user alice is not allowed to execute '/usr/bin/env' as root on host." >&2; exit 1; fi
    stamp_ok && exit 0
    echo "sudo: a password is required" >&2; exit 1
fi
if [ "$1" = "-S" ]; then
    if [ "$mode" = primehang ]; then sleep 60; exit 1; fi
    if [ "$mode" = primehostrefuse ]; then echo "Sorry, user alice may not run sudo on unlocked-1." >&2; exit 1; fi
    IFS= read -r line
    if [ "$tally" -ge "$deny" ]; then echo "sudo: The account is locked due to $tally failed logins." >&2; exit 1; fi
    if [ "$line" = "$pw" ]; then
        echo 0 > "$D/tally"
        [ "$mode" = notimestamp ] || echo "$PPID" > "$D/stamp"
        exit 0
    fi
    tally=$((tally+1)); echo "$tally" > "$D/tally"
    echo "Sorry, try again." >&2
    if [ "$tally" -ge "$deny" ]; then echo "sudo: The account is locked due to $tally failed logins." >&2; fi
    exit 1
fi
if [ "$1" = "-n" ]; then
    shift
    if stamp_ok; then [ "$mode" = expire ] && rm -f "$D/stamp"; exec "$@"; fi
    echo "sudo: a password is required" >&2; exit 1
fi
echo "fake sudo: unsupported call: $*" >&2; exit 2
'''

SYSTEMCTL = r'''#!/bin/bash
D="${FAKE_DIR:?}"
echo "$*" >> "$D/systemctl_calls"
case "$(cat "$D/systemctl_mode" 2>/dev/null || echo ok)" in
    ok) exit 0;;
    auth) case "$*" in *--no-ask-password*) echo "Failed to reboot system via logind: Interactive authentication required." >&2; exit 1;; esac; exit 0;;
    other) echo "Failed to connect to bus: No such file or directory" >&2; exit 1;;
esac
'''


class Fakes:
    """Create the fakes in a temp folder; `env()` returns the environment to run with them."""

    def __init__(self, password="s3cret-p\u00e4ss"):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.bin = os.path.join(self.dir, "bin")
        os.mkdir(self.bin)
        for name, body in (("sudo", SUDO), ("systemctl", SYSTEMCTL)):
            path = os.path.join(self.bin, name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.set("password", password)

    def set(self, name, value):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as fh:
            fh.write(str(value))

    def read(self, name, default=""):
        try:
            with open(os.path.join(self.dir, name), encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            return default

    def env(self):
        return {"PATH": self.bin + os.pathsep + os.environ.get("PATH", ""), "FAKE_DIR": self.dir}

    def close(self):
        self.tmp.cleanup()
