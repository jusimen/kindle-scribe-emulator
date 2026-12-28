# Kindle Scribe emulator

Run the original Kindle Scribe 5.20.1 applications offline on **Linux, Windows (WSL 2) or macOS**. Read books, write in notebooks and test changes to the Kindle interface from your browser.

[Quick start](#quick-start) · [Learn](#learn) · [Guides](#guides) · [Reference](docs/commands.md)

| Home | Reader | Notebook |
| :---: | :---: | :---: |
| [![Home with The Moonlit Library under Your recent items](docs/images/home.png)](docs/images/home.png) | [![Opening page of The Moonlit Library in the Kindle reader](docs/images/reader.png)](docs/images/reader.png) | [![A handwritten hello on a saved page with the Kindle pen toolbar](docs/images/handwriting.png)](docs/images/handwriting.png) |

## Quick start

**A fresh checkout needs private Kindle files.** The source ZIP excludes the firmware, device capture and generated boot files. An update package alone is insufficient.

### Set up your computer

The emulator needs Python 3.11+, OpenSSL and `qemu-system-arm`. Install Make to run the [project commands](docs/commands.md).

| Platform | Install | Launch from the project folder |
| --- | --- | --- |
| Linux | On Debian 12 or Ubuntu 24.04, run `sudo apt update` then `sudo apt install python3 openssl qemu-system-arm make`. | Run [`sh ./start.sh`](start.sh). |
| Windows | Follow the [WSL 2 setup](#windows-setup) below. | Double-click [**Start Stock Home.cmd**](Start%20Stock%20Home.cmd) in File Explorer. |
| macOS | With Homebrew, run `brew install python openssl@3 qemu`. | Double-click [**Start Stock Home.command**](Start%20Stock%20Home.command) in Finder. |

#### Windows setup

Windows runs Python and QEMU inside WSL 2. The viewer opens in your Windows browser.

1. If you need WSL, run `wsl --install -d Debian` in an administrator PowerShell window. Restart if prompted, open Debian and finish account setup. Check for version **2** with `wsl -l -v` in PowerShell. [Microsoft’s WSL setup guide](https://learn.microsoft.com/en-us/windows/wsl/install)
2. In Debian, install the packages from the Linux row above. Run all `make` commands in this Linux terminal.
3. Keep the project and its [user disks](#two-user-disks) in your Linux home directory, for example `~/scribe`. Open the project in File Explorer by running `explorer.exe .` inside that directory. [Microsoft’s file storage guidance](https://learn.microsoft.com/en-us/windows/wsl/filesystems)

### Start Stock Home

1. Restore the [required local inputs](stock/README.md#required-local-inputs). Run [`make stock-verify`](docs/commands.md#stock-verify) from the repository root.
2. Use the [launcher for your platform](#set-up-your-computer) or run [`make run`](docs/commands.md#run). If the browser stays closed, open [the local viewer](http://127.0.0.1:8766/). Windows uses [WSL localhost forwarding](https://learn.microsoft.com/en-us/windows/wsl/networking#accessing-linux-networking-apps-from-windows-localhost).
3. Leave the terminal open. The first boot can take several minutes. Tap **Done** if a navigation tip appears.
4. On a new [offline profile](#offline-profile), open **The Moonlit Library** under **Your recent items**. Tap the right edge to turn the page.

Closing the tab leaves the emulator running. Run the launcher again to reopen it. Press **Control-C** in the original terminal to stop it.

### Open the separate Library

Use this mode if your books or notebooks are on the [Library disk](#two-user-disks). Stop Home, run [`make stock-library`](docs/commands.md#stock-library) and open [the viewer](http://127.0.0.1:8766/). Select **Local notebooks** to open the notebook list.

## Learn

### Stock applications

You can test the Kindle interface without writing to a physical reader. QEMU runs the original Home, reader and notebook applications from a read-only system image. A Linux compatibility kernel supplies the virtual hardware. See [what runs in the guest](stock/README.md#what-runs) and [how the files were verified](stock/README.md#what-came-from-where).

### Browser viewer

The browser displays the guest’s 1860 × 2480 screen. With **Pen** off, taps operate the Kindle controls. With **Pen** on, strokes go to the Kindle editor. The green trace gives immediate feedback while the editor draws the ink.

### Offline profile

**Offline Reader** is a local profile. You can use Home and Notebooks without signing in. The guest has no external network connection. Store links may appear, but purchases, recommendations and cloud sync are unavailable.

### Two user disks

Each mode saves its own books and notebooks. If an item seems to be missing, reopen the mode that created it.

| Mode | Notebook list | Disk relative to the repository root |
| --- | --- | --- |
| [Stock Home](#start-stock-home) | Kindle **Notebooks** tab | `stock/local/profile/userstore.img` |
| [Separate Library](#open-the-separate-library) | Viewer **Local notebooks** button | `stock/local/userstore.img` |

## Guides

- [Import a DRM-free book](stock/README.md#home-and-library)
- [Create a notebook and save handwriting](stock/README.md#native-notebooks)
- [Back up books and notebooks](stock/README.md#local-storage)
- [Check startup, keyboard input and display latency](stock/README.md#interaction-checks)

### Fork and test

Start a fork with an empty `stock/local/` so it gets its own [user disks](#two-user-disks). You can run [`make test`](docs/commands.md#test) and [`make stock-viewer-test`](docs/commands.md#stock-viewer-test) before restoring any Kindle files.

| To change | Start here | Try the change |
| --- | --- | --- |
| [Browser controls](#browser-viewer) | [Viewer files](stock/viewer/) and [base styles](web/style.css) | Reload the tab. |
| Display updates and input | [Viewer server](stock/viewer.py) | Restart the emulator. |
| Services that start with the [guest](#stock-applications) | [Startup script](stock/runtime/init) and [boot archive](stock/guest.py) | Restart the emulator. |
| Virtual hardware or native display code | [Kernel](stock/kernel/) and [runtime](stock/runtime/) | [Rebuild](stock/README.md#rebuild-if-needed) and restart. |

With Home running, use [`make stock-check`](docs/commands.md#stock-check) in a second terminal to verify a live frame. Commit the changes you want to share, then run [`make package`](docs/commands.md#package) to export the source ZIP.

## Reference

See the [command reference](docs/commands.md) for all launch, test, build and diagnostic targets. The [stock baseline](stock/README.md) records the verified files and hardware limitations.

## License

The emulator code and original documentation are available under the [MIT License](LICENSE). Amazon firmware, Kindle interface assets and other third-party materials remain subject to their own terms.
