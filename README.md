# Kindle Scribe emulator

Run the original Kindle Scribe 5.20.1 Home, Library and Notebooks applications offline on a Mac. QEMU boots a Linux compatibility kernel with a read-only Kindle system image. The browser shows the guest display and sends taps and pen strokes back to the guest.

## Start Stock Home

With the [verified local files](stock/README.md#required-local-inputs) in place, double-click **[Start Stock Home.command](Start%20Stock%20Home.command)**. From a terminal, run `make run` and open [the viewer](http://127.0.0.1:8766/). Both launch the same offline profile. Double-click the launcher again to reopen the running viewer without rebooting the guest. A cold boot can take several minutes. Leave the terminal open and use Control-C to stop the guest.

The host needs Python 3.11+, OpenSSL and `qemu-system-arm`. The source package excludes the Kindle images, device capture, generated boot files and personal data. A fresh checkout needs these [setup steps](stock/README.md#required-local-inputs) before it can boot.

See the [reader guide](stock/README.md#run-kindle-home-on-this-mac) for book imports, notebooks, the separate Library disk and offline limitations.

## Fork and test

Clone this repository or unpack the source ZIP into a new project. Keep the originals in `stock/originals/` and start each fork with an empty `stock/local/` for an independent user disk.

- Edit [guest startup](stock/runtime/init) to change which services run. [guest.py](stock/guest.py) assembles the boot archive at launch.
- Edit the [viewer](stock/viewer/) and [base styles](web/style.css) for browser controls. [viewer.py](stock/viewer.py) handles display updates and input.
- For kernel or native bridge changes, follow the [rebuild instructions](stock/README.md#rebuild-if-needed).

Run `make test` for the Python checks and `make stock-viewer-test` for the Node.js checks. Both work without Kindle files. With Home running, use `make stock-check` to verify the live display, catalog and notebook services.

Run `make package` from a Git checkout to export the latest commit to `build/scribe-emulator.zip`. Review new files before committing. Local images, generated builds, books and notebooks stay outside the archive.
