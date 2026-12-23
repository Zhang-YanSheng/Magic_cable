# Magic Cable

A relay that reads messages from a COM port and forwards each one to a lab instrument chosen by its identifier. The experiment control sends lines like `RF_RIGOL:FREQ 352.288MHz\n` or `MCL:73\n`. The legacy setup used COM4 at 9600 baud, 8N1. Each line is split at the **first** `:`. The text before it is the identifier; the rest (the payload) goes to `write()` of the instrument mapped to that identifier.

**The UI owns the identifiers.** It keeps the `{identifier: instrument}` mapping. Instruments never store or know their identifier; they only receive payloads.

Status: the `instruments/` package (standard interface + three instruments) and the PyQt5 UI (`python magic_cable.py`) are built. Neither has been tried on the lab hardware yet.

`README.md` is the guide for people, including how to add an instrument. Keep it in sync when the interface or conventions change.

## Layout
- `instruments/`: one instrument class per file.
  - `core/`: the base classes, not instruments themselves.
    - `core/base.py`: `Instrument` base class and `InstrumentError`. This is the contract the UI relies on.
    - `core/visa_instrument.py`: `VisaInstrument`, shared pyvisa code for SCPI devices.
  - `rigol_dsg815.py`, `mcl_z_stage.py`, `tcp_virtual_instrument.py`: the concrete instruments. They import their base with `from .core.base import ...` or `from .core.visa_instrument import ...`.
  - `__init__.py`: `INSTRUMENT_TYPES` registry `{class name: class}` for the UI.
- `Magic cable.bat`: double-click launcher. It runs `start "" "%PYTHON_FOLDER%\pythonw.exe" magic_cable.py` from its own folder, after putting the conda DLL folders on PATH (what `conda activate` does). `start` returns at once, so there is no console window while the UI runs. `PYTHON_FOLDER` is empty by default, and `:find_conda` then fills it: first the installation of a `conda` on PATH (`where conda`, one folder up), then `anaconda3`/`miniconda3`/`miniforge3` under `%USERPROFILE%`, `%LOCALAPPDATA%`, `%ProgramData%` and `%SystemDrive%\`. Setting the line by hand overrides the search (e.g. for a conda env). Only a missing conda or `pythonw.exe` is reported by the launcher (pause, exit code 1); it can't see the UI's exit code. It must keep CRLF line endings, which `.gitattributes` enforces.
- `magic_cable.py`: entry point. It imports only PyQt5 and the light `ui` modules before the splash (`ui/splash.py`, the same style as the user's RF sequence builder), then imports `ui.main_window` and opens `MainWindow` while the splash is shown. The splash stays up for at least `SPLASH_MINIMUM_SECONDS` (1 s), because the start alone takes about 0.1 s. It sets the app icon `assets/MagicUSBCable2.ico` plus a Windows AppUserModelID, without which the taskbar shows Python's icon. Under pythonw, `sys.stdout`/`sys.stderr` are None, so a start-up failure is logged and shown in a QMessageBox (`show_startup_error`, naming the log file that `setup_logging` returns), and a failure before Qt works goes to a ctypes `MessageBoxW`. It closes the log file at the end.
- `assets/MagicUSBCable2.ico`: the app icon, a copy of the one in the old `Magic cable\PRODUCTION` folder.
- `ui/` (PyQt5):
  - `main_window.py`: COM port box, Add/Delete instrument, the fixed "Main" tab (`main_tab`: a VISA device list with Refresh on top, `main_console` below), session save/load, `shutdown()`. The VISA list comes from `instruments.list_visa_resources()` (in `core/visa_instrument.py`, so pyvisa is imported in one place only).
  - `instrument_tab.py`: one tab per instrument, plus `text_to_value` / `value_to_text` for the setting line edits.
  - `com_port.py`: `ComPortReader`, a background thread reading lines.
  - `router.py`: `Router`, which splits `ID:payload` lines and calls `relay(payload)` on the matching tabs.
  - `session.py`, `widgets.py` (LogConsole; StatusLight, a flat 14 px circle with a `#555` border and a plain word next to it, as in the RF sequence builder; `make_dot_icon` draws the same circle for tab titles), `splash.py` (StartupSplash), `app_logging.py` (TaggedLogger, ConsoleLogHandler, log file, excepthooks).
- `tests/`: pytest. Hardware is faked with pytest's `monkeypatch`: a fake `pyvisa` module and a fake `cdll` returning a fake Madlib. `conftest.py` provides a real localhost TCP server (`server`), a `qt_app` on the offscreen platform, and `wait_until`. UI tests use pyserial's `loop://` as the COM port.
- `legacy code/`: the original, tested Jupyter workflow. It is gitignored but stays on disk. **Reference only**: do not edit it or import from it. Check new behaviour against it, especially the SCPI and DLL call sequences.
- Gitignored, per-PC state: `session.json` (plus `.tmp` and `session.broken.json`) and `logs/` (one file per run).

## Instrument contract
To add an instrument:
1. Subclass `Instrument`, or `VisaInstrument` for a VISA/SCPI device. Use one file per class and the `Vendor_Model` class name style (e.g. `Rigol_DSG815`, `Agilent_33250A`).
2. Write an `__init__` that takes no arguments, calls `super().__init__()`, then adds each setting on its own line (`self.settings["port"] = 10001`) and sets the connection handle to `None`. Keep `__init__` small. Do **not** add an `identifier` setting.
3. Implement `_connect()` (open + initialize from `self.settings`), `_disconnect()` and `_write(message)`. A `VisaInstrument` only needs `_initialize()` and `_shutdown()`.
4. `_disconnect()` must work on a **half-open** connection: `connect()` calls it to clean up when `_connect()` fails partway.
5. Report problems by raising `InstrumentError`. Use `self.log` (the `logging` module), never `print`. Messages carry no identifier; the router adds it when it catches an error.
6. Add the class to `INSTRUMENT_TYPES` in `instruments/__init__.py`.

Instruments are **write-only**: there is no `query` in the interface. The one read is the MCL stage's position readback (`read_z`). The VISA classes also read internally during connect and disconnect (`*IDN?`, and on the Rigol `FM:DEV?` and `OUTP?`), as the legacy code did; these only feed the log.

`connect`, `disconnect` and `write` hold `self.lock` (an RLock). The COM-port thread writes while the GUI thread connects, disconnects and edits settings.

## UI threading and logging
- **Two threads.** The COM-port thread reads lines and relays them itself: `Router.handle_line` → `InstrumentTab.relay` → `instrument.write`. This means a slow instrument never blocks the window. The GUI thread does everything else, including `connect()`, which blocks with a wait cursor.
- **`InstrumentTab.relay` runs in the COM thread.** It must never touch widgets. It signals the GUI through `tab.notifier`, a parentless QObject, so it is still valid while the tab is deleted.
- **The routing table** `{identifier: [tabs]}` is rebuilt by the GUI (`MainWindow.update_routes`) and swapped under `Router.lock`. When deleting a tab, remove its routes **before** disconnecting it.
- **Each tab has its own logger** `magic_cable.instrumentN`, wrapped in a `TaggedLogger` that prefixes `[identifier]`, and assigned to `instrument.log`. The tab's `LogConsole` is attached to it. The Main tab's console listens to `magic_cable.com` and `magic_cable.app`. Every message also propagates to the root logger and so to the file of the run. The UI loggers set themselves to DEBUG; don't rely on `setup_logging` for that.
- `ConsoleLogHandler` delivers `(text, level)` through a Qt signal, so logging from any thread is safe. Call `LogConsole.stop_logging()` before a console goes away.
- `LogConsole.add_message` appends one HTML block per line (`white-space:pre`, which keeps the spacing). ERROR and worse are red, and each emits `error_shown`. `InstrumentTab` sets `has_error` on that signal; only Clear error resets it (connecting does not). `InstrumentTab.state()` gives the one status light and the tab icon: "error" (red) whenever `has_error`, connected or not; otherwise "connected" (green) or "disconnected" (grey). The tab emits `errors_changed` so the main window updates the icon. `has_error` is not saved in the session.
- **Session.** `MainWindow.save()` runs after every change and is skipped while `loading_session` is True, so a half-loaded session is never written. Writes are atomic (`.tmp` + `os.replace`). Nothing auto-connects on start.
- **Clean exit.** `MainWindow.shutdown()` runs once, from `closeEvent`, `aboutToQuit` and after `exec_()`. It saves the session, closes the COM port, then shuts down every tab (disconnect + detach console). `main()` then calls `logging.shutdown()`. Ctrl+C works through a SIGINT handler plus a wake-up QTimer.

## Settings semantics
Settings are a plain dict of **startup and connection config only**: the VISA address, host/port, DLL path, and initial frequency, level or position. They are applied in `connect()`; a change made while connected waits for the next reconnect. `set_setting` checks that the name exists but does **no type conversion**, so the UI must pass correctly typed values (int port, float frequency, bool flags). Raw relayed commands (e.g. `FREQ …` arriving over serial) are not reflected back into `settings`.

## Conventions
- **Keep it simple.** No type hints. No features nobody asked for.
- **Readability over succinctness.**
  - No conditional expressions (`a if cond else b`). Always write a full `if`/`else` block.
  - No short aliases such as `s = self.settings`. Write `self.settings["..."]` where it is needed.
  - One assignment per line (no `a, b = x, y`) and full names (`terminator`, not `term`).
- Import `pyvisa` inside `_connect`, never at module level, so `import instruments` works on PCs without it.
- Tests must never need real hardware.

## Running tests
`python` on PATH on this dev PC is the Windows Store stub. Use Anaconda:
```powershell
& "C:\Users\yz661\AppData\Local\anaconda3\python.exe" -m pytest -v
```
The dev PC has no pyvisa, NI-VISA or Madlib.dll. Hardware checks happen only on the lab PC, e.g. `with Rigol_DSG815() as rf: rf.write("FREQ 352.288MHz")` (check the front panel), or `with MCL_Z_Stage() as z: z.write("73")` (the readback is logged).

## Gotchas
- pyvisa shares one `ResourceManager` between all instruments. Never close it from an instrument, because that would also close every other VISA instrument's connection. Close only `self.inst`.
- ctypes: use attribute access (`dll.MCL_SingleReadZ`), not `dll["MCL_SingleReadZ"]`. Item access returns a new function pointer each time, so a `restype` set on it is lost.
- `TCP_Virtual_Instrument` appends the `terminator` setting (default `"\n"`) to every message. The legacy DMD code relayed serial payloads with **no** terminator (but sent `arm\n` with one); set `terminator` to `""` to reproduce those bytes exactly.
- The legacy "safe mode" in `serial_handler.py` (`SYSTem:ERRor?` after each write) is **not** carried over, because instruments are write-only.
- The DSG815 FM deviation is capped at 250 kHz (`Rigol_DSG815.MAX_FM_DEVIATION_KHZ`).
- PyQt5 **aborts the process** on an unhandled exception in a slot unless `sys.excepthook` is set. `install_exception_hooks` logs such exceptions instead; keep it.
- Setting line edits react to `textEdited`, which is emitted only for typing, not for `setText`. In tests, use the `type_into` helper (setText + emit textEdited).
- Settings whose default contains control characters (the TCP `terminator`) are shown and parsed with escapes (`\n`). Other strings, such as Windows paths, are taken literally.
- The Windows `offscreen` Qt platform draws no text. For a screenshot that is readable, render with the `windows` platform and `widget.grab()`, without showing the window.
