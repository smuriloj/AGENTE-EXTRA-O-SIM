@echo off
chcp 65001 >nul 2>&1
title EXTRATOR CNC - Agente de Ativacao
color 0E

echo.
echo  Iniciando Extrator CNC...
echo  (Ctrl+C para parar)
echo.

:: Ir para o diretorio do script
cd /d "%~dp0"

:: Verificar .env
if not exist ".env" (
    echo ERRO: Arquivo .env nao encontrado!
    echo Execute setup_windows.bat primeiro.
    pause
    exit /b 1
)

:: Verificar Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERRO: Python nao encontrado!
    echo Execute setup_windows.bat primeiro.
    pause
    exit /b 1
)

:: Executar agente
python run_agent.py

echo.
echo  Agente finalizado.
echo.
pause
