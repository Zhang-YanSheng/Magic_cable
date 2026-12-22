"""Instruments the Magic Cable relay can forward COM-port messages to.

INSTRUMENT_TYPES lets the UI list the available instruments by name and
create one, e.g. INSTRUMENT_TYPES["Rigol_DSG815"]().
"""

from .core.base import Instrument, InstrumentError
from .core.visa_instrument import VisaInstrument, list_visa_resources
from .mcl_z_stage import MCL_Z_Stage
from .rigol_dsg815 import Rigol_DSG815
from .tcp_virtual_instrument import TCP_Virtual_Instrument

INSTRUMENT_TYPES = {
    "Rigol_DSG815": Rigol_DSG815,
    "MCL_Z_Stage": MCL_Z_Stage,
    "TCP_Virtual_Instrument": TCP_Virtual_Instrument,
}
