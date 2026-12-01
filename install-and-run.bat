@echo off
REM Caps Lock Notifier v2 — one-time setup, then runs the program.
REM Installs the two small libraries used for the system tray icon,
REM then starts the notifier with pythonw (no console window).
py -m pip install --quiet pystray pillow
start "" pythonw "%~dp0CapsLockNotifier.pyw"
echo Caps Lock Notifier is running - look for the Aa icon in the system tray.
pause
