#!/usr/bin/env bash
# 0 = applied, 1 = not applied, 2 = not applicable
set -u
ok=1
for d in /sys/bus/pci/devices/*; do
    [ "$(cat $d/device 2>/dev/null)" = 0x9d70 ] && [ "$(cat $d/subsystem_vendor 2>/dev/null)" = 0x144d ] &&
    [ "$(cat $d/subsystem_device 2>/dev/null)" = 0xc135 ] && ok=0
done
[ $ok -eq 0 ] || exit 2
[ -x /usr/local/libexec/tabpro-audio-amp-init ] && systemctl is-enabled --quiet tabpro-audio-amp.service 2>/dev/null && exit 0
exit 1
