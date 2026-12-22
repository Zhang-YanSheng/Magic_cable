"""Test helpers shared by several test files."""

import os
import socket
import threading
import time

import pytest


@pytest.fixture(scope="session")
def qt_app():
    """A QApplication that draws nothing on screen, for the UI tests."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication

    application = QApplication.instance()
    if application is None:
        application = QApplication([])
    return application


@pytest.fixture
def wait_until(qt_app):
    """Return a function that runs the Qt event loop until a condition is true (or 2 s pass)."""

    def wait(condition):
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            qt_app.processEvents()
            if condition():
                return True
            time.sleep(0.01)
        return False

    return wait


class LineServer:
    """Small localhost server that records every line it receives."""

    def __init__(self):
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.lines = []
        self.connection = None
        self.client_connected = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        try:
            self.connection = self.listener.accept()[0]
        except OSError:
            return  # closed before a client connected
        self.client_connected.set()
        buffer = b""
        try:
            while True:
                data = self.connection.recv(4096)
                if not data:
                    return
                buffer = buffer + data
                while b"\n" in buffer:
                    end_of_line = buffer.index(b"\n")
                    self.lines.append(buffer[:end_of_line].decode())
                    buffer = buffer[end_of_line + 1:]
        except OSError:
            return

    def wait_for_lines(self, count):
        deadline = time.monotonic() + 2.0
        while len(self.lines) < count and time.monotonic() < deadline:
            time.sleep(0.01)
        return self.lines

    def close(self):
        if self.connection is not None:
            self.connection.close()
        self.listener.close()


@pytest.fixture
def server():
    line_server = LineServer()
    yield line_server
    line_server.close()
