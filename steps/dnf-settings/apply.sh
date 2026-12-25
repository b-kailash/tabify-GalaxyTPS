#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
conf=/etc/dnf/dnf.conf; [ -f "$conf" ] || die "$conf not found"
ip=$(opt ip_resolve 4); keep=$(opt installonly 2)
lines=""
[ "$ip" != leave ] && lines="${lines}ip_resolve=$ip"$'\n'
[ "$keep" != leave ] && lines="${lines}installonly_limit=$keep"$'\n'
[ -n "$lines" ] || { log "nothing selected; no change"; exit 0; }
log "will add to $conf:"; printf '%s' "$lines" | sed 's/^/      /'
[ "$DRY" = 1 ] && exit 0
mkdir -p "$SYS_STATE"; [ -e "$SYS_STATE/dnf.conf.orig" ] || cp -a "$conf" "$SYS_STATE/dnf.conf.orig"
sed -i '/^# tabify-GalaxyTPS begin/,/^# tabify-GalaxyTPS end/d' "$conf"
sed -i 's/^#tabpro-disabled# //' "$conf"          # undo an earlier run before redoing it
# a later line wins in dnf.conf, so park any existing line for a key we are about to set
[ "$ip" != leave ]   && sed -i -E 's/^(ip_resolve)[[:space:]]*=/#tabpro-disabled# \1=/' "$conf"
[ "$keep" != leave ] && sed -i -E 's/^(installonly_limit)[[:space:]]*=/#tabpro-disabled# \1=/' "$conf"
grep -q '^\[main\]' "$conf" || printf '[main]\n' >> "$conf"
tmp=$(mktemp); blk=$(mktemp)
{ echo '# tabify-GalaxyTPS begin (managed by tabify-GalaxyTPS; remove with the wizard Revert)'; printf '%s' "$lines"; echo '# tabify-GalaxyTPS end'; } > "$blk"
awk -v blk="$blk" '{print} /^\[main\]/ && !done {while ((getline l < blk) > 0) print l; done=1}' "$conf" > "$tmp"
cat "$tmp" > "$conf"; rm -f "$tmp" "$blk"
log "done (the original is saved as $SYS_STATE/dnf.conf.orig)"
