@echo off
rem Builds dist\DOS2Builder.exe (one file, can be sent to a friend).
cd /d "%~dp0"
".venv\Scripts\python.exe" -m pytest -q || goto :fail
".venv\Scripts\python.exe" tools\make_icon.py || goto :fail
rem the in-game mod, installed from the app (Mod window); needs LSLib in tools\lslib
".venv\Scripts\python.exe" tools\build_mod.py --no-install || goto :fail
".venv\Scripts\pyinstaller.exe" DOS2Builder.spec --noconfirm --clean || goto :fail
rem modules inside this exe, for tests\test_runtime.py: commit tests\runtime_modules.txt with the new exe
".venv\Scripts\python.exe" tools\runtime_modules.py || goto :fail
echo.
echo Done: dist\DOS2Builder.exe
goto :eof
:fail
echo Build failed.
exit /b 1
