@echo off
cd /d "%~dp0\..\.."
if not exist build mkdir build
set "RVT=%ProgramFiles%\Autodesk\Revit 2024"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:library /platform:x64 /out:build\LowLifeFast.dll /r:"%RVT%\RevitAPI.dll" /r:"%RVT%\RevitAPIUI.dll" apps\etransmit\FastTransfer.cs
if errorlevel 1 exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed --name LowLifeETransmit ^
 --add-data "%CD%\build\LowLifeFast.dll;." ^
 --specpath build --paths lib --add-data "%CD%\lib\lowlife\locale\en.json;lowlife/locale" ^
 --icon "%CD%\LowLife.tab\ToolsExport.panel\ExportViews.pushbutton\icon.png" ^
 apps\etransmit\lowlife_etransmit.py
