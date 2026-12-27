#!/usr/bin/env bash
# Measures what the window's sudo path (elevate.py) will meet, with real sudo and PAM, on a throwaway Fedora system.
# Run it as ROOT inside a disposable container or VM, never on a machine you care about: it creates a user "tabtest"
# with a known password, writes /etc/sudoers.d/99-matrix and changes nothing else.
#
#   podman run --rm -v "$PWD:/src:ro" registry.fedoraproject.org/fedora:latest bash /src/tools/sudo-matrix.sh
#
# For each sudoers setting it runs the exact calls the window makes, from a process with no terminal:
#   sudo -S -p '' -v   (the password on stdin, once)     sudo -n -v     sudo -n -l env
#   sudo -n env X=1 sh -c 'echo $X $SUDO_USER'           (what a step sees)
# and prints the exit codes and the first lines of output, with sudo in its own session, in its own process group and
# in the caller's. Paste the output into docs/design/testing.md.
set -uo pipefail

[ "$(id -u)" = 0 ] || { echo "run as root in a throwaway container or VM" >&2; exit 1; }
PW='matrix-Pass-1'
U=tabtest

if ! command -v sudo >/dev/null 2>&1 || ! command -v runuser >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
    dnf install -y sudo util-linux pam python3 >/dev/null 2>&1 || { echo "need sudo, runuser, PAM and python3 (dnf install sudo util-linux pam python3)" >&2; exit 1; }
fi
id "$U" >/dev/null 2>&1 || useradd -m "$U"
echo "$U:$PW" | chpasswd
usermod -aG wheel "$U"
echo "sudo: $(sudo --version | head -n1)"

as_user() { runuser -u "$U" -- "$@"; }
reset() { as_user sudo -K 2>/dev/null; faillock --user "$U" --reset 2>/dev/null; rm -f /etc/sudoers.d/99-matrix; }
rules() { printf '%s\n' "$@" > /etc/sudoers.d/99-matrix; chmod 0440 /etc/sudoers.d/99-matrix; visudo -c -q || echo "(sudoers rejected)"; }

# The calls of one case. A small Python program makes them the way elevate.py does (subprocess.Popen from one parent
# process, no terminal). Without a terminal sudo keys its timestamp to the parent process and possibly the session, so
# every case runs three ways: sudo in its own session, in its own process group (what elevate.py uses) and in the
# caller's.
cat > /tmp/matrix-calls.py <<'CALLS'
import subprocess, sys
pw, how, steps = sys.argv[1], sys.argv[2], sys.argv[3:]
extra = {"session": {"start_new_session": True}, "group": {"process_group": 0}, "same": {}}[how]
def call(label, args, stdin=None):
    p = subprocess.run(["sudo"] + args, input=stdin, capture_output=True, **extra)
    out = (p.stdout + p.stderr).decode(errors="replace").strip().splitlines()[:2]
    print("  %-28s exit %-3s %s" % (label, p.returncode, "|".join(out)))
for what in steps:
    if what == "check": call("check (sudo -n -v)", ["-n", "-v"])
    elif what == "prime": call("prime (sudo -S -v)", ["-S", "-p", "", "-v"], (pw + "\n").encode())
    elif what == "wrong": call("prime, wrong password", ["-S", "-p", "", "-v"], b"nope\n")
    elif what == "list": call("sudo -n -l env", ["-n", "-l", "env"])
    elif what == "step": call("step env (sudo -n env)", ["-n", "env", "X=1", "sh", "-c", "echo $X $SUDO_USER"])
CALLS
chmod 0755 /tmp/matrix-calls.py

calls() {   # calls STEPS... : the same steps three ways
    local mode
    for mode in session group same; do
        case "$mode" in
            session) echo "  -- sudo in its own session (start_new_session=True)" ;;
            group) echo "  -- sudo in its own process group (process_group=0; what elevate.py uses)" ;;
            same) echo "  -- sudo in the caller's process group and session" ;;
        esac
        reset_stamp
        as_user python3 /tmp/matrix-calls.py "$PW" "$mode" "$@"
    done
}
reset_stamp() { as_user sudo -K 2>/dev/null; }

run_case() {
    local name=$1; shift
    echo "== $name"
    reset
    [ "$#" -eq 0 ] || rules "$@"
    calls check prime check list step
}

run_case "default wheel rule"
run_case "timestamp_timeout=0" 'Defaults timestamp_timeout=0'
run_case "requiretty" 'Defaults requiretty'
run_case "use_pty" 'Defaults use_pty'
run_case "!visiblepw" 'Defaults !visiblepw'
run_case "timestamp_type=global" 'Defaults timestamp_type=global'

echo "== NOPASSWD limited to one command (no wheel)"
reset
gpasswd -d "$U" wheel >/dev/null 2>&1
rules "$U ALL=(ALL) NOPASSWD: /usr/bin/true"
calls check list prime step

echo "== user outside sudoers"
reset
calls check prime
usermod -aG wheel "$U"

echo "== pam_faillock (deny=3 is Fedora's default when faillock is enabled): wrong passwords, then the tally"
reset
as_user python3 /tmp/matrix-calls.py "$PW" session wrong wrong wrong wrong prime
echo "    faillock tally after the run:"
faillock --user "$U" 2>&1 | sed 's/^/      /'
reset
echo "(done; the throwaway user $U and its home are left in this container)"
