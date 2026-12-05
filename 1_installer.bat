@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Choisit le Python de python.org (lanceur py) avant celui de MSYS2
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
echo === Installation de l'agent de stage ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python n'est pas installe. Installe-le depuis https://www.python.org/downloads/ en cochant "Add python.exe to PATH", puis relance ce fichier.
  pause
  exit /b 1
)
%PY% --version
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
echo.
echo Installation terminee. Lance maintenant 0_configurer_profil.bat, puis 2_configurer_cles.bat (facultatif) et 3_chercher_offres.bat
pause
