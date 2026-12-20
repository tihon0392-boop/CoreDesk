@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Обновление и сборка CoreDesk ===

taskkill /F /IM CoreDesk.exe >nul 2>&1
timeout /t 1 /nobreak >nul

if exist "dist\CoreDesk\Data" (
    if exist "_backup_data" rmdir /S /Q "_backup_data"
    xcopy /E /I /Y "dist\CoreDesk\Data" "_backup_data" >nul
)

set PYEXE=.venv\Scripts\python.exe
set PYINSTALLER=.venv\Scripts\pyinstaller.exe
if not exist "%PYEXE%" set PYEXE=python
if not exist "%PYINSTALLER%" set PYINSTALLER=pyinstaller

"%PYEXE%" -c "from pathlib import Path; from PySide6.QtGui import QGuiApplication; from ui.app_icon import ensure_ico_file; app=QGuiApplication([]); ensure_ico_file(Path('Data/app_icon.ico'))"

"%PYINSTALLER%" --noconfirm --clean --onedir --windowed ^
    --name "CoreDesk" ^
    --icon "Data\app_icon.ico" ^
    --hidden-import "win32com.client" ^
    --hidden-import "pythoncom" ^
    --hidden-import "pywintypes" ^
    main.py

if exist "dist\CoreDesk\CoreDesk.exe" (
    if not exist "dist\CoreDesk\Data" mkdir "dist\CoreDesk\Data"
    if exist "_backup_data" (
        xcopy /E /I /Y "_backup_data" "dist\CoreDesk\Data" >nul
        rmdir /S /Q "_backup_data"
    ) else (
        if exist "Data\app_state.db" copy /Y "Data\app_state.db" "dist\CoreDesk\Data\app_state.db" >nul
        if exist "Data\icons" xcopy /E /I /Y "Data\icons" "dist\CoreDesk\Data\icons" >nul
    )
    if exist "Data\app_icon.ico" copy /Y "Data\app_icon.ico" "dist\CoreDesk\Data\app_icon.ico" >nul
    echo.
    echo [ГОТОВО] CoreDesk обновлён и запускается...
    start "" "dist\CoreDesk\CoreDesk.exe"
) else (
    echo.
    echo [ОШИБКА] Сборка не удалась. Проверьте установку pyinstaller в .venv
    pause
)
