@echo off
rem Video Subtitler - double-click to start. First run sets everything up (a few minutes).
chcp 65001 >nul
cd /d "%~dp0"
set "VENV=%~dp0.venv"
set "MARK=%VENV%\installed-1.txt"

if exist "%VENV%\Scripts\python.exe" goto install
echo.
echo  First run: setting up Video Subtitler. This takes a few minutes.
echo  第一次執行：正在安裝所需套件，需要幾分鐘。
echo.
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m venv "%VENV%"
) else (
  python -m venv "%VENV%"
)
if not exist "%VENV%\Scripts\python.exe" (
  echo.
  echo  Python 3.9 or newer was not found.
  echo  找不到 Python。請先到 https://www.python.org/downloads/ 安裝，
  echo  安裝時勾選 "Add python.exe to PATH"，再重新執行這個檔案。
  echo.
  pause
  exit /b 1
)

:install
if exist "%MARK%" goto run
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -r "app\requirements.txt"
if errorlevel 1 (
  echo.
  echo  Installing packages failed. Check the internet connection and try again.
  echo  套件安裝失敗，請確認網路連線後重新執行。
  pause
  exit /b 1
)
echo ok> "%MARK%"

:run
"%VENV%\Scripts\python.exe" "app\server.py" %*
if errorlevel 1 pause
