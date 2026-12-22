"""The main window: COM port settings, the Main tab, one tab per instrument, session saving
and clean exit."""

import logging
import os

import serial.tools.list_ports
from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtGui import QFontDatabase, QIntValidator
from PyQt5.QtWidgets import (QApplication, QComboBox, QGroupBox, QHBoxLayout, QLabel, QMainWindow,
                             QMenu, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget,
                             QVBoxLayout, QWidget)

from instruments import INSTRUMENT_TYPES, list_visa_resources
from .app_logging import TaggedLogger
from .com_port import ComPortReader
from .instrument_tab import InstrumentTab
from .router import Router
from .session import load_session, save_session
from .widgets import LogConsole, StatusLight, make_dot_icon

BAUD_RATES = ["9600", "19200", "38400", "57600", "115200"]
DEFAULT_PORT = "COM4"
DEFAULT_BAUD_RATE = "9600"


class MainWindow(QMainWindow):
    """The Magic Cable window. The first tab ("Main") lists the VISA devices and shows the
    COM-port and program messages; each other tab is an instrument."""

    def __init__(self, session_path):
        super().__init__()
        self.setWindowTitle("Magic Cable")
        self.resize(900, 750)
        self.session_path = session_path
        self.loading_session = True  # no saving until the saved session has been loaded
        self.has_shut_down = False
        self.com_reader = None
        self.app_log = TaggedLogger(logging.getLogger("magic_cable.app"), "APP")
        self.com_log = TaggedLogger(logging.getLogger("magic_cable.com"), "COM")
        self.app_log.logger.setLevel(logging.DEBUG)  # the console shows every message
        self.com_log.logger.setLevel(logging.DEBUG)
        self.router = Router(self.com_log)

        top_row = QHBoxLayout()
        top_row.addWidget(self.build_com_port_box(), 1)
        top_row.addWidget(self.build_instruments_box())

        self.main_console = LogConsole()
        self.main_console.attach(self.app_log.logger)
        self.main_console.attach(self.com_log.logger)
        console_box = QGroupBox("Console")
        console_layout = QVBoxLayout(console_box)
        console_layout.addWidget(QLabel(
            "Every line received on the COM port, lines that could not be relayed, "
            "and program messages."))
        console_layout.addWidget(self.main_console)

        # The Main tab: VISA devices in the top half, the console in the bottom half.
        self.main_tab = QWidget()
        main_tab_layout = QVBoxLayout(self.main_tab)
        main_tab_layout.addWidget(self.build_visa_box(), 1)
        main_tab_layout.addWidget(console_box, 1)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.main_tab, "Main")
        self.tabs.currentChanged.connect(self.on_current_tab_changed)

        central_widget = QWidget()
        layout = QVBoxLayout(central_widget)
        layout.addLayout(top_row)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central_widget)

        self.load_saved_session()
        self.refresh_com_state()
        self.on_current_tab_changed()

    def build_com_port_box(self):
        self.port_combo = QComboBox()
        self.port_combo.setEditable(True)
        self.port_combo.setMinimumWidth(120)
        self.refresh_ports_button = QPushButton("Refresh")
        self.refresh_ports_button.setToolTip("Look for COM ports again")
        self.refresh_ports_button.clicked.connect(self.refresh_ports)
        self.baud_combo = QComboBox()
        self.baud_combo.setEditable(True)
        self.baud_combo.addItems(BAUD_RATES)
        self.baud_combo.setValidator(QIntValidator(1, 10000000))
        self.com_connect_button = QPushButton("Connect")
        self.com_connect_button.clicked.connect(self.toggle_com_port)
        self.com_light = StatusLight()
        self.refresh_ports()
        self.port_combo.currentTextChanged.connect(self.save)
        self.baud_combo.currentTextChanged.connect(self.save)

        box = QGroupBox("COM port")
        layout = QHBoxLayout(box)
        layout.addWidget(QLabel("Port"))
        layout.addWidget(self.port_combo)
        layout.addWidget(self.refresh_ports_button)
        layout.addSpacing(10)
        layout.addWidget(QLabel("Baud rate"))
        layout.addWidget(self.baud_combo)
        layout.addStretch()
        layout.addWidget(self.com_connect_button)
        layout.addWidget(self.com_light)
        return box

    def build_instruments_box(self):
        add_menu = QMenu(self)
        for instrument_type in INSTRUMENT_TYPES:
            action = add_menu.addAction(instrument_type)
            action.setData(instrument_type)
        add_menu.triggered.connect(self.on_add_menu_triggered)
        self.add_button = QPushButton("Add")
        self.add_button.setToolTip("Add an instrument")
        self.add_button.setMenu(add_menu)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setToolTip("Delete the instrument of the current tab")
        self.delete_button.clicked.connect(self.delete_current_instrument)
        self.connect_all_button = QPushButton("Connect all")
        self.connect_all_button.setToolTip("Connect every enabled instrument, one after the other")
        self.connect_all_button.clicked.connect(self.connect_all_instruments)
        self.disconnect_all_button = QPushButton("Disconnect all")
        self.disconnect_all_button.setToolTip("Disconnect every connected instrument, one after the other")
        self.disconnect_all_button.clicked.connect(self.disconnect_all_instruments)

        box = QGroupBox("Instruments")
        layout = QHBoxLayout(box)
        layout.addWidget(self.add_button)
        layout.addWidget(self.delete_button)
        layout.addSpacing(10)
        layout.addWidget(self.connect_all_button)
        layout.addWidget(self.disconnect_all_button)
        return box

    def build_visa_box(self):
        self.visa_list = QPlainTextEdit()
        self.visa_list.setReadOnly(True)
        self.visa_list.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.visa_list.setPlaceholderText("Click Refresh to list the VISA devices.")
        self.visa_status = QLabel("")
        self.refresh_visa_button = QPushButton("Refresh")
        self.refresh_visa_button.setToolTip("Ask the VISA library for the devices it can see")
        self.refresh_visa_button.clicked.connect(self.refresh_visa_devices)

        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self.visa_status, 1)
        bottom_row.addWidget(self.refresh_visa_button)

        box = QGroupBox("VISA devices")
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel(
            "The addresses of the VISA devices this PC can see. Select one and copy it "
            "(Ctrl+C) into the resource setting of an instrument."))
        layout.addWidget(self.visa_list)
        layout.addLayout(bottom_row)
        return box

    # --------------------------------------------------------- VISA devices
    def refresh_visa_devices(self):
        """List the VISA devices. This can take a few seconds."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            resources = list_visa_resources()
        except Exception as error:
            self.visa_list.setPlainText("")
            self.visa_status.setText("Could not list the VISA devices (see the console).")
            self.app_log.error("could not list the VISA devices: %s", error)
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.visa_list.setPlainText("\n".join(resources))
        if len(resources) == 1:
            self.visa_status.setText("1 device found.")
        else:
            self.visa_status.setText(f"{len(resources)} devices found.")
        self.app_log.info("found %d VISA devices: %s", len(resources), ", ".join(resources))

    # ------------------------------------------------------------- COM port
    def refresh_ports(self):
        typed_port = self.port_combo.currentText()
        self.port_combo.clear()
        for port in serial.tools.list_ports.comports():
            self.port_combo.addItem(port.device)
        self.port_combo.setCurrentText(typed_port)

    def toggle_com_port(self):
        if self.com_reader is None:
            self.connect_com_port()
        else:
            self.disconnect_com_port()

    def connect_com_port(self):
        port = self.port_combo.currentText().strip()
        try:
            baudrate = int(self.baud_combo.currentText())
        except ValueError:
            self.com_log.error("the baud rate must be a whole number")
            self.show_com_error()
            return
        reader = ComPortReader(port, baudrate, self.router.handle_line, self.com_log)
        try:
            reader.open()
        except Exception as error:
            self.com_log.error("cannot open %s: %s", port, error)
            self.show_com_error()
            return
        reader.failed.connect(self.on_com_port_failed)
        self.com_reader = reader
        self.com_log.info("opened %s at %d baud", port, baudrate)
        self.refresh_com_state()
        self.save()

    def disconnect_com_port(self):
        if self.com_reader is None:
            return
        self.com_reader.close()
        self.com_reader = None
        self.com_log.info("closed the COM port")
        self.refresh_com_state()

    def on_com_port_failed(self, message):
        self.com_log.error("the COM port stopped working: %s", message)
        self.disconnect_com_port()
        self.show_com_error()

    def refresh_com_state(self):
        if self.com_reader is None:
            self.com_light.set_state("disconnected")
            self.com_connect_button.setText("Connect")
            self.tabs.setTabIcon(0, make_dot_icon("disconnected"))
        else:
            self.com_light.set_state("connected")
            self.com_connect_button.setText("Disconnect")
            self.tabs.setTabIcon(0, make_dot_icon("connected"))
        # The port can only be changed while it is closed.
        port_is_closed = self.com_reader is None
        self.port_combo.setEnabled(port_is_closed)
        self.baud_combo.setEnabled(port_is_closed)
        self.refresh_ports_button.setEnabled(port_is_closed)

    def show_com_error(self):
        self.com_light.set_state("error")
        self.tabs.setTabIcon(0, make_dot_icon("error"))

    # ---------------------------------------------------------- instruments
    def instrument_tabs(self):
        tabs = []
        for index in range(1, self.tabs.count()):
            tabs.append(self.tabs.widget(index))
        return tabs

    def on_add_menu_triggered(self, action):
        tab = self.add_instrument_tab(action.data())
        self.tabs.setCurrentWidget(tab)
        tab.identifier_edit.setFocus()
        self.on_instruments_changed()

    def add_instrument_tab(self, instrument_type):
        tab = InstrumentTab(instrument_type, INSTRUMENT_TYPES[instrument_type])
        tab.changed.connect(self.on_instruments_changed)
        tab.errors_changed.connect(self.update_tab_titles)
        self.tabs.addTab(tab, tab.title())
        return tab

    def delete_current_instrument(self):
        tab = self.tabs.currentWidget()
        if tab is self.main_tab:
            return
        answer = QMessageBox.question(
            self, "Delete instrument",
            f"Delete {tab.title()}? It will be disconnected and its settings removed.")
        if answer != QMessageBox.Yes:
            return
        self.tabs.removeTab(self.tabs.indexOf(tab))
        self.update_routes()  # stop relaying to it before it disconnects
        tab.shutdown()
        tab.deleteLater()
        self.app_log.info("deleted instrument %s", tab.title())
        self.save()

    def connect_all_instruments(self):
        """Connect every enabled instrument that is not connected yet, in tab order.

        An instrument that fails to connect is skipped; its console shows why.
        """
        enabled_tabs = []
        for tab in self.instrument_tabs():
            if tab.enabled_checkbox.isChecked():
                enabled_tabs.append(tab)
        for tab in enabled_tabs:
            if not tab.instrument.connected:
                tab.connect_instrument()

        connected_count = 0
        for tab in enabled_tabs:
            if tab.instrument.connected:
                connected_count = connected_count + 1
        if connected_count < len(enabled_tabs):
            self.app_log.warning("connect all: %d of %d enabled instruments are connected",
                                 connected_count, len(enabled_tabs))
        else:
            self.app_log.info("connect all: %d of %d enabled instruments are connected",
                              connected_count, len(enabled_tabs))

    def disconnect_all_instruments(self):
        """Disconnect every connected instrument, in tab order."""
        for tab in self.instrument_tabs():
            if tab.instrument.connected:
                tab.disconnect_instrument()
        self.app_log.info("disconnect all: all instruments are disconnected")

    def on_instruments_changed(self):
        self.update_routes()
        self.update_tab_titles()
        self.save()

    def update_routes(self):
        """Tell the router which enabled instrument belongs to which identifier."""
        routes = {}
        for tab in self.instrument_tabs():
            if tab.enabled_checkbox.isChecked() and tab.identifier != "":
                if tab.identifier not in routes:
                    routes[tab.identifier] = []
                routes[tab.identifier].append(tab)
        self.router.set_routes(routes)

    def update_tab_titles(self):
        for index in range(1, self.tabs.count()):
            tab = self.tabs.widget(index)
            self.tabs.setTabText(index, tab.title())
            self.tabs.setTabToolTip(index, tab.instrument_type)
            # The same colour as the light in the tab.
            self.tabs.setTabIcon(index, make_dot_icon(tab.state()))

    def on_current_tab_changed(self):
        self.delete_button.setEnabled(self.tabs.currentWidget() is not self.main_tab)
        self.save()

    # -------------------------------------------------------------- session
    def session_data(self):
        instruments = []
        for tab in self.instrument_tabs():
            instruments.append(tab.to_session())
        return {
            "com_port": {
                "port": self.port_combo.currentText(),
                "baudrate": self.baud_combo.currentText(),
            },
            "instruments": instruments,
            "current_tab": self.tabs.currentIndex(),
            "window_geometry": bytes(self.saveGeometry().toHex()).decode("ascii"),
        }

    def save(self):
        """Write session.json. Called after every change, so nothing is lost after a crash."""
        if self.loading_session:
            return
        try:
            save_session(self.session_path, self.session_data())
        except OSError as error:
            self.app_log.error("could not save the session to %s: %s", self.session_path, error)

    def load_saved_session(self):
        try:
            session = load_session(self.session_path)
        except (OSError, ValueError) as error:
            session = {}
            self.app_log.error("could not read %s: %s", self.session_path, error)
            self.keep_broken_session_file()

        try:
            com_port = session.get("com_port", {})
            self.port_combo.setCurrentText(str(com_port.get("port", DEFAULT_PORT)))
            self.baud_combo.setCurrentText(str(com_port.get("baudrate", DEFAULT_BAUD_RATE)))
            for saved_instrument in session.get("instruments", []):
                self.load_instrument(saved_instrument)
            self.update_routes()
            self.update_tab_titles()
            self.tabs.setCurrentIndex(session.get("current_tab", 0))
            if "window_geometry" in session:
                self.restoreGeometry(QByteArray.fromHex(session["window_geometry"].encode("ascii")))
        except Exception:
            self.app_log.exception("part of the saved session could not be loaded")
        finally:
            self.loading_session = False
        if self.session_path.exists():
            self.app_log.info("loaded the session from %s", self.session_path)

    def load_instrument(self, saved_instrument):
        instrument_type = saved_instrument.get("type")
        if instrument_type not in INSTRUMENT_TYPES:
            self.app_log.warning("skipped a saved instrument of unknown type %r", instrument_type)
            return
        tab = self.add_instrument_tab(instrument_type)
        tab.load(saved_instrument)

    def keep_broken_session_file(self):
        """Rename an unreadable session.json, so it is not overwritten and can be inspected."""
        broken_path = self.session_path.with_name("session.broken.json")
        try:
            os.replace(self.session_path, broken_path)
            self.app_log.error("it was renamed to %s; starting with an empty session", broken_path)
        except OSError as error:
            self.app_log.error("could not rename it: %s", error)

    # ------------------------------------------------------------ clean exit
    def closeEvent(self, event):
        self.shutdown()
        event.accept()

    def shutdown(self):
        """Save the session and release everything. Safe to call more than once."""
        if self.has_shut_down:
            return
        self.has_shut_down = True
        self.app_log.info("shutting down")
        self.save()
        self.disconnect_com_port()  # stop relaying before the instruments disconnect
        for tab in self.instrument_tabs():
            tab.shutdown()
        self.main_console.stop_logging()
        self.app_log.info("shut down cleanly")  # still written to the log file
