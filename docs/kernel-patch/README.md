# Kernel patch: ACPI ID for the TabPro S accelerometer

`0001-iio-accel-st_accel_i2c-Add-ACPI-ID-for-Samsung-SMO8A.patch` adds one line to
`drivers/iio/accel/st_accel_i2c.c` so the kernel's existing ST accelerometer driver binds the
Samsung `SMO8A80` ACPI device (an ST **LIS2HH12**, I2C address `0x1d`). Once it is merged, the
`accel-rotation` DKMS module in this repo is no longer needed (the mounting-matrix `hwdb` rule stays).

It applies cleanly to current Linux `master` (checked with `git apply --check`).

## Before you send it

1. **Put your own name and address in the sign-off.** The patch contains the placeholder
   `Signed-off-by: Your Name <you@example.com>`. A sign-off is your certification of the
   [Developer Certificate of Origin](https://developercertificate.org/); only you can make it.
   Edit the commit (`git commit --amend -s`) so the author and sign-off are really you.
2. **Check the kernel's current rules on AI-assisted patches** (`Documentation/process/` in the
   tree). The patch carries an `Assisted-by:` trailer because an AI tool helped draft it; keep, change
   or remove that line to match the policy, and make sure you understand and can defend every line.
3. **Re-test.** The commit message says it was tested with an out-of-tree build of the driver carrying
   this change. Please confirm that on your own device before sending.

## Sending it

```sh
git clone https://git.kernel.org/pub/scm/linux/kernel/git/jic23/iio.git   # the IIO tree; use its "testing" branch
cd iio && git checkout testing
git am /path/to/0001-iio-accel-st_accel_i2c-Add-ACPI-ID-for-Samsung-SMO8A.patch
git commit --amend -s                       # fix author and sign-off
./scripts/checkpatch.pl --strict -g HEAD    # should be clean
./scripts/get_maintainer.pl -1              # who to send it to
git send-email --to=<maintainer from the line above> --cc=linux-iio@vger.kernel.org HEAD~1
```

From the `MAINTAINERS` file (checked 25 Dec 2026), the IIO subsystem is maintained by Jonathan Cameron,
with David Lechner, Nuno Sá and Andy Shevchenko as reviewers, on the `linux-iio@vger.kernel.org` list.
Use `get_maintainer.pl` for the authoritative, current list. Mailing-list etiquette: plain-text email,
no HTML, reply inline to review comments, and be patient.
