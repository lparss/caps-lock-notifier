# Caps Lock Notifier

A tiny Windows tray app that shows a small toast whenever **Caps Lock is on**,
so you never type a whole sentence in caps by accident again.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## Download

Go to the [**Releases**](../../releases) page and download
`CapsLockNotifier.exe` — that's the only file you need. Double-click it,
no installation, no Python needed.

## What it does

- Shows a small red toast in the bottom-right corner while Caps Lock is on
  (just "CAPS LOCK ON"), and hides it when Caps Lock goes off
- Lives in the system tray as a little **Aa** icon (red when Caps Lock is on),
  so it's always there even when no toast is showing
- Right-click the tray icon (or the toast) for options:
  - **Start with Windows** — launches automatically at login
  - **Play sound on toggle** — a soft notification chime when Caps Lock is turned on (never when turning it off)
  - **Quit**
- The toast has an ✕ to dismiss it until the next time Caps Lock is toggled
- Won't open twice — a second launch just exits quietly

## Uninstall

Right-click the tray icon (or the toast) and choose **Uninstall...**.
It asks once to confirm, then removes the Start with Windows shortcut,
quits, and deletes the program file itself. That is everything the app
ever creates — there is nothing else to clean up. (Or just quit it and
delete `CapsLockNotifier.exe` by hand; same result.)

## Run from source

Requires Python 3.9+ on Windows.

```bat
pip install -r requirements.txt
pythonw CapsLockNotifier.pyw
```

Or just double-click `install-and-run.bat`, which installs the dependencies
and starts it for you.

## Build the .exe yourself

```bat
pip install -r requirements.txt pyinstaller
pyinstaller --noconsole --onefile --name "CapsLockNotifier" CapsLockNotifier.pyw
```

The exe lands in `dist\CapsLockNotifier.exe`. (Releases are also built
automatically — see `.github/workflows/release.yml`.)

## License

MIT — free to use, copy, and modify. See [LICENSE](LICENSE).
