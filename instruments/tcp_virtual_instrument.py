"""Generic virtual instrument reached through a TCP/IP socket.

The default settings match the legacy DMD box (localhost:10001, greeted with
"Hello, world"). Change host and port to talk to another server.
"""

import socket

from .core.base import Instrument, InstrumentError


class TCP_Virtual_Instrument(Instrument):
    """Write-only TCP client. Each message is sent followed by the terminator."""

    def __init__(self):
        super().__init__()
        self.settings["host"] = "localhost"
        self.settings["port"] = 10001
        self.settings["timeout_s"] = 2.0
        self.settings["terminator"] = "\n"           # added to every message; "" for none
        self.settings["handshake"] = "Hello, world"  # sent once on connect; "" to skip
        self.sock = None

    def _connect(self):
        address = (self.settings["host"], self.settings["port"])
        self.sock = socket.create_connection(address, timeout=self.settings["timeout_s"])
        if self.settings["handshake"]:
            self._write(self.settings["handshake"])

    def _disconnect(self):
        if self.sock is None:
            return
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # the server has already closed the connection
        self.sock.close()
        self.sock = None

    def _write(self, message):
        data = (message + self.settings["terminator"]).encode("utf-8")
        try:
            self.sock.sendall(data)
        except OSError as error:
            # Close the broken link so the UI shows the instrument as disconnected.
            self._disconnect()
            self.connected = False
            raise InstrumentError(f"connection lost: {error}")
