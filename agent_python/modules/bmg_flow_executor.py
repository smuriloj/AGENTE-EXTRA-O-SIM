"""
=============================================================================
  EXECUTOR DE FLUXO COMPLETO - PORTAL BMG
=============================================================================
  Este e o CEREBRO OPERACIONAL do agente.
  Executa todo o fluxo real no portal BMG usando Playwright.
  
  FLUXO:
  ======
  1. LOGIN → 2. PULAR biometria → 3. Selecionar BALDE →
  4. Processar CLIENTE (fechar popups, verificar dados) →
  5. SIMULAR → 6. EXTRAIR dados → 7. Escrever EXCEL →
  8. DESISTIR → 9. PROXIMO cliente
  
  INTELIGENCIA:
  =============
  - Usa GPT-4 Vision para interpretar telas desconhecidas
  - Motor de regras para popups conhecidos
  - Recovery automatico (reload, re-login)
  - Logs detalhados de cada acao
  - Screenshots em cada erro
  
  ANTI-DETECCAO:
  ==============
  - Digitacao com delay humano (80-100ms entre teclas)
  - Pausas aleatorias entre acoes
  - Mouse movements naturais
  - Navegador real Chrome (nao headless)
  - User-Agent e locale pt-BR
=============================================================================
"""

import asyncio
import logging
import random
import re
import os
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta

logger = logging.getLogger("agent.bmg_flow")


@dataclass 
class ProductInfo:
    """Informacao de um produto extraido da simulacao"""
    nome: str              # Ex: "Crédito na Conta"
    sub_nome: str          # Ex: "Super Conta BMG - INSS"
    full_name: str         # Ex: "Crédito na Conta - Super Conta BMG - INSS"
    valor: str             # Ex: "3.819,02"
    parcelas: str          # Ex: "em 15x de 716,67"
    valor_formatado: str   # Ex: "3.819,02 em 15x de 716,67"


@dataclass
class ClientResult:
    """Resultado do processamento de um cliente"""
    success: bool
    cpf: str = ""
    nome: str = ""
    status: str = ""       # "simulated", "incomplete", "error", "skipped"
    produtos: List[ProductInfo] = field(default_factory=list)
    error_message: str = ""
    screenshots: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0


class BMGFlowExecutor:
    """
    Executor do fluxo completo no portal BMG.
    
    DEPENDENCIAS:
    - Playwright (async)
    - VisionModule (GPT-4 Vision)
    - ExcelManager (openpyxl)
    - RuleEngine
    
    USO:
    ----
    flow = BMGFlowExecutor(page, vision, excel, rule_engine, config)
    await flow.execute_full_session(baldes=["Crédito na Conta/CNC Novo"])
    """

    def __init__(self, page, vision_module, excel_manager, rule_engine, config: Dict):
        """
        Args:
            page: Playwright page object (ja inicializado)
            vision_module: VisionModule com API key configurada
            excel_manager: ExcelManager com BALDES.xlsx carregado
            rule_engine: RuleEngine com regras carregadas
            config: Dict com configuracoes (timeouts, credenciais, etc)
        """
        self.page = page
        self.vision = vision_module
        self.excel = excel_manager
        self.rules = rule_engine
        self.config = config
        
        # Estado da sessao
        self.is_logged_in = False
        self.session_start = None
        self.clients_processed = 0
        self.clients_success = 0
        self.clients_skipped = 0
        self.clients_error = 0
        self.consecutive_errors = 0
        self.max_consecutive_errors = 5
        
        # Configuracoes
        self.screenshot_dir = config.get("screenshot_dir", "agent_python/screenshots")
        os.makedirs(self.screenshot_dir, exist_ok=True)

    # =========================================================================
    # METODOS AUXILIARES
    # =========================================================================

    async def _human_delay(self, min_ms: int = 500, max_ms: int = 2000):
        """Pausa aleatoria para parecer humano"""
        delay = random.randint(min_ms, max_ms) / 1000.0
        await asyncio.sleep(delay)

    async def _type_human(self, selector: str, text: str, delay_ms: int = 80):
        """Digita texto como humano (tecla por tecla com delay)"""
        await self.page.click(selector)
        await asyncio.sleep(0.3)
        await self.page.fill(selector, "")  # Limpar campo
        await self.page.type(selector, text, delay=delay_ms)

    async def _safe_click(self, selector: str, timeout: int = 10000) -> bool:
        """Clica em elemento com tratamento de erro"""
        try:
            await self.page.wait_for_selector(selector, state="visible", timeout=timeout)
            await self.page.click(selector)
            return True
        except Exception as e:
            logger.warning(f"Falha ao clicar '{selector}': {e}")
            return False

    async def _safe_click_text(self, text: str, timeout: int = 10000) -> bool:
        """Clica em elemento pelo texto"""
        selectors = [
            f"button:has-text('{text}')",
            f"a:has-text('{text}')",
            f"input[value='{text}']",
            f"text='{text}'",
            f"//*[contains(text(),'{text}')]",
        ]
        for sel in selectors:
            try:
                element = await self.page.wait_for_selector(sel, timeout=3000)
                if element:
                    await element.click()
                    return True
            except Exception:
                continue
        logger.warning(f"Nao encontrou elemento com texto '{text}'")
        return False

    async def _take_screenshot(self, name: str) -> str:
        """Captura screenshot com timestamp"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{name}_{timestamp}.png"
        path = os.path.join(self.screenshot_dir, filename)
        try:
            await self.page.screenshot(path=path, full_page=True)
            logger.info(f"Screenshot: {path}")
            return path
        except Exception as e:
            logger.error(f"Falha screenshot: {e}")
            return ""

    async def _get_page_text(self) -> str:
        """Retorna texto visivel da pagina"""
        try:
            return await self.page.inner_text("body")
        except Exception:
            return ""

    async def _is_element_visible(self, selector: str) -> bool:
        """Verifica se elemento esta visivel"""
        try:
            element = await self.page.query_selector(selector)
            if element:
                return await element.is_visible()
            return False
        except Exception:
            return False

    async def _is_button_enabled(self, selector: str) -> bool:
        """Verifica se botao esta habilitado"""
        try:
            element = await self.page.query_selector(selector)
            if element:
                disabled = await element.get_attribute("disabled")
                return disabled is None
            return False
        except Exception:
            return False

    def _check_session_expiry(self) -> bool:
        """Verifica se sessao esta proxima de expirar"""
        if not self.session_start:
            return False
        elapsed = datetime.now() - self.session_start
        max_minutes = self.config.get("max_session_minutes", 85)
        return elapsed > timedelta(minutes=max_minutes)

    # =========================================================================
    # FASE 1: LOGIN
    # =========================================================================

    async def execute_login(self) -> bool:
        """
        Executa login completo no portal BMG.
        Inclui: navegar → preencher → clicar → verificar
        """
        logger.info("=" * 60)
        logger.info("FASE 1: LOGIN")
        logger.info("=" * 60)

        login_url = self.config.get("login_url", 
            "https://portalfranqueado.help.com.br/cas/login"
            "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
        )
        username = self.config.get("username", "")
        password = self.config.get("password", "")

        try:
            # 1.1 Navegar para login
            logger.info(f"Navegando para: {login_url}")
            await self.page.goto(login_url, wait_until="networkidle")
            await self.page.wait_for_selector("#username", state="visible", timeout=15000)
            logger.info("Pagina de login carregada")

            # 1.2 Esperar reCAPTCHA v3
            await asyncio.sleep(2)

            # 1.3 Preencher usuario (digitacao humana)
            logger.info("Preenchendo usuario...")
            await self._type_human("#username", username, delay_ms=80)

            # 1.4 Preencher senha
            logger.info("Preenchendo senha...")
            await self._human_delay(400, 800)
            await self._type_human("#rawpassword", password, delay_ms=100)

            # 1.5 Pausa humana antes de clicar
            await self._human_delay(800, 1500)

            # 1.6 Clicar Entrar
            logger.info("Clicando 'Entrar'...")
            async with self.page.expect_navigation(timeout=30000, wait_until="networkidle"):
                await self.page.click("input[name='submit']")

            # 1.7 Verificar resultado
            current_url = self.page.url
            if "dnabmg.help.com.br" in current_url and "cas/login" not in current_url:
                logger.info("LOGIN BEM-SUCEDIDO!")
                self.is_logged_in = True
                self.session_start = datetime.now()
                return True
            else:
                logger.error(f"Login falhou. URL: {current_url}")
                await self._take_screenshot("login_failed")
                return False

        except Exception as e:
            logger.error(f"Erro no login: {e}")
            await self._take_screenshot("login_error")
            return False

    # =========================================================================
    # FASE 2: PULAR BIOMETRIA
    # =========================================================================

    async def skip_biometric(self) -> bool:
        """
        Detecta e pula tela de validacao biometrica.
        Clica em "Pular".
        """
        logger.info("=" * 60)
        logger.info("FASE 2: PULAR BIOMETRIA")
        logger.info("=" * 60)

        try:
            # Esperar tela carregar
            await asyncio.sleep(2)
            
            page_text = await self._get_page_text()
            
            # Verificar se estamos na tela de biometria
            biometric_indicators = [
                "Validação Biométrica",
                "Validacao Biometrica",
                "biometri",
                "Indicador Direito",
            ]
            
            is_biometric = any(ind.lower() in page_text.lower() for ind in biometric_indicators)
            
            if not is_biometric:
                logger.info("Tela de biometria nao detectada - pulando fase")
                return True

            logger.info("Tela de biometria detectada!")
            await self._human_delay(500, 1000)

            # Clicar em "Pular"
            clicked = await self._safe_click_text("Pular")
            if not clicked:
                # Tentar seletores alternativos
                alt_selectors = [
                    "button:has-text('PULAR')",
                    "a:has-text('Pular')",
                    ".btn:has-text('Pular')",
                ]
                for sel in alt_selectors:
                    if await self._safe_click(sel, timeout=3000):
                        clicked = True
                        break

            if clicked:
                logger.info("Botao PULAR clicado!")
                await asyncio.sleep(2)
                return True
            else:
                logger.error("Nao conseguiu clicar em PULAR")
                await self._take_screenshot("biometric_pular_failed")
                # Tentar usar Vision API pra encontrar o botao
                return await self._vision_find_and_click("Pular")

        except Exception as e:
            logger.error(f"Erro na biometria: {e}")
            await self._take_screenshot("biometric_error")
            return False

    # =========================================================================
    # FASE 3: SELECIONAR BALDE
    # =========================================================================

    async def select_balde(self, nivel_1: str, nivel_2: str) -> bool:
        """
        Seleciona balde no menu lateral.
        
        Args:
            nivel_1: Nome do balde principal (ex: "Crédito na Conta")
            nivel_2: Nome do sub-balde (ex: "CNC Novo")
        """
        logger.info("=" * 60)
        logger.info(f"FASE 3: SELECIONAR BALDE: {nivel_1} → {nivel_2}")
        logger.info("=" * 60)

        try:
            # Verificar que estamos na tela de Atendimento
            await self.page.wait_for_selector(
                "text=Atendimento", timeout=10000
            )
            logger.info("Tela de Atendimento detectada")

            # 3.1 Clicar no balde nivel 1 (ou no "+" dele)
            logger.info(f"Clicando no balde: '{nivel_1}'")
            await self._human_delay(300, 700)
            
            # Tentar clicar no texto do balde ou no "+" ao lado
            balde_clicked = False
            balde_selectors = [
                f"text='{nivel_1}'",
                f"//*[contains(text(),'{nivel_1}')]",
                f"td:has-text('{nivel_1}')",
                f"span:has-text('{nivel_1}')",
                f"a:has-text('{nivel_1}')",
            ]
            
            for sel in balde_selectors:
                try:
                    element = await self.page.wait_for_selector(sel, timeout=3000)
                    if element:
                        # Clicar no "+" que esta proximo ao texto
                        # O "+" pode ser um botao/link ao lado
                        parent = await element.evaluate_handle("el => el.closest('tr') || el.parentElement")
                        plus_btn = await parent.query_selector("text='+', .expand, .toggle, button")
                        if plus_btn:
                            await plus_btn.click()
                        else:
                            await element.click()
                        balde_clicked = True
                        break
                except Exception:
                    continue

            if not balde_clicked:
                logger.warning(f"Nao encontrou balde '{nivel_1}' - tentando Vision API")
                balde_clicked = await self._vision_find_and_click(nivel_1)

            if not balde_clicked:
                logger.error(f"Falha ao selecionar balde nivel 1: '{nivel_1}'")
                return False

            # 3.2 Esperar sub-menu abrir
            logger.info("Esperando sub-menu abrir...")
            await asyncio.sleep(1.5)

            # 3.3 Clicar no sub-balde (nivel 2)
            logger.info(f"Clicando no sub-balde: '{nivel_2}'")
            await self._human_delay(300, 600)
            
            sub_clicked = await self._safe_click_text(nivel_2)
            if not sub_clicked:
                # Sub-menu pode ter scrollbar - tentar scroll
                logger.info("Tentando scroll no sub-menu...")
                sub_menu = await self.page.query_selector("[class*='submenu'], [class*='dropdown'], .popover")
                if sub_menu:
                    await sub_menu.evaluate("el => el.scrollTop += 200")
                    await asyncio.sleep(0.5)
                    sub_clicked = await self._safe_click_text(nivel_2)

            if not sub_clicked:
                logger.error(f"Falha ao selecionar sub-balde: '{nivel_2}'")
                await self._take_screenshot("subbalde_failed")
                return False

            # 3.4 Esperar cliente carregar
            logger.info("Esperando cliente carregar...")
            await asyncio.sleep(3)
            
            logger.info(f"Balde selecionado: {nivel_1} → {nivel_2}")
            return True

        except Exception as e:
            logger.error(f"Erro ao selecionar balde: {e}")
            await self._take_screenshot("balde_error")
            return False

    # =========================================================================
    # FASE 4: PROCESSAR CLIENTE
    # =========================================================================

    async def process_current_client(self) -> ClientResult:
        """
        Processa o cliente atual na tela.
        
        FLUXO:
        1. Fechar popups (loop)
        2. Verificar se dados completos (SIMULAR habilitado?)
        3a. Se completo: clicar SIMULAR → extrair → Excel → DESISTIR
        3b. Se incompleto: DESISTIR
        """
        start_time = datetime.now()
        logger.info("-" * 60)
        logger.info("FASE 4: PROCESSAR CLIENTE")
        logger.info("-" * 60)

        result = ClientResult(success=False)

        try:
            # 4.1 FECHAR POPUPS (loop inteligente)
            logger.info("4.1 Verificando popups...")
            popups_closed = await self._close_all_popups()
            logger.info(f"  Popups fechados: {popups_closed}")

            # 4.2 EXTRAIR NOME E CPF do cliente
            logger.info("4.2 Extraindo nome e CPF...")
            client_info = await self._extract_client_info()
            result.cpf = client_info.get("cpf", "")
            result.nome = client_info.get("nome", "")
            logger.info(f"  Cliente: {result.nome} | CPF: {result.cpf}")

            # 4.3 VERIFICAR SE SIMULAR ESTA HABILITADO
            logger.info("4.3 Verificando botao SIMULAR...")
            simular_enabled = await self._check_simular_enabled()

            if not simular_enabled:
                # CLIENTE INCOMPLETO - pular
                logger.info("  SIMULAR DESABILITADO - cliente incompleto, pulando")
                result.status = "incomplete"
                result.error_message = "Dados do cliente incompletos (SIMULAR desabilitado)"
                
                # Clicar DESISTIR
                await self._click_desistir()
                
                self.clients_skipped += 1
                result.duration_seconds = (datetime.now() - start_time).total_seconds()
                return result

            # 4.4 SIMULAR
            logger.info("4.4 Clicando SIMULAR...")
            await self._human_delay(300, 600)
            simular_clicked = await self._safe_click_text("Simular")
            
            if not simular_clicked:
                # Tentar seletores alternativos
                simular_clicked = await self._safe_click(
                    "input[value='Simular'], button:has-text('Simular')"
                )

            if not simular_clicked:
                logger.error("  Falha ao clicar SIMULAR")
                result.status = "error"
                result.error_message = "Nao conseguiu clicar SIMULAR"
                await self._click_desistir()
                return result

            # 4.5 ESPERAR RESULTADO DA SIMULACAO
            logger.info("4.5 Aguardando resultado da simulacao...")
            await asyncio.sleep(5)  # Simulacao pode demorar

            # Verificar se simulacao completou
            page_text = await self._get_page_text()
            if "Simulação completa" in page_text or "Simulacao completa" in page_text:
                logger.info("  Simulacao completa!")
            else:
                # Esperar mais um pouco
                await asyncio.sleep(5)

            # 4.6 EXTRAIR PRODUTOS
            logger.info("4.6 Extraindo produtos da simulacao...")
            produtos = await self._extract_products()
            result.produtos = produtos
            
            if produtos:
                logger.info(f"  {len(produtos)} produto(s) encontrado(s)")
                for p in produtos:
                    logger.info(f"    - {p.full_name}: {p.valor_formatado}")
                
                result.success = True
                result.status = "simulated"
                self.clients_success += 1
            else:
                logger.info("  Nenhum produto disponivel")
                result.status = "no_products"
                result.error_message = "Simulacao sem produtos disponiveis"

            # 4.7 DESISTIR (volta para tela de baldes)
            logger.info("4.7 Clicando DESISTIR...")
            await self._click_desistir()

            self.clients_processed += 1
            self.consecutive_errors = 0
            result.duration_seconds = (datetime.now() - start_time).total_seconds()
            return result

        except Exception as e:
            logger.error(f"Erro ao processar cliente: {e}")
            result.status = "error"
            result.error_message = str(e)
            result.screenshots.append(await self._take_screenshot("client_error"))
            
            self.clients_error += 1
            self.consecutive_errors += 1
            
            # Tentar recovery
            if self.consecutive_errors >= self.max_consecutive_errors:
                logger.critical("MUITOS ERROS CONSECUTIVOS - parar agente!")
                raise
            
            # Tentar desistir e continuar
            try:
                await self._click_desistir()
            except Exception:
                # Se nem desistir funciona, recarregar pagina
                await self._recovery_reload()
            
            result.duration_seconds = (datetime.now() - start_time).total_seconds()
            return result

    # =========================================================================
    # METODOS DE SUPORTE - POPUPS
    # =========================================================================

    async def _close_all_popups(self) -> int:
        """
        Fecha todos os popups que aparecerem.
        Retorna numero de popups fechados.
        
        Conforme instrucoes do usuario:
        "A cada 1 clique ele fecha uma caixa"
        """
        popups_closed = 0
        max_attempts = 10  # Maximo de popups que podem aparecer
        
        for attempt in range(max_attempts):
            # Verificar se tem algum popup/modal visivel
            popup_detected = await self._detect_popup()
            
            if not popup_detected:
                break
            
            logger.info(f"  Popup detectado (tentativa {attempt + 1})")
            
            # Tentar fechar com botao "Fechar"
            closed = await self._try_close_popup()
            
            if closed:
                popups_closed += 1
                await asyncio.sleep(0.5)  # Esperar animacao fechar
            else:
                # Tentar clicar fora do modal
                await self.page.click("body", position={"x": 10, "y": 10})
                await asyncio.sleep(0.5)
                popups_closed += 1  # Contar como tentativa
        
        return popups_closed

    async def _detect_popup(self) -> bool:
        """Detecta se ha algum popup/modal visivel"""
        popup_selectors = [
            ".modal.show",
            ".modal[style*='display: block']",
            ".modal-dialog:visible",
            "[class*='popup']:visible",
            "[class*='dialog']:visible",
            "[role='dialog']:visible",
            ".overlay:visible",
            # Seletores especificos do BMG
            ".modal-content",
        ]
        
        for sel in popup_selectors:
            try:
                element = await self.page.query_selector(sel)
                if element and await element.is_visible():
                    return True
            except Exception:
                continue
        
        # Verificar por texto de popup conhecido
        try:
            page_text = await self._get_page_text()
            popup_texts = [
                "Atenção",
                "cliente vulnerável",
                "Sr.(a) precisa",
                "oferta disponível",
            ]
            for text in popup_texts:
                if text.lower() in page_text.lower():
                    # Verificar se ha botao Fechar visivel (confirma popup)
                    fechar = await self.page.query_selector("button:has-text('Fechar')")
                    if fechar and await fechar.is_visible():
                        return True
        except Exception:
            pass
        
        return False

    async def _try_close_popup(self) -> bool:
        """Tenta fechar popup clicando Fechar"""
        close_selectors = [
            "button:has-text('Fechar')",
            ".modal button:has-text('Fechar')",
            ".modal-footer button:has-text('Fechar')",
            ".close",
            "button.close",
            "[aria-label='Close']",
            ".modal-header .close",
        ]
        
        for sel in close_selectors:
            try:
                element = await self.page.query_selector(sel)
                if element and await element.is_visible():
                    await element.click()
                    logger.info(f"  Popup fechado via: {sel}")
                    return True
            except Exception:
                continue
        
        return False

    # =========================================================================
    # METODOS DE SUPORTE - EXTRACAO DE DADOS
    # =========================================================================

    async def _extract_client_info(self) -> Dict[str, str]:
        """Extrai nome e CPF do cliente da tela atual"""
        info = {"nome": "", "cpf": ""}
        
        try:
            # Tentar extrair por seletores comuns
            # CPF geralmente esta em input com label "CPF:"
            cpf_selectors = [
                "input[id*='cpf']",
                "input[name*='cpf']",
                "//label[contains(text(),'CPF')]/following::input[1]",
            ]
            
            for sel in cpf_selectors:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        val = await element.input_value()
                        if val and len(val) >= 11:
                            info["cpf"] = val.strip()
                            break
                except Exception:
                    continue

            # Nome
            nome_selectors = [
                "input[id*='nome']",
                "input[name*='nome']",
                "//label[contains(text(),'Nome')]/following::input[1]",
            ]
            
            for sel in nome_selectors:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        val = await element.input_value()
                        if val and len(val) > 2:
                            info["nome"] = val.strip()
                            break
                except Exception:
                    continue

            # Se nao conseguiu por seletores, tentar com Vision API
            if not info["cpf"] or not info["nome"]:
                logger.info("  Usando Vision API para extrair nome/CPF...")
                info = await self._vision_extract_client_info()

        except Exception as e:
            logger.error(f"Erro ao extrair info do cliente: {e}")
        
        return info

    async def _check_simular_enabled(self) -> bool:
        """
        Verifica se o botao SIMULAR esta habilitado.
        
        HABILITADO = dados completos → pode simular
        DESABILITADO = dados faltando → pular cliente
        """
        simular_selectors = [
            "input[value='Simular']",
            "button:has-text('Simular')",
        ]
        
        for sel in simular_selectors:
            try:
                element = await self.page.query_selector(sel)
                if element:
                    # Verificar atributo disabled
                    disabled = await element.get_attribute("disabled")
                    if disabled is not None:
                        return False
                    
                    # Verificar se esta visivel e clicavel
                    is_visible = await element.is_visible()
                    is_enabled = await element.is_enabled()
                    
                    return is_visible and is_enabled
            except Exception:
                continue
        
        # Se nao encontrou o botao, usar Vision API
        logger.info("  Usando Vision API para verificar SIMULAR...")
        return await self._vision_check_simular()

    async def _extract_products(self) -> List[ProductInfo]:
        """
        Extrai produtos da tela de resultado da simulacao.
        
        Produtos disponiveis tem formato:
          [check] Nome do Produto
                  Sub-tipo                    Valor
                                              em Nx de Parcela    [Configurar]
        """
        products = []
        
        try:
            # ESTRATEGIA 1: Usar Vision API (mais confiavel para este layout)
            logger.info("  Usando Vision API para extrair produtos...")
            screenshot_bytes = await self.page.screenshot()
            
            vision_result = await self.vision.interpret_screenshot(
                screenshot_bytes,
                custom_prompt="""
                Analise esta tela de "Simulação completa" do portal BMG.
                
                Extraia TODOS os produtos DISPONÍVEIS (com check verde).
                Para cada produto, extraia:
                1. nome: Nome do produto (ex: "Crédito na Conta")
                2. sub_nome: Sub-tipo (ex: "Super Conta BMG - INSS") 
                3. valor: Valor total (ex: "3.819,02")
                4. parcelas: Parcelas (ex: "em 15x de 716,67")
                
                TAMBÉM extraia:
                5. cliente_nome: Nome completo do cliente
                6. cliente_cpf: CPF do cliente
                
                NÃO inclua produtos da seção "Produtos Indisponíveis".
                
                Retorne JSON:
                {
                    "cliente_nome": "...",
                    "cliente_cpf": "...",
                    "produtos": [
                        {
                            "nome": "...",
                            "sub_nome": "...",
                            "valor": "...",
                            "parcelas": "..."
                        }
                    ]
                }
                """
            )
            
            if vision_result and hasattr(vision_result, 'raw_response'):
                # Parsear resposta da Vision API
                import json
                try:
                    data = json.loads(vision_result.raw_response)
                    for p in data.get("produtos", []):
                        nome = p.get("nome", "")
                        sub = p.get("sub_nome", "")
                        full = f"{nome} - {sub}" if sub else nome
                        valor = p.get("valor", "")
                        parcelas = p.get("parcelas", "")
                        valor_fmt = f"{valor} {parcelas}".strip()
                        
                        products.append(ProductInfo(
                            nome=nome,
                            sub_nome=sub,
                            full_name=full,
                            valor=valor,
                            parcelas=parcelas,
                            valor_formatado=valor_fmt,
                        ))
                except json.JSONDecodeError:
                    logger.warning("  Falha ao parsear JSON da Vision API")
            
            # ESTRATEGIA 2: Fallback - extrair por regex do texto da pagina
            if not products:
                logger.info("  Fallback: extraindo por texto da pagina...")
                products = await self._extract_products_from_text()

        except Exception as e:
            logger.error(f"Erro ao extrair produtos: {e}")
        
        return products

    async def _extract_products_from_text(self) -> List[ProductInfo]:
        """Extrai produtos do texto da pagina usando regex"""
        products = []
        page_text = await self._get_page_text()
        
        # Pattern: "Valor em Nx de Parcela"
        pattern = r'(\d{1,3}(?:\.\d{3})*,\d{2})\s*em\s*(\d+x\s*de\s*\d{1,3}(?:\.\d{3})*,\d{2})'
        matches = re.finditer(pattern, page_text)
        
        for match in matches:
            valor = match.group(1)
            parcelas = f"em {match.group(2)}"
            valor_fmt = f"{valor} {parcelas}"
            
            # Tentar encontrar nome do produto proximo
            # (texto antes do valor na pagina)
            start = max(0, match.start() - 200)
            context = page_text[start:match.start()]
            
            # Procurar nomes de produtos conhecidos no contexto
            known_products = [
                "Crédito na Conta",
                "Credito na Conta",
                "Super Conta BMG",
                "Cartão BMG",
                "Antecipação em Conta",
                "CNC",
            ]
            
            product_name = "Produto Desconhecido"
            for kp in known_products:
                if kp.lower() in context.lower():
                    product_name = kp
                    break
            
            products.append(ProductInfo(
                nome=product_name,
                sub_nome="",
                full_name=product_name,
                valor=valor,
                parcelas=parcelas,
                valor_formatado=valor_fmt,
            ))
        
        return products

    # =========================================================================
    # METODOS DE SUPORTE - DESISTIR
    # =========================================================================

    async def _click_desistir(self) -> bool:
        """
        Clica DESISTIR e confirma no dialog.
        Volta para tela de baldes.
        """
        try:
            # Clicar DESISTIR
            await self._human_delay(300, 600)
            clicked = await self._safe_click_text("Desistir")
            
            if not clicked:
                clicked = await self._safe_click(
                    "input[value='Desistir'], button:has-text('Desistir')"
                )
            
            if not clicked:
                logger.error("Nao encontrou botao DESISTIR")
                return False

            # Esperar dialog "Finalizar Atendimento"
            await asyncio.sleep(1)
            
            page_text = await self._get_page_text()
            if "Finalizar Atendimento" in page_text or "deseja desistir" in page_text:
                logger.info("  Dialog 'Finalizar Atendimento' detectado")
                
                # Clicar CONFIRMAR
                await self._human_delay(300, 500)
                confirmed = await self._safe_click_text("Confirmar")
                
                if confirmed:
                    logger.info("  Desistencia confirmada")
                    await asyncio.sleep(2)  # Esperar voltar pra tela de baldes
                    return True
                else:
                    logger.warning("  Nao encontrou botao Confirmar")
                    # Tentar fechar o dialog
                    await self._safe_click_text("Fechar")
                    return False
            
            # Se nao apareceu dialog, pode ter ido direto
            await asyncio.sleep(1)
            return True

        except Exception as e:
            logger.error(f"Erro ao desistir: {e}")
            return False

    # =========================================================================
    # METODOS DE SUPORTE - VISION API
    # =========================================================================

    async def _vision_find_and_click(self, target_text: str) -> bool:
        """Usa Vision API para encontrar e clicar em elemento"""
        try:
            screenshot = await self.page.screenshot()
            interpretation = await self.vision.interpret_screenshot(
                screenshot,
                custom_prompt=f"""
                Procure na tela o botao ou link com texto "{target_text}".
                Retorne as coordenadas (x, y) do centro do elemento.
                Formato JSON: {{"found": true, "x": 500, "y": 300}}
                Se nao encontrar: {{"found": false}}
                """
            )
            
            if interpretation and hasattr(interpretation, 'raw_response'):
                import json
                data = json.loads(interpretation.raw_response)
                if data.get("found"):
                    x = data.get("x", 0)
                    y = data.get("y", 0)
                    await self.page.mouse.click(x, y)
                    logger.info(f"  Vision API clicou em ({x}, {y}) para '{target_text}'")
                    return True
        except Exception as e:
            logger.warning(f"  Vision API find_and_click falhou: {e}")
        
        return False

    async def _vision_extract_client_info(self) -> Dict[str, str]:
        """Usa Vision API para extrair nome e CPF da tela"""
        try:
            screenshot = await self.page.screenshot()
            interpretation = await self.vision.interpret_screenshot(
                screenshot,
                custom_prompt="""
                Extraia o NOME e CPF do cliente desta tela.
                O nome esta no campo "Nome:" e o CPF no campo "CPF:".
                Retorne JSON: {"nome": "NOME COMPLETO", "cpf": "000.000.000-00"}
                """
            )
            
            if interpretation and hasattr(interpretation, 'raw_response'):
                import json
                return json.loads(interpretation.raw_response)
        except Exception:
            pass
        
        return {"nome": "", "cpf": ""}

    async def _vision_check_simular(self) -> bool:
        """Usa Vision API para verificar se SIMULAR esta habilitado"""
        try:
            screenshot = await self.page.screenshot()
            interpretation = await self.vision.interpret_screenshot(
                screenshot,
                custom_prompt="""
                Observe o botao SIMULAR no canto inferior direito.
                Ele esta HABILITADO (cor laranja brilhante) ou DESABILITADO (cinza/apagado)?
                Retorne JSON: {"simular_enabled": true} ou {"simular_enabled": false}
                """
            )
            
            if interpretation and hasattr(interpretation, 'raw_response'):
                import json
                data = json.loads(interpretation.raw_response)
                return data.get("simular_enabled", False)
        except Exception:
            pass
        
        return False

    # =========================================================================
    # RECOVERY
    # =========================================================================

    async def _recovery_reload(self):
        """Recarrega pagina e verifica estado"""
        logger.warning("RECOVERY: Recarregando pagina...")
        try:
            await self.page.reload(wait_until="networkidle")
            await asyncio.sleep(3)
            
            # Verificar se ainda esta logado
            current_url = self.page.url
            if "cas/login" in current_url:
                logger.warning("RECOVERY: Sessao expirou - refazendo login")
                self.is_logged_in = False
                await self.execute_login()
                await self.skip_biometric()
            else:
                logger.info("RECOVERY: Pagina recarregada, sessao ativa")
        except Exception as e:
            logger.error(f"RECOVERY falhou: {e}")

    # =========================================================================
    # EXECUCAO DA SESSAO COMPLETA
    # =========================================================================

    async def execute_full_session(
        self,
        nivel_1: str = "Crédito na Conta",
        nivel_2: str = "CNC Novo",
        max_clients: int = 100,
    ) -> Dict[str, Any]:
        """
        Executa sessao completa de ativacao de leads.
        
        Args:
            nivel_1: Balde principal
            nivel_2: Sub-balde
            max_clients: Maximo de clientes para processar
            
        Returns:
            Dict com estatisticas da sessao
        """
        logger.info("=" * 80)
        logger.info("INICIANDO SESSAO DE ATIVACAO DE LEADS")
        logger.info(f"Balde: {nivel_1} → {nivel_2}")
        logger.info(f"Max clientes: {max_clients}")
        logger.info("=" * 80)

        session_start = datetime.now()
        results: List[ClientResult] = []

        try:
            # FASE 1: Login
            if not self.is_logged_in:
                if not await self.execute_login():
                    return {"error": "Falha no login", "results": []}

            # FASE 2: Pular biometria
            await self.skip_biometric()

            # FASE 3: Selecionar balde
            if not await self.select_balde(nivel_1, nivel_2):
                return {"error": "Falha ao selecionar balde", "results": []}

            # FASE 4-8: Loop de processamento de clientes
            for client_num in range(1, max_clients + 1):
                logger.info(f"\n{'#' * 60}")
                logger.info(f"  CLIENTE {client_num}/{max_clients}")
                logger.info(f"{'#' * 60}")

                # Verificar sessao
                if self._check_session_expiry():
                    logger.warning("Sessao proxima de expirar - refazendo login")
                    await self.execute_login()
                    await self.skip_biometric()
                    await self.select_balde(nivel_1, nivel_2)

                # Processar cliente
                result = await self.process_current_client()
                results.append(result)

                # Escrever no Excel se teve dados
                if result.success and result.produtos:
                    from .excel_manager import ClientData
                    
                    produtos_dict = {}
                    for p in result.produtos:
                        produtos_dict[p.full_name] = p.valor_formatado
                    
                    client_data = ClientData(
                        nome=result.nome,
                        cpf=result.cpf,
                        produtos=produtos_dict,
                    )
                    
                    write_result = self.excel.write_client_data(client_data)
                    if write_result.success:
                        logger.info(f"  Excel: {write_result.message}")
                    else:
                        logger.error(f"  Excel ERRO: {write_result.message}")

                # Pausa entre clientes
                await self._human_delay(1000, 3000)

                # Log de progresso
                logger.info(
                    f"  Progresso: {self.clients_processed} processados, "
                    f"{self.clients_success} sucesso, "
                    f"{self.clients_skipped} pulados, "
                    f"{self.clients_error} erros"
                )

                # Verificar se precisa re-selecionar balde
                # (apos DESISTIR, volta pra tela de baldes)
                page_text = await self._get_page_text()
                if "Escolha uma base" in page_text or "Atendimento" in page_text:
                    # Precisa selecionar balde novamente
                    logger.info("  Re-selecionando balde...")
                    if not await self.select_balde(nivel_1, nivel_2):
                        logger.error("  Falha ao re-selecionar balde")
                        break

        except Exception as e:
            logger.critical(f"Erro fatal na sessao: {e}")

        # Resumo
        duration = (datetime.now() - session_start).total_seconds()
        summary = {
            "duration_seconds": duration,
            "duration_formatted": str(timedelta(seconds=int(duration))),
            "total_processed": self.clients_processed,
            "success": self.clients_success,
            "skipped": self.clients_skipped,
            "errors": self.clients_error,
            "balde": f"{nivel_1} → {nivel_2}",
            "results": results,
        }

        logger.info("\n" + "=" * 80)
        logger.info("SESSAO FINALIZADA")
        logger.info(f"  Duracao: {summary['duration_formatted']}")
        logger.info(f"  Processados: {summary['total_processed']}")
        logger.info(f"  Sucesso: {summary['success']}")
        logger.info(f"  Pulados: {summary['skipped']}")
        logger.info(f"  Erros: {summary['errors']}")
        logger.info("=" * 80)

        return summary
