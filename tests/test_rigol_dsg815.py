import sys
import types

import pytest

from instruments import InstrumentError, Rigol_DSG815


class FakeResource:
    """Records every command instead of talking to a real generator."""

    def __init__(self):
        self.log = []
        self.fail_on = set()
        self.address = None
        self.timeout = None
        self.closed = False

    def write(self, message):
        self.log.append(message)
        if message in self.fail_on:
            raise RuntimeError(f"VISA error on {message}")

    def query(self, message):
        self.log.append(message)
        replies = {
            "*IDN?": "Rigol Technologies,DSG815,DSG8A231500098,00.01.07\n",
            "FM:DEV?": "250000\n",
            "OUTP?": "0\n",
        }
        return replies[message]

    def close(self):
        self.closed = True


class FakeResourceManager:
    def __init__(self, resource):
        self.resource = resource

    def open_resource(self, address):
        self.resource.address = address
        return self.resource


@pytest.fixture
def resource(monkeypatch):
    """Replace pyvisa with a fake whose ResourceManager hands out one FakeResource."""
    resource = FakeResource()
    manager = FakeResourceManager(resource)
    fake_pyvisa = types.SimpleNamespace(ResourceManager=lambda: manager)
    monkeypatch.setitem(sys.modules, "pyvisa", fake_pyvisa)
    return resource


def test_connect_sequence_matches_legacy(resource):
    rigol = Rigol_DSG815()
    rigol.connect()
    assert resource.address == "USB0::0x1AB1::0x099C::DSG8A231500098::INSTR"
    assert resource.timeout == 5000
    assert resource.log == ["*IDN?", "*RST", "FREQ 400MHz", "LEV -20dBm", "OUTP ON"]
    assert rigol.connected


def test_fm_sequence_and_deviation_limit(resource):
    rigol = Rigol_DSG815()
    rigol.set_setting("frequency_MHz", 352.288)
    rigol.set_setting("fm_enabled", True)
    rigol.set_setting("fm_deviation_kHz", 300.0)
    rigol.connect()
    assert resource.log == [
        "*IDN?", "*RST", "FREQ 352.288MHz", "LEV -20dBm",
        "FM:SOUR EXT", "FM:STAT ON", "MOD:STAT ON", "FM:EXT:COUP DC",
        "FM:EXT:IMP 100k", "FM:DEV 250kHz", "FM:DEV?", "OUTP ON",
    ]


def test_output_off_setting(resource):
    rigol = Rigol_DSG815()
    rigol.set_setting("output_on", False)
    rigol.connect()
    assert resource.log[-1] == "OUTP OFF"


def test_write_passes_scpi_through(resource):
    rigol = Rigol_DSG815()
    rigol.connect()
    resource.log.clear()
    rigol.write("FREQ 352.288MHz\n")
    assert resource.log == ["FREQ 352.288MHz"]


def test_disconnect_sequence(resource):
    rigol = Rigol_DSG815()
    rigol.connect()
    resource.log.clear()
    rigol.disconnect()
    assert resource.log == ["OUTP OFF", "*RST", "OUTP?"]
    assert resource.closed
    assert not rigol.connected


def test_disconnect_closes_even_when_shutdown_fails(resource):
    rigol = Rigol_DSG815()
    rigol.connect()
    resource.fail_on = {"OUTP OFF"}
    rigol.disconnect()
    assert resource.closed
    assert not rigol.connected


def test_failed_initialization_still_closes_resource(resource):
    resource.fail_on = {"*RST"}
    rigol = Rigol_DSG815()
    with pytest.raises(InstrumentError):
        rigol.connect()
    assert resource.closed
    assert not rigol.connected
