FROM debian:bookworm AS source
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    linux-source-6.1 gcc-arm-linux-gnueabihf libc6-dev-armhf-cross \
    build-essential bison flex bc libssl-dev libelf-dev xz-utils cpio kmod
WORKDIR /src
RUN tar -xf /usr/src/linux-source-6.1.tar.xz --strip-components=1
ENV ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf-
RUN make tinyconfig && make -j4 scripts_basic

COPY configure.sh /configure.sh
RUN sh /configure.sh

FROM scratch AS config
COPY --from=source /out/kernel.config /

FROM source AS kernel
# Linux 6.1 selects Binder protocol 7 through the UAPI compiler flag.
# The historical ANDROID_BINDER_IPC_32BIT Kconfig symbol is no longer used.
COPY scribe.c drivers/video/fbdev/scribe.c
RUN printf '\nobj-y += scribe.o\n' >> drivers/video/fbdev/Makefile && \
    make -s -j8 KCFLAGS=-DBINDER_IPC_32BIT zImage && cp arch/arm/boot/zImage /out/
COPY probe.c /probe.c
RUN arm-linux-gnueabihf-gcc -static -Os -DBINDER_IPC_32BIT -o /init /probe.c && \
    printf '%s\n' 'dir /proc 0555 0 0' 'dir /dev 0755 0 0' 'nod /dev/console 0600 0 0 c 5 1' \
        'file /init /init 0755 0 0' >/probe.list && \
    usr/gen_init_cpio /probe.list >/probe.cpio && gzip -c /probe.cpio > /out/probe.cpio.gz

FROM scratch AS output
COPY --from=kernel /out/ /
