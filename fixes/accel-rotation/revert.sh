#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
N=st-accel-i2c-smo8a80; V=1.0
rmmod st_accel_i2c_smo8a80 2>/dev/null || true
dkms remove -m "$N" -v "$V" --all 2>/dev/null || true
rm -rf "/usr/src/$N-$V" /etc/udev/hwdb.d/61-sensor-tabpro.hwdb
systemd-hwdb update
udevadm trigger --action=change --subsystem-match=iio || true
systemctl restart iio-sensor-proxy 2>/dev/null || true
log "removed. (dkms and iio-sensor-proxy packages were left installed)"
