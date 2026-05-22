"""
=============================================================================
  EXTRATOR CNC - Script Principal
=============================================================================
  Execute este arquivo para iniciar o agente de ativação de leads.
  
  USO:
  ====
  python run_agent.py
  
  PRE-REQUISITOS:
  ===============
  1. pip install playwright openpyxl openai
  2. playwright install chromium
  3. Configurar OPENAI_API_KEY (variavel de ambiente ou .env)
  4. Ter o arquivo BALDES.xlsx no caminho correto
  
  CONFIGURACAO:
  =============
  Edite as variaveis abaixo ou use variaveis de ambiente:
  - OPENAI_API_KEY: Chave da API OpenAI
  - BALDES_PATH: Caminho para o arquivo BALDES.xlsx
  - HEADLESS: True/False (False = ver navegador)
  - MAX_CLIENTS: Maximo de clientes por sessao
  
=============================================================================
"""

import asyncio
import logging
import os
import sys
from datetime import datetime

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            f"agent_python/logs/session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log",
            mode="w",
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
    "username": "046960.195-78",
    "password": "Pedro2801**",
    
    # OpenAI
    "openai_api_key": os.environ.get("OPENAI_API_KEY", ""),
    
    # Excel
    "baldes_path": os.environ.get(
        "BALDES_PATH",
        r"C:\Users\Sergio - SOB\Desktop\baldes de cnc\BALDES.xlsx"
    ),
    
    # Balde a processar
    "balde_nivel_1": "Crédito na Conta",
    "balde_nivel_2": "CNC Novo",
    
    # Limites
    "max_clients": int(os.environ.get("MAX_CLIENTS", "100")),
    "max_session_minutes": 85,
    
    # Navegador
    "headless": os.environ.get("HEADLESS", "false").lower() == "true",
    "slow_mo": 50,  # ms entre acoes do Playwright
    
    # Screenshots
    "screenshot_dir": "agent_python/screenshots",
    
    # Modo
    "mode": "supervised",  # "supervised" ou "autonomous"
}


async def main():
    """Funcao principal - executa o agente"""
    
    logger.info("=" * 80)
    logger.info("  EXTRATOR CNC - Agente de Ativação de Leads")
    logger.info(f"  Inicio: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    logger.info(f"  Modo: {CONFIG['mode']}")
    logger.info(f"  Balde: {CONFIG['balde_nivel_1']} → {CONFIG['balde_nivel_2']}")
    logger.info(f"  Max clientes: {CONFIG['max_clients']}")
    logger.info(f"  Headless: {CONFIG['headless']}")
    logger.info("=" * 80)

    # Validar configuracao
    if not CONFIG["openai_api_key"]:
        logger.warning(
            "OPENAI_API_KEY nao configurada! "
            "O agente funcionara sem Vision API (modo degradado)."
        )
        logger.warning("Configure: export OPENAI_API_KEY='sk-...'")

    # Criar diretorios
    os.makedirs("agent_python/screenshots", exist_ok=True)
    os.makedirs("agent_python/logs", exist_ok=True)

    try:
        # Importar modulos
        from playwright.async_api import async_playwright
        from modules.vision_module import VisionModule
        from modules.excel_manager import ExcelManager
        from modules.bmg_flow_executor import BMGFlowExecutor
        from rules.rule_engine import RuleEngine

        # Inicializar Excel
        logger.info("Inicializando Excel...")
        excel = ExcelManager(CONFIG["baldes_path"])
        
        # Criar backup antes de modificar
        if os.path.exists(CONFIG["baldes_path"]):
            backup_path = excel.create_backup()
            logger.info(f"Backup do Excel: {backup_path}")

        existing_cpfs = excel.get_existing_cpfs()
        logger.info(f"CPFs existentes no Excel: {len(existing_cpfs)}")

        # Inicializar Vision Module
        vision = VisionModule(api_key=CONFIG["openai_api_key"])

        # Inicializar Rule Engine
        rules = RuleEngine()

        # Inicializar Playwright
        logger.info("Iniciando navegador Chrome...")
        async with async_playwright() as p:
            # Lancar Chrome (nao headless para reCAPTCHA v3)
            browser = await p.chromium.launch(
                headless=CONFIG["headless"],
                slow_mo=CONFIG["slow_mo"],
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )

            # Criar contexto com configuracoes anti-deteccao
            context = await browser.new_context(
                viewport={"width": 1366, "height": 768},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                locale="pt-BR",
                timezone_id="America/Sao_Paulo",
                extra_http_headers={
                    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
                },
                ignore_https_errors=True,
            )

            # Remover flag webdriver (anti-deteccao)
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """)

            page = await context.new_page()

            # Criar executor de fluxo
            flow = BMGFlowExecutor(
                page=page,
                vision_module=vision,
                excel_manager=excel,
                rule_engine=rules,
                config=CONFIG,
            )

            # EXECUTAR SESSAO!
            logger.info("\n" + "=" * 80)
            logger.info("  INICIANDO SESSAO DE ATIVACAO")
            logger.info("=" * 80 + "\n")

            summary = await flow.execute_full_session(
                nivel_1=CONFIG["balde_nivel_1"],
                nivel_2=CONFIG["balde_nivel_2"],
                max_clients=CONFIG["max_clients"],
            )

            # Exibir resumo
            logger.info("\n" + "=" * 80)
            logger.info("  RESUMO DA SESSAO")
            logger.info("=" * 80)
            logger.info(f"  Duracao: {summary.get('duration_formatted', '?')}")
            logger.info(f"  Clientes processados: {summary.get('total_processed', 0)}")
            logger.info(f"  Sucesso: {summary.get('success', 0)}")
            logger.info(f"  Pulados (incompletos): {summary.get('skipped', 0)}")
            logger.info(f"  Erros: {summary.get('errors', 0)}")
            logger.info(f"  Excel atualizado: {CONFIG['baldes_path']}")
            logger.info("=" * 80)

            # Fechar navegador
            await browser.close()

    except ImportError as e:
        logger.error(f"Modulo nao encontrado: {e}")
        logger.error("Instale: pip install playwright openpyxl openai")
        logger.error("Depois: playwright install chromium")
    except KeyboardInterrupt:
        logger.info("\nAgente interrompido pelo usuario (Ctrl+C)")
    except Exception as e:
        logger.critical(f"Erro fatal: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
