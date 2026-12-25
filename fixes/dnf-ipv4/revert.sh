#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
sed -i '/^ip_resolve=4[[:space:]]*$/d' /etc/dnf/dnf.conf
log "removed ip_resolve=4 from /etc/dnf/dnf.conf"
