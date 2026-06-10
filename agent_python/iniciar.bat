@echo off
chcp 65001 >nul 2>&1
title EXTRATOR CNC - Agente de Ativacao
color 0E

echo.
echo  ============================================
echo   EXTRATOR CNC v6.5c - 100%% GUI Desktop
echo  ============================================
echo  (Interface grafica - ZERO console)
echo.

:: Ir para o diretorio do script
cd /d "%~dp0"

:: Verificar .env - se nao existe, copiar do .env.example
if not exist ".env" (
    if exist ".env.example" (
        echo  .env nao encontrado - copiando de .env.example...
        copy ".env.example" ".env" >nul
        echo  IMPORTANTE: Edite o arquivo .env com suas credenciais!
        echo  Abrindo .env no Bloco de Notas...
        notepad ".env"
        echo.
        echo  Apos editar e salvar o .env, pressione qualquer tecla para continuar.
        pause
    ) else (
        echo  ERRO: Arquivo .env nao encontrado!
        echo  Crie o arquivo .env com suas credenciais.
        echo  Execute setup_windows.bat primeiro.
        pause
        exit /b 1
    )
)

:: Verificar Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  ERRO: Python nao encontrado!
    echo  Execute setup_windows.bat primeiro.
    pause
    exit /b 1
)

:: Executar agente
echo  Iniciando agente...
echo.
python run_agent.py

echo.
echo  Agente finalizado.
echo.
pause
