@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

set "SCRIPT_DIR=%~dp0"
set "PYTHON=python"
set "REPO_URL=https://github.com/InfernoPC/meme_gallery.git"
set "CONSOLE_MODE=0"
if /i "%~1"=="--console" set "CONSOLE_MODE=1"

REM === Check for updates ===
where git >nul 2>nul
if errorlevel 1 goto :SKIP_UPDATE

pushd "%SCRIPT_DIR%"

REM If no .git, ask to initialize for auto-update
if not exist "%SCRIPT_DIR%.git" (
  echo [Update] No Git version control detected.
  echo [Update] Note: Initializing Git will reset tracked files to origin/main.
  set "INIT_CHOICE=N"
  set /p "INIT_CHOICE=Initialize Git and overwrite tracked files for auto-update? [Y/N, default N]: "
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

REM Only prompt when remote has commits that local does not
REM (local commits not yet pushed should not trigger an update prompt)
set "BEHIND=0"
for /f %%A in ('git rev-list --count HEAD..origin/main 2^>nul') do set "BEHIND=%%A"

if "%BEHIND%"=="0" (
  echo [Update] Already up to date.
  popd
  goto :SKIP_UPDATE
)

REM Read VERSION from local and remote version.py for display
set "LOCAL_VER="
set "REMOTE_VER="
for /f tokens^=2^ delims^=^" %%A in ('type version.py 2^>nul') do set "LOCAL_VER=%%A"
for /f tokens^=2^ delims^=^" %%A in ('git show origin/main:version.py 2^>nul') do set "REMOTE_VER=%%A"

set "VER_INFO="
if defined LOCAL_VER if defined REMOTE_VER set "VER_INFO= (!LOCAL_VER! -> !REMOTE_VER!)"

echo.
echo [Update] New version available!VER_INFO!
set "UPDATE_CHOICE=N"
set /p "UPDATE_CHOICE=Update now? [Y/N, default N]: "
if /i not "%UPDATE_CHOICE%"=="Y" (
  echo [Update] Skipped.
  popd
  goto :SKIP_UPDATE
)

REM Check for local uncommitted tracked changes or unpushed commits before updating
set "HAS_LOCAL_CHANGES=0"
set "AHEAD=0"
for /f %%A in ('git rev-list --count origin/main..HEAD 2^>nul') do set "AHEAD=%%A"
for /f "delims=" %%A in ('git status --porcelain --untracked-files=no 2^>nul') do set "HAS_LOCAL_CHANGES=1"

if "!HAS_LOCAL_CHANGES!"=="1" goto :PROMPT_LOCAL_RESET
if not "!AHEAD!"=="0" goto :PROMPT_LOCAL_RESET
goto :DO_FF_PULL

:PROMPT_LOCAL_RESET
echo.
echo [Update] Local modifications detected:
if "!HAS_LOCAL_CHANGES!"=="1" (
  call git status --short --untracked-files=no
)
if not "!AHEAD!"=="0" (
  echo   - !AHEAD! local commit^(s^) not on origin/main
)
set "RESET_CHOICE=N"
set /p "RESET_CHOICE=Reset and overwrite local changes to update? [Y/N, default N]: "
if /i not "!RESET_CHOICE!"=="Y" (
  echo [Update] Kept local changes, skipping update.
  popd
  goto :SKIP_UPDATE
)
echo [Update] Resetting to origin/main...
call git reset --hard origin/main
if errorlevel 1 (
  echo [Update] Reset failed, continuing with current version.
) else (
  echo [Update] Update successful!
)
popd
goto :SKIP_UPDATE

:DO_FF_PULL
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
if "%CONSOLE_MODE%"=="1" (
  "%SCRIPT_DIR%.venv\Scripts\python.exe" "%SCRIPT_DIR%main.py"
) else (
  start "" "%SCRIPT_DIR%.venv\Scripts\pythonw.exe" "%SCRIPT_DIR%main.py"
)

endlocal
exit /b
