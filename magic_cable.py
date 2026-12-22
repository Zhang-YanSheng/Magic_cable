"""Start the Magic Cable UI:  python magic_cable.py  (or pythonw magic_cable.py: no console window)

The splash screen appears as early as possible: only PyQt5 is loaded before it, the
rest of the program while it is shown. Without a console (pythonw, which the launcher
"Magic cable.bat" uses), an error that stops the start is shown in a message box,
since there is nowhere else to see it.
"""

import logging
import signal
import sys
import time
import traceback
from pathlib import Path

PROJECT_FOLDER = Path(__file__).resolve().parent
SESSION_PATH = PROJECT_FOLDER / "session.json"
LOG_FOLDER = PROJECT_FOLDER / "logs"
ICON_PATH = PROJECT_FOLDER / "assets" / "MagicUSBCable2.ico"

# The start takes only a fraction of a second, so the splash screen is kept up at
# least this long, to be seen. 0 opens the main window as soon as it is ready.
SPLASH_MINIMUM_SECONDS = 1.0

# Windows groups the windows of a program by this ID, and shows the window icon in
# the taskbar. Without it, the taskbar shows the icon of python.exe.
WINDOWS_APP_ID = "MagicCable.MagicCable"

MB_ICONERROR = 0x10  # the red cross icon of a Windows message box


def main():
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    from ui.app_logging import TaggedLogger, install_exception_hooks, setup_logging
    from ui.splash import StartupSplash

    log_path = setup_logging(LOG_FOLDER)
    app_log = TaggedLogger(logging.getLogger("magic_cable.app"), "APP")
    install_exception_hooks(app_log)

    application = QApplication(sys.argv)
    set_app_icon(application)
    splash = StartupSplash(ICON_PATH)
    splash.show()
    splash_shown_at = time.monotonic()
    try:
        splash.show_status("Loading the instruments...")
        from ui.main_window import MainWindow
        splash.show_status("Opening the last session...")
        window = MainWindow(SESSION_PATH)
    except Exception:
        splash.close()
        app_log.exception("Magic Cable could not start")
        show_startup_error(traceback.format_exc(), log_path)
        logging.shutdown()
        return 1
    application.aboutToQuit.connect(window.shutdown)

    # Ctrl+C in the terminal (if started from one) closes the window cleanly. Python
    # only runs signal handlers between Qt events, so a timer wakes it up regularly.
    def close_window(signal_number, frame):
        window.close()

    signal.signal(signal.SIGINT, close_window)
    wake_up_timer = QTimer()
    wake_up_timer.timeout.connect(lambda: None)
    wake_up_timer.start(200)

    def show_main_window():
        window.show()
        splash.finish(window)

    splash.show_status("Opening the main window...")
    seconds_left = SPLASH_MINIMUM_SECONDS - (time.monotonic() - splash_shown_at)
    if seconds_left > 0:
        QTimer.singleShot(int(seconds_left * 1000), show_main_window)
    else:
        show_main_window()
    exit_code = application.exec_()
    window.shutdown()   # does nothing if the window already shut down
    logging.shutdown()  # flush and close the log file
    return exit_code


def set_app_icon(application):
    """Use the Magic Cable icon for every window, and in the Windows taskbar."""
    from PyQt5.QtGui import QIcon

    application.setWindowIcon(QIcon(str(ICON_PATH)))
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)


def show_startup_error(details, log_path):
    """Show an error that stopped the start in a message box. details is the traceback."""
    from PyQt5.QtWidgets import QMessageBox

    last_line = details.strip().splitlines()[-1]
    text = f"Magic Cable could not start:\n\n{last_line}\n\nThe details are in the log file:\n{log_path}"
    box = QMessageBox(QMessageBox.Critical, "Magic Cable could not start", text)
    box.setDetailedText(details)
    box.exec_()


def show_error_without_qt(details):
    """Last resort, when even PyQt5 can't be used (e.g. it is not installed)."""
    if sys.stderr is not None:
        print(details, file=sys.stderr)
    if sys.platform == "win32":
        import ctypes
        # The end of a traceback says the most; a message box can't show a long one.
        ctypes.windll.user32.MessageBoxW(None, details[-1500:], "Magic Cable could not start", MB_ICONERROR)


if __name__ == "__main__":
    try:
        exit_code = main()
    except Exception:
        show_error_without_qt(traceback.format_exc())
        exit_code = 1
    sys.exit(exit_code)
