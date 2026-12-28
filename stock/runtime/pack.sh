#!/bin/sh
# Runs in the armhf cross-build image. The only input is the display bridge.
set -eu
cd /base
arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o display /src/display.c -lXtst -lXdamage -lXfixes -lX11
arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o windows /src/windows.c -lX11
arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o pen /src/pen.c
# Xvfb uses software rendering with GLX disabled, so Mesa's DRI plugins
# and LLVM aren't needed in the initramfs.
mkdir -p proc dev sys tmp run kindle var/log var/run var/lib/xkb root
chmod 1777 tmp
ln -sf busybox bin/sh
find . -name dri -prune -o -name 'libLLVM*' -prune -o -name 'libicu*' -prune -o -name 'libz3*' -prune -o -print0 | cpio --null -o -H newc | gzip -1
