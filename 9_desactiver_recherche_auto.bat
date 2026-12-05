@echo off
schtasks /Delete /F /TN "Agent stage - matin"
schtasks /Delete /F /TN "Agent stage - soir"
echo Recherche automatique desactivee.
pause
