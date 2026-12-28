#!/bin/sh
# Test the ARM window manager against a local, isolated X server.
set -eu
cd "$(dirname "$0")"
docker build --target x11-tests -t scribe-x-tests:bookworm .
docker run --rm --pull=never --network none --cap-drop ALL --security-opt no-new-privileges \
    -v "$PWD:/src:ro" -w /tmp scribe-x-tests:bookworm sh -ec '
    for name in windows test_windows; do
        arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o "$name" "/src/$name.c" -lX11
    done
    arm-linux-gnueabihf-gcc -O2 -Wall -Wextra -Werror -o test_display /src/test_display.c -lXtst -lXdamage -lXfixes -lX11
    mkdir -p /run/virtual-screen
    Xvfb -displayfd 1 -screen 0 1860x2480x8 -cc 0 -nolisten tcp \
        -fbdir /run/virtual-screen -noreset -extension RENDER -extension GLX >display &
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
    qemu-arm -L /base ./test_display
    qemu-arm -L /base ./windows >manager &
    wait_ready manager
    qemu-arm -L /base ./test_windows
'
