@echo off
chcp 65001 >nul
echo Activation de la recherche automatique (tous les jours a 9h et 18h, quand le PC est allume)...
schtasks /Create /F /SC DAILY /ST 09:00 /TN "Agent stage - matin" /TR "\"%~dp08_recherche_auto.bat\""
schtasks /Create /F /SC DAILY /ST 18:00 /TN "Agent stage - soir" /TR "\"%~dp08_recherche_auto.bat\""
echo.
echo C'est fait. Pour arreter : lance 9_desactiver_recherche_auto.bat
pause
