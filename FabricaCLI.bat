@echo off
setlocal
rem FabricaCLI - inicializador portatil (ADR-0003).
rem Usa SEMPRE o Python embutido desta pasta. Nao recorre ao Python do sistema.
set "RAIZ=%~dp0"
set "PYTHONUTF8=1"

if not exist "%RAIZ%python\python.exe" (
    echo [FabricaCLI] Python embutido nao encontrado em "%RAIZ%python\".
    echo Esta pasta nao veio do pacote de instalacao. Veja docs\distribuicao.md
    pause
    exit /b 1
)

"%RAIZ%python\python.exe" "%RAIZ%main.py" %*
set "CODIGO=%ERRORLEVEL%"
if not "%CODIGO%"=="0" pause
exit /b %CODIGO%
