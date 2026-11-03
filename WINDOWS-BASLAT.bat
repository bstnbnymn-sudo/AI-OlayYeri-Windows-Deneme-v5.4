@echo off
cd /d "%~dp0"
if not exist "Windows-Uygulamasi\AIOlayYeri.exe" (
 echo Once WINDOWS-OLUSTUR.bat dosyasini calistirin.
 pause
 exit /b 1
)
start "" "Windows-Uygulamasi\AIOlayYeri.exe"
