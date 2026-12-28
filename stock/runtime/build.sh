#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p work
docker build --tag scribe-x-arm:bookworm runtime
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    -v "$PWD/runtime:/src:ro" scribe-x-arm:bookworm sh /src/pack.sh >work/display.cpio.gz.part
gzip -t work/display.cpio.gz.part
mv work/display.cpio.gz.part work/display.cpio.gz
# The index avoids scanning 130 MB of Scribe fonts at every cold boot.
# The tools image holds only Debian utilities. All Kindle files stay read-only.
docker run --rm --network none --read-only --cap-drop ALL \
    --cap-add SYS_CHROOT --cap-add SETUID --cap-add SETGID \
    --security-opt no-new-privileges --pids-limit 96 --memory 2g \
    --tmpfs /tmp:exec,size=1500m \
    -v "$PWD/originals/rootfs.img:/stock.img:ro" \
    -v "$PWD/runtime/fonts.sh:/fonts.sh:ro" \
    scribe-stock-tools:4027930 sh /fonts.sh >work/fonts.tar.part
mv work/fonts.tar.part work/fonts.tar
