"""Tests of the whole window, with a loopback COM port and a localhost TCP instrument."""

import json
import socket
import sys
import types

import pytest
from PyQt5.QtWidgets import QMessageBox

from ui.main_window import MainWindow
from ui.widgets import make_dot_icon


@pytest.fixture
def make_window(qt_app, tmp_path):
    """Return a function that opens a MainWindow using tmp_path/session.json."""
    windows = []

    def make():
        window = MainWindow(tmp_path / "session.json")
        windows.append(window)
        return window

    yield make
    for window in windows:
        window.shutdown()
        window.deleteLater()
    qt_app.processEvents()


def type_into(edit, text):
    """Put text in a line edit as if it was typed (setText alone does not emit textEdited)."""
    edit.setText(text)
    edit.textEdited.emit(text)


def add_instrument(window, instrument_type):
    for action in window.add_button.menu().actions():
        if action.data() == instrument_type:
            action.trigger()
    return window.tabs.currentWidget()


def add_tcp_instrument(window, port):
    tab = add_instrument(window, "TCP_Virtual_Instrument")
    type_into(tab.identifier_edit, "DMD")
    type_into(tab.setting_edits["host"], "127.0.0.1")
    type_into(tab.setting_edits["port"], str(port))
    return tab


def console_contains(console, text):
    for line in console.lines():
        if text in line:
            return True
    return False


def test_starts_with_only_the_main_tab(make_window):
    window = make_window()
    assert window.tabs.count() == 1
    assert window.tabs.tabText(0) == "Main"
    assert window.port_combo.currentText() == "COM4"
    assert window.baud_combo.currentText() == "9600"
    assert not window.delete_button.isEnabled()


def test_refresh_lists_the_visa_devices(make_window, monkeypatch):
    addresses = ("USB0::0x1AB1::0x099C::DSG8A231500098::INSTR", "ASRL6::INSTR")
    fake_manager = types.SimpleNamespace(list_resources=lambda: addresses)
    fake_pyvisa = types.SimpleNamespace(ResourceManager=lambda: fake_manager)
    monkeypatch.setitem(sys.modules, "pyvisa", fake_pyvisa)
    window = make_window()
    assert window.visa_list.toPlainText() == ""
    window.refresh_visa_button.click()
    assert window.visa_list.toPlainText().splitlines() == list(addresses)
    assert window.visa_status.text() == "2 devices found."


def test_visa_refresh_without_pyvisa_shows_an_error(make_window, monkeypatch, wait_until):
    monkeypatch.setitem(sys.modules, "pyvisa", None)  # makes "import pyvisa" fail
    window = make_window()
    window.refresh_visa_button.click()
    assert window.visa_list.toPlainText() == ""
    assert "Could not list" in window.visa_status.text()
    assert wait_until(lambda: console_contains(window.main_console, "could not list the VISA devices"))


def tab_icon_is(window, tab, state):
    """True if the tab's icon is the LED of the given state."""
    shown = window.tabs.tabIcon(window.tabs.indexOf(tab)).pixmap(14, 14).toImage()
    expected = make_dot_icon(state).pixmap(14, 14).toImage()
    return shown == expected


def test_light_shows_connected_error_or_disconnected(make_window, server, wait_until):
    window = make_window()
    tab = add_tcp_instrument(window, server.port)
    assert tab.status_light.text() == "Disconnected"
    assert tab_icon_is(window, tab, "disconnected")
    assert not tab.clear_error_button.isEnabled()

    tab.enabled_checkbox.setChecked(True)
    tab.connect_button.click()
    assert tab.status_light.text() == "Connected"
    assert tab_icon_is(window, tab, "connected")

    # An error while connected: red, and the instrument stays connected.
    tab.log.error("something went wrong")
    assert wait_until(lambda: tab.status_light.text() == "Error")
    assert tab.instrument.connected
    assert tab_icon_is(window, tab, "error")
    assert tab.clear_error_button.isEnabled()

    tab.clear_error_button.click()
    assert tab.status_light.text() == "Connected"
    assert tab_icon_is(window, tab, "connected")
    assert not tab.clear_error_button.isEnabled()
    assert console_contains(tab.console, "something went wrong")  # the console text is kept

    # An error while disconnected is red too.
    tab.connect_button.click()
    assert tab.status_light.text() == "Disconnected"
    type_into(tab.setting_edits["port"], "abc")
    tab.connect_button.click()  # refused: logs an error
    assert not tab.instrument.connected
    assert tab.status_light.text() == "Error"
    assert tab_icon_is(window, tab, "error")

    tab.clear_error_button.click()
    assert tab.status_light.text() == "Disconnected"
    assert tab_icon_is(window, tab, "disconnected")


def test_connect_all_and_disconnect_all(make_window, server):
    window = make_window()
    working = add_tcp_instrument(window, server.port)
    working.enabled_checkbox.setChecked(True)

    probe = socket.create_server(("127.0.0.1", 0))
    closed_port = probe.getsockname()[1]
    probe.close()  # nothing listens on this port now
    failing = add_tcp_instrument(window, closed_port)
    type_into(failing.identifier_edit, "BROKEN")
    failing.enabled_checkbox.setChecked(True)

    not_enabled = add_tcp_instrument(window, server.port)
    type_into(not_enabled.identifier_edit, "OFF")

    window.connect_all_button.click()
    assert working.instrument.connected
    assert not failing.instrument.connected  # it failed, but the others were still tried
    assert failing.status_light.text() == "Error"
    assert not not_enabled.instrument.connected
    assert not console_contains(not_enabled.console, "connecting")  # not even tried
    assert console_contains(window.main_console, "1 of 2 enabled instruments are connected")

    window.disconnect_all_button.click()
    assert not working.instrument.connected
    assert working.status_light.text() == "Disconnected"


def test_new_tab_title_follows_the_identifier(make_window):
    window = make_window()
    tab = add_instrument(window, "TCP_Virtual_Instrument")
    assert window.tabs.tabText(1) == "new TCP_Virtual_Instrument"
    type_into(tab.identifier_edit, "DMD")
    assert window.tabs.tabText(1) == "DMD"
    type_into(tab.identifier_edit, "bad:name")
    assert tab.identifier == "DMD"  # the last valid identifier is kept


def test_connect_is_only_possible_when_enabled(make_window, server):
    window = make_window()
    tab = add_tcp_instrument(window, server.port)
    assert not tab.connect_button.isEnabled()
    tab.enabled_checkbox.setChecked(True)
    assert tab.connect_button.isEnabled()
    tab.connect_button.click()
    assert tab.instrument.connected
    assert tab.status_light.text().endswith("Connected")
    assert not tab.setting_edits["port"].isEnabled()  # settings are locked while connected

    tab.enabled_checkbox.setChecked(False)  # disabling disconnects
    assert not tab.instrument.connected
    assert not tab.connect_button.isEnabled()


def test_invalid_setting_is_marked_and_blocks_connect(make_window, wait_until):
    window = make_window()
    tab = add_tcp_instrument(window, 10001)
    type_into(tab.setting_edits["port"], "abc")
    assert "port" in tab.invalid_settings
    assert tab.instrument.settings["port"] == 10001
    tab.enabled_checkbox.setChecked(True)
    tab.connect_button.click()
    assert not tab.instrument.connected
    assert wait_until(lambda: console_contains(tab.console, "fix the settings marked in red"))


def test_line_from_com_port_is_relayed_to_the_instrument(make_window, server, wait_until):
    window = make_window()
    tab = add_tcp_instrument(window, server.port)
    tab.enabled_checkbox.setChecked(True)
    tab.connect_button.click()

    window.port_combo.setCurrentText("loop://")  # pyserial loopback: what is written is read back
    window.com_connect_button.click()
    assert window.com_reader is not None
    assert window.com_light.text().endswith("Connected")

    window.com_reader.serial_port.write(b"DMD:arm\r\nRF_AG:FREQ 1MHz\n")
    assert server.wait_for_lines(2) == ["Hello, world", "arm"]
    assert wait_until(lambda: console_contains(tab.console, "relay: arm"))
    assert wait_until(lambda: console_contains(window.main_console, "received: DMD:arm"))
    assert wait_until(lambda: console_contains(window.main_console, "'RF_AG'"))


def test_com_port_that_cannot_be_opened_shows_an_error(make_window, wait_until):
    window = make_window()
    window.port_combo.setCurrentText("COM_DOES_NOT_EXIST")
    window.com_connect_button.click()
    assert window.com_reader is None
    assert window.com_light.text().endswith("Error")
    assert wait_until(lambda: console_contains(window.main_console, "cannot open COM_DOES_NOT_EXIST"))


def test_session_is_saved_and_restored(make_window, server, tmp_path):
    window = make_window()
    tab = add_tcp_instrument(window, server.port)
    tab.enabled_checkbox.setChecked(True)
    window.port_combo.setCurrentText("loop://")
    window.baud_combo.setCurrentText("19200")
    window.shutdown()

    saved = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    assert saved["com_port"] == {"port": "loop://", "baudrate": "19200"}
    assert saved["instruments"][0]["type"] == "TCP_Virtual_Instrument"
    assert saved["instruments"][0]["identifier"] == "DMD"
    assert saved["instruments"][0]["enabled"] is True
    assert saved["instruments"][0]["settings"]["port"] == server.port

    restored = make_window()
    assert restored.tabs.count() == 2
    assert restored.tabs.tabText(1) == "DMD"
    restored_tab = restored.tabs.widget(1)
    assert restored_tab.identifier == "DMD"
    assert restored_tab.enabled_checkbox.isChecked()
    assert restored_tab.instrument.settings["port"] == server.port
    assert restored_tab.setting_edits["port"].text() == str(server.port)
    assert restored_tab.setting_edits["terminator"].text() == "\\n"
    assert not restored_tab.instrument.connected  # nothing connects by itself
    assert restored.port_combo.currentText() == "loop://"
    assert restored.baud_combo.currentText() == "19200"


def test_broken_session_file_is_kept_aside(make_window, tmp_path, wait_until):
    (tmp_path / "session.json").write_text("{broken", encoding="utf-8")
    window = make_window()
    assert window.tabs.count() == 1
    assert (tmp_path / "session.broken.json").exists()
    assert wait_until(lambda: console_contains(window.main_console, "could not read"))


def test_delete_instrument(make_window, server, monkeypatch, tmp_path):
    monkeypatch.setattr(QMessageBox, "question", lambda *arguments: QMessageBox.Yes)
    window = make_window()
    tab = add_tcp_instrument(window, server.port)
    tab.enabled_checkbox.setChecked(True)
    tab.connect_button.click()
    assert window.delete_button.isEnabled()

    window.delete_button.click()
    assert window.tabs.count() == 1
    assert not tab.instrument.connected
    assert window.router.routes == {}
    saved = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    assert saved["instruments"] == []


def test_closing_the_window_releases_everything(make_window, server):
    window = make_window()
    tab = add_tcp_instrument(window, server.port)
    tab.enabled_checkbox.setChecked(True)
    tab.connect_button.click()
    window.port_combo.setCurrentText("loop://")
    window.com_connect_button.click()

    window.close()
    assert window.com_reader is None
    assert not tab.instrument.connected
    assert tab.instrument.sock is None
    assert tab.logger.handlers == []  # the console no longer receives messages
