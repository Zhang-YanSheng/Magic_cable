import pytest

from instruments import INSTRUMENT_TYPES, Instrument, InstrumentError


class Dummy(Instrument):
    def __init__(self):
        super().__init__()
        self.settings["port"] = 10001
        self.fail_connect = False
        self.fail_disconnect = False
        self.calls = []

    def _connect(self):
        self.calls.append("connect")
        if self.fail_connect:
            raise RuntimeError("boom")

    def _disconnect(self):
        self.calls.append("disconnect")
        if self.fail_disconnect:
            raise RuntimeError("stuck")

    def _write(self, message):
        self.calls.append(("write", message))


def test_get_settings_returns_a_copy():
    dummy = Dummy()
    dummy.get_settings()["port"] = 1
    assert dummy.settings["port"] == 10001


def test_set_setting():
    dummy = Dummy()
    dummy.set_setting("port", 20000)
    assert dummy.settings["port"] == 20000


def test_unknown_setting_raises_keyerror():
    with pytest.raises(KeyError):
        Dummy().set_setting("nope", 1)


def test_write_before_connect_raises():
    with pytest.raises(InstrumentError):
        Dummy().write("hello")


def test_connect_write_disconnect():
    dummy = Dummy()
    dummy.connect()
    dummy.connect()  # a second connect does nothing
    dummy.write("hello\r\n")
    dummy.disconnect()
    dummy.disconnect()  # a second disconnect does nothing
    assert dummy.calls == ["connect", ("write", "hello"), "disconnect"]
    assert not dummy.connected


def test_failed_connect_cleans_up_and_stays_disconnected():
    dummy = Dummy()
    dummy.fail_connect = True
    with pytest.raises(InstrumentError, match="boom"):
        dummy.connect()
    assert dummy.calls == ["connect", "disconnect"]
    assert not dummy.connected


def test_disconnect_never_raises():
    dummy = Dummy()
    dummy.fail_disconnect = True
    dummy.connect()
    dummy.disconnect()
    assert not dummy.connected


def test_context_manager():
    with Dummy() as dummy:
        assert dummy.connected
    assert not dummy.connected


def test_setting_change_while_connected_is_only_stored():
    dummy = Dummy()
    dummy.connect()
    dummy.set_setting("port", 1234)
    assert dummy.settings["port"] == 1234
    assert dummy.calls == ["connect"]  # nothing was sent to the device


def test_every_instrument_type_can_be_created():
    assert set(INSTRUMENT_TYPES) == {"Rigol_DSG815", "MCL_Z_Stage", "TCP_Virtual_Instrument"}
    for instrument_class in INSTRUMENT_TYPES.values():
        instrument = instrument_class()
        assert instrument.settings
        assert not instrument.connected
