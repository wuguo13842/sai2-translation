@echo off
REM Stage 2: patch exe with the finalized map, auto inject icons, output to Output_exe
REM Map source: work\en_cn_corrected.txt if it exists, otherwise the newest
REM en_cn_map_fixed_????????.txt found in ..\mappings.
setlocal
cd /d "%~dp0scripts"
if not exist "..\work" mkdir "..\work"
if not exist "..\Output_exe" mkdir "..\Output_exe"

REM Prefer the hand-edited result; fall back to the newest map library.
set "MAPARG=..\work\en_cn_corrected.txt"
if exist "%MAPARG%" goto :havemap
set "MAPNAME="
for /f "delims=" %%M in ('dir /b /o-n "..\mappings\en_cn_map_fixed_????????.txt" 2^>nul') do if not defined MAPNAME set "MAPNAME=%%M"
if not defined MAPNAME goto :err
set "MAPARG=..\mappings\%MAPNAME%"
:havemap
echo Using map: %MAPARG%

echo [1/2] Patching exe and injecting icons ...
python 01.apply_cn.py --map "%MAPARG%" --log "..\work\apply_log.txt"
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
