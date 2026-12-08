@echo off
REM Stage 1: scan English -> build merged anchor -> correct addresses
REM Put the original SAI2 exe at input_exe\sai2.exe before running.
REM Optional arg 1: map file name (default = newest en_cn_map_fixed_????????.txt in ..\mappings)
setlocal
cd /d "%~dp0tools"

REM A fresh clone contains none of the working folders, so create all of them here.
if not exist "..\input_exe" mkdir "..\input_exe"
if not exist "..\work" mkdir "..\work"
if not exist "..\Output_exe" mkdir "..\Output_exe"

if not exist "..\input_exe\sai2.exe" (
  echo ERROR. Put the original exe as input_exe\sai2.exe, then run again.
  pause
  exit /b 1
)

echo [1/4] Scanning English strings ...
python 01.extract_en_from.py
if errorlevel 1 goto :err

echo [2/4] Dumping text-offset key map ...
python 07.extract_keys_and_text.py --cols56 -o "..\work\keys_and_texts_map-cols56.txt"
if errorlevel 1 goto :err

echo [3/4] Merging both anchors into full_en.txt ...
set "ANCHOR=..\work\full_en.txt"
if exist "..\work\full_all.txt" (
  copy /b "..\work\keys_and_texts_map-cols56.txt"+"..\work\full_all.txt" "%ANCHOR%" >nul
) else (
  copy /y "..\work\keys_and_texts_map-cols56.txt" "%ANCHOR%" >nul
)
if not exist "%ANCHOR%" goto :err

echo [4/4] Correcting addresses ...
set "FIX04="
for /f "delims=" %%F in ('dir /b /a-d "04.*.py" 2^>nul') do set "FIX04=%%F"
if not defined FIX04 goto :err

set "MAPNAME=%~1"
if not defined MAPNAME (
  for /f "delims=" %%M in ('dir /b /o-n "..\mappings\en_cn_map_fixed_????????.txt" 2^>nul') do if not defined MAPNAME set "MAPNAME=%%M"
)
if not defined MAPNAME goto :err
set "MAPPATH=..\mappings\%MAPNAME%"
if not "%MAPNAME%"=="%MAPNAME:\=%" set "MAPPATH=%MAPNAME%"
if not "%MAPNAME%"=="%MAPNAME:/=%" set "MAPPATH=%MAPNAME%"
echo Using map: %MAPPATH%

python "%FIX04%" "%ANCHOR%" "%MAPPATH%" -o "..\work\en_cn_corrected.txt"
if errorlevel 1 goto :err

echo.
echo Done. Edit work\en_cn_corrected.txt by hand, then run 2_build.bat
pause
exit /b 0

:err
echo.
echo ERROR. Check the message above, fix it, then run again.
pause
exit /b 1
