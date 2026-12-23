# Magic Cable

Magic Cable relays text commands from the experiment control computer to lab instruments.

The experiment control sends one line per command over a serial (COM) port:

```
RF_RIGOL:FREQ 352.288MHz
MCL:73
```

Each line is split at the first `:`. The part before it is the **identifier** and picks the instrument. The part after it is the **payload**, which is passed unchanged to that instrument's `write()` method. The UI decides which identifier belongs to which instrument; the instrument classes never see the identifier.

## How a message is relayed

Step by step, for the line `RF_RIGOL:FREQ 352.288MHz`:

1. **Reading.** A background thread reads the COM port (8 data bits, no parity, 1 stop bit, at the baud rate set in the UI). It collects bytes until a newline (`\n`), decodes the line as UTF-8, and removes spaces and line endings at both ends, so `\r\n` works as well as `\n`. Empty lines are skipped. The Main tab's console shows `received: RF_RIGOL:FREQ 352.288MHz`.
2. **Splitting.** The line is split at the first `:`.
   - The **identifier** is the part before it, without the spaces around it: `RF_RIGOL`.
   - The **payload** is everything after it, unchanged: `FREQ 352.288MHz`. A later `:` is part of the payload (`DMD:a:b` sends `a:b`). So is a space right after the `:`: `DMD: arm` sends ` arm`.
3. **Choosing the instruments.** The payload goes to every *enabled* instrument whose identifier matches exactly (upper and lower case count), one after the other, in tab order. An instrument that isn't enabled is never sent anything. The line is ignored, with a warning in the Main tab's console, if it has no `:` or if no enabled instrument has its identifier.
4. **Sending.** The instrument's console shows `relay: FREQ 352.288MHz`. Then the payload goes to the instrument's `write()`, which removes a line ending at its end (if any) and sends it:

   | Instrument | What the device gets |
   |---|---|
   | Rigol DSG815 (and any VISA instrument) | The payload as one SCPI command, through pyvisa's `write()`, which adds its own line ending. |
   | MCL Z stage | The payload must be a number. The stage moves to that position in µm, if it is between `min_um` and `max_um`. With `readback` on, it then waits `settle_time_s` and logs the measured position. |
   | TCP virtual instrument | The payload followed by the `terminator` setting (default `\n`), encoded as UTF-8. |

5. **Errors.** If sending fails, the instrument's console shows `relay failed: ...` in red, and its light turns red (**Error**) until you click Clear error. The usual causes:
   - the instrument is enabled but not connected (`not connected`);
   - the MCL payload isn't a number, or is out of range;
   - the TCP connection was lost (the instrument is then also marked as disconnected).

   A failed relay doesn't stop the lines that follow.

**Order and timing.** Lines are relayed one at a time, in the order they arrive. The window never waits for an instrument, but each line waits until the previous one has been sent. For example, an MCL move with `readback` on takes about `settle_time_s` (0.1 s by default). Lines that arrive meanwhile wait in the COM port's input buffer and are relayed afterwards.

**Changes apply at once.** Editing an identifier, ticking or unticking Enabled, adding or deleting an instrument: each changes where the next line goes, even while the COM port is connected.

**Settings are not updated by relayed commands.** For example, a `FREQ ...` payload changes the Rigol's frequency, but not its `frequency_MHz` setting. The settings are only the values applied at connect.

## Folder layout

```
Magic cable.bat           Double-click to start the UI (finds conda itself, or set PYTHON_FOLDER inside it)
magic_cable.py            Starts the UI: app icon, splash screen, main window
assets/
  MagicUSBCable2.ico      The app icon
ui/
  main_window.py          The window: COM port box, instrument tabs, session saving, clean exit
  instrument_tab.py       The tab of one instrument
  com_port.py             Reads lines from the COM port in a background thread
  router.py               Sends each line to the instruments with the matching identifier
  session.py              Reads and writes session.json
  splash.py               The splash screen shown while the UI starts
  widgets.py              Console with Clear button, status light
  app_logging.py          Log file, console logging, logging of crashes
instruments/
  core/
    base.py               Instrument base class and InstrumentError (the interface)
    visa_instrument.py    VisaInstrument, a base for VISA / SCPI instruments
  rigol_dsg815.py         Rigol DSG815 RF generator (VISA)
  mcl_z_stage.py          Mad City Labs Z piezo stage (Madlib.dll)
  tcp_virtual_instrument.py   Generic TCP/IP virtual instrument (e.g. the DMD box)
  __init__.py             INSTRUMENT_TYPES: the list of instruments the UI can offer
tests/                    pytest tests; they use fakes, so no hardware is needed
legacy code/              The original Jupyter notebooks (reference only)
```

## Setup

```
pip install -r requirements.txt
```

- **VISA instruments** (e.g. the Rigol) also need NI-VISA installed on the PC.
- **The MCL stage** needs the Mad City Labs driver, which provides `C:\Program Files\Mad City Labs\NanoDrive\Madlib.dll`.

## Using the UI

**Double-click `Magic cable.bat`.** It finds Anaconda, Miniconda or Miniforge by itself: first a `conda` on PATH, then the usual install folders (`anaconda3`, `miniconda3` or `miniforge3` in your user folder, `%LOCALAPPDATA%`, `C:\ProgramData` or `C:\`). To use a different Python or a conda environment, open the file in a text editor and set its `PYTHON_FOLDER` line, e.g. `set "PYTHON_FOLDER=D:\anaconda3"`.

The UI runs without a console window: the launcher's window closes at once, a splash screen shows while the UI starts, and then the main window opens. Messages are shown in the UI's consoles and kept in the `logs` folder. If the UI can't start, a message box says why and names the log file. If Python itself can't be found, the launcher's window stays open with a message.

For a desktop shortcut with the Magic Cable icon: right-click `Magic cable.bat` → Show more options → Create shortcut, move the shortcut to the desktop, then in its Properties → Change Icon, choose `assets\MagicUSBCable2.ico`.

To see Python's own output (for troubleshooting), start the UI from a terminal in the project folder instead. There, Ctrl+C closes the UI cleanly:

```
python magic_cable.py
```

**COM port (top left).** Choose the port (Refresh looks for ports again) and the baud rate, then click Connect. The light shows whether the port is open; it turns red if the port can't be opened or stops working. The port is read as 8 data bits, no parity, 1 stop bit.

**Instruments (top right).** "Add" opens a list of the instrument types; each new instrument gets its own tab. "Delete" deletes the instrument of the current tab (after asking). "Connect all" connects the enabled instruments one after the other, in tab order; one that fails is skipped and the rest are still tried. "Disconnect all" disconnects every instrument.

**The "Main" tab** is always the first tab and can't be deleted.

- **VISA devices** (top half) lists the addresses of the VISA devices this PC can see. Click Refresh to update the list; this can take a few seconds. Select an address and copy it (Ctrl+C) into the `resource` setting of an instrument.
- **Console** (bottom half) shows every line received on the COM port, lines that could not be relayed (for example, no enabled instrument has that identifier), and program messages.

**Each instrument tab** has:

- **Enabled**: only enabled instruments receive messages, and only they can be connected. Unticking it disconnects the instrument.
- **Connect / Disconnect** and a status light, which is also shown as a dot in the tab title:
  - green **Connected**: connected, no error;
  - red **Error**: an error happened (a failed connect, a failed relay, ...), whether the instrument is connected or not;
  - grey **Disconnected**: not connected, no error.

  The light stays red until you click **Clear error**, so you can see that something went wrong even after the message has scrolled out of the console. Clear error does not clear the console.
- **identifier**: the text before the `:` in COM-port lines. A line is relayed to every enabled instrument with that identifier.
- **The settings** of the instrument, one line each. A value that doesn't fit (e.g. text in a number field) turns red and isn't used, and you can't connect until it is fixed. Settings are locked while the instrument is connected; disconnect to change them. True/False settings accept `True`/`False` (or `yes`/`no`, `on`/`off`, `1`/`0`). A setting that contains special characters, such as the TCP terminator, is shown with escapes: `\n` is a newline.
- **Console**: every message of this instrument, including every relayed message (`relay: ...`). Errors are shown in red. It keeps the last 1000 lines; Clear empties it.

Nothing connects by itself when the UI starts: connect the COM port and the instruments you need.

### Session and log files

- **`session.json`** (in the project folder) holds everything you set up: the COM port and baud rate, the instruments with their type, identifier, Enabled box and settings, the selected tab and the window position. It is saved after every change and when the UI closes, and loaded when the UI starts. It is not in git, because each PC has its own. If it can't be read, it is renamed to `session.broken.json` and the UI starts empty.
- **`logs/`** gets one file per run, `magic_cable_<date>_<time>.log`, with every message of every instrument and of the COM port. Each line starts with the tag of its source, e.g. `[RF_RIGOL]` or `[COM]`. The folder is not in git.

### Closing

Closing the window (or pressing Ctrl+C in the terminal, if it was started from one) shuts everything down in order. It saves the session, closes the COM port, then disconnects every instrument, which puts each in a safe state (e.g. the Rigol's output is switched off). Last, it closes the log file. An unexpected error is written to the log and the Main tab's console instead of crashing the program.

## Using an instrument from Python

The instrument classes can also be used without the UI, e.g. in a notebook. Every instrument is used the same way:

```python
from instruments import Rigol_DSG815

rigol = Rigol_DSG815()
print(rigol.get_settings())                # see what can be configured
rigol.set_setting("frequency_MHz", 352.288)
rigol.connect()                            # opens the link and applies the settings
rigol.write("LEV 5dBm")                    # a payload relayed from the COM port
rigol.disconnect()                         # puts the device in a safe state and closes it
```

The instrument also works in a `with` block, which disconnects even if an error occurs:

```python
with Rigol_DSG815() as rigol:
    rigol.write("FREQ 352.288MHz")
```

## The instrument interface

Every instrument class inherits from `Instrument` (in `instruments/core/base.py`) and so provides:

| Member | What it does |
|---|---|
| `settings` | A plain dictionary of connection and start-up settings, e.g. `{"host": "localhost", "port": 10001}`. |
| `get_settings()` | Returns a copy of `settings`. |
| `set_setting(name, value)` | Changes one setting. An unknown name raises `KeyError`. No type conversion is done, so pass the right type (e.g. an `int` for a port). |
| `connect()` | Opens the connection and sends the start-up commands, using the settings. |
| `disconnect()` | Puts the device in a safe state and releases it. Never raises. |
| `write(message)` | Sends one relayed payload to the device. A trailing newline is removed first. |
| `connected` | `True` between a successful `connect()` and `disconnect()`. |

Things to know:

- **Settings are only applied in `connect()`.** If you change a setting while connected, it takes effect the next time you connect.
- **Instruments are write-only.** There is no `query` method. (The MCL stage reads its position back after each move, but only to log it.)
- **Errors are raised as `InstrumentError`**, e.g. when the device is not found or a payload can't be understood. A bad payload does not disconnect the instrument.
- **Messages go to the `logging` module**, not `print`, so the UI can show them. Each class logs under `instruments.<ClassName>`.
- **`connect`, `disconnect` and `write` are thread-safe.** The COM-port loop can write from its own thread while the UI connects or changes settings.

## Adding a new instrument

### Step by step

1. **Create one file per instrument** in `instruments/`, e.g. `instruments/agilent_33250a.py`. Name the class `Vendor_Model`, e.g. `Agilent_33250A`.
2. **Choose the base class.**
   - `VisaInstrument` for anything that speaks SCPI through VISA (USB, GPIB, LAN or serial VISA addresses). You only write the start-up and shut-down commands.
   - `Instrument` for everything else (a DLL, a socket, a serial port, ...). You write the connect, disconnect and write code yourself.
3. **Write `__init__`.** It takes no arguments. Call `super().__init__()`, add each setting on its own line, and set the connection object to `None`. Do not add an identifier setting; the UI handles identifiers.
4. **Write the connection code** (see the two templates below).
5. **Register the class** in `instruments/__init__.py`: import it and add it to `INSTRUMENT_TYPES`. It then appears in the list of the UI's "Add" button, and its settings appear as line edits in its tab. Use `int`, `float`, `bool` or `str` default values: the UI uses the type of the default to read what is typed.
6. **Add a test** in `tests/` that uses a fake instead of the real device (see "Testing a new instrument").

### Template 1: a VISA / SCPI instrument

A `VisaInstrument` already opens the VISA resource, sets the timeout, reads `*IDN?` to check the link, and closes the resource on disconnect. You only fill in two methods:

- `_initialize()`: the commands to send right after connecting.
- `_shutdown()`: the commands that make the device safe before the connection closes.

Example, based on the Agilent 33250A code in the legacy notebook:

```python
"""Agilent 33250A function generator over VISA."""

from .core.visa_instrument import VisaInstrument


class Agilent_33250A(VisaInstrument):
    """Agilent 33250A. Relayed messages are raw SCPI, e.g. "FREQ 40MHz"."""

    def __init__(self):
        super().__init__()
        self.settings["resource"] = "ASRL6::INSTR"
        self.settings["frequency_MHz"] = 40.0
        self.settings["output_on"] = True

    def _initialize(self):
        self.inst.write("*RST")
        self.inst.write("OUTP OFF")
        self.inst.write(f"FREQ {self.settings['frequency_MHz']}MHz")
        if self.settings["output_on"]:
            self.inst.write("OUTP ON")

    def _shutdown(self):
        self.inst.write("OUTP OFF")
        self.inst.write("*RST")
```

`self.inst` is the open pyvisa resource. `write()` is already implemented: it sends the payload to `self.inst.write()` unchanged.

### Template 2: any other instrument

Subclass `Instrument` and implement three methods:

| Method | Must do |
|---|---|
| `_connect()` | Open the connection and send the start-up commands, using `self.settings`. Raise an exception if anything fails. |
| `_disconnect()` | Make the device safe and release it. It must also work when `_connect()` stopped halfway, so check for `None` before closing things. |
| `_write(message)` | Send one payload to the device. Raise `InstrumentError` if the payload is invalid or the device refuses it. |

The base class does the rest. If `_connect()` raises, `connect()` calls `_disconnect()` to clean up and raises an `InstrumentError`. `disconnect()` logs any error from `_disconnect()` instead of raising it. `write()` checks that the instrument is connected before calling `_write()`.

Example: a device that takes text lines on a serial port:

```python
"""Example: an instrument that takes text commands on a serial port."""

from .core.base import Instrument, InstrumentError


class Example_Serial_Device(Instrument):
    """Relayed messages are sent as text lines."""

    def __init__(self):
        super().__init__()
        self.settings["port"] = "COM5"
        self.settings["baudrate"] = 9600
        self.serial_port = None

    def _connect(self):
        import serial  # imported here so the package loads on PCs without pyserial

        self.serial_port = serial.Serial(self.settings["port"], self.settings["baudrate"], timeout=1)
        self.serial_port.write(b"*RST\n")

    def _disconnect(self):
        if self.serial_port is None:
            return
        self.serial_port.close()
        self.serial_port = None

    def _write(self, message):
        if message == "":
            raise InstrumentError("empty message")
        self.serial_port.write((message + "\n").encode("ascii"))
```

`mcl_z_stage.py` (a DLL) and `tcp_virtual_instrument.py` (a socket) are complete real examples of this template.

### Rules for instrument code

- Raise `InstrumentError` for problems. Use `self.log.info(...)` / `self.log.warning(...)`, never `print`.
- Import hardware libraries (`pyvisa`, `serial`, ...) inside `_connect`, so `import instruments` works on PCs that don't have them.
- Keep it simple and readable:
  - no type hints;
  - no one-line `a if condition else b`; write a full `if` / `else`;
  - no short aliases such as `s = self.settings`; write `self.settings["..."]`;
  - one assignment per line, and full names.

### Testing a new instrument

The tests never touch real hardware. Each test replaces the hardware library with a small fake that records what it was sent, using pytest's `monkeypatch`:

- **VISA instruments**: copy the `FakeResource` and `resource` fixture from `tests/test_rigol_dsg815.py`. The fixture replaces the `pyvisa` module with a fake, so `resource.log` lists every command your class sent.
- **DLL instruments**: see `tests/test_mcl_z_stage.py`, which replaces `cdll` with a fake Madlib.
- **Socket instruments**: see `tests/test_tcp_virtual_instrument.py`, which uses the small localhost server (the `server` fixture) in `tests/conftest.py`.

A good test checks the exact start-up command sequence, that a payload is passed through, and that the connection is closed on `disconnect()` even if a shut-down command fails.

Run the tests from the project folder:

```
python -m pytest -v
```

The tests also cover the UI (`tests/test_main_window.py`, `tests/test_ui_parts.py`). They run without showing a window and use pyserial's `loop://` port instead of a real COM port: what is written to it is read back, as if the experiment control had sent it.

Then try the real device on the lab PC:

```python
from instruments import Agilent_33250A

with Agilent_33250A() as generator:
    generator.write("FREQ 41MHz")
```

## Differences from the legacy notebook

- **A line goes to every enabled instrument with its identifier.** The legacy code sent it only to the first one.
- **A line without `:` is ignored with a warning.** The legacy code split it in the wrong place and looked up a wrong identifier.
- **Spaces and line endings around a line, and spaces around the identifier, are removed.** So `\r\n` line endings work; the legacy code kept the `\r` at the end of the payload.
- **The DMD / TCP instrument adds `"\n"` after every message.** The legacy code relayed serial payloads without one. Set the `terminator` setting to `""` to get the old behaviour.
- **The MCL stage stops with an error** if the device is not found or a payload is not a number. The legacy code carried on.
- **Instruments no longer check `SYSTem:ERRor?`** after each write (the legacy "safe mode"), because they are write-only.
