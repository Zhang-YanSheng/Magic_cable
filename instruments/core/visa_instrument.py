"""Shared code for SCPI instruments reached through VISA."""

from .base import Instrument


def list_visa_resources():
    """Return the addresses of all devices the VISA library can see, e.g. "USB0::...::INSTR"."""
    import pyvisa  # imported here so the package also loads on PCs without pyvisa

    # The ResourceManager is shared with the connected instruments: never close it.
    resource_manager = pyvisa.ResourceManager()
    return list(resource_manager.list_resources())


class VisaInstrument(Instrument):
    """Base for VISA instruments.

    A subclass puts its start-up commands in _initialize() and its safe-state
    commands in _shutdown().
    """

    def __init__(self):
        super().__init__()
        self.settings["resource"] = ""        # VISA address, e.g. "USB0::...::INSTR"
        self.settings["timeout_ms"] = 5000
        self.inst = None

    def _connect(self):
        import pyvisa  # imported here so the package also loads on PCs without pyvisa

        resource_manager = pyvisa.ResourceManager()
        self.inst = resource_manager.open_resource(self.settings["resource"])
        self.inst.timeout = self.settings["timeout_ms"]
        # Reading the ID first confirms the link works (as the legacy code did).
        idn = self.inst.query("*IDN?").strip()
        self.log.info("found %s", idn)
        self._initialize()

    def _disconnect(self):
        # pyvisa shares one ResourceManager between all instruments, so only
        # this instrument's resource is closed, never the manager.
        if self.inst is None:
            return
        try:
            self._shutdown()
        finally:
            self.inst.close()
            self.inst = None

    def _write(self, message):
        self.inst.write(message)

    def _initialize(self):
        """Send the start-up commands. Called on connect, after *IDN?."""

    def _shutdown(self):
        """Put the device in a safe state. Called before the connection closes."""
