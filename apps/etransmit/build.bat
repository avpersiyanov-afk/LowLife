@echo off
cd /d "%~dp0\..\.."
python -m PyInstaller --noconfirm --clean --onefile --windowed --name LowLifeETransmit ^
 --specpath build --paths lib --add-data "%CD%\lib\lowlife\locale\en.json;lowlife/locale" ^
 --icon "%CD%\LowLife.tab\ToolsExport.panel\ExportViews.pushbutton\icon.png" ^
 apps\etransmit\lowlife_etransmit.py
