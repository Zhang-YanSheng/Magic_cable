"""Logging for the UI: the log file of the run, the on-screen consoles and crash logging."""

import logging
import sys
import threading
from datetime import datetime

from PyQt5.QtCore import QObject, pyqtSignal

FILE_FORMAT = "%(asctime)s %(levelname)-8s %(message)s"
CONSOLE_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-8s %(message)s"
CONSOLE_TIME_FORMAT = "%H:%M:%S"


def setup_logging(log_folder):
    """Send every message of this run to a new file in log_folder. Returns the path of the file."""
    log_folder.mkdir(exist_ok=True)
    file_name = datetime.now().strftime("magic_cable_%Y-%m-%d_%H-%M-%S.log")
    log_path = log_folder / file_name
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(FILE_FORMAT))

    # Other libraries (e.g. pyvisa) log INFO and above. The UI's own loggers set
    # themselves to DEBUG, so all of their messages reach the file.
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(file_handler)

    # Warnings and errors also go to the terminal, if the program was started from
    # one (with pythonw, which the launcher uses, there is none).
    if sys.stderr is not None:
        terminal_handler = logging.StreamHandler()
        terminal_handler.setLevel(logging.WARNING)
        terminal_handler.setFormatter(logging.Formatter(FILE_FORMAT))
        root_logger.addHandler(terminal_handler)
    return log_path


def install_exception_hooks(log):
    """Log uncaught exceptions. Without this, PyQt5 aborts the program on any error in a slot."""

    def log_exception(exception_type, exception, traceback):
        log.error("uncaught exception", exc_info=(exception_type, exception, traceback))

    def log_thread_exception(arguments):
        log_exception(arguments.exc_type, arguments.exc_value, arguments.exc_traceback)

    sys.excepthook = log_exception
    threading.excepthook = log_thread_exception


class TaggedLogger(logging.LoggerAdapter):
    """A logger that starts every message with a tag, e.g. "[RF_RIGOL] connected".

    The tag tells apart the messages of different instruments in the log file.
    Change it by assigning to .tag.
    """

    def __init__(self, logger, tag):
        super().__init__(logger, {})
        self.tag = tag

    def process(self, message, keyword_arguments):
        return f"[{self.tag}] {message}", keyword_arguments


class LogSignal(QObject):
    """Carries formatted log messages, with their level, to the GUI thread."""

    message = pyqtSignal(str, int)

    def __init__(self):
        super().__init__()


class ConsoleLogHandler(logging.Handler):
    """Logging handler that sends each message to an on-screen console.

    It can be used from any thread: the text reaches the console through a Qt
    signal, which Qt delivers in the GUI thread.
    """

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.setFormatter(logging.Formatter(CONSOLE_FORMAT, CONSOLE_TIME_FORMAT))
        self.signal = LogSignal()

    def emit(self, record):
        try:
            self.signal.message.emit(self.format(record), record.levelno)
        except Exception:
            self.handleError(record)
