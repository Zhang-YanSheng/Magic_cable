"""The tab of one instrument: enable, identifier, settings, connect and console."""

import codecs
import itertools
import logging
from functools import partial

from PyQt5.QtCore import QObject, Qt, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QCheckBox, QFormLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)

from .app_logging import TaggedLogger
from .widgets import LogConsole, StatusLight

INVALID_STYLE = "background-color: #ffcdd2;"

# Gives each tab its own logger, so each console only shows its own instrument.
tab_numbers = itertools.count(1)


def has_control_characters(text):
    for character in text:
        if character < " ":
            return True
    return False


def value_to_text(value, escaped):
    """Text shown in a line edit. With escaped=True a newline is shown as \\n."""
    if isinstance(value, str) and escaped:
        return value.encode("unicode_escape").decode("ascii")
    return str(value)


def text_to_value(text, current_value, escaped):
    """Convert the text of a line edit to the type of the current value.

    Raises ValueError if the text does not fit that type.
    """
    if isinstance(current_value, bool):
        lowered_text = text.strip().lower()
        if lowered_text in ("true", "1", "yes", "on"):
            return True
        if lowered_text in ("false", "0", "no", "off"):
            return False
        raise ValueError("expected True or False")
    if isinstance(current_value, int):
        return int(text)
    if isinstance(current_value, float):
        return float(text)
    if escaped:
        return codecs.decode(text, "unicode_escape")
    return text


def saved_to_value(saved_value, current_value):
    """Convert a value read from session.json to the type of the current value."""
    if isinstance(current_value, str):
        if not isinstance(saved_value, str):
            raise ValueError("expected text")
        return saved_value
    return text_to_value(str(saved_value), current_value, False)


class ConnectionNotifier(QObject):
    """Tells the GUI thread that an instrument's connection may have changed.

    The COM-port thread uses it after a failed relay. It has no parent widget,
    so it stays valid for the COM-port thread even while the tab is deleted.
    """

    changed = pyqtSignal()

    def __init__(self):
        super().__init__()


class InstrumentTab(QWidget):
    """The tab of one instrument."""

    # Emitted when anything the main window saves or routes on changes: the
    # identifier, the enabled box, a setting or the connection.
    changed = pyqtSignal()

    # Emitted when an error is shown or cleared (only the lights depend on it).
    errors_changed = pyqtSignal()

    def __init__(self, instrument_type, instrument_class):
        super().__init__()
        self.instrument_type = instrument_type
        self.instrument = instrument_class()
        self.identifier = ""
        self.invalid_settings = set()
        # True once an error is shown in the console, until "Clear error" is pressed.
        self.has_error = False

        # Settings such as a terminator ("\n") are shown and typed as \n.
        self.escaped_settings = set()
        for name, value in self.instrument.settings.items():
            if isinstance(value, str) and has_control_characters(value):
                self.escaped_settings.add(name)

        self.logger = logging.getLogger(f"magic_cable.instrument{next(tab_numbers)}")
        self.logger.setLevel(logging.DEBUG)  # the console shows every message
        self.log = TaggedLogger(self.logger, instrument_type)
        self.instrument.log = self.log
        self.notifier = ConnectionNotifier()
        self.notifier.changed.connect(self.on_connection_changed)

        self.enabled_checkbox = QCheckBox("Enabled")
        self.enabled_checkbox.toggled.connect(self.on_enabled_toggled)
        self.connect_button = QPushButton("Connect")
        self.connect_button.clicked.connect(self.toggle_connection)
        self.status_light = StatusLight()
        self.clear_error_button = QPushButton("Clear error")
        self.clear_error_button.setToolTip("Turn the red Error light back to green (the console text is kept)")
        self.clear_error_button.clicked.connect(self.clear_error)

        self.identifier_edit = QLineEdit()
        self.identifier_edit.setPlaceholderText("the text before ':' in COM-port messages")
        self.identifier_edit.textEdited.connect(self.on_identifier_edited)
        self.setting_edits = {}
        for name, value in self.instrument.settings.items():
            edit = QLineEdit(value_to_text(value, name in self.escaped_settings))
            edit.textEdited.connect(partial(self.on_setting_edited, name))
            self.setting_edits[name] = edit

        self.console = LogConsole()
        self.console.attach(self.logger)
        self.console.error_shown.connect(self.on_error_shown)

        top_row = QHBoxLayout()
        top_row.addWidget(self.enabled_checkbox)
        top_row.addSpacing(20)
        top_row.addWidget(QLabel(f"Type: {instrument_type}"))
        top_row.addStretch()
        top_row.addWidget(self.connect_button)
        top_row.addWidget(self.status_light)
        top_row.addWidget(self.clear_error_button)

        form = QFormLayout()
        form.addRow("identifier", self.identifier_edit)
        for name, edit in self.setting_edits.items():
            form.addRow(name, edit)
        self.settings_box = QGroupBox()
        self.settings_box.setLayout(form)

        console_box = QGroupBox("Console")
        console_layout = QVBoxLayout(console_box)
        console_layout.addWidget(self.console)

        layout = QVBoxLayout(self)
        layout.addLayout(top_row)
        layout.addWidget(self.settings_box)
        layout.addWidget(console_box, 1)

        self.set_identifier("")
        self.refresh_state()

    # ------------------------------------------------------------- session
    def load(self, saved):
        """Apply one instrument entry of session.json."""
        for name, saved_value in saved.get("settings", {}).items():
            if name not in self.instrument.settings:
                self.log.warning("ignored the saved setting %r: this instrument has no such setting",
                                 name)
                continue
            try:
                value = saved_to_value(saved_value, self.instrument.settings[name])
            except ValueError:
                self.log.warning("ignored the saved setting %s = %r: wrong type", name, saved_value)
                continue
            self.instrument.set_setting(name, value)
            self.setting_edits[name].setText(value_to_text(value, name in self.escaped_settings))
        self.identifier_edit.setText(saved.get("identifier", ""))
        self.set_identifier(self.identifier_edit.text())
        self.enabled_checkbox.setChecked(saved.get("enabled") is True)
        self.refresh_state()

    def to_session(self):
        """Return this instrument's entry for session.json."""
        return {
            "type": self.instrument_type,
            "identifier": self.identifier,
            "enabled": self.enabled_checkbox.isChecked(),
            "settings": self.instrument.get_settings(),
        }

    def title(self):
        """Text for the tab title."""
        if self.identifier == "":
            return f"new {self.instrument_type}"
        return self.identifier

    # ------------------------------------------------------------- editing
    def on_identifier_edited(self, text):
        self.set_identifier(text)
        self.changed.emit()

    def set_identifier(self, text):
        identifier = text.strip()
        if identifier == "" or ":" in identifier:
            # Keep the last valid identifier until the field is fixed.
            self.identifier_edit.setStyleSheet(INVALID_STYLE)
            self.identifier_edit.setToolTip("Required. It must not contain ':'.")
            return
        self.identifier_edit.setStyleSheet("")
        self.identifier_edit.setToolTip("")
        self.identifier = identifier
        self.log.tag = identifier

    def on_setting_edited(self, name, text):
        edit = self.setting_edits[name]
        try:
            value = text_to_value(text, self.instrument.settings[name], name in self.escaped_settings)
        except ValueError as error:
            # Keep the last valid value until the field is fixed.
            edit.setStyleSheet(INVALID_STYLE)
            edit.setToolTip(f"Not accepted: {error}")
            self.invalid_settings.add(name)
            return
        edit.setStyleSheet("")
        edit.setToolTip("")
        self.invalid_settings.discard(name)
        self.instrument.set_setting(name, value)
        self.changed.emit()

    def on_enabled_toggled(self, checked):
        if not checked:
            self.instrument.disconnect()
        self.refresh_state()
        self.changed.emit()

    # ---------------------------------------------------------- connection
    def toggle_connection(self):
        if self.instrument.connected:
            self.disconnect_instrument()
        else:
            self.connect_instrument()

    def connect_instrument(self):
        if not self.enabled_checkbox.isChecked():
            self.log.error("cannot connect: the instrument is not enabled")
            return
        if len(self.invalid_settings) > 0:
            self.log.error("cannot connect: fix the settings marked in red first")
            return
        self.log.info("connecting with settings %s", self.instrument.get_settings())
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.instrument.connect()
        except Exception as error:
            self.log.error("%s", error)
        finally:
            QApplication.restoreOverrideCursor()
        self.refresh_state()
        self.changed.emit()

    def disconnect_instrument(self):
        self.instrument.disconnect()
        self.refresh_state()
        self.changed.emit()

    def on_connection_changed(self):
        self.refresh_state()
        self.changed.emit()

    def state(self):
        """"error" (red, connected or not), "connected" (green) or "disconnected" (grey)."""
        if self.has_error:
            return "error"
        if self.instrument.connected:
            return "connected"
        return "disconnected"

    def refresh_state(self):
        """Update the light, the buttons and the setting fields."""
        self.status_light.set_state(self.state())
        if self.instrument.connected:
            self.connect_button.setText("Disconnect")
            self.settings_box.setTitle("Identifier and settings (disconnect to change the settings)")
        else:
            self.connect_button.setText("Connect")
            self.settings_box.setTitle("Identifier and settings")
        self.connect_button.setEnabled(self.enabled_checkbox.isChecked())
        self.clear_error_button.setEnabled(self.has_error)
        for edit in self.setting_edits.values():
            edit.setEnabled(not self.instrument.connected)

    # --------------------------------------------------------------- errors
    def on_error_shown(self):
        self.has_error = True
        self.refresh_state()
        self.errors_changed.emit()

    def clear_error(self):
        self.has_error = False
        self.refresh_state()
        self.errors_changed.emit()

    # ------------------------------------------------------------- relaying
    def relay(self, payload):
        """Send a payload from the COM port to the instrument.

        Called from the COM-port thread, so it must not touch any widget.
        """
        self.log.info("relay: %s", payload)
        try:
            self.instrument.write(payload)
        except Exception as error:
            self.log.error("relay failed: %s", error)
            self.notifier.changed.emit()

    def shutdown(self):
        """Disconnect the instrument and detach the console. Called when the tab is closed."""
        self.instrument.disconnect()
        self.console.stop_logging()
