"""Small widgets shared by the main window and the instrument tabs."""

import html
import logging

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFontDatabase, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
                             QWidget)

from .app_logging import ConsoleLogHandler

ERROR_TEXT_COLOR = "#c62828"  # red, for error lines in the consoles

# The colour of the light in each state, as in the RF sequence builder.
STATE_COLORS = {
    "connected": "#2eaa3c",
    "disconnected": "#9e9e9e",
    "error": "#d62c2c",
}
LIGHT_BORDER_COLOR = "#555555"
LIGHT_SIZE = 14

STATE_NAMES = {
    "connected": "Connected",
    "disconnected": "Disconnected",
    "error": "Error",
}


def make_dot_icon(state):
    """Return the light of the state as an icon, for tab titles."""
    pixmap = QPixmap(LIGHT_SIZE, LIGHT_SIZE)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(LIGHT_BORDER_COLOR), 1))
    painter.setBrush(QColor(STATE_COLORS[state]))
    painter.drawEllipse(QRectF(0.5, 0.5, LIGHT_SIZE - 1, LIGHT_SIZE - 1))
    painter.end()
    return QIcon(pixmap)


class StatusLight(QWidget):
    """A round light with a word next to it, e.g. a green light and "Connected"."""

    def __init__(self):
        super().__init__()
        self.light = QLabel()
        self.light.setFixedSize(LIGHT_SIZE, LIGHT_SIZE)
        self.label = QLabel()
        # Wide enough for the longest word, so the buttons next to it don't move.
        self.label.setMinimumWidth(self.label.fontMetrics().horizontalAdvance("Disconnected") + 4)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.light)
        layout.addWidget(self.label)
        self.set_state("disconnected")

    def set_state(self, state):
        """Show the state: "connected", "disconnected" or "error"."""
        self.light.setStyleSheet(
            f"background-color: {STATE_COLORS[state]}; border-radius: {LIGHT_SIZE // 2}px;"
            f" border: 1px solid {LIGHT_BORDER_COLOR};")
        self.label.setText(STATE_NAMES[state])

    def text(self):
        """The word shown, e.g. "Connected"."""
        return self.label.text()


class LogConsole(QWidget):
    """Read-only console that shows log messages, with a Clear button.

    Errors are shown in red. It keeps the last MAX_LINES lines; older lines
    are discarded.
    """

    MAX_LINES = 1000

    # Emitted once for every ERROR (or worse) message shown.
    error_shown = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(self.MAX_LINES)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.text.clear)

        self.handler = ConsoleLogHandler()
        self.handler.signal.message.connect(self.add_message)
        self.loggers = []

        button_row = QHBoxLayout()
        button_row.addStretch()
        button_row.addWidget(self.clear_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.text)
        layout.addLayout(button_row)

    def add_message(self, text, level):
        """Add one log message. It can span several lines, e.g. a traceback."""
        if level >= logging.ERROR:
            style = f"white-space:pre; color:{ERROR_TEXT_COLOR}"
        else:
            style = "white-space:pre"
        # One block per line, so the MAX_LINES limit counts real lines.
        for line in text.split("\n"):
            self.text.appendHtml(f'<span style="{style}">{html.escape(line)}</span>')
        if level >= logging.ERROR:
            self.error_shown.emit()

    def attach(self, logger):
        """Show the messages of this logging.Logger in the console."""
        logger.addHandler(self.handler)
        self.loggers.append(logger)

    def stop_logging(self):
        """Detach from all loggers. Call this before the console is deleted."""
        for logger in self.loggers:
            logger.removeHandler(self.handler)
        self.loggers = []
        self.handler.close()

    def lines(self):
        """Return the text of the console as a list of lines (used by the tests)."""
        return self.text.toPlainText().splitlines()
