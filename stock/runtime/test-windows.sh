#!/bin/sh
# Uses only the ARM cross-build image from runtime/build.sh.
set -eu
cd "$(dirname "$0")"
docker run --rm --pull=never --network none --cap-drop ALL --security-opt no-new-privileges \
    -v "$PWD:/src:ro" -w /tmp scribe-x-arm:bookworm sh -ec '
    for name in windows test_windows; do
        arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o "$name" "/src/$name.c" -lX11
    done
    arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o test_display /src/test_display.c -lXtst -lXdamage -lXfixes -lX11
    ln -s /base/usr/bin/xkbcomp /usr/bin/xkbcomp
    mkdir -p /run/virtual-screen
    export LD_LIBRARY_PATH=/base/usr/lib/arm-linux-gnueabihf:/base/lib/arm-linux-gnueabihf
    /base/usr/bin/Xvfb -displayfd 1 -screen 0 1860x2480x8 -cc 0 -nolisten tcp \
        -fbdir /run/virtual-screen -noreset -extension RENDER -extension GLX \
        -xkbdir /base/usr/share/X11/xkb >display &
    wait_ready() {
        for i in $(seq 1 100); do
            [ -s "$1" ] && return 0
            sleep .05
        done
        echo "Timed out waiting for $1" >&2
        exit 1
    }
    wait_ready display
    export DISPLAY=:$(cat display)
    ./test_display
    ./windows >manager &
    wait_ready manager
    ./test_windows
'
