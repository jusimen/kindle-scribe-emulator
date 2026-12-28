# Command reference

[Quick start](../README.md#quick-start) · [Learn](../README.md#learn) · [Guides](../README.md#guides)

Run these [Makefile](../Makefile) targets from the repository root on Linux, [Windows with WSL 2](../README.md#windows-setup) or macOS. Start with [the local inputs](../stock/README.md#required-local-inputs) for any target that boots or verifies Kindle software.

## Launch

### run

`make run` starts [Stock Home](../README.md#start-stock-home) with the [offline profile](../README.md#offline-profile). This is also the default for `make`. The terminal prints the viewer URL. A second launch reports the existing viewer if it matches the requested mode.

### stock-home

`make stock-home` runs the same [offline profile](../README.md#offline-profile) as [`make run`](#run). The [desktop launchers](../README.md#set-up-your-computer) also open the browser. If another app occupies the port, the launcher exits without opening that app.

### stock-library

`make stock-library` starts the [separate Library disk](../README.md#two-user-disks). Stop the running guest before switching modes. Both modes use the same local viewer port.

## Test

### test

`make test` runs the Python unit tests for the [guest](../README.md#stock-applications), viewer and storage. No Kindle files or running guest are required.

### stock-viewer-test

`make stock-viewer-test` runs the [browser viewer](../README.md#browser-viewer) input and refresh tests with Node.js. The tests use a virtual clock and need no guest.

### stock-windows-test

`make stock-windows-test` checks [display updates and input](../README.md#browser-viewer) in the guest window manager on all three platforms. Docker builds the test image, then runs the ARM clients under QEMU on an isolated X11 display. See [interaction checks](../stock/README.md#interaction-checks).

### stock-check

`make stock-check` waits for the running [guest](../README.md#stock-applications) to report its services and return a nonempty frame. It exits with an error on boot failure or timeout. See [what the check covers](../stock/README.md#interaction-checks).

### stock-timings

`make stock-timings` runs the live check and compares full and conditional [viewer](../README.md#browser-viewer) requests. Keep the screen still. See [how to interpret the results](../stock/README.md#interaction-checks).

## Build and export

### stock-verify

`make stock-verify` checks the [stock files](../README.md#stock-applications), device inventory and package signatures against the pinned baseline. Missing or changed inputs stop verification. See the [verification caveat](../stock/README.md#run-the-checks).

### stock-build

`make stock-build` runs [verification](#stock-verify) and builds the [compatibility kernel](../README.md#stock-applications), boot archive and font index. See [build requirements](../stock/README.md#rebuild-if-needed).

### package

`make package` writes the latest Git commit to `build/scribe-emulator.zip`. Run it in a Git checkout. Uncommitted edits stay out of the archive. The [archive rules](../.gitattributes) exclude the private images, generated builds and [user disks](../README.md#two-user-disks).

## Diagnostics

### stock-boot

`make stock-boot` uses `qemu-system-aarch64` to try the original device kernel for up to six seconds and saves early messages to `stock/work/stock-boot.log`. This [kernel test](../stock/README.md#separate-original-kernel-test) is expected to fail on QEMU’s virtual hardware. The [interactive guest](../README.md#stock-applications) uses a separate kernel.

### stock-userspace

`make stock-userspace` verifies the [stock applications](../README.md#stock-applications) and probes them in an offline Docker container. This diagnostic lacks a Binder driver and can time out waiting for a window. Read the terminal output and compare it with [the probe results](../stock/README.md#separate-original-kernel-test).
