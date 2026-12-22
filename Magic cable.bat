@echo off
rem Starts the Magic Cable UI. Double-click this file.
rem
rem The UI runs without a console window (pythonw), and this window closes at
rem once. Messages are shown in the UI's consoles and kept in the logs folder.
rem An error that stops the start is shown in a message box.
rem To see Python's own output, run "python magic_cable.py" in a terminal.

setlocal

rem ---------------------------------------------------------------------------
rem The Python installation (or conda environment) that has PyQt5, pyserial
rem and pyvisa installed. Change this line if Python is somewhere else, e.g.
rem     set "PYTHON_FOLDER=C:\ProgramData\anaconda3"
rem     set "PYTHON_FOLDER=%LOCALAPPDATA%\anaconda3\envs\magic_cable"
set "PYTHON_FOLDER=%LOCALAPPDATA%\anaconda3"
rem ---------------------------------------------------------------------------

if not exist "%PYTHON_FOLDER%\pythonw.exe" (
    echo Python was not found in "%PYTHON_FOLDER%".
    echo Open "Magic cable.bat" in a text editor and set PYTHON_FOLDER
    echo to the folder that contains pythonw.exe.
    echo.
    pause
    exit /b 1
)

rem Let Python find the DLLs of a conda installation, as "conda activate" does.
rem Folders that don't exist (e.g. in a plain Python installation) are harmless.
set "PATH=%PYTHON_FOLDER%;%PYTHON_FOLDER%\Library\mingw-w64\bin;%PYTHON_FOLDER%\Library\usr\bin;%PYTHON_FOLDER%\Library\bin;%PYTHON_FOLDER%\Scripts;%PATH%"

rem Run from the folder of this file, which is the project folder.
cd /d "%~dp0"

rem "start" returns at once: this window closes and the UI keeps running.
start "" "%PYTHON_FOLDER%\pythonw.exe" magic_cable.py

endlocal
