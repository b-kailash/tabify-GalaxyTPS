#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
N=st-accel-i2c-smo8a80; V=1.0; SRC=/usr/src/$N-$V
[ -d /sys/bus/acpi/devices/SMO8A80:00 ] || die "SMO8A80 accelerometer not present on this machine"
have dkms || pkg_install dkms
[ -e "/lib/modules/$(uname -r)/build" ] || pkg_install "kernel-devel-$(uname -r)"
have gcc || pkg_install gcc make
rpm -q iio-sensor-proxy >/dev/null 2>&1 || pkg_install iio-sensor-proxy

log "building and installing the DKMS module"
rmmod st_accel_i2c_smo8a80 2>/dev/null || true
dkms remove -m "$N" -v "$V" --all >/dev/null 2>&1 || true
rm -rf "$SRC"; mkdir -p "$SRC"
cp "$TABPRO_FIX_DIR"/module/{st_accel_i2c_smo8a80.c,st_accel.h,Makefile,dkms.conf} "$SRC"/
dkms add -m "$N" -v "$V"
dkms build -m "$N" -v "$V"
dkms install -m "$N" -v "$V"

log "installing the mounting-orientation rule"
if grep -qs SMO8A80 /etc/udev/hwdb.d/61-sensor-local.hwdb 2>/dev/null; then
    rm -f /etc/udev/hwdb.d/61-sensor-local.hwdb     # earlier hand-made copy of this rule
fi
install -Dm0644 "$TABPRO_FIX_DIR/61-sensor-tabpro.hwdb" /etc/udev/hwdb.d/61-sensor-tabpro.hwdb
systemd-hwdb update

log "loading the driver"
modprobe st_accel_i2c_smo8a80
udevadm trigger --action=change --subsystem-match=iio
udevadm settle
systemctl restart iio-sensor-proxy
log "done: rotate the tablet to test. (Secure Boot must be off or the module signed.)"
