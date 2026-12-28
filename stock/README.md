# Kindle Scribe stock baseline

The connected Kindle reported **5.20.1 (489393 050)** in its USB-visible `system/version.txt`. The stock Home application runs on an emulated ARM board using a Linux compatibility kernel. The independent firmware demo remains available through `make run`.

## Required local inputs

The source archive includes the emulator code. The optional stock mode is pinned to one local 5.20.1 capture. For custom firmware, start with the [independent ARM example](../README.md#start-a-firmware-project).

To reuse a verified local setup in a new checkout, restore these private inputs at the same paths relative to the repository root.

- `stock/originals/` holds the matching update package, public key, extracted images and `device/` capture. [baseline.py](baseline.py) lists the exact filenames and checksums, including the inventory and Home bundle.
- `stock/work/ota/` holds the extracted manifest, payloads and detached signatures.
- `stock/work/kernel/identity/zImage`, `stock/work/display.cpio.gz` and `stock/work/fonts.tar` are generated locally. Reuse trusted local outputs or follow [the build steps](#rebuild-if-needed).

Run `make stock-verify` from the repository root. A generic update file alone cannot satisfy the device capture checks. Leave `stock/local/` empty for a new profile. Each checkout creates its own user disk.

## Run Kindle Home on this Mac

Open **[Start Stock Home.command](../Start%20Stock%20Home.command)** or run `make stock-home` from the repository root. The launcher verifies the original images before starting QEMU. Visit [the live viewer](http://127.0.0.1:8766/) and leave the launcher terminal running. A cold start can take several minutes, especially on a busy Mac. Closing the tab leaves the guest running so you can reopen the viewer without rebooting. Press Control-C in the terminal to stop the guest.

### Home and Library

**Offline Reader** is a fictitious local profile for the stock Home and Notebooks screens. Tap **Done** on the navigation tip if it appears. Home can briefly show “Refreshing your Home content” before displaying **Your recent items**. The guest has only loopback networking. No Amazon account, physical Kindle, cloud library, store, sync or online recommendations are connected. Some online controls are still visible. Leave them unused.

1. Open **The Moonlit Library**, an original story installed on a new virtual disk. Dismiss the first-use tip if it appears. Tap the right or left side of a page to turn it. Tap near the top to show reading controls. Use the viewer's **Back** arrow to return to Library.
2. To import your own DRM-free files, put them directly in `local/profile/books/` on this Mac and restart the launcher. New TXT, MOBI and PDF files are copied into the guest at boot. The stock scanner and reader handle format support. Plain UTF-8 text is the tested format. A copied file may take time to appear.
3. Imports are one way. The guest can only see the copies. Each name is imported once, so give a revised file a new name. The limit per startup is 128 new files of up to 32 MiB each, totaling at most 64 MiB. Subdirectories and hidden files are skipped. Links are rejected.

### Native notebooks

1. Tap **Notebooks** in the Kindle bottom bar, then **+** and **Create notebook**.
2. Enter a name on the Kindle keyboard, choose a template, and tap **Create**. Allow the offline editor to finish saving the new file and restart. Dismiss any first-use tip. When the list returns, select the cover to open it. If the editor is still starting, try the same cover again.
3. Switch **Pen** on for handwriting. Turn it off before tapping the eraser, toolbar or other controls. Select the viewer's **Back** arrow and wait until the notebook list returns before stopping the guest.

Use **Zoom in** for a larger page. Pen input uses a simulated Wacom digitizer with fixed pressure. Choose **Dismiss** if Kindle offers to set a passcode. Quitting with an open notebook risks losing recent edits.

The template picker is original, but the selected template may not survive offline creation. A medium-ruled notebook reopened on blank paper in testing. Ink, the title and its entry in Home and Notebooks survived a restart. Navigation and writing tips may reappear after reboot.

### Local storage

`local/profile/userstore.img` is a private 2 GiB sparse ext4 volume. It holds local files and the original editor’s pages, plus the KPP databases under `.offline`. Other system settings and logs are temporary. Stop the VM before backing up [local](local/). Keep the backup private. Only new disk images are initialized. Mount errors never trigger formatting.

To return to the **previous Library and local notebook launcher**, stop the VM and run `make stock-library`. That mode uses `local/userstore.img`, `local/books/` and `local/notebooks.json`. Its **Notebooks** shortcuts open the viewer's own list, backed by the original KFX editor. There is no migration or sharing between the two disks. Use the same mode that created a notebook to reopen it.

### Interaction checks

Run `make stock-check` from a second terminal to verify the mounted Home hash, user disk, scanner, catalog, notebook service, app manager, initial Home or Library window and a live, nonempty frame. The guest reports KPP window identifiers in `work/home-boot.log`. Compare the `APPID:KPP-HOME` and `APPID:KPP-LIBRARY` entries as the same application window changes views. The browser waits for the selected mode’s first window and the profile catalog when applicable and requires a mapped KPP or KFXReader window covering most of the display.

Run `make stock-timings` with the screen still to compare 20 full captures and 20 automatic refreshes over localhost. It reports the median time per request, skipped images and bytes received. These numbers measure display delivery only. The Kindle application also needs time to process a tap and render its next screen. `make test` exercises the host and guest protocols. `make stock-viewer-test` uses Node.js to test the browser timers and input queue without a running guest.

Run `make stock-windows-test` on a separate virtual display using the local `scribe-x-arm:bookworm` Docker image. It checks full and partial repaints, pen updates, keyboard focus after closing dialogs, and notebook controls. To check typing in the viewer, tap **Search Kindle** with **Pen** off, enter a few letters on the Kindle keyboard, then tap Backspace. The keyboard should stay open until you dismiss it.

### Responsiveness

The viewer shows taps immediately. In **Pen** mode a green guide follows the pointer for 200 ms while the Kindle draws the actual ink. Only the Kindle editor saves strokes. The guide is disabled with reduced motion.

After a tap the viewer checks for new pixels roughly every 40 ms, including transfer and decoding time. It backs off to 160 ms during longer transitions and waits 400 ms between idle checks. Only one capture runs at a time. Hidden tabs stop polling. **Refresh** forces a full capture.

The bridge reads Xvfb's screen from guest RAM and copies changed rectangles into the panel. Small updates travel as strips of rows from the guest to the browser. The browser applies a strip only to the matching previous frame. Reconnecting and out-of-date tabs receive a full image. The stock WetInk service draws directly into panel memory, so the bridge also samples the rows around recent pen movements and sends a final full frame after the pen settles.

The viewer batches pointer samples in order and releases the input channel before encoding PNGs. The guest runs two emulated cores with a 256 MiB translation cache. Xvfb uses the native 8-bit grayscale layout with MIT-SHM and without XRender compositing. Input and display services have priority over indexing and metrics. The metrics cache lives in guest RAM. Books, reading data and notebooks stay on the synchronous user disk.

### What runs

The original ARM `/app/bin/KPPMainAppV2` and its Hermes bundle come from the read-only stock image. [The guest startup script](runtime/init) verifies the bundle against the Scribe capture, mounts the seven stock SquashFS resources, and uses a separate writable user disk. The original software creates its own databases, including the content catalog. Stock processes include the Binder service manager, D-Bus, the application manager, registration, device capabilities, connectivity services, Java framework, catalog, scanner, indexer, KPP and the status bar. The supervisor seeds the Home first-boot preference in RAM, then waits for Java's `frameworkStarted` and KPP's `load` before opening the selected view. See `work/home-boot.log` for the latest run.

The [reader fixture](runtime/reader.lua) publishes read-only display values on the guest's LIPC bus. The native registration daemon still starts for Java dependencies. It has no credentials, and its own account state can differ from the display profile. After normal power and Java startup the supervisor enables the built-in offline notebook screens using the firmware's Java demo option. This keeps KPP's retail carousel and its session reset out of the viewer. Cloud notebook sync is unavailable. The [local catalog rule](runtime/catalog.sql) holds a newly created notebook entry during the initial offline rollback. The supervisor checks for a nonempty local notebook before marking the entry complete. It leaves the sync status pending. KPP handles tab taps, the creation menu and notebook list, and KFXReader handles pages and ink.

[Offline navigation](runtime/offline.h) selects **Cancel** on recognized cloud registration prompts, including the one Library can show when returning from a book. The bridge checks the Kindle window, the dialog geometry and the rendered message and button. These checks are specific to the English 5.20.1 Scribe display. If the dialog changes, the bridge leaves it for you to handle. Only `make stock-library` routes notebook taps to the host launcher.

[The compatibility kernel](kernel/) is a separately built ARMv7 Linux guest using Binder protocol 7. It supplies simulated board information, a fictitious serial and a linear 8-bit framebuffer. The virtual battery is fixed at 85%. The Mac launcher runs QEMU with a read-only system disk, a virtual user disk, no host shares and no external network. The stock connection manager has only loopback available. Local services may report missing hardware, offline and unregistered-account errors. The original Kindle kernel has a separate boot test below.

The firmware's Awesome window manager stalled during physical display initialization. [A small X11 manager](runtime/windows.c) positions the stock windows in portrait using the captured Kindle geometry. [The display bridge](runtime/display.c) uses XDamage to copy Xvfb's repainted regions into the virtual panel, where the original WetInkHandler also draws. It sends these pixels over a private virtio serial socket. It converts taps and drags into XTest events. [The digitizer](runtime/pen.c) supplies pen input via Linux uinput. [The browser server](viewer.py) binds only to localhost. It has no sample screen or fallback screenshot. Pen pressure, e-ink waveforms, rotation, sensors, power management and some dialogs or hardware-dependent actions can differ from a physical reader.

### Rebuild if needed

The generated kernel, boot archive and font index are local to `stock/work/`. With the existing images present, normal use requires Python 3.11+, OpenSSL and `qemu-system-arm`. Rebuilding also requires Docker, the local tool image described below, and network access to Debian packages. Run `make stock-build` from the repository root. The kernel build boots a separate test guest to check Binder, 32-bit time calls, the simulated board and framebuffer. `work/kernel/identity/probe.log` records the result. The font cache comes from the firmware's own ARM fontconfig tool inside a disposable offline container.

## What came from where

| Input | Origin and verification |
| --- | --- |
| `originals/device/usb-version.txt` | Read directly from the Scribe over MTP in this session. |
| `originals/device/inventory.tar.gz` | Retrieved again over MTP. It was originally collected on the device on 2026-10-18. All 41 recorded file checksums passed. This is a partial capture, not a fresh partition dump. |
| `originals/update_kindle_scribe_5.20.1.bin` | [Amazon Scribe 5.20.1](https://s3.amazonaws.com/firmwaredownloads/update_kindle_scribe_5.20.1.bin), 492,204,252 bytes, target OTA 4893930050. |
| `originals/boot.img` and `originals/rootfs.img` | Extracted from the Amazon update, with the original 768 MiB ext3 filesystem kept read-only. `originals/boot/` contains the unmodified Linux zImage, ramdisk and default Barolo device tree from the FIT boot image. |
| `originals/device/app/KPPMainApp/js/KPPMainApp.js.hbc` | From the device archive. Byte-for-byte identical to the Amazon root filesystem copy. Hermes bytecode, not source. |
| `work/home/KPPMainApp.js.hbc` | Starts identical to the verified device bundle. The emulator never runs this editable copy. |

The full build string is `050-juno_2001_barolo_bellatrix3-489393`. Of the archived entries, 39 matched files in the Amazon root filesystem. A 40th, the runtime device model, matched the stock device tree. The remaining entry, `/etc/upstart/kmc.conf`, is an add-on on this device. It was left out of the stock runtime. No account data, personal books or settings partition were needed.

The SHA-256 of both Home bundles is `44e55c15e260c0327e27694a8e853ab88807cc7c400f41f10e1e85fc3a2301d4`. The version files also matched byte for byte. The full firmware is a matching Amazon release. This comparison cannot attest to every byte currently installed on the reader or which release shipped in its box.

## Run the checks

From the repository root, run the targets individually.

| Command | Expected result on this Mac |
| --- | --- |
| `make stock-home` | Opens the stock Home screen with the offline profile and native notebook list. |
| `make stock-library` | Opens the previous user disk with Library and the host notebook launcher. |
| `make stock-verify` | Checks local hashes, inventory and signatures. Requires Python 3.11+ and OpenSSL. |
| `make stock-boot` | Runs the unmodified guest for up to six seconds. Saves selected early kernel messages to `work/stock-boot.log`. Returns a failure while a stock boot remains unconfirmed. |
| `make stock-userspace` | Runs stock binaries through QEMU user mode inside a disposable, offline Linux container. Compares version files and Home. Checks for an X11 window. This earlier diagnostic lacks a Binder driver and is expected to time out. See `work/stock-userspace.log`. |
| `make run` | Starts the independent sample firmware. It has no access to the stock image directory. |

**Verification caveat.** Both SP01 signing envelopes and all nine detached SHA-256 signatures verified with the production public key included in the downloaded root filesystem. This tests internal consistency. The key was not independently pinned to the physical device. The legacy MD5 entry for the auxiliary `data.stgz` differs from the raw file, although its signatures verify. Its contents are excluded from all runtime tests. The boot image and compressed root filesystem matched the listed checksums. No package was installed, re-signed or sent to the Kindle.

## Separate original kernel test

[boot.py](boot.py) uses a two-core Cortex-A53 in 32-bit mode, 1 GiB RAM and the original Scribe device tree. Networking is off. The root filesystem is attached read-only as a virtio disk. The guest expects an eMMC partition and a different UART, so this is not yet a compatible board. The early log comes from printk records in temporary guest memory. It is a diagnostic extract, not a complete serial log.

The original 4.9.77-lab126 kernel reports a missing Falcon BIOS, reaches interrupt initialization, faults on a memory-mapped access and halts. The stock interrupt controller starts at `0x0c000000` and the [QEMU virt](https://www.qemu.org/docs/master/system/arm/virt.html) controller here starts at `0x08000000`. The observed fault is consistent with that mismatch. The next hardware milestone is a compatible interrupt-controller mapping, followed by the timer, serial, storage, display and input devices. Changing only the CPU type will not implement those peripherals.

[probe.sh](probe.sh) separately runs stock utilities, the original ARM loader and KPPMainAppV2 in an ephemeral copy. The loader resolved 183 entries. A virtual 1860 × 2480 X11 display, the stock font and locale resources and an isolated message bus did not produce a Home window. The process reported failed metrics calls until the test timeout. That log alone does not establish the cause. The full Kindle service environment is absent.

## Local tooling

The package reader is [KindleTool](https://github.com/NiLuJe/KindleTool/tree/40279304c46b8981940e0d5c1dde99129a563476), built in Docker. Place a checkout of the linked KindleTool revision at `stock/work/KindleTool`. The build context is only its source tree. No image, capture or personal directory is copied into the tool image. To rebuild with the existing checkout from this directory, run the following.

```sh
docker build --tag scribe-stock-tools:4027930 --file Dockerfile work/KindleTool
```

The package was unpacked into `work/ota` with KindleTool's standard extract command inside an offline container. The boot FIT contains the components at `/images/kernel`, `/images/ramdisk` and `/images/fdt-mt8113-barolo`. The root image is the decompressed `rootfs.img.gz`. The check scripts are pinned to this exact build. Keep `originals/` and `work/` local and outside version control.
