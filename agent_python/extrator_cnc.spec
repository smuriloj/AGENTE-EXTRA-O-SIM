# -*- mode: python ; coding: utf-8 -*-
# =============================================================================
#  EXTRATOR CNC - PyInstaller Spec File
# =============================================================================
#  Este arquivo configura como o PyInstaller empacota o ExtratorCNC.exe
#  
#  USO: pyinstaller extrator_cnc.spec --noconfirm
#  OU:  build_exe.bat (automatico)
# =============================================================================

import os
import sys
from pathlib import Path

# Diretorio base do projeto
BASE_DIR = os.path.dirname(os.path.abspath(SPECPATH))

# Verificar se o icone existe
icon_path = os.path.join(BASE_DIR, 'assets', 'icon.ico')
if not os.path.exists(icon_path):
    icon_path = None

# =============================================================================
# COLETAR TODOS OS ARQUIVOS PYTHON DO PROJETO
# =============================================================================
# O PyInstaller precisa saber sobre todos os modulos

# Hidden imports - modulos que o PyInstaller pode nao detectar automaticamente
hidden_imports = [
    # Modulos do projeto
    'modules',
    'modules.bmg_flow_executor',
    'modules.vision_module',
    'modules.excel_manager',
    'modules.anti_detection',
    'modules.logger_module',
    'modules.bmg_login_executor',
    'modules.browser_executor',
    'core',
    'core.agent',
    'core.state_machine',
    'rules',
    'rules.rule_engine',
    
    # GUI (v6.5c — 100% interface grafica)
    'tkinter',
    'tkinter.scrolledtext',
    'tkinter.messagebox',
    'tkinter.filedialog',
    'tkinter.font',
    
    # Dependencias que podem nao ser detectadas
    'playwright',
    'playwright.async_api',
    'playwright.sync_api',
    'playwright._impl',
    'playwright._impl._api_types',
    'openpyxl',
    'openpyxl.styles',
    'openpyxl.utils',
    'openai',
    'openai.resources',
    'dotenv',
    'asyncio',
    'hashlib',
    'json',
    'logging',
    'pathlib',
    'unicodedata',
    'base64',
    'dataclasses',
    'enum',
    'typing',
]

# =============================================================================
# DADOS ADICIONAIS (arquivos nao-Python que devem ir junto)
# =============================================================================
datas = [
    # Configs do portal
    (os.path.join(BASE_DIR, 'config_portal_bmg.py'), '.'),
    (os.path.join(BASE_DIR, 'config_portal_bmg_full.py'), '.'),
    
    # .env.example como template
    (os.path.join(BASE_DIR, '.env.example'), '.'),
]

# Adicionar icone se existir
if os.path.exists(os.path.join(BASE_DIR, 'assets', 'icon.png')):
    datas.append((os.path.join(BASE_DIR, 'assets', 'icon.png'), 'assets'))
if os.path.exists(os.path.join(BASE_DIR, 'assets', 'icon.ico')):
    datas.append((os.path.join(BASE_DIR, 'assets', 'icon.ico'), 'assets'))

# =============================================================================
# ANALISE
# =============================================================================
a = Analysis(
    [os.path.join(BASE_DIR, 'run_agent.py')],
    pathex=[BASE_DIR],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[os.path.join(BASE_DIR, 'hooks')],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Excluir modulos pesados e desnecessarios
        # NOTA: tkinter NAO excluido — usado pela GUI (v6.5c)
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PIL',
        'Pillow',
        'cv2',
        'tensorflow',
        'torch',
        'pytest',
        'unittest',
        '_pytest',
    ],
    noarchive=False,
    optimize=0,
)

# =============================================================================
# EMPACOTAMENTO
# =============================================================================
pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ExtratorCNC',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # v6.5c: 100% GUI — ZERO janela CMD
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
    version_info=None,
)

# =============================================================================
# COLETAR TUDO NA PASTA dist/ExtratorCNC/
# =============================================================================
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ExtratorCNC',
)
