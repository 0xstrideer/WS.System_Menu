@echo off
rem Launcher Windows (CMD e PowerShell).  Uso: launch.cmd [caminho\para\menu.toml]
rem Mensagens sem acentos de proposito: o CMD pode estar em outra code page.
setlocal

set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "CONFIG=%~1"
if "%CONFIG%"=="" set "CONFIG=%ROOT%\config\menu.toml"

rem 1) launcher oficial "py -3"; 2) "python" no PATH.
rem O alias da Microsoft Store para "python" falha no teste abaixo e e ignorado.
set "PY="
py -3 -c "" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "" >nul 2>&1 && set "PY=python"

if not defined PY (
    echo [x] Python 3 nao encontrado.
    echo     Instale com: winget install Python.Python.3.12
    echo     ou baixe em https://www.python.org/downloads/
    exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [x] Python 3.10+ necessario. Versao encontrada:
    %PY% --version
    echo     Arquivos .toml exigem 3.11+; no 3.10 use a configuracao em .json.
    exit /b 1
)

set "PYTHONPATH=%ROOT%;%PYTHONPATH%"
%PY% -m menu_core "%CONFIG%"
exit /b %errorlevel%
