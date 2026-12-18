@echo off
cd /d "%~dp0"
set PY=python
where python >nul 2>&1 || set PY=py
%PY% -m pip install -U -r requirements.txt pyinstaller
%PY% -m PyInstaller --noconfirm --clean --onefile --noconsole --name RoundRec --icon icon.ico --add-data "icon.ico;." --add-data "icon.png;." --collect-all customtkinter --collect-all imageio_ffmpeg --collect-all sounddevice --collect-all _sounddevice_data roundrec.pyw
echo.
echo Done. Your app: dist\RoundRec.exe
pause
