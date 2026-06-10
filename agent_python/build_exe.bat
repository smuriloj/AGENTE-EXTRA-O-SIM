@echo off
chcp 65001 >nul 2>&1
title EXTRATOR CNC - Gerador de EXE
color 0B

echo.
echo  ================================================================
echo   EXTRATOR CNC - GERADOR DE EXECUTAVEL (.EXE)
echo  ================================================================
echo.
echo   Este script vai gerar o ExtratorCNC.exe
echo   Tempo estimado: 3-5 minutos na primeira vez
echo.
echo  ================================================================
echo.

:: Ir para o diretorio do script
cd /d "%~dp0"

:: =================================================================
:: PASSO 1: Verificar Python
:: =================================================================
echo  [1/5] Verificando Python...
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
:: PASSO 2: Instalar/atualizar PyInstaller
:: =================================================================
echo.
echo  [2/5] Instalando PyInstaller...
pip install pyinstaller --upgrade --quiet 2>nul
if %errorlevel% neq 0 (
    echo         Tentando com --user...
    pip install pyinstaller --upgrade --user --quiet 2>nul
)
echo         PyInstaller OK

:: =================================================================
:: PASSO 3: Instalar dependencias do projeto
:: =================================================================
echo.
echo  [3/5] Instalando dependencias do projeto...
pip install -r requirements.txt --quiet 2>nul
echo         Dependencias OK

:: =================================================================
:: PASSO 4: Instalar Playwright Chromium
:: =================================================================
echo.
echo  [4/5] Verificando Playwright Chromium...
python -c "from playwright.sync_api import sync_playwright" 2>nul
if %errorlevel% neq 0 (
    echo         Instalando Playwright browsers...
    playwright install chromium
) else (
    echo         Playwright OK
)

:: =================================================================
:: PASSO 5: GERAR O .EXE
:: =================================================================
echo.
echo  [5/5] Gerando ExtratorCNC.exe...
echo         Isso pode levar 3-5 minutos...
echo.

:: Limpar build anterior
if exist "build" rmdir /s /q "build" 2>nul
if exist "dist" rmdir /s /q "dist" 2>nul

:: Executar PyInstaller com spec
pyinstaller extrator_cnc.spec --noconfirm

if %errorlevel% neq 0 (
    echo.
    echo  ================================================================
    echo   ERRO NA COMPILACAO!
    echo  ================================================================
    echo.
    echo   Se o erro for sobre modulo nao encontrado, tente:
    echo   1. pip install -r requirements.txt
    echo   2. Rodar este script novamente
    echo.
    pause
    exit /b 1
)

:: =================================================================
:: SUCESSO
:: =================================================================
echo.
echo  ================================================================
echo   SUCESSO! ExtratorCNC.exe GERADO!
echo  ================================================================
echo.
echo   Localizacao: dist\ExtratorCNC\
echo.
echo   Arquivos gerados:
echo     dist\ExtratorCNC\ExtratorCNC.exe    (o executavel)
echo     dist\ExtratorCNC\.env               (configuracao - EDITE!)
echo     dist\ExtratorCNC\.env.example       (template)
echo.
echo   COMO USAR:
echo   1. Abra a pasta  dist\ExtratorCNC\
echo   2. Edite o .env com suas credenciais (se necessario)
echo   3. De duplo-clique em ExtratorCNC.exe
echo.
echo   PARA DISTRIBUIR:
echo   - Copie TODA a pasta dist\ExtratorCNC\ para outro PC
echo   - Ou compacte como .zip e envie
echo   - NAO precisa de Python instalado no PC destino!
echo.
echo  ================================================================
echo.

:: Copiar .env e .env.example para dist
if exist ".env" copy ".env" "dist\ExtratorCNC\.env" >nul 2>&1
if exist ".env.example" copy ".env.example" "dist\ExtratorCNC\.env.example" >nul 2>&1

:: Abrir pasta de saida
explorer "dist\ExtratorCNC"

pause
