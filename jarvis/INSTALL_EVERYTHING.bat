@echo off
setlocal
title JARVIS installer
cd /d "%~dp0"

if not exist requirements.txt (
  echo.
  echo  It looks like this was run from INSIDE the zip file.
  echo  Windows only extracts this one script, not the rest of JARVIS.
  echo.
  echo  Please: right-click the zip, choose "Extract All", open the
  echo  extracted jarvis folder, and run INSTALL_EVERYTHING.bat from there.
  echo.
  pause
  exit /b 1
)

echo  ==================================================
echo    J A R V I S   -  one-click installer
echo.
echo    Installs everything automatically. Safe to
echo    re-run any time - it resumes where it stopped.
echo  ==================================================
echo.

rem ============ 1. PYTHON ============
set "PYCMD="
py -3 --version >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD goto have_python
python --version >nul 2>nul
if not errorlevel 1 set "PYCMD=python"
if defined PYCMD goto have_python

echo [1/7] Installing Python automatically...
where winget >nul 2>nul
if errorlevel 1 goto no_winget
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
call :refreshpath
py -3 --version >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD goto have_python
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYCMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
if not defined PYCMD goto python_fail

:have_python
echo [1/7] Python ... OK

rem ============ 2. APP ENVIRONMENT ============
echo [2/7] Creating the app environment...
if not exist .venv %PYCMD% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto python_fail
set "VPY=%~dp0.venv\Scripts\python.exe"

rem ============ 3. PACKAGES (single failures don't stop the install) ====
echo [3/7] Installing components - a few minutes the first time...
"%VPY%" -m pip install --upgrade pip >nul 2>nul
"%VPY%" -m pip install -r requirements.txt
if not errorlevel 1 goto pkgs_done
echo       Bulk install hit a snag - installing one by one instead...
for %%P in (ollama numpy requests beautifulsoup4 psutil pyperclip faster-whisper sounddevice openwakeword onnxruntime piper-tts pyttsx3 pyautogui pycaw comtypes) do (
  "%VPY%" -m pip install %%P || echo       skipped %%P - Jarvis has a built-in fallback for it
)
:pkgs_done
"%VPY%" -c "import ollama, numpy, faster_whisper, sounddevice"
if errorlevel 1 goto pip_fail
echo [3/7] Components ... OK

rem ============ 4. SPEECH MODELS (all optional, all survivable) =========
echo [4/7] Downloading ears, wake word and voice...
"%VPY%" -c "import openwakeword.utils as u; u.download_models()" || echo       wake-word models skipped - push-to-talk still works
"%VPY%" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')" || echo       whisper will download on first run instead
if not exist voices mkdir voices
pushd voices
"%VPY%" -m piper.download_voices en_GB-alan-medium || echo       voice download skipped - Windows TTS fallback will speak instead
popd

rem ============ 5. THE BRAIN (auto-sized to your GPU) ==================
echo [5/7] Setting up the AI brain...
set "OLLAMA=ollama"
where ollama >nul 2>nul
if not errorlevel 1 goto have_ollama
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" goto have_ollama_path
where winget >nul 2>nul
if errorlevel 1 goto no_winget_ollama
winget install -e --id Ollama.Ollama --silent --accept-package-agreements --accept-source-agreements
call :refreshpath
:have_ollama_path
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
:have_ollama
start "ollama-server" /min "%OLLAMA%" serve
timeout /t 6 /nobreak >nul

set "BRAIN=gpt-oss:20b"
for /f "usebackq delims=" %%M in (`"%VPY%" pick_model.py`) do set "BRAIN=%%M"
echo       Brain chosen for your GPU: %BRAIN%
echo       Downloading it now - several GB, one time, resumes if interrupted...

set "TRIES=0"
:pull_brain
"%OLLAMA%" pull %BRAIN%
if not errorlevel 1 goto brain_ok
set /a TRIES+=1
if %TRIES% geq 3 goto ollama_fail
echo       Download hiccup - retrying, attempt %TRIES% of 3...
timeout /t 8 /nobreak >nul
goto pull_brain
:brain_ok

echo       Downloading the vision model so he can SEE your screen - about 3 GB...
"%OLLAMA%" pull qwen2.5vl:3b
if errorlevel 1 "%OLLAMA%" pull qwen2.5vl:3b
if errorlevel 1 echo       Vision skipped - everything else still works fine.

rem ============ 6. DESKTOP ICON (optional) =============================
echo [6/7] Creating your desktop shortcut...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\JARVIS.lnk'); $s.TargetPath='%~dp0run.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%SystemRoot%\System32\shell32.dll,27'; $s.Save()"
if errorlevel 1 echo       Shortcut skipped - just double-click run.bat instead.

rem ============ 7. SELF TEST ===========================================
echo [7/7] Checking everything...
"%VPY%" selftest.py

echo  ==================================================
echo    DONE. Double-click the JARVIS icon on your
echo    desktop any time. Starting him now...
echo  ==================================================
timeout /t 3 /nobreak >nul
call run.bat
exit /b 0


rem ============ helpers and failure messages ============

:refreshpath
set "UPATH="
for /f "skip=2 tokens=2,*" %%A in ('reg query "HKCU\Environment" /v PATH 2^>nul') do set "UPATH=%%B"
if defined UPATH set "PATH=%PATH%;%UPATH%"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Launcher;%LOCALAPPDATA%\Programs\Ollama;C:\Windows"
exit /b 0

:no_winget
echo.
echo   This Windows is missing the winget app manager, so Python
echo   can't be auto-installed. Do this once by hand:
echo     1. Get Python 3.12 from  https://www.python.org/downloads/
echo     2. During install, TICK "Add python.exe to PATH"
echo     3. Run this installer again.
pause
exit /b 1

:python_fail
echo.
echo   Python didn't install cleanly. Do this once by hand:
echo     1. Get Python 3.12 from  https://www.python.org/downloads/
echo     2. During install, TICK "Add python.exe to PATH"
echo     3. Run this installer again.
pause
exit /b 1

:pip_fail
echo.
echo   A core component failed to install. Screenshot this window
echo   and send it to Claude - it's usually a one-line fix.
pause
exit /b 1

:no_winget_ollama
echo.
echo   Nearly there - install Ollama by hand from
echo       https://ollama.com/download
echo   then run this installer again to finish.
pause
exit /b 1

:ollama_fail
echo.
echo   The brain model download failed after three tries - check your
echo   internet connection and run this installer again. Progress is
echo   saved, so it resumes where it left off.
pause
exit /b 1
