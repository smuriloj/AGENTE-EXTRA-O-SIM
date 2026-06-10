@echo off
chcp 65001 >nul 2>&1
title EXTRATOR CNC - Instalar Chromium
color 0E

echo.
echo  ================================================================
echo   EXTRATOR CNC - INSTALAR NAVEGADOR CHROMIUM
echo  ================================================================
echo.
echo   O Extrator CNC precisa do navegador Chromium instalado.
echo   Este script instala automaticamente.
echo   (Precisa rodar apenas UMA VEZ)
echo.
echo  ================================================================
echo.

:: Ir para o diretorio do script
cd /d "%~dp0"

:: Verificar se Python existe (para rodar playwright install)
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  Python nao encontrado. Tentando instalar via npx...
    npx playwright install chromium 2>nul
    if %errorlevel% neq 0 (
        echo.
        echo  ================================================================
        echo   INSTALACAO MANUAL NECESSARIA
        echo  ================================================================
        echo.
        echo   Instale Python 3.10+ de: https://www.python.org
        echo   Depois execute:
        echo     pip install playwright
        echo     playwright install chromium
        echo.
        pause
        exit /b 1
    )
    goto :success
)

:: Instalar playwright e chromium via Python
echo  Instalando Playwright...
pip install playwright --quiet 2>nul

echo  Instalando Chromium (pode levar 1-2 minutos)...
playwright install chromium

if %errorlevel% neq 0 (
    echo.
    echo  Tentando metodo alternativo...
    python -m playwright install chromium
)

:success
echo.
echo  ================================================================
echo   CHROMIUM INSTALADO COM SUCESSO!
echo  ================================================================
echo.
echo   Agora voce pode executar o ExtratorCNC.exe
echo.
echo  ================================================================
echo.
pause
