#!/bin/sh
# Run only inside the disposable offline tools container. All external inputs are read-only.
set -eu
test -r /stock.img && test -d /device
cd /tmp
mkdir guest
debugfs -R 'rdump / /tmp/guest' /stock.img 2>debugfs.log
if [ "$(wc -l <debugfs.log)" -gt 1 ]; then head -6 debugfs.log; fi
for f in etc/version.txt etc/prettyversion.txt app/KPPMainApp/js/KPPMainApp.js.hbc; do
    cmp "/device/$f" "guest/$f"
    printf 'Device match  %s\n' "$f"
done
test -x guest/app/bin/KPPMainAppV2
file guest/bin/busybox.nosuid guest/app/bin/KPPMainAppV2
# The static emulator is the only host program staged in the scratch tree.
cp /usr/bin/qemu-arm-static guest/qemu-arm-static
arm() {
    timeout -k 2s 16s chroot --userspec=65534:65534 guest /qemu-arm-static -cpu cortex-a7 "$@"
}
arm /bin/cat /etc/version.txt > version.out
cmp version.out /device/etc/version.txt
cat version.out
arm /bin/cat /etc/prettyversion.txt
arm /bin/cat /app/KPPMainApp/js/KPPMainApp.js.hbc > home.hbc
cmp home.hbc /device/app/KPPMainApp/js/KPPMainApp.js.hbc
sha256sum home.hbc
printf '\nChecking the original Home runtime dependencies\n'
if arm /lib/ld-linux-armhf.so.3 --list /app/bin/KPPMainApp > deps.txt; then
    printf 'ARM loader resolved %s entries\n' "$(wc -l <deps.txt)"
else
    echo 'Loader failed'
    exit 1
fi
printf '\nTesting Home with an isolated X11 display\n'
ulimit -c 0
# Expand the stock resources normally mounted by firmware startup.
for path in usr/share/X11/xkb usr/java/lib/fonts etc/kdb.src usr/lib/locale usr/share/keyboard; do
    test -f "guest/$path.sqsh" || continue
    unsquashfs -processors 2 -no-xattrs -no-progress -f -d "guest/$path" "guest/$path.sqsh" >/dev/null
done
# There are no system daemons in a fresh userspace copy. Provide a disposable
# runtime directory and attach a virtual X server with the captured X11 depth.
mkdir -p guest/var/tmp guest/var/run/dbus
chmod 1777 guest/var/tmp
export DISPLAY=:9
export XAUTHORITY=/tmp/xauth
touch "$XAUTHORITY"
xauth add :9 . "$(openssl rand -hex 16)"
cp "$XAUTHORITY" guest/var/tmp/xauth
chmod 644 guest/var/tmp/xauth
Xvfb :9 -nolisten tcp -auth "$XAUTHORITY" -screen 0 1860x2480x8 -cc 0 >x.log 2>&1 &
sleep 1
if ! xdpyinfo >/dev/null 2>&1; then cat x.log; exit 1; fi
# Use a private D-Bus address, with no route to any host buses or devices.
dbus-daemon --session --fork --address=unix:path=/tmp/guest/var/run/dbus/system_bus_socket
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/var/run/dbus/system_bus_socket
export DBUS_SESSION_BUS_ADDRESS="$DBUS_SYSTEM_BUS_ADDRESS"
arm /app/bin/KPPMainApp >home.log 2>&1 &
task=$!
window=no
for i in 1 2 3 4; do
    sleep 3
    xwininfo -root -tree >tree
    grep 'child' tree | head -1
    if grep -Eq '^ +[1-9][0-9]* child' tree; then window=yes; fi
    kill -0 "$task" 2>/dev/null || break
done
result=0
wait "$task" || result=$?
head -c 512 home.log
printf '\nHome status %s. A process launch does not confirm GUI readiness.\n' "$result"
if [ "$window" = no ]; then
    echo 'No Home window observed on the virtual X11 display.'
    exit 1
fi
