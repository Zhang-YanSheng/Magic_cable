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
rem and pyvisa installed. Leave it empty to find Anaconda, Miniconda or
rem Miniforge automatically. Set it to use another Python or a conda
rem environment, e.g.
rem     set "PYTHON_FOLDER=D:\anaconda3"
rem     set "PYTHON_FOLDER=%LOCALAPPDATA%\anaconda3\envs\magic_cable"
set "PYTHON_FOLDER="
rem ---------------------------------------------------------------------------

if not defined PYTHON_FOLDER call :find_conda

if not defined PYTHON_FOLDER (
    echo Anaconda, Miniconda or Miniforge was not found.
    echo Open "Magic cable.bat" in a text editor and set PYTHON_FOLDER
    echo to the folder that contains pythonw.exe.
    echo.
    pause
    exit /b 1
)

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
exit /b 0


rem Sets PYTHON_FOLDER to the first conda installation found, or leaves it
rem empty.
:find_conda

rem 1. A conda on PATH. conda.exe is in the Scripts folder and conda.bat in
rem    the condabin folder, both one level below the installation.
for /f "delims=" %%C in ('where conda 2^>nul') do (
    if exist "%%~dpC..\pythonw.exe" (
        for %%P in ("%%~dpC..") do set "PYTHON_FOLDER=%%~fP"
        goto :eof
    )
)

rem 2. The folders the installers suggest, for one user or for all users.
for %%F in (
    "%USERPROFILE%\anaconda3"
    "%USERPROFILE%\miniconda3"
    "%USERPROFILE%\miniforge3"
    "%LOCALAPPDATA%\anaconda3"
    "%LOCALAPPDATA%\miniconda3"
    "%LOCALAPPDATA%\miniforge3"
    "%ProgramData%\anaconda3"
    "%ProgramData%\miniconda3"
    "%ProgramData%\miniforge3"
    "%SystemDrive%\anaconda3"
    "%SystemDrive%\miniconda3"
    "%SystemDrive%\miniforge3"
) do (
    if exist "%%~F\pythonw.exe" (
        set "PYTHON_FOLDER=%%~F"
        goto :eof
    )
)

goto :eof
