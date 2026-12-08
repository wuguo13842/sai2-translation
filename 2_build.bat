@echo off
REM Stage 2: patch exe with the finalized map, auto inject icons, output to Output_exe
setlocal
cd /d "%~dp0scripts"
if not exist "..\work" mkdir "..\work"
if not exist "..\Output_exe" mkdir "..\Output_exe"

echo [1/2] Patching exe and injecting icons ...
python 01.apply_cn.py --map "..\work\en_cn_corrected.txt" --log "..\work\apply_log.txt"
if errorlevel 1 goto :err

echo [2/2] Moving final exe ...
if not exist "sai2.exe" goto :err
move /y "sai2.exe" "..\Output_exe\sai2.exe"

echo.
echo Done. Final exe is at Output_exe\sai2.exe
echo Check work\apply_log.txt for skipped lines.
pause
exit /b 0

:err
echo.
echo ERROR. Check the message above, fix it, then run again.
pause
exit /b 1
