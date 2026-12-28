# Scribe Emulator

Build ARMv7 firmware, boot it in QEMU and interact with a 1860 × 2480 grayscale panel in your browser. The starter needs no Kindle, account, Amazon files or sibling projects. **Never flash the virtual board's ELF to a physical Kindle.**

For the original Kindle Home, Library and Notebooks, see [Stock mode](stock/README.md). If this checkout already has the verified local files, run `make stock-home` and open [the offline reader](http://127.0.0.1:8766/).

## Start a firmware project

Use Python 3.11+, GNU Make, `arm-none-eabi-gcc` with its bare-metal libraries, and `qemu-system-arm`. No Python packages or frontend build step are needed. From the repository root, run

```sh
make test-starter
make run APP=starter
```

Open [the viewer](http://127.0.0.1:8765/). Tap a gray band to move the crosshair. This is the ARM code in [examples/starter.c](examples/starter.c) drawing into shared RAM. Stop the server with Ctrl-C.

1. Copy the file with `cp examples/starter.c examples/myreader.c`.
2. Run `make run APP=myreader`. Add `PORT=9876` to run alongside another project.
3. Edit `examples/myreader.c`. In another terminal run `make firmware APP=myreader`, then click **Restart** in the viewer. Each project has its own ELF under `build/`.

Use a simple filename without spaces. The name `scribe` selects the larger demo. To run a trusted, prebuilt guest, use `python3 server.py --firmware path/to/guest.elf`. It must implement the board interface below. Kindle update packages and Linux userspace programs use different formats.

## Fork or export

Clone this directory as an independent Git repository with `git clone /path/to/emulator my-reader`, or unpack the source ZIP and initialize your own history. To make a fresh ZIP, commit the source you want to share and run `make package`. It writes `build/scribe-emulator.zip` from the last commit. Uncommitted edits stay local.

Keep Amazon files in `stock/originals/`, VM state and personal books in `stock/local/`, and generated files in `build/` or `stock/work/`. These paths are ignored by Git and excluded from the ZIP. Review any new assets before committing them.

## macOS reader demo

Run `make run` or double-click **Start Scribe.command**. The Finder launcher picks an available port and opens your browser. Building the demo additionally needs Apple Command Line Tools, Helvetica Neue and Georgia. [The atlas builder](font/atlas.c) generates glyph masks locally.

Start in [firmware/main.c](firmware/main.c) with `home()` and `tap()`. [Drawing primitives](firmware/draw.c), [sample stories](firmware/books.h) and [cover art](art.c) are separate. Rebuild with `make firmware` and press **Restart**. Reload for [web](web/) edits and restart the server for Python edits.

### Try the demo

- Tap **The Long Trail** or a book cover. Tap either half of a page, swipe horizontally, or use the arrow keys. **Aa** toggles the text size. The four short stories and their author names are fictional fixtures.
- Open **Notebook** and draw with a mouse, touch or a browser-supported pen. Select the eraser or undo arrow, or tap **Clear** twice to empty the page. A page holds up to 2,048 strokes and 65,536 sampled points.
- Press **P** to sleep, then tap to wake. **H** goes Home. **Esc** closes an open panel or goes back. Press **?** for all shortcuts.
- Use the half-shaded circle for grayscale depth, ghosting and a simulated flash on page turns. **R** clears residual images. The on-device sliders open Settings with a grayscale test strip.
- **Inspector** shows screen coordinates, input events, the renderer and time to acknowledge each event. This excludes PNG encoding and browser display time. **Screenshot** downloads the original 8-bit PNG, independent of preview effects.

**Restart** relaunches QEMU and rereads the ELF. Pages, settings and the notebook survive this warm restart. Closing the server deletes the virtual RAM and ends the session. Save a screenshot first to keep a drawing.

### Optional Store preview

`make store` uses Go 1.26 and a sibling `../kpm-store` checkout. For another location run `make store KPM_STORE=/path/to/kpm-store`. Go may need its module cache or network access on the first build. Open **Apps → KPM Store**. The [build overlay](store/build.py) uses a test catalog and a [Mac helper](store/preview.go) that simulates package changes in memory. Home exits the preview.

## Board interface

[firmware/boot.S](firmware/boot.S) sets up the stack, clears BSS and calls `main()`. The board uses QEMU virt, a Cortex-A7 and 64 MiB of RAM. Only the screen geometry and input conventions model the Scribe.

| Guest address | Purpose |
| --- | --- |
| `0x08000000`, `0x08010000` | QEMU virt GICv2 distributor and CPU interface |
| `0x09000000` | PL011 serial port, interrupt 33 |
| `0x40000000` | Start of shared RAM |
| `0x40010000` | Firmware entry point in [firmware/link.ld](firmware/link.ld) |
| `0x41e00000` | Initial stack top |
| `0x41f00000` | Input event, little-endian 16-bit fields |
| `0x42000000` | Row-major display, 1860 bytes per row, black 0 to white 255 |
| `0x42800000` | Session journal for warm restarts |

1. Call `board_init()` and send `'!'` once with [board_send](firmware/board.c).
2. Call `board_wait()` before reading [INPUT](firmware/device.h). The first event is `BOOT`. [The host](machine.py) writes kind, point count, hour, minute and Store availability, then up to 1,024 triples of x, y and pressure (0–1024). All fields are little-endian 16-bit integers.
3. Draw into `FRAME` and send one byte per event, including ticks and refreshes. Use `'X'` for custom screens. Return to step 2.

The demo uses H for Home, L for Library, R for Reader, N and E for notebook pen and eraser, A for Apps, P for Settings, S for Sleep and K for the optional Store. [The browser](web/app.js) maps reader swipes and notebook strokes using these IDs. To change the input protocol, update both `firmware/device.h` and `machine.py`.

[server.py](server.py) binds to loopback, serves the four viewer files and accepts JSON at `POST /event`. Each server owns one QEMU instance shared by all its tabs. Use a separate port for each running guest.

## Checks

`make test-starter` boots the starter and tests the crosshair. On macOS, `make test` also builds and boots the demo, checks PNG output, input and persistence, and runs the stock host tests with temporary data. Store tests run when the helper exists. `make stock-viewer-test` uses Node.js. See [stock checks](stock/README.md#interaction-checks) for the optional live guest and Docker tests.
