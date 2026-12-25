#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
f=/etc/dnf/dnf.conf
grep -qE '^ip_resolve=4[[:space:]]*$' "$f" && { log "already set"; exit 0; }
if grep -q '^\[main\]' "$f"; then
    sed -i '/^\[main\]/a ip_resolve=4' "$f"
else
    printf '[main]\nip_resolve=4\n' >> "$f"
fi
log "set ip_resolve=4 in $f"
