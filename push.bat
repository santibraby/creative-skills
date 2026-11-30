@echo off
REM Push creative-skills to GitHub (santibraby/creative-skills). Double-click to run.
REM Uses Git for Windows and its own GitHub sign-in (a browser window the first time).
cd /d "%~dp0"
where git >nul 2>nul || (echo Git for Windows is not installed: https://git-scm.com/download/win & pause & exit /b 1)
set "SD=%CD:\=/%"
set "G=git -c safe.directory=%SD%"
%G% config user.name >nul 2>nul || %G% config user.name "santibraby"
%G% config user.email >nul 2>nul || %G% config user.email "santibraby@users.noreply.github.com"
%G% add -A
%G% diff --cached --quiet || %G% commit -m "Update %date% %time%"
%G% push -u origin main
if errorlevel 1 (echo. & echo Push failed - see the message above. & pause & exit /b 1)
echo. & echo Pushed to https://github.com/santibraby/creative-skills
pause
