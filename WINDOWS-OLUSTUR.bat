@echo off
setlocal
cd /d "%~dp0"
echo AI Olay Yeri Kroki Windows derlemesi
where dotnet >nul 2>nul
if errorlevel 1 (
 echo HATA: .NET 8 SDK kurulu degil. https://dotnet.microsoft.com/download/dotnet/8.0
 pause
 exit /b 1
)
dotnet publish "Desktop\AIOlayYeri.csproj" -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -o "Windows-Uygulamasi"
if errorlevel 1 (
 echo HATA: Derleme basarisiz. Hata mesajini paylasin.
 pause
 exit /b 1
)
xcopy "AI-Engine" "Windows-Uygulamasi\AI-Engine\" /E /I /Y >nul
xcopy "Examples" "Windows-Uygulamasi\Examples\" /E /I /Y >nul
copy "requirements.txt" "Windows-Uygulamasi\requirements.txt" >nul
echo.
echo Windows-Uygulamasi\AIOlayYeri.exe olusturuldu.
echo Video analizi icin Python 3 ve pip install -r requirements.txt gerekir.
pause
