@echo off
setlocal
pushd "%~dp0.." || exit /b 1
python -B tools\team.py release
set "rc=%errorlevel%"
popd
pause
exit /b %rc%
