"""Rigol DSG815 RF signal generator (9 kHz - 1.5 GHz) over VISA."""

from .core.visa_instrument import VisaInstrument


class Rigol_DSG815(VisaInstrument):
    """Rigol DSG815. Relayed messages are raw SCPI, e.g. "FREQ 352.288MHz"."""

    MAX_FM_DEVIATION_KHZ = 250.0

    def __init__(self):
        super().__init__()
        self.settings["resource"] = "USB0::0x1AB1::0x099C::DSG8A231500098::INSTR"
        self.settings["frequency_MHz"] = 400.0
        self.settings["level_dBm"] = -20.0
        self.settings["output_on"] = True
        self.settings["fm_enabled"] = False
        self.settings["fm_deviation_kHz"] = 250.0

    def _initialize(self):
        self.inst.write("*RST")
        self.inst.write(f"FREQ {self.settings['frequency_MHz']:.12g}MHz")
        self.inst.write(f"LEV {self.settings['level_dBm']:.12g}dBm")
        if self.settings["fm_enabled"]:
            self._enable_fm()
        if self.settings["output_on"]:
            self.inst.write("OUTP ON")
        else:
            self.inst.write("OUTP OFF")

    def _enable_fm(self):
        deviation_kHz = self.settings["fm_deviation_kHz"]
        if deviation_kHz > self.MAX_FM_DEVIATION_KHZ:
            self.log.warning("FM deviation %.0f kHz is above the DSG815 limit; using %.0f kHz",
                             deviation_kHz, self.MAX_FM_DEVIATION_KHZ)
            deviation_kHz = self.MAX_FM_DEVIATION_KHZ
        self.inst.write("FM:SOUR EXT")
        self.inst.write("FM:STAT ON")
        self.inst.write("MOD:STAT ON")
        self.inst.write("FM:EXT:COUP DC")
        self.inst.write("FM:EXT:IMP 100k")
        self.inst.write(f"FM:DEV {deviation_kHz:.0f}kHz")
        self.log.info("FM configured, deviation = %s", self.inst.query("FM:DEV?").strip())

    def _shutdown(self):
        self.inst.write("OUTP OFF")
        self.inst.write("*RST")
        self.log.info("output status = %s", self.inst.query("OUTP?").strip())
