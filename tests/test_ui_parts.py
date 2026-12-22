"""Tests of the UI parts that can be checked without the main window."""

import logging

import pytest
from PyQt5.QtGui import QIcon

import magic_cable
from ui.instrument_tab import saved_to_value, text_to_value, value_to_text
from ui.router import Router
from ui.session import load_session, save_session
from ui.splash import StartupSplash
from ui.widgets import LogConsole, StatusLight


@pytest.mark.parametrize("text, current_value, expected", [
    ("5000", 1, 5000),
    ("352.288", 1.0, 352.288),
    ("false", True, False),
    ("On", False, True),
    ("C:\\new\\Madlib.dll", "", "C:\\new\\Madlib.dll"),  # backslashes in plain text are kept
])
def test_text_to_value(text, current_value, expected):
    value = text_to_value(text, current_value, False)
    assert value == expected
    assert type(value) is type(expected)


@pytest.mark.parametrize("text, current_value", [("abc", 1), ("5.5", 1), ("maybe", True)])
def test_text_to_value_rejects_wrong_types(text, current_value):
    with pytest.raises(ValueError):
        text_to_value(text, current_value, False)


def test_escaped_settings_show_control_characters_as_text():
    assert value_to_text("\r\n", True) == "\\r\\n"
    assert text_to_value("\\r\\n", "\n", True) == "\r\n"


def test_saved_to_value():
    assert saved_to_value(400, 1.0) == 400.0
    assert type(saved_to_value(400, 1.0)) is float
    with pytest.raises(ValueError):
        saved_to_value(5, "text")
    with pytest.raises(ValueError):
        saved_to_value("abc", 1)


class FakeTarget:
    def __init__(self):
        self.payloads = []

    def relay(self, payload):
        self.payloads.append(payload)


def test_router_relays_the_text_after_the_first_colon():
    router = Router(logging.getLogger("test.router"))
    target = FakeTarget()
    router.set_routes({"DMD": [target]})
    router.handle_line("DMD:load:3")
    router.handle_line(" DMD :arm")
    assert target.payloads == ["load:3", "arm"]


def test_router_sends_to_every_instrument_with_the_identifier():
    router = Router(logging.getLogger("test.router"))
    first = FakeTarget()
    second = FakeTarget()
    router.set_routes({"RF": [first, second]})
    router.handle_line("RF:OUTP ON")
    assert first.payloads == ["OUTP ON"]
    assert second.payloads == ["OUTP ON"]


def test_router_ignores_unknown_and_malformed_lines(caplog):
    router = Router(logging.getLogger("test.router"))
    target = FakeTarget()
    router.set_routes({"DMD": [target]})
    with caplog.at_level(logging.INFO, logger="test.router"):
        router.handle_line("RF_AG:FREQ 1MHz")
        router.handle_line("no separator")
    assert target.payloads == []
    assert "no enabled instrument has the identifier 'RF_AG'" in caplog.text
    assert "no ':'" in caplog.text


def test_session_round_trip(tmp_path):
    path = tmp_path / "session.json"
    assert load_session(path) == {}
    save_session(path, {"instruments": [{"type": "MCL_Z_Stage"}]})
    assert load_session(path) == {"instruments": [{"type": "MCL_Z_Stage"}]}
    assert not (tmp_path / "session.json.tmp").exists()


def test_broken_session_file_raises_value_error(tmp_path):
    path = tmp_path / "session.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        load_session(path)


def line_color(console, line_number):
    block = console.text.document().findBlockByNumber(line_number)
    return block.begin().fragment().charFormat().foreground().color().name()


def test_console_shows_errors_in_red(qt_app):
    console = LogConsole()
    logger = logging.getLogger("test.console_colors")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    console.attach(logger)
    errors_shown = []
    console.error_shown.connect(lambda: errors_shown.append(True))

    logger.info("before")
    logger.error("first line\nsecond line")
    logger.info("after")

    lines = console.lines()
    assert len(lines) == 4
    assert lines[1].endswith("first line")
    assert "ERROR    " in lines[1]  # the spacing of the message is kept
    assert lines[2] == "second line"
    assert line_color(console, 0) != "#c62828"
    assert line_color(console, 1) == "#c62828"
    assert line_color(console, 2) == "#c62828"
    assert line_color(console, 3) != "#c62828"  # red does not spill over to later lines
    assert errors_shown == [True]
    console.stop_logging()


def test_console_keeps_the_last_1000_lines(qt_app):
    console = LogConsole()
    logger = logging.getLogger("test.console")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    console.attach(logger)
    for number in range(1500):
        logger.info("line %d", number)
    qt_app.processEvents()
    lines = console.lines()
    assert len(lines) == 1000
    assert lines[0].endswith("line 500")
    assert lines[-1].endswith("line 1499")

    console.clear_button.click()
    assert console.lines() == []

    console.stop_logging()
    assert logger.handlers == []


def test_status_light_shows_each_state(qt_app):
    light = StatusLight()
    assert light.text() == "Disconnected"
    light.set_state("connected")
    assert light.text() == "Connected"
    assert "#2eaa3c" in light.light.styleSheet()
    light.set_state("error")
    assert light.text() == "Error"
    assert "#d62c2c" in light.light.styleSheet()


def test_app_icon_has_every_size(qt_app):
    icon = QIcon(str(magic_cable.ICON_PATH))
    assert not icon.isNull()
    sizes = []
    for size in icon.availableSizes():
        sizes.append(size.width())
    assert 16 in sizes
    assert 256 in sizes


def test_splash_shows_the_progress(qt_app):
    splash = StartupSplash(magic_cable.ICON_PATH)
    splash.show_status("Loading the instruments...")
    assert splash.message() == "Loading the instruments..."
    assert splash.pixmap().width() == 460
    splash.close()
