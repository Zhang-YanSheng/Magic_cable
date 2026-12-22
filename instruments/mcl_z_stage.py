"""Mad City Labs Nano-Drive Z piezo stage, driven through Madlib.dll."""

from ctypes import c_double, cdll
from time import sleep

from .core.base import Instrument, InstrumentError


class MCL_Z_Stage(Instrument):
    """MCL Z stage. Relayed messages are a position in um, e.g. "73"."""

    def __init__(self):
        super().__init__()
        self.settings["dll_path"] = "C:\\Program Files\\Mad City Labs\\NanoDrive\\Madlib.dll"
        self.settings["initial_position_um"] = 50.0
        self.settings["min_um"] = 0.0
        self.settings["max_um"] = 100.0
        self.settings["readback"] = True       # read and log the position after each move
        self.settings["settle_time_s"] = 0.1   # wait before the readback
        self.dll = None
        self.handle = 0

    def _connect(self):
        self.dll = cdll.LoadLibrary(self.settings["dll_path"])
        # Attribute access keeps the same function object, so the restype sticks.
        self.dll.MCL_SingleReadZ.restype = c_double
        self.handle = self.dll.MCL_InitHandle()
        if self.handle == 0:
            raise InstrumentError("MCL device not found (is it on, or used by another program?)")
        self.log.info("initialization ok, handle = %d", self.handle)
        self.dll.MCL_PrintDeviceInfo(self.handle)
        self.move_to(self.settings["initial_position_um"])

    def _disconnect(self):
        if self.dll is not None:
            self.dll.MCL_ReleaseAllHandles()
        self.dll = None
        self.handle = 0

    def _write(self, message):
        try:
            position_um = float(message)
        except ValueError:
            raise InstrumentError(f"cannot read a position from {message!r}")
        self.move_to(position_um)

    def move_to(self, position_um):
        """Move to position_um. A position out of range raises InstrumentError."""
        with self.lock:
            if self.handle == 0:
                raise InstrumentError("stage not connected")
            if position_um < self.settings["min_um"] or position_um > self.settings["max_um"]:
                raise InstrumentError(f"z = {position_um:.2f} um is out of range")
            error_code = self.dll.MCL_SingleWriteZ(c_double(position_um), self.handle)
            if error_code != 0:
                raise InstrumentError(f"MCL write error {error_code}")
            if self.settings["readback"]:
                sleep(self.settings["settle_time_s"])
                self.log.info("position now at z = %.2f um", self.read_z())

    def read_z(self):
        """Return the measured Z position in um."""
        with self.lock:
            if self.handle == 0:
                raise InstrumentError("stage not connected")
            return self.dll.MCL_SingleReadZ(self.handle)
