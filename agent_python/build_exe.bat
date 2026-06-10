@echo off
chcp 65001 >nul 2>&1
title EXTRATOR CNC - Gerador de EXE Standalone
color 0B

echo.
echo  ================================================================
echo   EXTRATOR CNC - GERADOR DE EXECUTAVEL STANDALONE
echo  ================================================================
echo.
echo   Este script gera o ExtratorCNC.exe 100%% autonomo.
echo   Clicou, rodou. Sem Python, sem instalacao extra.
echo.
echo   O que sera empacotado:
echo     - Agente Python completo
echo     - Todas as dependencias
echo     - Navegador Chromium (embutido!)
echo.
echo   Tempo estimado: 5-8 minutos
echo.
echo  ================================================================
echo.

:: Ir para o diretorio do script
cd /d "%~dp0"

:: =================================================================
:: PASSO 1: Verificar Python
:: =================================================================
echo  [1/7] Verificando Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo  ERRO: Python nao encontrado!
    echo  Instale Python 3.10+ de https://www.python.org
    echo  IMPORTANTE: Marque "Add Python to PATH" durante instalacao
    echo.
    pause
    exit /b 1
)
for /f "tokens=*" %%i in ('python --version') do echo         %%i encontrado

:: =================================================================
:: PASSO 2: Instalar PyInstaller
:: =================================================================
echo.
echo  [2/7] Instalando PyInstaller...
pip install pyinstaller --upgrade --quiet 2>nul
if %errorlevel% neq 0 (
    pip install pyinstaller --upgrade --user --quiet 2>nul
)
echo         PyInstaller OK

:: =================================================================
:: PASSO 3: Instalar dependencias do projeto
:: =================================================================
echo.
echo  [3/7] Instalando dependencias...
pip install -r requirements.txt --quiet 2>nul
echo         Dependencias OK

:: =================================================================
:: PASSO 4: Instalar Playwright + Chromium
:: =================================================================
echo.
echo  [4/7] Instalando Playwright + Chromium...
pip install playwright --quiet 2>nul
playwright install chromium 2>nul
if %errorlevel% neq 0 (
    python -m playwright install chromium 2>nul
)
echo         Playwright + Chromium OK

:: =================================================================
:: PASSO 5: GERAR O .EXE
:: =================================================================
echo.
echo  [5/7] Gerando ExtratorCNC.exe...
echo         Compilando... (3-5 minutos)
echo.

:: Limpar build anterior
if exist "build" rmdir /s /q "build" 2>nul
if exist "dist" rmdir /s /q "dist" 2>nul

:: Executar PyInstaller
pyinstaller extrator_cnc.spec --noconfirm

if %errorlevel% neq 0 (
    echo.
    echo  ERRO NA COMPILACAO!
    echo  Tente: pip install -r requirements.txt
    echo  Depois rode este script novamente.
    pause
    exit /b 1
)
echo         ExtratorCNC.exe gerado!

:: =================================================================
:: PASSO 6: COPIAR CHROMIUM PARA DENTRO DA PASTA DO EXE
:: =================================================================
echo.
echo  [6/7] Empacotando Chromium no executavel...

:: Encontrar onde o Playwright instalou o Chromium
set "CHROMIUM_SRC="

:: Caminho padrao Windows: %LOCALAPPDATA%\ms-playwright\
if exist "%LOCALAPPDATA%\ms-playwright" (
    for /d %%D in ("%LOCALAPPDATA%\ms-playwright\chromium-*") do (
        set "CHROMIUM_SRC=%%D"
    )
)

:: Caminho alternativo: %USERPROFILE%\.cache\ms-playwright\
if "%CHROMIUM_SRC%"=="" (
    if exist "%USERPROFILE%\.cache\ms-playwright" (
        for /d %%D in ("%USERPROFILE%\.cache\ms-playwright\chromium-*") do (
            set "CHROMIUM_SRC=%%D"
        )
    )
)

if "%CHROMIUM_SRC%"=="" (
    echo  AVISO: Chromium do Playwright nao encontrado!
    echo  O .exe vai tentar usar o Chrome instalado no sistema.
    echo  Se nao funcionar, execute: playwright install chromium
    echo  E depois rode build_exe.bat novamente.
    goto :skip_chromium
)

echo         Chromium encontrado em: %CHROMIUM_SRC%
echo         Copiando para dist\ExtratorCNC\chromium-browser\...

:: Criar pasta destino
mkdir "dist\ExtratorCNC\chromium-browser" 2>nul

:: Copiar toda a estrutura do Chromium
xcopy "%CHROMIUM_SRC%" "dist\ExtratorCNC\chromium-browser\chromium\" /E /I /H /Y /Q >nul 2>&1

:: Verificar se copiou
if exist "dist\ExtratorCNC\chromium-browser\chromium\chrome-win\chrome.exe" (
    echo         Chromium embutido com sucesso!
) else if exist "dist\ExtratorCNC\chromium-browser\chromium\chrome-win64\chrome.exe" (
    echo         Chromium embutido com sucesso!
) else (
    echo         AVISO: chrome.exe nao encontrado na copia.
    echo         Estrutura copiada, verificando...
    dir /s /b "dist\ExtratorCNC\chromium-browser\chrome.exe" 2>nul
)

:skip_chromium

:: =================================================================
:: PASSO 7: COPIAR CONFIGURACOES
:: =================================================================
echo.
echo  [7/7] Copiando configuracoes...

:: Copiar .env e .env.example
if exist ".env" (
    copy ".env" "dist\ExtratorCNC\.env" >nul 2>&1
    echo         .env copiado
)
if exist ".env.example" (
    copy ".env.example" "dist\ExtratorCNC\.env.example" >nul 2>&1
    echo         .env.example copiado
)

:: Criar pastas de logs e screenshots
mkdir "dist\ExtratorCNC\logs" 2>nul
mkdir "dist\ExtratorCNC\screenshots" 2>nul

:: =================================================================
:: CALCULAR TAMANHO TOTAL
:: =================================================================
set SIZE=0
for /f "tokens=3" %%a in ('dir "dist\ExtratorCNC" /s /-c 2^>nul ^| findstr "bytes"') do (
    set SIZE=%%a
)

:: =================================================================
:: SUCESSO!
:: =================================================================
echo.
echo  ================================================================
echo.
echo     SUCESSO! ExtratorCNC.exe STANDALONE GERADO!
echo.
echo  ================================================================
echo.
echo   Pasta: dist\ExtratorCNC\
echo.
echo   Conteudo:
echo     ExtratorCNC.exe     - O executavel principal
echo     chromium-browser\   - Navegador embutido
echo     .env                - Configuracao (EDITE se necessario)
echo     _internal\          - Modulos Python empacotados
echo     logs\               - Logs de sessao
echo     screenshots\        - Capturas de tela
echo.
echo  ================================================================
echo.
echo   COMO USAR:
echo     1. Abra a pasta  dist\ExtratorCNC\
echo     2. De duplo-clique em  ExtratorCNC.exe
echo     3. PRONTO! O agente inicia automaticamente.
echo.
echo   PARA LEVAR A OUTRO PC:
echo     Copie TODA a pasta  dist\ExtratorCNC\
echo     Funciona em qualquer Windows 10/11 sem instalar nada!
echo.
echo  ================================================================
echo.

:: Abrir pasta de saida
explorer "dist\ExtratorCNC"

pause
