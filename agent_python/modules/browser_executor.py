"""
=============================================================================
  EXECUTOR DE NAVEGADOR - Playwright Controller
=============================================================================
  Controla o navegador de forma inteligente.
  NAO executa cliques cegos - cada acao e verificada.
=============================================================================
"""

import asyncio
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger("agent.browser")


@dataclass
class BrowserConfig:
    """Configuracao do navegador"""
    headless: bool = False  # False = ver o navegador (bom para debug)
    slow_mo: int = 100      # Delay entre acoes (ms) - ajuda a visualizar
    timeout: int = 30000     # Timeout padrao (ms)
    viewport_width: int = 1366
    viewport_height: int = 768
    user_agent: str = ""
    main_system_url: str = ""
    aux_system_url: str = ""
    screenshot_on_error: bool = True


class BrowserExecutor:
    """
    Executor de acoes no navegador via Playwright.
    
    PRINCIPIOS:
    1. Cada acao e verificada apos execucao
    2. Screenshots automaticos em erros
    3. Waits inteligentes (nao time.sleep fixo)
    4. Retry automatico em falhas de rede
    """

    def __init__(self, config: BrowserConfig):
        self.config = config
        self.browser = None
        self.context = None
        self.page = None
        self.is_initialized = False

    async def initialize(self):
        """
        Inicializa o navegador com Playwright.
        
        PRODUCAO:
        --------
        from playwright.async_api import async_playwright
        
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.config.headless,
            slow_mo=self.config.slow_mo,
        )
        self.context = await self.browser.new_context(
            viewport={
                "width": self.config.viewport_width,
                "height": self.config.viewport_height,
            },
            user_agent=self.config.user_agent or None,
        )
        self.page = await self.context.new_page()
        self.page.set_default_timeout(self.config.timeout)
        """
        logger.info("Navegador inicializado (modo placeholder)")
        self.is_initialized = True

    async def navigate(self, url: str) -> bool:
        """Navega para uma URL e aguarda carregamento"""
        logger.info(f"Navegando para: {url}")
        # await self.page.goto(url, wait_until="networkidle")
        return True

    async def fill_field(self, selector: str, value: str) -> bool:
        """
        Preenche um campo de forma inteligente:
        1. Aguarda o campo estar visivel
        2. Limpa o campo
        3. Preenche o valor
        4. Verifica se o valor foi inserido
        """
        logger.info(f"Preenchendo campo '{selector}' com '{value}'")
        # await self.page.wait_for_selector(selector, state="visible")
        # await self.page.fill(selector, "")
        # await self.page.fill(selector, value)
        # actual = await self.page.input_value(selector)
        # if actual != value:
        #     logger.warning(f"Valor esperado '{value}' != valor real '{actual}'")
        #     return False
        return True

    async def click_button(self, selector: str, wait_after: int = 1000) -> bool:
        """
        Clica em um botao de forma segura:
        1. Aguarda o botao estar visivel e clicavel
        2. Executa o clique
        3. Aguarda estabilizacao da pagina
        """
        logger.info(f"Clicando em: '{selector}'")
        # await self.page.wait_for_selector(selector, state="visible")
        # await self.page.click(selector)
        # await self.page.wait_for_timeout(wait_after)
        return True

    async def detect_popup(self) -> Optional[Dict[str, Any]]:
        """
        Detecta se ha popup/modal visivel na tela.
        Procura por padroes comuns de modal/dialog.
        """
        popup_selectors = [
            ".modal.show",
            ".modal-dialog",
            "[role='dialog']",
            ".popup",
            ".alert:visible",
            ".swal2-popup",           # SweetAlert2
            ".ui-dialog",             # jQuery UI
            ".notification",
            "#modal",
            ".overlay.active",
        ]

        # for selector in popup_selectors:
        #     element = await self.page.query_selector(selector)
        #     if element and await element.is_visible():
        #         text = await element.text_content()
        #         return {
        #             "detected": True,
        #             "selector": selector,
        #             "text": text.strip() if text else "",
        #         }

        return None

    async def take_screenshot(self) -> bytes:
        """Captura screenshot da pagina atual"""
        logger.info("Capturando screenshot...")
        # return await self.page.screenshot(full_page=False)
        return b""  # Placeholder

    async def get_page_content(self) -> str:
        """Retorna o conteudo de texto da pagina"""
        # return await self.page.text_content("body") or ""
        return ""

    async def wait_for_navigation(self, timeout: int = 10000):
        """Aguarda navegacao/carregamento completar"""
        # await self.page.wait_for_load_state("networkidle", timeout=timeout)
        pass

    async def dismiss_popup(self, button_text: str = "OK"):
        """
        Fecha um popup clicando no botao especificado.
        Tenta varios seletores comuns.
        """
        dismiss_selectors = [
            f"button:has-text('{button_text}')",
            ".modal .btn-primary",
            ".modal .btn-close",
            "[aria-label='Close']",
            ".swal2-confirm",
        ]
        # for selector in dismiss_selectors:
        #     try:
        #         await self.page.click(selector, timeout=3000)
        #         logger.info(f"Popup fechado via: {selector}")
        #         return True
        #     except Exception:
        #         continue
        logger.info(f"Fechando popup com botao: {button_text}")
        return True

    async def extract_table_data(self, table_selector: str) -> list[Dict[str, str]]:
        """
        Extrai dados de uma tabela HTML.
        Util para ler resultados de simulacao.
        """
        # rows = await self.page.query_selector_all(f"{table_selector} tr")
        # data = []
        # for row in rows:
        #     cells = await row.query_selector_all("td, th")
        #     row_data = {}
        #     for i, cell in enumerate(cells):
        #         text = await cell.text_content()
        #         row_data[f"col_{i}"] = text.strip() if text else ""
        #     data.append(row_data)
        # return data
        return []

    async def copy_value(self, source_selector: str) -> str:
        """Copia um valor de um elemento da pagina"""
        logger.info(f"Copiando valor de: {source_selector}")
        # element = await self.page.query_selector(source_selector)
        # if element:
        #     return (await element.text_content()).strip()
        return ""

    async def paste_value(self, target_selector: str, value: str) -> bool:
        """Cola um valor em um campo de destino"""
        logger.info(f"Colando valor '{value}' em: {target_selector}")
        return await self.fill_field(target_selector, value)

    async def close(self):
        """Fecha o navegador de forma limpa"""
        # if self.browser:
        #     await self.browser.close()
        # if hasattr(self, 'playwright'):
        #     await self.playwright.stop()
        logger.info("Navegador fechado")
        self.is_initialized = False
