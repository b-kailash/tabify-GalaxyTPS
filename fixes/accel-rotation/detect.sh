#!/usr/bin/env bash
set -u
[ -d /sys/bus/acpi/devices/SMO8A80:00 ] || exit 2
modinfo -n st_accel_i2c_smo8a80 >/dev/null 2>&1 && [ -f /etc/udev/hwdb.d/61-sensor-tabpro.hwdb ] && exit 0
exit 1
