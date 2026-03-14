@echo off
:: AfiliadoIA — Lançador de scripts locais
:: Este .bat contorna a restrição de ExecutionPolicy do PowerShell.
::
::  Uso:
::    iniciar.bat start        → inicia toda a stack
::    iniciar.bat start api    → só API (sem frontend)
::    iniciar.bat stop         → para tudo
::    iniciar.bat test         → roda todos os testes
::    iniciar.bat test cobranca → roda um módulo específico

setlocal
set ROOT=%~dp0
set ACAO=%1
set PARAM=%2

if "%ACAO%"=="" (
    echo.
    echo  Uso: iniciar.bat [start^|stop^|test] [opcoes]
    echo.
    echo  Exemplos:
    echo    iniciar.bat start              - inicia API + Worker + Frontend
    echo    iniciar.bat start api          - inicia so a API ^(sem frontend^)
    echo    iniciar.bat stop               - para tudo
    echo    iniciar.bat stop limpar        - para tudo e apaga dados do banco
    echo    iniciar.bat test               - roda todos os testes
    echo    iniciar.bat test cobranca      - roda test_cobranca.py
    echo    iniciar.bat test amazon,shopee - roda múltiplos módulos
    echo.
    goto :eof
)

if /I "%ACAO%"=="start" (
    if /I "%PARAM%"=="api" (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%start-local.ps1" -SemFrontend -SemWorker
    ) else if /I "%PARAM%"=="semworker" (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%start-local.ps1" -SemWorker
    ) else if /I "%PARAM%"=="resetar" (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%start-local.ps1" -Resetar
    ) else (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%start-local.ps1"
    )
    goto :eof
)

if /I "%ACAO%"=="stop" (
    if /I "%PARAM%"=="limpar" (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%stop-local.ps1" -LimparBanco
    ) else (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%stop-local.ps1"
    )
    goto :eof
)

if /I "%ACAO%"=="test" (
    if "%PARAM%"=="" (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%test-local.ps1"
    ) else (
        powershell.exe -ExecutionPolicy Bypass -File "%ROOT%test-local.ps1" -Modulo "%PARAM%"
    )
    goto :eof
)

echo  Acao desconhecida: %ACAO%
echo  Use: start, stop ou test
