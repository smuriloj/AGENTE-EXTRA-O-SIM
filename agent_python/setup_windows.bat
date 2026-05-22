@echo off
chcp 65001 >nul 2>&1
title EXTRATOR CNC - Instalacao
color 0A

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║     EXTRATOR CNC - INSTALACAO AUTOMATICA            ║
echo ║     Portal BMG - Agente de Ativacao de Leads        ║
echo ╚══════════════════════════════════════════════════════╝
echo.

:: Verificar Python
echo [1/4] Verificando Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo ERRO: Python nao encontrado!
    echo Instale Python 3.11+ de: https://www.python.org/downloads/
    echo IMPORTANTE: Marque "Add Python to PATH" durante instalacao.
    echo.
    pause
    exit /b 1
)
python --version
echo      OK!
echo.

:: Instalar dependencias
echo [2/4] Instalando dependencias Python...
echo      (playwright, openpyxl, openai, python-dotenv)
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo ERRO ao instalar dependencias!
    echo Tente manualmente: pip install -r requirements.txt
    pause
    exit /b 1
)
echo      OK!
echo.

:: Instalar Chromium para Playwright
echo [3/4] Instalando Chromium para automacao...
echo      (pode demorar 1-2 minutos na primeira vez)
playwright install chromium
if %errorlevel% neq 0 (
    echo.
    echo ERRO ao instalar Chromium!
    echo Tente: python -m playwright install chromium
    pause
    exit /b 1
)
echo      OK!
echo.

:: Verificar .env
echo [4/4] Verificando configuracao...
if not exist ".env" (
    echo      Arquivo .env nao encontrado.
    echo      Criando a partir do .env.example...
    copy .env.example .env >nul
    echo.
    echo ══════════════════════════════════════════════════════
    echo  IMPORTANTE: Edite o arquivo .env com suas credenciais
    echo  Abra: %cd%\.env
    echo  Configure: OPENAI_API_KEY e BMG_PASSWORD
    echo ══════════════════════════════════════════════════════
) else (
    echo      .env encontrado - OK!
)
echo.

:: Criar diretorios
if not exist "logs" mkdir logs
if not exist "screenshots" mkdir screenshots

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║          INSTALACAO CONCLUIDA COM SUCESSO!          ║
echo ║                                                      ║
echo ║  Para iniciar o agente:                              ║
echo ║    1. Dê duplo-clique em iniciar.bat                ║
echo ║    OU                                                ║
echo ║    2. Execute: python run_agent.py                   ║
echo ║                                                      ║
echo ║  Certifique-se que:                                  ║
echo ║    - O .env tem sua OPENAI_API_KEY                   ║
echo ║    - BALDES.xlsx esta na area de trabalho            ║
echo ║    - Google Chrome esta instalado                    ║
echo ╚══════════════════════════════════════════════════════╝
echo.
pause
