FROM debian:bookworm AS unpack
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential git pkg-config libarchive-dev zlib1g-dev nettle-dev
WORKDIR /src
COPY . .
RUN make -j2

FROM debian:bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
    libnettle8 libhogweed6 libarchive13 e2fsprogs squashfs-tools file binutils \
    qemu-user-static && rm -rf /var/lib/apt/lists/*
COPY --from=unpack /src/KindleTool/Release/kindletool /usr/local/bin/kindletool
WORKDIR /work
RUN apt-get update && apt-get install -y --no-install-recommends \
    lzop openssl xvfb x11-utils x11-apps xauth dbus && rm -rf /var/lib/apt/lists/*
