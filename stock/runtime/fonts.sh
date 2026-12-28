#!/bin/sh
# Build the temporary font index with the release's own ARM fontconfig.
set -eu
cd /tmp
mkdir guest
debugfs -R 'rdump / /tmp/guest' /stock.img 2>debugfs.log
cp /usr/bin/qemu-arm-static guest/qemu-arm-static
unsquashfs -processors 3 -no-xattrs -no-progress -f -d guest/usr/java/lib/fonts guest/usr/java/lib/fonts.sqsh >/dev/null
mkdir -p guest/var/cache/fontconfig guest/var/tmp
chmod 1777 guest/var/cache/fontconfig guest/var/tmp
export HOME=/tmp LANG=C
chroot --userspec=9000:150 guest /qemu-arm-static -cpu cortex-a7 /usr/bin/fc-cache >/tmp/fclog 2>&1 || tail -c 260 /tmp/fclog >&2
cd guest/var/cache/fontconfig
ls -lh >&2
tar cf - *.cache-*
