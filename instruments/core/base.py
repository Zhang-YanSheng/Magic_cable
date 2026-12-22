"""Standard interface shared by every instrument the relay UI can talk to.

The UI uses an instrument like this:

    instrument = Rigol_DSG815()
    instrument.set_setting("frequency_MHz", 352.288)
    instrument.connect()                  # open the link and apply the settings
    instrument.write("FREQ 352.288MHz")   # payload relayed from the COM port
    instrument.disconnect()               # clean exit, never raises

Instruments are write-only and do not know their message identifier: the UI
keeps the identifier -> instrument mapping. Settings are only applied in
connect(), so a change made while connected takes effect on the next connect.
"""

import logging
import threading


class InstrumentError(Exception):
    """Raised when an instrument cannot connect or cannot carry out a command."""


class Instrument:
    """Base class for all instruments.

    A subclass fills self.settings in its __init__ and implements _connect,
    _disconnect and _write. _disconnect must also work on a half-opened
    connection, because connect() calls it to clean up after a failure.
    """

    def __init__(self):
        self.settings = {}
        self.connected = False
        self.lock = threading.RLock()
        self.log = logging.getLogger("instruments." + type(self).__name__)

    def get_settings(self):
        """Return a copy of the settings dictionary."""
        return dict(self.settings)

    def set_setting(self, name, value):
        """Change one setting. It is applied on the next connect()."""
        if name not in self.settings:
            raise KeyError(f"{type(self).__name__} has no setting {name!r}")
        self.settings[name] = value

    def connect(self):
        """Open the connection and initialize the device from the settings."""
        with self.lock:
            if self.connected:
                return
            try:
                self._connect()
            except Exception as error:
                self._disconnect_quietly()
                raise InstrumentError(f"connect failed: {error}") from error
            self.connected = True
            self.log.info("connected")

    def disconnect(self):
        """Put the device in a safe state and release it. Never raises."""
        with self.lock:
            if not self.connected:
                return
            self._disconnect_quietly()
            self.connected = False
            self.log.info("disconnected")

    def write(self, message):
        """Send a message relayed from the UI to the device."""
        with self.lock:
            if not self.connected:
                raise InstrumentError("not connected")
            self._write(message.rstrip("\r\n"))

    def _disconnect_quietly(self):
        try:
            self._disconnect()
        except Exception:
            self.log.exception("error while disconnecting")

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exception_info):
        self.disconnect()

    # The three methods below are implemented by each instrument.

    def _connect(self):
        raise NotImplementedError

    def _disconnect(self):
        raise NotImplementedError

    def _write(self, message):
        raise NotImplementedError
