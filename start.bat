@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

set "SCRIPT_DIR=%~dp0"
set "PYTHON=python"
set "REPO_URL=git@gitlab-srcit.ieiworld.com:iei_it_notes/meme_gallery.git"

REM === Check for updates ===
where git >nul 2>nul
if errorlevel 1 goto :SKIP_UPDATE

pushd "%SCRIPT_DIR%"

REM 若沒有 .git，詢問是否要初始化以啟用自動更新
if not exist "%SCRIPT_DIR%.git" (
  echo [更新] 偵測到此目錄沒有 Git 版本控制。
  set "INIT_CHOICE=N"
  set /p "INIT_CHOICE=是否要初始化 Git 以啟用自動更新？(Y/N，預設N)： "
  if /i not "!INIT_CHOICE!"=="Y" (
    popd
    goto :SKIP_UPDATE
  )
  echo [更新] 初始化 Git...
  git init
  git remote add origin %REPO_URL%
  git fetch origin
  git reset origin/main
  git branch --set-upstream-to=origin/main main
  echo [更新] Git 初始化完成，已連結遠端倉庫。
  popd
  goto :SKIP_UPDATE
)
git fetch origin >nul 2>nul
if errorlevel 1 (
  echo [更新] 無法連線到遠端，跳過更新檢查。
  popd
  goto :SKIP_UPDATE
)

REM Compare local HEAD with remote
for /f "delims=" %%A in ('git rev-parse HEAD') do set "LOCAL_HEAD=%%A"
for /f "delims=" %%A in ('git rev-parse origin/main') do set "REMOTE_HEAD=%%A"

if "%LOCAL_HEAD%"=="%REMOTE_HEAD%" (
  echo [更新] 已是最新版本。
  popd
  goto :SKIP_UPDATE
)

echo.
echo [更新] 發現新版本！
set "UPDATE_CHOICE=N"
set /p "UPDATE_CHOICE=是否要立即更新？(Y/N，預設N)： "
if /i not "%UPDATE_CHOICE%"=="Y" (
  echo [更新] 已跳過。
  popd
  goto :SKIP_UPDATE
)

echo [更新] 更新中...
git pull --ff-only origin main
if errorlevel 1 (
  echo [更新] 更新失敗，將以目前版本繼續啟動。
) else (
  echo [更新] 更新成功！
)
popd

:SKIP_UPDATE

REM Ensure venv exists
if not exist "%SCRIPT_DIR%.venv" (
  echo Creating virtual environment...
  %PYTHON% -m venv "%SCRIPT_DIR%.venv"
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

echo Current requirements hash: %REQ_HASH%
echo Previous requirements hash: %OLD_HASH%

set INSTALL_REQ=0
if not defined OLD_HASH (
  set INSTALL_REQ=1
) else (
  if /i "%OLD_HASH%" NEQ "%REQ_HASH%" set INSTALL_REQ=1
)

REM Install if needed
if %INSTALL_REQ%==1 (
  echo Installing dependencies...
  python -m pip install --upgrade pip
  pip install -r "%REQUIREMENTS%"
  > "%HASH_FILE%" (
    <nul set /p="%REQ_HASH%"
  )
) else (
  echo Dependencies unchanged, skipping installation.
)

echo Starting application...
start "" "%SCRIPT_DIR%.venv\Scripts\pythonw.exe" "%SCRIPT_DIR%main.py"

endlocal
exit /b
