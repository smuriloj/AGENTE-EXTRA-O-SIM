"""
=============================================================================
  EXECUTOR DE LOGIN - PORTAL BMG (portalfranqueado.help.com.br)
=============================================================================

  MAPEAMENTO DA TELA DE LOGIN:
  ============================

  ┌──────────────────────────────────────────────┐
  │  [Logo BMG]                                  │
  │                                              │
  │         ┌──────────────────────┐             │
  │         │  Acesso ao Sistema   │             │
  │         │                      │             │
  │         │  Usuario:            │             │
  │         │  ┌──────────────────┐│             │
  │         │  │ #username        ││ ◄── CPF     │
  │         │  └──────────────────┘│             │
  │         │                      │             │
  │         │  Senha:              │             │
  │         │  ┌──────────────────┐│             │
  │         │  │ #rawpassword     ││ ◄── Senha   │
  │         │  └──────────────────┘│   (texto)   │
  │         │                      │             │
  │         │  [#password]  HIDDEN │ ◄── SHA-256  │
  │         │  [lt]         HIDDEN │ ◄── Ticket   │
  │         │  [execution]  HIDDEN │ ◄── Token    │
  │         │  [recaptcha]  HIDDEN │ ◄── reCAPv3  │
  │         │                      │             │
  │         │         [Entrar] ────┼── Submit     │
  │         └──────────────────────┘             │
  │                                              │
  │  ⚠ Importante    ❓ Precisa de Ajuda         │
  │  (verificar URL)  (31) 3239-5270             │
  │                                              │
  │  BMG em Conta v1.1.34                        │
  └──────────────────────────────────────────────┘

  FLUXO DE SUBMIT (JavaScript do site):
  =====================================
  1. Usuario clica "Entrar"
  2. event.preventDefault() impede submit normal
  3. grecaptcha.execute() gera token reCAPTCHA v3
  4. Token inserido em #g-recaptcha-response
  5. Funcao crypt() (SHA-256) hasheia a senha
  6. Hash vai para campo hidden #password
  7. Campo #rawpassword e desabilitado
  8. Form e submetido programaticamente
  9. Redirect CAS para dnabmg.help.com.br

  SELETORES MAPEADOS:
  ====================
  #username            → Campo CPF/usuario (input text)
  #rawpassword         → Campo senha visivel (input password)
  #password            → Campo senha hasheada (hidden)
  #fm1                 → Formulario de login
  input[name='submit'] → Botao "Entrar"
  #erros               → Container de mensagens de erro
  #erros > #msg        → Mensagem de erro especifica
  #g-recaptcha-response → Token reCAPTCHA (hidden)

=============================================================================
"""

import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger("agent.bmg_login")


class BMGLoginExecutor:
    """
    Executor especializado para login no Portal BMG.
    
    PARTICULARIDADES deste portal:
    1. Senha e criptografada client-side (SHA-256 via JS)
    2. reCAPTCHA v3 invisivel (baseado em score)
    3. Tokens de sessao CAS mudam a cada carregamento
    4. Monitoramento Dynatrace + Hotjar ativos
    """

    # URLs
    LOGIN_URL = (
        "https://portalfranqueado.help.com.br/cas/login"
        "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
    )
    MAIN_SYSTEM_URL = "https://dnabmg.help.com.br"

    # Seletores
    SEL_USERNAME = "#username"
    SEL_PASSWORD = "#rawpassword"
    SEL_PASSWORD_HIDDEN = "#password"
    SEL_SUBMIT = "input[name='submit']"
    SEL_FORM = "#fm1"
    SEL_ERRORS = "#erros"
    SEL_ERROR_MSG = "#erros > #msg"
    SEL_RECAPTCHA = "#g-recaptcha-response"
    SEL_TITLE = "h1"

    def __init__(self, page, credentials: Dict[str, str]):
        """
        Args:
            page: Playwright page object
            credentials: {"username": "046960.195-78", "password": "Pedro2801**"}
        """
        self.page = page
        self.credentials = credentials
        self.login_attempts = 0
        self.max_login_attempts = 3

    async def execute_login(self) -> Dict[str, Any]:
        """
        Executa o fluxo completo de login.
        
        Returns:
            {
                "success": bool,
                "state": str,  # "logged_in", "error", "blocked", "captcha", etc
                "message": str,
                "screenshot_path": str (se erro),
                "url_after": str,
            }
        """
        self.login_attempts += 1
        logger.info(
            f"Tentativa de login {self.login_attempts}/{self.max_login_attempts}"
        )

        try:
            # ============================================
            # PASSO 1: Navegar para pagina de login
            # ============================================
            logger.info("Navegando para pagina de login...")
            await self.page.goto(self.LOGIN_URL, wait_until="networkidle")
            await self.page.wait_for_selector(
                self.SEL_USERNAME, state="visible", timeout=15000
            )
            logger.info("Pagina de login carregada")

            # ============================================
            # PASSO 2: Verificar que estamos na pagina certa
            # ============================================
            title = await self.page.text_content(self.SEL_TITLE)
            if title and "acesso" in title.lower():
                logger.info(f"Pagina verificada: '{title.strip()}'")
            else:
                logger.warning(f"Titulo inesperado: '{title}'")

            # ============================================
            # PASSO 3: Esperar reCAPTCHA v3 carregar
            # ============================================
            # reCAPTCHA v3 precisa de tempo para calcular score
            # Comportamento natural aumenta o score
            await asyncio.sleep(2)

            # ============================================
            # PASSO 4: Preencher usuario (digitacao humana)
            # ============================================
            logger.info("Preenchendo usuario...")
            await self.page.click(self.SEL_USERNAME)
            await asyncio.sleep(0.3)
            # Limpar campo caso tenha algo
            await self.page.fill(self.SEL_USERNAME, "")
            # Digitar como humano (tecla por tecla)
            await self.page.type(
                self.SEL_USERNAME,
                self.credentials["username"],
                delay=80,  # 80ms entre cada tecla
            )

            # ============================================
            # PASSO 5: Preencher senha (digitacao humana)
            # ============================================
            logger.info("Preenchendo senha...")
            await asyncio.sleep(0.5)  # Pausa natural
            await self.page.click(self.SEL_PASSWORD)
            await asyncio.sleep(0.3)
            await self.page.type(
                self.SEL_PASSWORD,
                self.credentials["password"],
                delay=100,  # 100ms entre cada tecla (mais lento = mais natural)
            )

            # ============================================
            # PASSO 6: Pausa antes de clicar (humano)
            # ============================================
            await asyncio.sleep(1.0)

            # ============================================
            # PASSO 7: Clicar em "Entrar"
            # ============================================
            # IMPORTANTE: O click dispara o JavaScript do site que:
            #   1. Executa reCAPTCHA v3
            #   2. Criptografa a senha com SHA-256
            #   3. Submete o formulario
            # Playwright precisa ESPERAR todo esse processo
            logger.info("Clicando em 'Entrar'...")

            # Usar Promise.all para click + navigation simultaneos
            # O site faz redirect apos login bem-sucedido
            async with self.page.expect_navigation(
                timeout=30000, wait_until="networkidle"
            ):
                await self.page.click(self.SEL_SUBMIT)

            # ============================================
            # PASSO 8: Analisar resultado
            # ============================================
            return await self._analyze_post_login()

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Erro durante login: {error_msg}")

            # Tentar capturar screenshot do erro
            screenshot_path = await self._take_error_screenshot("login_error")

            # Verificar se e timeout (pagina nao redirecionou)
            if "timeout" in error_msg.lower():
                # Pode ser que o login tenha falhado silenciosamente
                return await self._analyze_post_login()

            return {
                "success": False,
                "state": "error",
                "message": f"Erro no login: {error_msg}",
                "screenshot_path": screenshot_path,
                "url_after": self.page.url,
            }

    async def _analyze_post_login(self) -> Dict[str, Any]:
        """
        Analisa o estado da pagina apos tentativa de login.
        Usa OBSERVACAO, nao suposicao.
        """
        current_url = self.page.url
        logger.info(f"URL apos login: {current_url}")

        # CENARIO 1: Redirecionou para o sistema principal = SUCESSO
        if "dnabmg.help.com.br" in current_url and "cas/login" not in current_url:
            logger.info("LOGIN BEM-SUCEDIDO! Redirecionado para sistema principal")
            return {
                "success": True,
                "state": "logged_in",
                "message": "Login realizado com sucesso",
                "url_after": current_url,
            }

        # CENARIO 2: Ainda na pagina de login = verificar erros
        if "cas/login" in current_url:
            # Verificar se tem mensagem de erro
            error_element = await self.page.query_selector(self.SEL_ERROR_MSG)
            if error_element:
                error_text = await error_element.text_content()
                error_text = error_text.strip() if error_text else "Erro desconhecido"
                logger.warning(f"Erro de login: {error_text}")

                # Classificar o erro
                state = self._classify_login_error(error_text)
                screenshot_path = await self._take_error_screenshot("login_failed")

                return {
                    "success": False,
                    "state": state,
                    "message": error_text,
                    "screenshot_path": screenshot_path,
                    "url_after": current_url,
                }

            # Sem mensagem de erro mas ainda no login
            logger.warning("Ainda na pagina de login sem mensagem de erro")
            screenshot_path = await self._take_error_screenshot("login_stuck")
            return {
                "success": False,
                "state": "unknown",
                "message": "Login nao redirecionou. Possivel problema de reCAPTCHA.",
                "screenshot_path": screenshot_path,
                "url_after": current_url,
            }

        # CENARIO 3: Redirecionou para outra pagina inesperada
        logger.warning(f"Redirecionamento inesperado: {current_url}")
        screenshot_path = await self._take_error_screenshot("unexpected_redirect")
        return {
            "success": False,
            "state": "unexpected_redirect",
            "message": f"Redirecionamento inesperado: {current_url}",
            "screenshot_path": screenshot_path,
            "url_after": current_url,
        }

    def _classify_login_error(self, error_text: str) -> str:
        """Classifica o tipo de erro de login baseado no texto"""
        text_lower = error_text.lower()

        if any(w in text_lower for w in ["bloqueado", "bloqueio", "excesso"]):
            return "account_blocked"
        elif any(w in text_lower for w in ["credenciais", "incorret", "invalid"]):
            return "wrong_credentials"
        elif any(w in text_lower for w in ["expirad", "timeout", "sessao"]):
            return "session_expired"
        elif any(w in text_lower for w in ["alterar senha", "nova senha"]):
            return "password_change"
        elif any(w in text_lower for w in ["indisponivel", "manutencao", "erro"]):
            return "system_error"
        else:
            return "unknown_error"

    async def _take_error_screenshot(self, prefix: str) -> str:
        """Captura screenshot para debug/auditoria"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"agent_python/screenshots/{prefix}_{timestamp}.png"
        try:
            await self.page.screenshot(path=path, full_page=True)
            logger.info(f"Screenshot salvo: {path}")
            return path
        except Exception as e:
            logger.error(f"Falha ao salvar screenshot: {e}")
            return ""

    async def check_if_logged_in(self) -> bool:
        """Verifica se ja esta logado (sessao ativa)"""
        try:
            current_url = self.page.url
            return (
                "dnabmg.help.com.br" in current_url
                and "cas/login" not in current_url
            )
        except Exception:
            return False

    async def retry_login_if_needed(self) -> Dict[str, Any]:
        """Tenta login novamente se permitido"""
        if self.login_attempts >= self.max_login_attempts:
            return {
                "success": False,
                "state": "max_retries",
                "message": f"Maximo de {self.max_login_attempts} tentativas atingido",
                "url_after": self.page.url,
            }
        logger.info("Tentando login novamente...")
        return await self.execute_login()
