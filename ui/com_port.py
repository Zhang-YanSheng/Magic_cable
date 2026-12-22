"""Reading lines from the COM port in a background thread."""

import threading

import serial
from PyQt5.QtCore import QObject, pyqtSignal


class ComPortReader(QObject):
    """Reads lines from a serial port in a background thread.

    Each complete line is passed to handle_line, in the background thread.
    If the port stops working, the failed signal is emitted with the error text.

    The port can be a name such as "COM4", or a pyserial URL such as "loop://"
    (a loopback port, used by the tests).
    """

    failed = pyqtSignal(str)

    def __init__(self, port, baudrate, handle_line, log):
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.handle_line = handle_line
        self.log = log
        self.serial_port = None
        self.thread = None
        self.stop_requested = threading.Event()

    def open(self):
        """Open the port and start reading. Raises an exception if the port can't be opened."""
        # 8 data bits, no parity, 1 stop bit (pyserial's defaults, as in the legacy code).
        self.serial_port = serial.serial_for_url(self.port, baudrate=self.baudrate, timeout=0.1)
        self.stop_requested.clear()
        self.thread = threading.Thread(target=self.read_loop, name="COM port reader", daemon=True)
        self.thread.start()

    def close(self):
        """Stop the reading thread and close the port. Safe to call more than once."""
        self.stop_requested.set()
        if self.thread is not None:
            self.thread.join(timeout=2.0)
            self.thread = None
        if self.serial_port is not None:
            self.serial_port.close()
            self.serial_port = None

    def read_loop(self):
        buffer = b""
        while not self.stop_requested.is_set():
            try:
                data = self.serial_port.read(max(1, self.serial_port.in_waiting))
            except Exception as error:
                if not self.stop_requested.is_set():
                    self.failed.emit(str(error))
                return
            buffer = buffer + data
            while b"\n" in buffer:
                end_of_line = buffer.index(b"\n")
                line = buffer[:end_of_line].decode("utf-8", errors="replace").strip()
                buffer = buffer[end_of_line + 1:]
                if line != "":
                    self.pass_on(line)

    def pass_on(self, line):
        # One bad line must not stop the reader.
        try:
            self.handle_line(line)
        except Exception:
            self.log.exception("error while handling %r", line)
