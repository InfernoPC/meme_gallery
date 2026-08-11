@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

set "SCRIPT_DIR=%~dp0"
set "PYTHON=python"
set "REPO_URL=https://github.com/InfernoPC/meme_gallery.git"

REM === Check for updates ===
where git >nul 2>nul
if errorlevel 1 goto :SKIP_UPDATE

pushd "%SCRIPT_DIR%"

REM If no .git, ask to initialize for auto-update
if not exist "%SCRIPT_DIR%.git" (
  echo [Update] No Git version control detected.
  set "INIT_CHOICE=N"
  set /p "INIT_CHOICE=Initialize Git for auto-update? [Y/N, default N]: "
  if /i not "!INIT_CHOICE!"=="Y" (
    popd
    goto :SKIP_UPDATE
  )
  echo [Update] Initializing Git...
  call git init
  call git remote add origin %REPO_URL%
  call git fetch origin
  call git reset --hard origin/main
  echo [Update] Git initialized and linked to remote.
  popd
  goto :SKIP_UPDATE
)
REM If origin is not GitHub, switch to GitHub HTTPS automatically
set "CUR_ORIGIN="
for /f "delims=" %%A in ('git remote get-url origin 2^>nul') do set "CUR_ORIGIN=%%A"
echo %CUR_ORIGIN% | findstr /i "github.com" >nul
if errorlevel 1 (
  echo [Update] origin is not GitHub, switching...
  call git remote set-url origin %REPO_URL%
  echo [Update] Remote updated to GitHub HTTPS.
)

call git fetch origin >nul 2>nul
if errorlevel 1 (
  echo [Update] Cannot connect to remote, skipping update check.
  popd
  goto :SKIP_UPDATE
)

REM Compare local HEAD with remote
for /f "delims=" %%A in ('git rev-parse HEAD') do set "LOCAL_HEAD=%%A"
for /f "delims=" %%A in ('git rev-parse origin/main') do set "REMOTE_HEAD=%%A"

if "%LOCAL_HEAD%"=="%REMOTE_HEAD%" (
  echo [Update] Already up to date.
  popd
  goto :SKIP_UPDATE
)

echo.
echo [Update] New version available!
set "UPDATE_CHOICE=N"
set /p "UPDATE_CHOICE=Update now? [Y/N, default N]: "
if /i not "%UPDATE_CHOICE%"=="Y" (
  echo [Update] Skipped.
  popd
  goto :SKIP_UPDATE
)

echo [Update] Updating...
call git pull --ff-only origin main
if errorlevel 1 (
  echo [Update] Update failed, continuing with current version.
) else (
  echo [Update] Update successful!
)
popd

:SKIP_UPDATE

REM Ensure venv exists
if not exist "%SCRIPT_DIR%.venv" (
  echo [Info] Creating virtual environment...
  call %PYTHON% -m venv "%SCRIPT_DIR%.venv"
  if errorlevel 1 (
    echo [Error] Failed to create virtual environment!
    pause
    exit /b 1
  )
  echo [Info] Virtual environment created.
)

REM Paths
set "REQUIREMENTS=%SCRIPT_DIR%requirements.txt"
set "HASH_FILE=%SCRIPT_DIR%.requirements.hash"

REM Calculate MD5 of requirements.txt
for /f "usebackq tokens=1 delims= " %%A in (`certutil -hashfile "%REQUIREMENTS%" MD5 ^| find /i /v "hash"`) do set "REQ_HASH=%%A"

REM Activate venv
call "%SCRIPT_DIR%.venv\Scripts\activate.bat"

REM Check if requirements changed
set "OLD_HASH="
if exist "%HASH_FILE%" (
  for /f "usebackq delims=" %%B in ("%HASH_FILE%") do set "OLD_HASH=%%B"
)

echo [Info] Current requirements hash: %REQ_HASH%
echo [Info] Previous requirements hash: %OLD_HASH%

set INSTALL_REQ=0
if not defined OLD_HASH (
  set INSTALL_REQ=1
) else (
  if /i "%OLD_HASH%" NEQ "%REQ_HASH%" set INSTALL_REQ=1
)

REM Install if needed
if %INSTALL_REQ%==1 (
  echo [Info] Installing dependencies...
  call python -m pip install --upgrade pip
  call pip install -r "%REQUIREMENTS%"
  if errorlevel 1 (
    echo [Error] Failed to install dependencies!
    pause
    exit /b 1
  )
  > "%HASH_FILE%" (
    <nul set /p="%REQ_HASH%"
  )
  echo [Info] Dependencies installed.
) else (
  echo [Info] Dependencies unchanged, skipping installation.
)

echo [Info] Starting application...
start "" "%SCRIPT_DIR%.venv\Scripts\pythonw.exe" "%SCRIPT_DIR%main.py"

endlocal
exit /b
