@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Configuration des cles (laisse vide et appuie sur Entree pour passer) ===
echo.
set /p AK="Cle API Anthropic (console.anthropic.com) : "
if not "%AK%"=="" setx ANTHROPIC_API_KEY "%AK%" >nul
set /p FTID="France Travail - client_id (francetravail.io) : "
if not "%FTID%"=="" setx FT_CLIENT_ID "%FTID%" >nul
set /p FTSEC="France Travail - client_secret : "
if not "%FTSEC%"=="" setx FT_CLIENT_SECRET "%FTSEC%" >nul
set /p AZID="Adzuna - app_id (developer.adzuna.com) : "
if not "%AZID%"=="" setx ADZUNA_APP_ID "%AZID%" >nul
set /p AZKEY="Adzuna - app_key : "
if not "%AZKEY%"=="" setx ADZUNA_APP_KEY "%AZKEY%" >nul
set /p SMU="Envoi direct : adresse Gmail (sinon vide) : "
if not "%SMU%"=="" setx SMTP_USER "%SMU%" >nul
set /p SMP="Envoi direct : mot de passe d'application Gmail (sinon vide) : "
if not "%SMP%"=="" setx SMTP_PASSWORD "%SMP%" >nul
echo.
echo Cles enregistrees. Ferme cette fenetre : elles seront actives dans les prochaines.
pause
