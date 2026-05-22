"""
=============================================================================
  EXTRATOR CNC - Script Principal (PRODUCAO)
=============================================================================
  Execute este arquivo para iniciar o agente de ativacao de leads.
  
  USO (Windows):
  ==============
  cd agent_python
  python run_agent.py
  
  OU duplo-clique no setup_windows.bat (primeira vez)
  OU duplo-clique no iniciar.bat (execucoes seguintes)
  
  PRE-REQUISITOS:
  ===============
  1. Python 3.11+ instalado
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
# RESOLVER DIRETORIO BASE (funciona de qualquer lugar)
# =============================================================================
# BASE_DIR = pasta onde run_agent.py esta (agent_python/)
BASE_DIR = Path(__file__).resolve().parent

# Garantir que estamos no diretorio correto para imports
os.chdir(BASE_DIR)
sys.path.insert(0, str(BASE_DIR))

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
        # Tentar .env no diretorio de execucao
        if Path(".env").exists():
            load_dotenv()
except ImportError:
    pass  # python-dotenv nao instalado, usar variaveis de ambiente

# Configurar logging (agora com paths absolutos)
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
    banner = r"""
 ╔══════════════════════════════════════════════════════════════╗
 ║                                                              ║
 ║   ███████╗██╗  ██╗████████╗██████╗  █████╗ ████████╗ ██████╗ ║
 ║   ██╔════╝╚██╗██╔╝╚══██╔══╝██╔══██╗██╔══██╗╚══██╔══╝██╔═══╝ ║
 ║   █████╗   ╚███╔╝    ██║   ██████╔╝███████║   ██║   ██║     ║
 ║   ██╔══╝   ██╔██╗    ██║   ██╔══██╗██╔══██║   ██║   ██║     ║
 ║   ███████╗██╔╝ ██╗   ██║   ██║  ██║██║  ██║   ██║   ╚██████╗║
 ║   ╚══════╝╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝    ╚═════╝║
 ║                                                              ║
 ║          EXTRATOR CNC - Agente de Ativacao de Leads          ║
 ║          Portal BMG (portalfranqueado.help.com.br)           ║
 ║          v2.0 - Producao com GPT-4o Vision                   ║
 ║                                                              ║
 ╚══════════════════════════════════════════════════════════════╝
"""
    print(banner)


def check_prerequisites():
    """Verifica pre-requisitos antes de iniciar"""
    errors = []
    warnings = []
    
    # 1. Verificar Python version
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
        sys.exit(1)
    
    logger.info(f"Inicio: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    logger.info(f"Diretorio: {BASE_DIR}")
    logger.info(f"Modo: {CONFIG['mode']}")
    logger.info(f"Balde: {CONFIG['balde_nivel_1']} -> {CONFIG['balde_nivel_2']}")
    logger.info(f"Max clientes: {CONFIG['max_clients']}")
    logger.info(f"Headless: {CONFIG['headless']}")
    logger.info(f"Sessao max: {CONFIG['max_session_minutes']} min")
    logger.info(f"Screenshots: {CONFIG['screenshot_dir']}")
    logger.info(f"Logs: {LOGS_DIR}")

    # Validar OpenAI API key
    has_api_key = bool(CONFIG["openai_api_key"])
    if has_api_key:
        logger.info(f"OpenAI API key: ...{CONFIG['openai_api_key'][-8:]}")
    
    # Validar caminho do Excel
    baldes_path = CONFIG["baldes_path"]

    try:
        # =====================================================
        # IMPORTAR MODULOS
        # =====================================================
        from playwright.async_api import async_playwright
        from modules.vision_module import VisionModule
        from modules.excel_manager import ExcelManager
        from modules.bmg_flow_executor import BMGFlowExecutor
        from modules.anti_detection import AntiDetection, HumanProfile
        from rules.rule_engine import RuleEngine

        # =====================================================
        # INICIALIZAR EXCEL
        # =====================================================
        logger.info("Inicializando Excel...")
        excel = ExcelManager(baldes_path)
        
        if os.path.exists(baldes_path):
            backup_path = excel.create_backup()
            logger.info(f"Backup: {backup_path}")

        existing_cpfs = excel.get_existing_cpfs()
        logger.info(f"CPFs existentes: {len(existing_cpfs)}")

        # =====================================================
        # INICIALIZAR VISION MODULE
        # =====================================================
        vision = VisionModule(
            api_key=CONFIG["openai_api_key"],
            screenshot_dir=str(SCREENSHOTS_DIR),
        )

        # =====================================================
        # INICIALIZAR RULE ENGINE
        # =====================================================
        rules = RuleEngine()
        stats = rules.get_stats()
        logger.info(
            f"Motor de regras: {stats['total_rules']} regras "
            f"({stats['bmg_rules']} BMG-especificas)"
        )

        # =====================================================
        # INICIALIZAR ANTI-DETECCAO
        # =====================================================
        profile = HumanProfile(
            typing_speed_wpm=45,
            typing_variance=0.3,
            mouse_speed=1.0,
            pause_between_actions=(0.5, 2.0),
            error_probability=0.01,
        )
        anti = AntiDetection(profile=profile)

        # =====================================================
        # INICIALIZAR PLAYWRIGHT COM ANTI-DETECCAO
        # =====================================================
        logger.info("Iniciando navegador Chrome...")
        async with async_playwright() as p:
            # Lancar Chrome (nao headless para reCAPTCHA v3)
            browser = await p.chromium.launch(
                headless=CONFIG["headless"],
                slow_mo=CONFIG["slow_mo"],
                args=anti.get_browser_args(),
            )

            # Criar contexto com anti-deteccao
            context_opts = anti.get_context_options()
            context_opts["ignore_https_errors"] = True
            context = await browser.new_context(**context_opts)

            # Injetar script anti-deteccao
            await context.add_init_script(anti.get_init_script())

            page = await context.new_page()
            logger.info("Navegador iniciado com anti-deteccao ativada")

            # =====================================================
            # CRIAR EXECUTOR DE FLUXO
            # =====================================================
            flow = BMGFlowExecutor(
                page=page,
                vision_module=vision,
                excel_manager=excel,
                rule_engine=rules,
                config=CONFIG,
                anti_detection=anti,
            )

            # =====================================================
            # EXECUTAR SESSAO!
            # =====================================================
            logger.info("\n" + "=" * 80)
            logger.info("  INICIANDO SESSAO DE ATIVACAO")
            logger.info("=" * 80 + "\n")

            summary = await flow.execute_full_session(
                nivel_1=CONFIG["balde_nivel_1"],
                nivel_2=CONFIG["balde_nivel_2"],
                max_clients=CONFIG["max_clients"],
            )

            # =====================================================
            # EXIBIR RESUMO
            # =====================================================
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
            
            # Estatisticas do Vision
            vision_stats = vision.get_stats()
            logger.info(f"  Vision tokens: {vision_stats['total_tokens']}")
            logger.info(f"  Vision custo estimado: ${vision_stats['estimated_cost_usd']}")
            logger.info("=" * 80)

            # Fechar navegador
            await browser.close()
            logger.info("Navegador fechado")

    except ImportError as e:
        logger.error(f"Modulo nao encontrado: {e}")
        logger.error("Instale: pip install -r requirements.txt")
        logger.error("Depois: playwright install chromium")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("\nAgente interrompido pelo usuario (Ctrl+C)")
    except Exception as e:
        logger.critical(f"Erro fatal: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    # Windows: usar WindowsSelectorEventLoopPolicy para evitar warnings
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
