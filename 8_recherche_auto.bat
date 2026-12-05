@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Choisit le Python de python.org (lanceur py) avant celui de MSYS2
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
rem Recherche automatique (lancee par le Planificateur de taches) : aucune question, rien n'est envoye.
%PY% agent.py chercher --auto >> "data\recherche_auto.log" 2>&1
set NB=0
if exist "data\nb_a_regarder.txt" set /p NB=<"data\nb_a_regarder.txt"
if not "%NB%"=="0" powershell -NoProfile -Command "(New-Object -ComObject WScript.Shell).Popup('Agent stage : %NB% offre(s) a regarder. Lance 7_interface.bat ou 4_reprendre_candidatures.bat (detail dans data\derniere_recherche.txt).', 60, 'Recherche de stage', 64)" >nul
