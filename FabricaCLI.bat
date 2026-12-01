@echo off
setlocal
rem FabricaCLI - inicializador portatil (ADR-0003).
rem Usa SEMPRE o Python embutido desta pasta. Nao recorre ao Python do sistema.
set "RAIZ=%~dp0"
set "PYTHONUTF8=1"

if not exist "%RAIZ%python\python.exe" goto :sem_python

"%RAIZ%python\python.exe" "%RAIZ%main.py" %*
set "CODIGO=%ERRORLEVEL%"
if not "%CODIGO%"=="0" pause
exit /b %CODIGO%

:sem_python
echo [FabricaCLI] Python embutido nao encontrado em "%RAIZ%python\".
if exist "%RAIZ%python\bin\python3" (
    echo Esta pasta e o pacote para LINUX ^(tem python\bin\python3^). No Windows, use o pacote Windows:
    echo     FabricaCLI-^<commit^>-windows.zip  ^(gerado com: python scripts\montar_pacote.py --plataforma windows^)
    goto :fim_erro
)
if exist "%RAIZ%.git\" if not exist "%RAIZ%python\" (
    echo Esta pasta e um clone do repositorio ^(desenvolvimento^), que nao leva o Python embutido.
    echo Para desenvolver: conda activate fabricacli e depois python main.py
    echo Para instalar: use o pacote FabricaCLI-^<commit^>-windows.zip ^(veja docs\distribuicao.md^)
    goto :fim_erro
)
echo A pasta python\ esta incompleta. Extraia o pacote FabricaCLI-^<commit^>-windows.zip de novo.
echo Se o antivirus removeu o python.exe, libere o arquivo e extraia de novo. Veja docs\distribuicao.md

:fim_erro
pause
exit /b 1
