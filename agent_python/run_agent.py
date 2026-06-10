"""
=============================================================================
  EXTRATOR CNC - Script Principal (PRODUCAO)
=============================================================================
  Execute este arquivo para iniciar o agente de ativacao de leads.
  
  USO (Windows):
  ==============
  1. ExtratorCNC.exe (executavel compilado — recomendado)
  2. python run_agent.py (direto com Python)
  3. iniciar.bat (via batch file)
  
  PRE-REQUISITOS (se rodar via Python):
  =====================================
  1. Python 3.10+ instalado
  2. pip install -r requirements.txt
  3. playwright install chromium
  4. Configurar .env com API key e credenciais
  5. Ter o arquivo BALDES.xlsx no caminho correto
=============================================================================
"""

import asyncio
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# =============================================================================
# RESOLVER DIRETORIO BASE (funciona como .py E como .exe empacotado)
# =============================================================================
# Quando empacotado com PyInstaller:
#   - sys._MEIPASS = pasta temporaria com arquivos internos
#   - sys.executable = caminho do .exe
#   - BASE_DIR = pasta do .exe (para .env, logs, screenshots)
#   - INTERNAL_DIR = pasta temporaria com modulos Python
# Quando rodando como .py:
#   - __file__ = caminho do run_agent.py
#   - BASE_DIR = INTERNAL_DIR = pasta do projeto

IS_FROZEN = getattr(sys, 'frozen', False)

if IS_FROZEN:
    BASE_DIR = Path(sys.executable).resolve().parent
    INTERNAL_DIR = Path(sys._MEIPASS)
    sys.path.insert(0, str(INTERNAL_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent
    INTERNAL_DIR = BASE_DIR

# Garantir que estamos no diretorio correto para imports
os.chdir(BASE_DIR)
sys.path.insert(0, str(BASE_DIR))

# =============================================================================
# CHROMIUM EMBUTIDO: Configurar Playwright para usar o browser local
# =============================================================================
# Quando rodando como .exe, o Chromium esta empacotado em:
#   ExtratorCNC/chromium-browser/  (copiado pelo build_exe.bat)
# A variavel PLAYWRIGHT_BROWSERS_PATH diz ao Playwright onde procurar
#
# Quando rodando como .py, usa o Chromium instalado normalmente
# =============================================================================

CHROMIUM_LOCAL_PATH = None

if IS_FROZEN:
    # Procurar Chromium empacotado junto ao .exe
    possible_paths = [
        BASE_DIR / "chromium-browser",
        BASE_DIR / "pw-browsers",
        BASE_DIR / "_internal" / "chromium-browser",
    ]
    for p in possible_paths:
        if p.exists():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(p)
            CHROMIUM_LOCAL_PATH = p
            break
else:
    # Se nao esta congelado mas tem chromium-browser local, usar
    local_chromium = BASE_DIR / "chromium-browser"
    if local_chromium.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(local_chromium)
        CHROMIUM_LOCAL_PATH = local_chromium

# Criar diretorios necessarios
LOGS_DIR = BASE_DIR / "logs"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

# Carregar .env se existir
try:
    from dotenv import load_dotenv
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    else:
        if Path(".env").exists():
            load_dotenv()
except ImportError:
    pass

# Configurar logging
log_filename = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            str(LOGS_DIR / log_filename),
            mode="w",
            encoding="utf-8",
        ),
    ],
)
logger = logging.getLogger("agent.main")


# =============================================================================
# FUNCAO: Encontrar executavel do Chromium
# =============================================================================
def find_chromium_executable() -> str:
    """Encontra o executavel do Chromium — embutido ou instalado pelo Playwright.
    
    Ordem de busca:
    1. Chromium embutido na pasta do .exe (chromium-browser/)
    2. Playwright browsers instalados no sistema
    3. Chrome instalado no sistema (fallback)
    
    Returns:
        Caminho para o executavel, ou None se nao encontrado
    """
    import glob
    
    # 1. Chromium embutido (junto ao .exe ou na pasta do projeto)
    if CHROMIUM_LOCAL_PATH and CHROMIUM_LOCAL_PATH.exists():
        # Playwright organiza: chromium-XXXX/chrome-win/chrome.exe
        patterns = [
            str(CHROMIUM_LOCAL_PATH / "**" / "chrome.exe"),
            str(CHROMIUM_LOCAL_PATH / "**" / "chromium.exe"),
            str(CHROMIUM_LOCAL_PATH / "**" / "chrome-win" / "chrome.exe"),
            str(CHROMIUM_LOCAL_PATH / "**" / "chrome-win64" / "chrome.exe"),
        ]
        for pattern in patterns:
            matches = glob.glob(pattern, recursive=True)
            if matches:
                logger.info(f"  Chromium embutido: {matches[0]}")
                return matches[0]
    
    # 2. Playwright browsers path padrao
    pw_paths = [
        Path.home() / "AppData" / "Local" / "ms-playwright",  # Windows
        Path.home() / ".cache" / "ms-playwright",  # Linux
    ]
    for pw_path in pw_paths:
        if pw_path.exists():
            patterns = [
                str(pw_path / "chromium-*" / "chrome-win" / "chrome.exe"),
                str(pw_path / "chromium-*" / "chrome-win64" / "chrome.exe"),
                str(pw_path / "chromium-*" / "chrome-linux" / "chrome"),
            ]
            for pattern in patterns:
                matches = glob.glob(pattern)
                if matches:
                    # Pegar a versao mais recente
                    matches.sort(reverse=True)
                    logger.info(f"  Chromium Playwright: {matches[0]}")
                    return matches[0]
    
    # 3. Chrome do sistema (fallback)
    system_chrome = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe"),
    ]
    for chrome in system_chrome:
        if os.path.exists(chrome):
            logger.info(f"  Chrome do sistema: {chrome}")
            return chrome
    
    return None


# =============================================================================
# CONFIGURACAO
# =============================================================================

CONFIG = {
    # Credenciais do portal BMG
    "login_url": (
        "https://portalfranqueado.help.com.br/cas/login"
        "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
    ),
    "username": os.environ.get("BMG_USERNAME", "046960.195-78"),
    "password": os.environ.get("BMG_PASSWORD", "Pedro2801**"),
    
    # OpenAI
    "openai_api_key": os.environ.get("OPENAI_API_KEY", ""),
    
    # Excel
    "baldes_path": os.environ.get(
        "BALDES_PATH",
        str(Path.home() / "Desktop" / "baldes de cnc" / "BALDES.xlsx")
    ),
    
    # Balde a processar
    "balde_nivel_1": os.environ.get("BALDE_NIVEL_1", "Credito na Conta"),
    "balde_nivel_2": os.environ.get("BALDE_NIVEL_2", "CNC Novo"),
    
    # Limites
    "max_clients": int(os.environ.get("MAX_CLIENTS", "100")),
    "max_session_minutes": int(os.environ.get("MAX_SESSION_MINUTES", "85")),
    
    # Navegador
    "headless": os.environ.get("HEADLESS", "false").lower() == "true",
    "slow_mo": int(os.environ.get("SLOW_MO", "50")),
    
    # Screenshots (path absoluto)
    "screenshot_dir": str(SCREENSHOTS_DIR),
    
    # Modo
    "mode": os.environ.get("AGENT_MODE", "supervised"),
}


def print_banner():
    """Exibe banner de inicio"""
    mode = "EXE" if IS_FROZEN else "Python"
    banner = f"""
 ================================================================
 
   ███████╗██╗  ██╗████████╗██████╗  █████╗ ████████╗ ██████╗ 
   ██╔════╝╚██╗██╔╝╚══██╔══╝██╔══██╗██╔══██╗╚══██╔══╝██╔═══╝ 
   █████╗   ╚███╔╝    ██║   ██████╔╝███████║   ██║   ██║     
   ██╔══╝   ██╔██╗    ██║   ██╔══██╗██╔══██║   ██║   ██║     
   ███████╗██╔╝ ██╗   ██║   ██║  ██║██║  ██║   ██║   ╚██████╗
   ╚══════╝╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝    ╚═════╝
 
   EXTRATOR CNC - Agente de Ativacao de Leads
   Portal BMG (portalfranqueado.help.com.br)
   v6.5 - Executavel Standalone [{mode}]
 
 ================================================================
"""
    print(banner)


def check_prerequisites():
    """Verifica pre-requisitos antes de iniciar"""
    errors = []
    warnings = []
    
    # 1. Se estamos no .exe, pular verificacao de Python version
    if not IS_FROZEN:
        if sys.version_info < (3, 10):
            errors.append(
                f"Python 3.10+ necessario (atual: {sys.version_info.major}.{sys.version_info.minor})"
            )
    
    # 2. Verificar dependencias
    missing_deps = []
    try:
        import playwright
    except ImportError:
        missing_deps.append("playwright")
    
    try:
        import openpyxl
    except ImportError:
        missing_deps.append("openpyxl")
    
    try:
        import openai
    except ImportError:
        missing_deps.append("openai")
    
    if missing_deps:
        if IS_FROZEN:
            errors.append(
                f"Modulos internos corrompidos: {', '.join(missing_deps)}\n"
                f"   Re-gere o .exe com build_exe.bat"
            )
        else:
            errors.append(
                f"Dependencias faltando: {', '.join(missing_deps)}\n"
                f"   Execute: pip install -r requirements.txt"
            )
    
    # 3. Verificar API key
    if not CONFIG["openai_api_key"]:
        warnings.append(
            "OPENAI_API_KEY nao configurada! "
            "O agente funcionara sem Vision API (modo degradado)."
        )
    
    # 4. Verificar Excel
    if not os.path.exists(CONFIG["baldes_path"]):
        warnings.append(
            f"BALDES.xlsx nao encontrado em: {CONFIG['baldes_path']}\n"
            f"   O agente criara um novo arquivo automaticamente."
        )
    
    # 5. Verificar .env
    if not (BASE_DIR / ".env").exists():
        warnings.append(
            "Arquivo .env nao encontrado.\n"
            "   Copie .env.example para .env e configure suas credenciais."
        )
    
    # 6. Verificar Chromium disponivel
    chromium_path = find_chromium_executable()
    if chromium_path:
        logger.info(f"Chromium: OK")
    else:
        if IS_FROZEN:
            errors.append(
                "Chromium nao encontrado!\n"
                "   A pasta chromium-browser/ deve estar junto ao .exe\n"
                "   Re-gere o .exe com build_exe.bat"
            )
        else:
            warnings.append(
                "Chromium nao detectado localmente.\n"
                "   O Playwright tentara usar o instalado no sistema.\n"
                "   Se falhar, execute: playwright install chromium"
            )
    
    # Exibir resultados
    if errors:
        print("\n" + "=" * 60)
        print("  ERROS CRITICOS - Corrija antes de continuar:")
        print("=" * 60)
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
        print("=" * 60 + "\n")
        return False
    
    if warnings:
        print("\n  AVISOS:")
        for w in warnings:
            logger.warning(f"  {w}")
    
    return True


async def main():
    """Funcao principal - executa o agente"""
    print_banner()
    
    # Verificar pre-requisitos
    if not check_prerequisites():
        input("\n  Pressione ENTER para sair...")
        sys.exit(1)
    
    logger.info(f"Inicio: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    logger.info(f"Diretorio: {BASE_DIR}")
    logger.info(f"Modo exe: {IS_FROZEN}")
    logger.info(f"Modo: {CONFIG['mode']}")
    logger.info(f"Balde: {CONFIG['balde_nivel_1']} -> {CONFIG['balde_nivel_2']}")
    logger.info(f"Max clientes: {CONFIG['max_clients']}")
    logger.info(f"Headless: {CONFIG['headless']}")
    logger.info(f"Sessao max: {CONFIG['max_session_minutes']} min")
    logger.info(f"Screenshots: {CONFIG['screenshot_dir']}")
    logger.info(f"Logs: {LOGS_DIR}")
    if CHROMIUM_LOCAL_PATH:
        logger.info(f"Chromium local: {CHROMIUM_LOCAL_PATH}")

    # Validar OpenAI API key
    has_api_key = bool(CONFIG["openai_api_key"])
    if has_api_key:
        logger.info(f"OpenAI API key: ...{CONFIG['openai_api_key'][-8:]}")
    
    # Validar caminho do Excel
    baldes_path = CONFIG["baldes_path"]

    # ==========================================================
    # IMPORTAR MODULOS
    # ==========================================================
    try:
        from playwright.async_api import async_playwright
        from modules.vision_module import VisionModule
        from modules.excel_manager import ExcelManager
        from modules.bmg_flow_executor import BMGFlowExecutor
        from modules.anti_detection import AntiDetection, HumanProfile
        from rules.rule_engine import RuleEngine
    except ImportError as e:
        logger.error(f"Modulo nao encontrado: {e}")
        if IS_FROZEN:
            logger.error("O executavel pode estar corrompido. Re-gere com build_exe.bat")
        else:
            logger.error("Instale: pip install -r requirements.txt")
            logger.error("Depois: playwright install chromium")
        input("\n  Pressione ENTER para sair...")
        sys.exit(1)

    # ==========================================================
    # INICIALIZAR COMPONENTES
    # ==========================================================
    logger.info("Inicializando Excel...")
    excel = ExcelManager(baldes_path)
    
    if os.path.exists(baldes_path):
        backup_path = excel.create_backup()
        logger.info(f"Backup: {backup_path}")

    existing_cpfs = excel.get_existing_cpfs()
    logger.info(f"CPFs existentes: {len(existing_cpfs)}")

    vision = VisionModule(
        api_key=CONFIG["openai_api_key"],
        screenshot_dir=str(SCREENSHOTS_DIR),
    )

    rules = RuleEngine()
    stats = rules.get_stats()
    logger.info(
        f"Motor de regras: {stats['total_rules']} regras "
        f"({stats['bmg_rules']} BMG-especificas)"
    )

    profile = HumanProfile(
        typing_speed_wpm=45,
        typing_variance=0.3,
        mouse_speed=1.0,
        pause_between_actions=(0.5, 2.0),
        error_probability=0.01,
    )
    anti = AntiDetection(profile=profile)

    # ==========================================================
    # INICIALIZAR PLAYWRIGHT (SEM async with para NAO fechar auto)
    # v6.2: O browser so fecha com confirmacao do usuario!
    # v6.5: Detecta Chromium embutido para .exe standalone
    # ==========================================================
    logger.info("Iniciando navegador Chrome...")
    
    pw = await async_playwright().start()
    browser = None
    
    try:
        # Determinar argumentos de lancamento
        launch_args = {
            "headless": CONFIG["headless"],
            "slow_mo": CONFIG["slow_mo"],
            "args": anti.get_browser_args(),
        }
        
        # v6.5: Se temos Chromium embutido ou Chrome do sistema, usar diretamente
        chromium_exe = find_chromium_executable()
        if chromium_exe:
            launch_args["executable_path"] = chromium_exe
            logger.info(f"  Usando browser: {chromium_exe}")
        else:
            logger.info("  Usando Chromium padrao do Playwright")
        
        browser = await pw.chromium.launch(**launch_args)

        context_opts = anti.get_context_options()
        context_opts["ignore_https_errors"] = True
        context = await browser.new_context(**context_opts)
        await context.add_init_script(anti.get_init_script())

        page = await context.new_page()
        logger.info("Navegador iniciado com anti-deteccao ativada")

        # ======================================================
        # CRIAR EXECUTOR DE FLUXO
        # ======================================================
        flow = BMGFlowExecutor(
            page=page,
            vision_module=vision,
            excel_manager=excel,
            rule_engine=rules,
            config=CONFIG,
            anti_detection=anti,
        )

        # ======================================================
        # EXECUTAR SESSAO
        # ======================================================
        logger.info("\n" + "=" * 80)
        logger.info("  INICIANDO SESSAO DE ATIVACAO")
        logger.info("=" * 80 + "\n")

        summary = await flow.execute_full_session(
            nivel_1=CONFIG["balde_nivel_1"],
            nivel_2=CONFIG["balde_nivel_2"],
            max_clients=CONFIG["max_clients"],
        )

        # ======================================================
        # EXIBIR RESUMO
        # ======================================================
        logger.info("\n" + "=" * 80)
        logger.info("  RESUMO DA SESSAO")
        logger.info("=" * 80)
        logger.info(f"  Duracao: {summary.get('duration_formatted', '?')}")
        logger.info(f"  Clientes processados: {summary.get('total_processed', 0)}")
        logger.info(f"  Sucesso: {summary.get('success', 0)}")
        logger.info(f"  Pulados (incompletos): {summary.get('skipped', 0)}")
        logger.info(f"  Erros: {summary.get('errors', 0)}")
        logger.info(f"  Vision API calls: {summary.get('vision_calls', 0)}")
        logger.info(f"  Excel: {baldes_path}")
        
        vision_stats = vision.get_stats()
        logger.info(f"  Vision tokens: {vision_stats['total_tokens']}")
        logger.info(f"  Vision custo estimado: ${vision_stats['estimated_cost_usd']}")
        logger.info("=" * 80)

    except KeyboardInterrupt:
        logger.info("\n  Agente interrompido pelo usuario (Ctrl+C)")

    except Exception as e:
        # ==========================================================
        # v6.2: ERRO — mas NAO fechar o browser!
        # ==========================================================
        logger.critical("")
        logger.critical("!" * 70)
        logger.critical("!  ERRO ENCONTRADO — NAVEGADOR MANTIDO ABERTO!")
        logger.critical("!" * 70)
        logger.critical(f"!  Erro: {e}")
        logger.critical("!")
        logger.critical("!  O navegador continua aberto para voce:")
        logger.critical("!  1. Ver a tela atual do portal")
        logger.critical("!  2. Tirar screenshot manualmente se precisar")
        logger.critical("!  3. Verificar o estado do portal")
        logger.critical("!" * 70)
        logger.critical("")
        
        # Tentar salvar screenshot de emergencia
        try:
            if browser and browser.is_connected():
                pages = context.pages if context else []
                if pages:
                    emergency_path = str(SCREENSHOTS_DIR / f"ERRO_FATAL_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
                    await pages[0].screenshot(path=emergency_path, full_page=True)
                    logger.info(f"  Screenshot de emergencia salvo: {emergency_path}")
        except Exception:
            pass

    # ==============================================================
    # v6.2: CONFIRMACAO OBRIGATORIA ANTES DE FECHAR O NAVEGADOR
    # ==============================================================
    logger.info("")
    logger.info("=" * 70)
    logger.info("  NAVEGADOR AINDA ABERTO")
    logger.info("=" * 70)
    logger.info("  O navegador permanece aberto para inspecao.")
    logger.info("  Voce pode verificar a tela do portal agora.")
    logger.info("")
    logger.info("  Opcoes:")
    logger.info("    [ENTER]  = Fechar navegador e encerrar")
    logger.info("    [Ctrl+C] = Fechar navegador e encerrar")
    logger.info("=" * 70)
    
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, lambda: input("\n  >>> Pressione ENTER para fechar o navegador... ")
        )
    except (KeyboardInterrupt, EOFError):
        pass
    
    # Agora sim fechar tudo
    logger.info("")
    logger.info("  Fechando navegador...")
    try:
        if browser and browser.is_connected():
            await browser.close()
        await pw.stop()
        logger.info("  Navegador fechado com sucesso.")
    except Exception as e:
        logger.debug(f"  Erro ao fechar (pode ser normal): {e}")


if __name__ == "__main__":
    asyncio.run(main())
