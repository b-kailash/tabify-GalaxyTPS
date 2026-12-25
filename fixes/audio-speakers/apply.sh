#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
is_tabpro_s || die "not a Galaxy TabPro S; refusing to write amplifier registers"
have cc || pkg_install gcc
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp "$TABPRO_FIX_DIR"/upstream/* "$work"/
# the only change from upstream: also accept the "LTE" product name
cp "$TABPRO_FIX_DIR"/patched/tabpro-audio-amp-init "$work"/
log "validating hardware and installing the amplifier service"
"$work"/install.sh
log "done: speakers should now work (service re-applies at every boot)"
