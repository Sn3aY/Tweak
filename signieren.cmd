@echo off
rem Braucht: eigenes Code-Signing-Zertifikat, signtool (Windows SDK), Inno Setup (ISCC im PATH).
rem Den heruntergeladenen App-Ordner vorher nach dist\NexusOptimizer entpacken.
cd /d %~dp0
set S=signtool sign /a /fd SHA256 /tr http://timestamp.digicert.com /td SHA256
for /r dist %%f in (*.exe *.dll *.pyd) do (signtool verify /pa "%%f" >nul 2>&1 || %S% "%%f" || exit /b 1)
iscc "/Ssign=%S% $f" /DSign installer.iss
pause
