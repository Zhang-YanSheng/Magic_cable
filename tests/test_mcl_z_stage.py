import types

import pytest

from instruments import InstrumentError, MCL_Z_Stage, mcl_z_stage


class FakeFunction:
    """Stands in for a ctypes function: callable, with a restype attribute."""

    def __init__(self, function):
        self.function = function
        self.restype = None
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        return self.function(*args)


class FakeMadlib:
    """Stands in for Madlib.dll."""

    def __init__(self):
        self.z = 0.0
        self.handle = 1
        self.write_error = 0
        self.released = False
        self.MCL_InitHandle = FakeFunction(self.init_handle)
        self.MCL_PrintDeviceInfo = FakeFunction(self.print_device_info)
        self.MCL_SingleWriteZ = FakeFunction(self.single_write_z)
        self.MCL_SingleReadZ = FakeFunction(self.single_read_z)
        self.MCL_ReleaseAllHandles = FakeFunction(self.release_all_handles)

    def init_handle(self):
        return self.handle

    def print_device_info(self, handle):
        return 0

    def single_write_z(self, position, handle):
        self.z = position.value  # the stage class passes a c_double
        return self.write_error

    def single_read_z(self, handle):
        return self.z

    def release_all_handles(self):
        self.released = True


@pytest.fixture
def dll(monkeypatch):
    """Make cdll.LoadLibrary return a FakeMadlib."""
    dll = FakeMadlib()
    fake_cdll = types.SimpleNamespace(LoadLibrary=lambda path: dll)
    monkeypatch.setattr(mcl_z_stage, "cdll", fake_cdll)
    return dll


def make_stage():
    stage = MCL_Z_Stage()
    stage.set_setting("settle_time_s", 0.0)
    return stage


def test_connect_moves_to_initial_position(dll):
    stage = make_stage()
    stage.connect()
    assert stage.connected
    assert dll.z == 50.0
    assert stage.read_z() == 50.0
    assert dll.MCL_SingleReadZ.restype is not None


def test_device_not_found(dll):
    dll.handle = 0
    stage = make_stage()
    with pytest.raises(InstrumentError, match="not found"):
        stage.connect()
    assert not stage.connected
    assert dll.released  # cleanup ran


def test_write_moves_stage(dll):
    stage = make_stage()
    stage.connect()
    stage.write("73")
    assert dll.z == 73.0


@pytest.mark.parametrize("bad_message", ["abc", "150", "-1"])
def test_bad_messages_do_not_move(dll, bad_message):
    stage = make_stage()
    stage.connect()
    number_of_moves = len(dll.MCL_SingleWriteZ.calls)
    with pytest.raises(InstrumentError):
        stage.write(bad_message)
    assert len(dll.MCL_SingleWriteZ.calls) == number_of_moves
    assert stage.connected  # a bad message does not disconnect the stage


def test_driver_write_error_is_reported(dll):
    dll.write_error = -5
    stage = make_stage()
    with pytest.raises(InstrumentError, match="-5"):
        stage.connect()


def test_disconnect_releases_handles(dll):
    stage = make_stage()
    stage.connect()
    stage.disconnect()
    assert dll.released
    assert not stage.connected
    with pytest.raises(InstrumentError):
        stage.read_z()


def test_missing_dll():
    stage = MCL_Z_Stage()
    stage.set_setting("dll_path", "Z:\\does\\not\\exist\\Madlib.dll")
    with pytest.raises(InstrumentError, match="connect failed"):
        stage.connect()
    assert not stage.connected
