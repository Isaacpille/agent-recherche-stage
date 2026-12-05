@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Choisit le Python de python.org (lanceur py) avant celui de MSYS2
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
set /p ENT="Nom de l'entreprise (comme dans le tableau) : "
set /p ST="Nouveau statut (Envoyee, Relancee, Entretien, Refus, Acceptee) : "
%PY% agent.py marquer "%ENT%" %ST%
pause
