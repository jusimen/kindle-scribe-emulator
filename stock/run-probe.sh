#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec docker run --rm --network none --read-only --cap-drop ALL \
    --cap-add SYS_CHROOT --cap-add SETUID --cap-add SETGID \
    --security-opt no-new-privileges --pids-limit 96 --memory 2g \
    --tmpfs /tmp:exec,size=1550m \
    -v "$PWD/originals/rootfs.img:/stock.img:ro" \
    -v "$PWD/originals/device:/device:ro" \
    -v "$PWD/probe.sh:/probe.sh:ro" \
    scribe-stock-tools:4027930 sh /probe.sh
