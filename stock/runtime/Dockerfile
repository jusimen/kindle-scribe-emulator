FROM debian:bookworm AS runtime
RUN dpkg --add-architecture armhf && apt-get update && \
    apt-get install -y --no-install-recommends gcc-arm-linux-gnueabihf libc6-dev-armhf-cross \
    libxtst-dev:armhf libx11-dev:armhf cpio && mkdir -p /pkg/partial && \
    apt-get --download-only -o Dir::State::status=/dev/null -o Dir::Cache::archives=/pkg \
      -o APT::Architecture=armhf -y --no-install-recommends install \
      busybox-static:armhf xvfb:armhf xauth:armhf x11-utils:armhf strace:armhf && \
    mkdir /base && for i in /pkg/*.deb; do dpkg-deb -x "$i" /base; done && \
    rm -rf /base/usr/share/doc /base/usr/share/man /base/usr/share/locale /base/usr/share/lintian /pkg /var/lib/apt/lists/*
WORKDIR /base
RUN apt-get update && apt-get install -y --no-install-recommends libxdamage-dev:armhf && \
    cp -a /usr/lib/arm-linux-gnueabihf/libXdamage.so.1* /base/usr/lib/arm-linux-gnueabihf/ && \
    rm -rf /var/lib/apt/lists/*

# Run the ARM clients explicitly, even on hosts without ARM binfmt handlers.
FROM runtime AS x11-tests
RUN apt-get update && apt-get install -y --no-install-recommends qemu-user xvfb && \
    rm -rf /var/lib/apt/lists/*

FROM runtime
