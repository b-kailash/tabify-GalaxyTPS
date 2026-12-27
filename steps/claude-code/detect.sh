#!/usr/bin/env bash
set -u
case "$(uname -m)" in x86_64|aarch64) ;; *) exit 2 ;; esac     # the installer's own list
[ -x "${TABPRO_HOME:-${HOME:-/nonexistent}}/.local/bin/claude" ] && exit 0
exit 1
