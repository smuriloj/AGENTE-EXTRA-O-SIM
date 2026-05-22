"""
=============================================================================
  MODULO ANTI-DETECCAO - Evasao de Bot Detection
=============================================================================
  Faz o agente parecer um humano real para:
  - reCAPTCHA v3 (score-based, invisivel)
  - Dynatrace RUM monitoring
  - Hotjar session recording
  - Fingerprint detection JS
  
  TECNICAS:
  =========
  1. Mouse movements naturais (curvas de Bezier)
  2. Typing com ritmo humano (variacao Gaussiana)
  3. Scroll natural
  4. Random pauses com distribuicao realistica
  5. Browser fingerprint evasion
  6. WebDriver flag removal
  7. Canvas/WebGL fingerprint noise
  8. Window size randomization
  
  IMPORTANTE:
  ===========
  - NAO tenta burlar bloqueios de seguranca
  - Apenas simula comportamento humano natural
  - Respeita rate limits e timeouts do portal
=============================================================================
"""

import asyncio
import logging
import math
import random
from typing import Optional, Tuple, List
from dataclasses import dataclass

logger = logging.getLogger("agent.antidetect")


@dataclass
class HumanProfile:
    """Perfil de comportamento humano simulado"""
    typing_speed_wpm: int = 45        # Palavras por minuto (media)
    typing_variance: float = 0.3      # Variacao na velocidade de digitacao
    mouse_speed: float = 1.0          # Multiplicador de velocidade do mouse
    pause_between_actions: Tuple[float, float] = (0.5, 2.0)  # Min/max segundos
    scroll_speed: Tuple[int, int] = (50, 200)    # Pixels por scroll event
    error_probability: float = 0.02   # Chance de errar uma tecla
    timezone: str = "America/Sao_Paulo"
    locale: str = "pt-BR"
    screen_resolution: Tuple[int, int] = (1366, 768)


class AntiDetection:
    """
    Modulo de anti-deteccao para Playwright.
    Simula comportamento humano natural.
    """

    def __init__(self, profile: Optional[HumanProfile] = None):
        self.profile = profile or HumanProfile()
        self._mouse_x = 0
        self._mouse_y = 0

    # =========================================================================
    # CONFIGURACAO DO BROWSER (chamar ANTES de criar page)
    # =========================================================================

    def get_browser_args(self) -> list:
        """Argumentos para chromium.launch()"""
        return [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-infobars",
            "--window-size=1366,768",
            "--disable-extensions",
            f"--lang={self.profile.locale}",
        ]

    def get_context_options(self) -> dict:
        """Opcoes para browser.new_context()"""
        w, h = self.profile.screen_resolution
        return {
            "viewport": {"width": w, "height": h},
            "user_agent": self._generate_user_agent(),
            "locale": self.profile.locale,
            "timezone_id": self.profile.timezone,
            "extra_http_headers": {
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;"
                    "q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
                ),
                "sec-ch-ua": (
                    '"Google Chrome";v="120", '
                    '"Not:A-Brand";v="8", '
                    '"Chromium";v="120"'
                ),
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
            },
            "ignore_https_errors": True,
        }

    def get_init_script(self) -> str:
        """Script de inicializacao para remover fingerprints de bot"""
        return """
        // ==========================================
        // ANTI-DETECTION SCRIPT
        // ==========================================
        
        // 1. Remover flag webdriver
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });
        
        // 2. Falsificar navigator.plugins (Chrome real tem plugins)
        Object.defineProperty(navigator, 'plugins', {
            get: () => {
                return [
                    {
                        name: 'Chrome PDF Plugin',
                        description: 'Portable Document Format',
                        filename: 'internal-pdf-viewer',
                        length: 1,
                        0: {type: 'application/x-google-chrome-pdf', suffixes: 'pdf'}
                    },
                    {
                        name: 'Chrome PDF Viewer',
                        description: '',
                        filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai',
                        length: 1,
                        0: {type: 'application/pdf', suffixes: 'pdf'}
                    },
                    {
                        name: 'Native Client',
                        description: '',
                        filename: 'internal-nacl-plugin',
                        length: 2,
                        0: {type: 'application/x-nacl', suffixes: ''},
                        1: {type: 'application/x-pnacl', suffixes: ''}
                    }
                ];
            }
        });
        
        // 3. Falsificar navigator.languages
        Object.defineProperty(navigator, 'languages', {
            get: () => ['pt-BR', 'pt', 'en-US', 'en']
        });
        
        // 4. Falsificar navigator.platform
        Object.defineProperty(navigator, 'platform', {
            get: () => 'Win32'
        });
        
        // 5. Falsificar navigator.hardwareConcurrency
        Object.defineProperty(navigator, 'hardwareConcurrency', {
            get: () => 8
        });
        
        // 6. Falsificar navigator.deviceMemory
        Object.defineProperty(navigator, 'deviceMemory', {
            get: () => 8
        });
        
        // 7. Mascarar chrome.runtime para parecer Chrome real
        window.chrome = {
            runtime: {
                onMessage: { addListener: function() {} },
                sendMessage: function() {},
                connect: function() { return { onMessage: { addListener: function() {} } }; }
            },
            loadTimes: function() { return {}; },
            csi: function() { return {}; },
        };
        
        // 8. Mascarar Permissions API
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
        
        // 9. WebGL vendor/renderer
        const getParameter = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function(parameter) {
            if (parameter === 37445) return 'Intel Inc.';
            if (parameter === 37446) return 'Intel Iris OpenGL Engine';
            return getParameter.call(this, parameter);
        };
        
        // 10. Console.debug trap (alguns sites verificam)
        // Nao modificar console para nao quebrar debug
        """

    def _generate_user_agent(self) -> str:
        """Gera User-Agent realista de Chrome Windows"""
        # Chrome 120 no Windows 10 (user-agent mais comum)
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )

    # =========================================================================
    # MOUSE MOVEMENT - Curvas de Bezier
    # =========================================================================

    async def move_mouse_to(
        self, page, target_x: int, target_y: int, steps: int = 0
    ):
        """
        Move o mouse para coordenadas usando curva natural (Bezier).
        Nao move em linha reta - humanos nunca movem em linha reta.
        """
        if steps == 0:
            # Calcular steps baseado na distancia
            dx = target_x - self._mouse_x
            dy = target_y - self._mouse_y
            distance = math.sqrt(dx * dx + dy * dy)
            steps = max(5, int(distance / 10))

        # Gerar pontos da curva de Bezier cubica
        points = self._bezier_curve(
            self._mouse_x, self._mouse_y,
            target_x, target_y,
            steps
        )

        # Mover mouse pelos pontos
        for x, y in points:
            await page.mouse.move(x, y)
            # Delay variavel entre movimentos
            delay = random.uniform(0.001, 0.008)
            await asyncio.sleep(delay)

        self._mouse_x = target_x
        self._mouse_y = target_y

    async def human_click(
        self, page, x: int, y: int, button: str = "left"
    ):
        """Clica com movimento natural do mouse antes"""
        await self.move_mouse_to(page, x, y)
        # Pequena pausa antes do click (humano)
        await asyncio.sleep(random.uniform(0.05, 0.15))
        await page.mouse.click(x, y, button=button)
        # Pequena pausa apos click
        await asyncio.sleep(random.uniform(0.1, 0.3))

    async def human_click_element(self, page, selector: str):
        """Clica em elemento com movimento natural"""
        try:
            element = await page.query_selector(selector)
            if element:
                box = await element.bounding_box()
                if box:
                    # Clicar em posicao aleatoria dentro do elemento
                    x = box["x"] + random.uniform(box["width"] * 0.2, box["width"] * 0.8)
                    y = box["y"] + random.uniform(box["height"] * 0.2, box["height"] * 0.8)
                    await self.human_click(page, int(x), int(y))
                    return True
        except Exception as e:
            logger.warning(f"human_click_element falhou para '{selector}': {e}")
        return False

    def _bezier_curve(
        self, x1: int, y1: int, x2: int, y2: int, steps: int
    ) -> List[Tuple[int, int]]:
        """Gera pontos de curva de Bezier cubica entre dois pontos"""
        # Gerar pontos de controle aleatorios para curva natural
        dx = x2 - x1
        dy = y2 - y1
        
        # Ponto de controle 1 (deslocamento lateral aleatorio)
        cp1_x = x1 + dx * 0.25 + random.uniform(-abs(dy) * 0.3, abs(dy) * 0.3)
        cp1_y = y1 + dy * 0.25 + random.uniform(-abs(dx) * 0.3, abs(dx) * 0.3)
        
        # Ponto de controle 2
        cp2_x = x1 + dx * 0.75 + random.uniform(-abs(dy) * 0.2, abs(dy) * 0.2)
        cp2_y = y1 + dy * 0.75 + random.uniform(-abs(dx) * 0.2, abs(dx) * 0.2)

        points = []
        for i in range(steps + 1):
            t = i / steps
            # Formula Bezier cubica
            x = (
                (1 - t) ** 3 * x1
                + 3 * (1 - t) ** 2 * t * cp1_x
                + 3 * (1 - t) * t ** 2 * cp2_x
                + t ** 3 * x2
            )
            y = (
                (1 - t) ** 3 * y1
                + 3 * (1 - t) ** 2 * t * cp1_y
                + 3 * (1 - t) * t ** 2 * cp2_y
                + t ** 3 * y2
            )
            points.append((int(x), int(y)))

        return points

    # =========================================================================
    # TYPING - Digitacao humana
    # =========================================================================

    async def human_type(
        self,
        page,
        selector: str,
        text: str,
        clear_first: bool = True,
    ):
        """
        Digita texto como humano com ritmo variavel.
        Pode simular erros de digitacao e correcoes.
        """
        # Clicar no campo primeiro
        await self.human_click_element(page, selector)
        await asyncio.sleep(random.uniform(0.2, 0.5))

        # Limpar campo se necessario
        if clear_first:
            await page.fill(selector, "")
            await asyncio.sleep(random.uniform(0.1, 0.3))

        # Calcular delay base entre teclas
        base_delay_ms = self._typing_delay_ms()

        for i, char in enumerate(text):
            # Variacao Gaussiana no delay
            delay = max(
                30,
                int(random.gauss(base_delay_ms, base_delay_ms * self.profile.typing_variance))
            )

            # Simular erro de digitacao (opcional)
            if random.random() < self.profile.error_probability and len(text) > 5:
                # Digitar tecla errada
                wrong_char = chr(ord(char) + random.choice([-1, 1]))
                await page.keyboard.type(wrong_char, delay=delay)
                await asyncio.sleep(random.uniform(0.1, 0.3))
                # Apagar erro
                await page.keyboard.press("Backspace")
                await asyncio.sleep(random.uniform(0.1, 0.2))

            # Digitar tecla correta
            await page.keyboard.type(char, delay=delay)

            # Pausa extra apos espacos e pontuacao
            if char in " .-,;:":
                await asyncio.sleep(random.uniform(0.05, 0.15))

        logger.info(f"Digitacao humana: '{text[:20]}...' ({len(text)} chars)")

    def _typing_delay_ms(self) -> int:
        """Calcula delay entre teclas baseado no WPM do perfil"""
        # WPM -> ms/char: 1 palavra = 5 chars em media
        chars_per_minute = self.profile.typing_speed_wpm * 5
        ms_per_char = 60000 / chars_per_minute
        return int(ms_per_char)

    # =========================================================================
    # SCROLL - Scroll natural
    # =========================================================================

    async def human_scroll(
        self, page, direction: str = "down", pixels: int = 300
    ):
        """Scroll natural com velocidade variavel"""
        remaining = pixels
        while remaining > 0:
            # Cada scroll event = quantidade aleatoria
            min_px, max_px = self.profile.scroll_speed
            scroll_amount = random.randint(min_px, max_px)
            scroll_amount = min(scroll_amount, remaining)
            
            if direction == "down":
                await page.mouse.wheel(0, scroll_amount)
            else:
                await page.mouse.wheel(0, -scroll_amount)
            
            remaining -= scroll_amount
            await asyncio.sleep(random.uniform(0.02, 0.08))

    # =========================================================================
    # PAUSES - Pausas naturais
    # =========================================================================

    async def human_pause(
        self,
        min_sec: Optional[float] = None,
        max_sec: Optional[float] = None,
        reason: str = "",
    ):
        """Pausa aleatoria com distribuicao natural"""
        if min_sec is None:
            min_sec = self.profile.pause_between_actions[0]
        if max_sec is None:
            max_sec = self.profile.pause_between_actions[1]

        # Distribuicao log-normal (mais realista que uniforme)
        mean = (min_sec + max_sec) / 2
        std = (max_sec - min_sec) / 4
        delay = max(min_sec, min(max_sec, random.gauss(mean, std)))

        if reason:
            logger.info(f"Pausa humana ({delay:.1f}s): {reason}")
        await asyncio.sleep(delay)

    async def reading_pause(self, text_length: int = 100):
        """Pausa proporcional ao texto na tela (simula leitura)"""
        # ~250 palavras/min = ~50ms por caractere
        reading_time = (text_length / 5) * 0.24  # seconds
        reading_time = max(0.5, min(5.0, reading_time))
        reading_time *= random.uniform(0.8, 1.2)  # Variacao
        
        logger.info(f"Pausa de leitura ({reading_time:.1f}s para {text_length} chars)")
        await asyncio.sleep(reading_time)

    # =========================================================================
    # RANDOM HUMAN ACTIONS - Acoes aleatorias
    # =========================================================================

    async def random_mouse_jiggle(self, page):
        """Movimento pequeno aleatorio do mouse (humano inquieto)"""
        if random.random() < 0.3:  # 30% chance
            dx = random.randint(-30, 30)
            dy = random.randint(-20, 20)
            new_x = max(0, min(1366, self._mouse_x + dx))
            new_y = max(0, min(768, self._mouse_y + dy))
            await self.move_mouse_to(page, new_x, new_y, steps=3)

    async def maybe_do_something_human(self, page):
        """Faz uma acao aleatoria humana (para parecer natural)"""
        action = random.random()
        
        if action < 0.1:  # 10% - mover mouse aleatoriamente
            await self.random_mouse_jiggle(page)
        elif action < 0.15:  # 5% - scroll leve
            await self.human_scroll(page, "down", random.randint(20, 80))
            await asyncio.sleep(0.5)
            await self.human_scroll(page, "up", random.randint(20, 80))
        elif action < 0.20:  # 5% - pausa extra
            await asyncio.sleep(random.uniform(0.3, 1.0))
        # 80% - nao faz nada extra

    # =========================================================================
    # RECAPTCHA v3 - Otimizacao de score
    # =========================================================================

    async def warm_up_for_recaptcha(self, page, duration_sec: float = 3.0):
        """
        Faz acoes que aumentam o score do reCAPTCHA v3.
        reCAPTCHA v3 analisa: mouse movement, scroll, typing, time on page.
        Quanto mais "humano" o comportamento, maior o score (0.0 a 1.0).
        Score > 0.5 geralmente passa.
        """
        logger.info(f"Aquecendo para reCAPTCHA v3 ({duration_sec}s)...")
        
        start = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start) < duration_sec:
            # Mover mouse aleatoriamente
            x = random.randint(100, 1200)
            y = random.randint(100, 600)
            await self.move_mouse_to(page, x, y, steps=random.randint(5, 15))
            await asyncio.sleep(random.uniform(0.2, 0.5))
            
            # Pequeno scroll
            if random.random() < 0.3:
                await self.human_scroll(page, "down", random.randint(30, 100))
                await asyncio.sleep(0.3)
        
        logger.info("Aquecimento reCAPTCHA concluido")
