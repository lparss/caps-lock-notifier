"""
Caps Lock Notifier v2 — a proper little Windows program.
Based on Lapa's original Caps_Lock_Notifier.py.

What it does:
  - Shows a small toast in the bottom-right corner whenever Caps Lock is ON,
    and hides it when Caps Lock goes off.
  - Lives in the system tray (right-click the icon for options), so there is
    always a way to reach it even when Caps Lock is off and no toast is shown.
  - Remembers your choices: Start with Windows, play a sound on toggle.
  - "Uninstall..." in the menu removes the Startup shortcut, quits, and
    deletes the program file itself — a proper uninstall for a portable app.

Run it:
  - Double-click this file (needs Python installed — pythonw, so no console
    window pops up), or run install-and-run.bat once, which installs the two
    small libraries it uses (pystray + Pillow) and then starts it.
  - If pystray/Pillow are not installed, it still works, just without the
    tray icon (right-click the toast itself for the menu instead).

Requires: Windows, Python 3.9+.
"""

import ctypes
import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

VK_CAPITAL = 0x14
APP_NAME = "Caps Lock Notifier"
MUTEX_NAME = "CapsLockNotifierV2Mutex"

# --------------------------------------------------------------------------
# Small helpers (Windows-only bits, all stdlib)
# --------------------------------------------------------------------------

def is_caps_lock_on():
    """True if Caps Lock is currently on."""
    try:
        return bool(ctypes.windll.user32.GetKeyState(VK_CAPITAL) & 1)
    except Exception:
        return False


def make_single_instance():
    """Return False if another copy is already running (named mutex)."""
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def set_process_dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # per-monitor aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def get_work_area():
    """Usable screen area (excludes the taskbar). Returns (left, top, right, bottom)."""
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    rect = RECT()
    SPI_GETWORKAREA = 48
    if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    # Fallback: full screen
    return 0, 0, ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)


def round_window_corners(window, width, height, radius=14):
    """Give a borderless window rounded corners (Windows only)."""
    try:
        hwnd = window.winfo_id()
        rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, radius, radius)
        ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
    except Exception:
        pass  # Square corners are fine if this fails


def play_toggle_sound():
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONASTERISK)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Start with Windows (a shortcut in the Startup folder)
# --------------------------------------------------------------------------

def startup_shortcut_path():
    appdata = os.environ.get("APPDATA", "")
    return (Path(appdata) / "Microsoft" / "Windows" / "Start Menu"
            / "Programs" / "Startup" / f"{APP_NAME}.lnk")


def start_with_windows_enabled():
    return startup_shortcut_path().exists()


def set_start_with_windows(enabled):
    shortcut = startup_shortcut_path()
    if not enabled:
        try:
            shortcut.unlink(missing_ok=True)
        except Exception:
            pass
        return

    # Prefer pythonw.exe so no console window flashes at login.
    python_exe = Path(sys.executable)
    pythonw = python_exe.with_name("pythonw.exe")
    target = str(pythonw if pythonw.exists() else python_exe)
    script = os.path.abspath(__file__)
    ps = (
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{shortcut}'); "
        f"$s.TargetPath = '{target}'; "
        f"$s.Arguments = '\"{script}\"'; "
        f"$s.WorkingDirectory = '{os.path.dirname(script)}'; "
        f"$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                   capture_output=True, creationflags=0x08000000)  # CREATE_NO_WINDOW


# --------------------------------------------------------------------------
# Tray icon (optional: needs pystray + Pillow; the app works without it)
# --------------------------------------------------------------------------

try:
    import pystray
    from PIL import Image, ImageDraw, ImageFont
    HAVE_TRAY = True
except Exception:
    HAVE_TRAY = False


def make_tray_image(caps_on):
    """Draw a tiny 'Aa' keyboard-key icon; red when Caps Lock is on."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bg = (220, 60, 60, 255) if caps_on else (60, 65, 75, 255)
    draw.rounded_rectangle([4, 4, size - 4, size - 4], radius=14, fill=bg)
    try:
        font = ImageFont.truetype("segoeui.ttf", 30)
    except Exception:
        font = ImageFont.load_default()
    draw.text((size // 2, size // 2 - 2), "Aa", fill="white",
              font=font, anchor="mm")
    return img


# --------------------------------------------------------------------------
# The notifier
# --------------------------------------------------------------------------

class CapsLockNotifier:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()  # No main window; everything is toast + tray

        # Settings (kept in memory; the Startup toggle is stored on disk)
        self.sound_on = False

        # State
        self.was_caps_on = is_caps_lock_on()
        self.toast_visible = False
        self.dismissed_until_toggle = False
        self.alpha = 0.0
        self.fade_direction = None  # 'in', 'out', or None
        self.fade_step = 0.08
        self.fade_interval = 16  # ms — smoother than v1's 20ms
        self.poll_interval = 100  # ms

        # Toast size
        self.width = 230
        self.height = 58

        self._build_toast()
        self._build_tray()

        if self.was_caps_on:
            self._show_toast()

    # -- toast -------------------------------------------------------------
    def _build_toast(self):
        self.toast = tk.Toplevel(self.root)
        self.toast.withdraw()
        self.toast.title(APP_NAME)
        self.toast.overrideredirect(True)
        self.toast.attributes("-topmost", True)
        self.toast.attributes("-alpha", 0.0)

        # Bottom-right, just above the taskbar
        _, _, right, bottom = get_work_area()
        x = right - self.width - 16
        y = bottom - self.height - 16
        self.toast.geometry(f"{self.width}x{self.height}+{x}+{y}")
        round_window_corners(self.toast, self.width, self.height)

        frame = tk.Frame(self.toast, bg="#1f2937")
        frame.pack(fill="both", expand=True)

        # Red accent bar on the left
        tk.Frame(frame, bg="#ef4444", width=5).pack(side="left", fill="y")

        text_frame = tk.Frame(frame, bg="#1f2937")
        text_frame.pack(side="left", fill="both", expand=True, padx=12, pady=8)
        tk.Label(text_frame, text="CAPS LOCK ON", font=("Segoe UI", 11, "bold"),
                 fg="white", bg="#1f2937").pack(anchor="w")
        tk.Label(text_frame, text="Caps Lock is on — watch your typing",
                 font=("Segoe UI", 9), fg="#9ca3af", bg="#1f2937").pack(anchor="w")

        # Dismiss (X) — hides the toast until Caps Lock is toggled again
        close = tk.Label(frame, text="✕", font=("Segoe UI", 10),
                         fg="#9ca3af", bg="#1f2937", cursor="hand2")
        close.pack(side="right", padx=(0, 10))
        close.bind("<Button-1>", lambda e: self._dismiss_toast())

        # Right-click anywhere on the toast for the menu
        for widget in (self.toast, frame, text_frame):
            widget.bind("<Button-3>", self._show_menu)

        self.toast.protocol("WM_DELETE_WINDOW", self._dismiss_toast)

    # -- tray --------------------------------------------------------------
    def _build_tray(self):
        self.tray = None
        if not HAVE_TRAY:
            return
        self.tray = pystray.Icon(
            APP_NAME,
            make_tray_image(self.was_caps_on),
            APP_NAME,
            menu=pystray.Menu(
                pystray.MenuItem(
                    lambda item: "Caps Lock: ON" if self.was_caps_on else "Caps Lock: OFF",
                    lambda: None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Start with Windows",
                                 self._toggle_startup,
                                 checked=lambda item: start_with_windows_enabled()),
                pystray.MenuItem("Play sound on toggle",
                                 self._toggle_sound,
                                 checked=lambda item: self.sound_on),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Uninstall...", self._uninstall),
                pystray.MenuItem("Quit", self.quit),
            ),
        )
        # Run the tray icon on its own thread so it never blocks the toast.
        self.tray.run_detached()

    def _refresh_tray(self):
        if self.tray is not None:
            try:
                self.tray.icon = make_tray_image(self.was_caps_on)
                self.tray.update_menu()
            except Exception:
                pass

    # -- menu actions ------------------------------------------------------
    def _show_menu(self, event):
        startup_var = tk.BooleanVar(value=start_with_windows_enabled())
        sound_var = tk.BooleanVar(value=self.sound_on)
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_checkbutton(label="Start with Windows", variable=startup_var,
                             command=lambda: set_start_with_windows(startup_var.get()))
        menu.add_checkbutton(label="Play sound on toggle", variable=sound_var,
                             command=lambda: setattr(self, "sound_on", sound_var.get()))
        menu.add_separator()
        menu.add_command(label="Uninstall...", command=self._uninstall)
        menu.add_command(label="Quit", command=self.quit)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _toggle_startup(self):
        set_start_with_windows(not start_with_windows_enabled())
        self._refresh_tray()

    def _toggle_sound(self):
        self.sound_on = not self.sound_on
        self._refresh_tray()

    def _uninstall(self):
        """Remove the Start with Windows shortcut, quit, and delete the
        program file itself. A running exe cannot delete itself, so the
        actual delete is a tiny detached PowerShell command that waits
        2 seconds (until this process is gone) and then removes the file.
        When running from source (.pyw) there is no exe to delete, so it
        just removes the shortcut, quits, and says which files to delete.
        """
        if not messagebox.askyesno(
                "Uninstall Caps Lock Notifier",
                "This will quit the app, remove it from Start with Windows,\n"
                "and delete the program file. Are you sure?",
                parent=self.root):
            return

        set_start_with_windows(False)

        if getattr(sys, "frozen", False):
            # PyInstaller build: sys.executable IS the exe.
            exe = sys.executable
            ps = f"Start-Sleep -Seconds 2; Remove-Item -LiteralPath '{exe}' -Force"
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", ps],
                creationflags=0x08000000 | 0x00000008,  # NO_WINDOW | DETACHED
            )
        else:
            messagebox.showinfo(
                "Uninstall Caps Lock Notifier",
                "Startup shortcut removed. To finish, delete the program\n"
                "files (CapsLockNotifier.pyw and install-and-run.bat).",
                parent=self.root)

        self.quit()

    # -- toast show/hide ---------------------------------------------------
    def _show_toast(self):
        if self.toast_visible or self.dismissed_until_toggle:
            return
        self.toast_visible = True
        self.fade_direction = "in"
        self.alpha = 0.0
        self.toast.attributes("-alpha", 0.0)
        self.toast.deiconify()
        self.toast.lift()
        self._animate_fade()

    def _hide_toast(self):
        if not self.toast_visible:
            return
        self.fade_direction = "out"
        self._animate_fade()

    def _dismiss_toast(self):
        """Hide until the next Caps Lock toggle (the X button)."""
        self.dismissed_until_toggle = True
        self._hide_toast()

    def _animate_fade(self):
        try:
            if self.fade_direction == "in":
                self.alpha += self.fade_step
                if self.alpha >= 1.0:
                    self.alpha, self.fade_direction = 1.0, None
                self.toast.attributes("-alpha", self.alpha)
                if self.fade_direction == "in":
                    self.root.after(self.fade_interval, self._animate_fade)
            elif self.fade_direction == "out":
                self.alpha -= self.fade_step
                if self.alpha <= 0.0:
                    self.alpha = 0.0
                    self.toast_visible = False
                    self.fade_direction = None
                    self.toast.withdraw()
                else:
                    self.toast.attributes("-alpha", self.alpha)
                    self.root.after(self.fade_interval, self._animate_fade)
        except tk.TclError:
            self.toast_visible = False
            self.fade_direction = None

    # -- main loop ---------------------------------------------------------
    def _check_caps_lock(self):
        caps_on = is_caps_lock_on()
        if caps_on != self.was_caps_on:
            self.dismissed_until_toggle = False  # a toggle re-arms the toast
            if caps_on:
                self._show_toast()
            else:
                self._hide_toast()
            if self.sound_on:
                play_toggle_sound()
            self.was_caps_on = caps_on
            self._refresh_tray()
        self.root.after(self.poll_interval, self._check_caps_lock)

    def quit(self):
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.after(self.poll_interval, self._check_caps_lock)
        self.root.mainloop()


def main():
    set_process_dpi_aware()
    if not make_single_instance():
        return  # Another copy is already running — exit quietly
    try:
        CapsLockNotifier().run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
