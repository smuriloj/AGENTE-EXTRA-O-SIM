"""
=============================================================================
  MAPEAMENTO COMPLETO DO PORTAL BMG - HELP.COM.BR
=============================================================================
  Tela de Login analisada em: 2025
  URL: https://portalfranqueado.help.com.br/cas/login
  Sistema: BMG em Conta v1.1.34
  CAS (Central Authentication Service)
=============================================================================

  ⚠️  IMPORTANTE - DESCOBERTAS DA ANALISE:

  1. A SENHA E CRIPTOGRAFADA NO CLIENT-SIDE antes de enviar
     - Usa funcao JavaScript "crypt()" que e um SHA-256 customizado
     - O campo #rawpassword recebe a senha em texto puro
     - Ao submeter, a senha e hasheada e colocada no campo hidden #password
     - O campo #rawpassword e desabilitado antes do submit
     - CONSEQUENCIA: O agente NAO pode fazer POST direto com senha em texto
       Ele PRECISA usar Playwright para preencher o campo e deixar o JS
       do proprio site criptografar a senha

  2. TEM GOOGLE reCAPTCHA v3 (invisivel)
     - Site key: 6LdeeQ8sAAAAADhblsViegQhbEAynnMS98zvuN3y
     - Executado antes de cada submit
     - reCAPTCHA v3 e baseado em SCORE (nao mostra desafio visual)
     - Playwright com navegador real geralmente passa (score > 0.5)
     - Se o score for baixo, pode aparecer desafio visual
     - ESTRATEGIA: Usar Playwright com navegador REAL (nao headless)
       para manter score alto. Movimentos naturais do mouse ajudam.

  3. TOKENS HIDDEN no formulario
     - Campo "lt" (Login Ticket): Muda a cada carregamento da pagina
     - Campo "execution": Token longo de sessao CAS
     - Campo "_eventId": Sempre "submit"
     - CONSEQUENCIA: Nao da para reusar tokens. Cada login precisa
       carregar a pagina fresca.

  4. MONITORAMENTO Dynatrace e Adobe Analytics
     - O site usa Dynatrace RUM (Real User Monitoring)
     - E Adobe DTM para analytics
     - E Hotjar para gravacao de sessao
     - CUIDADO: Automacao muito agressiva pode ser detectada
     - ESTRATEGIA: Usar slow_mo e comportamento natural
=============================================================================
"""

# =============================================================================
# SELETORES CSS - TELA DE LOGIN
# =============================================================================

LOGIN_PAGE = {
    "url": "https://portalfranqueado.help.com.br/cas/login?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas",

    # Formulario principal
    "form": {
        "id": "fm1",
        "selector": "#fm1",
        "action": "/cas/login?service=https://dnabmg.help.com.br/login/cas",
        "method": "POST",
    },

    # Campos de entrada
    "fields": {
        "username": {
            "selector": "#username",
            "name": "username",
            "type": "text",
            "placeholder": "Nome do usuario",
            "tabindex": 1,
            "autocomplete": "off",
            "max_length": 25,
        },
        "password_visible": {
            # Este e o campo que o USUARIO ve e digita
            "selector": "#rawpassword",
            "name": "password",  # name="password" mas id="rawpassword"
            "type": "password",
            "placeholder": "Senha",
            "tabindex": 2,
            "autocomplete": "off",
            "max_length": 25,
            "nota": "Este campo e DESABILITADO antes do submit. A senha e hasheada para #password",
        },
        "password_hidden": {
            # Este campo hidden recebe a senha JA CRIPTOGRAFADA
            "selector": "#password",
            "type": "hidden",
            "nota": "Recebe o hash SHA-256 da senha via funcao crypt() do JavaScript",
        },
    },

    # Campos hidden (tokens de sessao)
    "hidden_tokens": {
        "lt": {
            "selector": "input[name='lt']",
            "nota": "Login Ticket - muda a cada carregamento",
        },
        "execution": {
            "selector": "input[name='execution']",
            "nota": "Token de sessao CAS - muito longo, muda a cada carregamento",
        },
        "event_id": {
            "selector": "input[name='_eventId']",
            "value": "submit",
        },
        "recaptcha": {
            "selector": "#g-recaptcha-response",
            "nota": "Preenchido automaticamente pelo reCAPTCHA v3",
        },
    },

    # Botao de submit
    "submit": {
        "selector": "input[name='submit']",
        "alt_selector": ".btn.btn-primary",
        "type": "submit",
        "value": "Entrar",
        "tabindex": 6,
    },

    # Area de erros
    "errors": {
        "container": "#erros",
        "message_selector": "#erros > #msg",
        "nota": "Div que exibe mensagens de erro de login",
    },

    # Elementos visuais para verificacao
    "verification": {
        "logo": "img[alt='Banco BMG']",
        "title": "h1",  # "Acesso ao Sistema"
        "version_text": ".pull-right",  # "BMG em Conta v1.1.34"
    },
}


# =============================================================================
# CREDENCIAIS (em producao, usar variaveis de ambiente ou vault)
# =============================================================================

CREDENTIALS = {
    "username": "046960.195-78",
    "password": "Pedro2801**",
}


# =============================================================================
# RECAPTCHA - Estrategia
# =============================================================================

RECAPTCHA_CONFIG = {
    "type": "v3",
    "site_key": "6LdeeQ8sAAAAADhblsViegQhbEAynnMS98zvuN3y",
    "action": "submit",
    "estrategia": """
    reCAPTCHA v3 funciona por SCORE (0.0 a 1.0).
    
    Para manter score ALTO com Playwright:
    1. Usar navegador REAL (chromium, nao headless se possivel)
    2. Carregar a pagina e ESPERAR 2-3 segundos antes de interagir
    3. Mover o mouse naturalmente ate os campos
    4. Digitar com velocidade humana (50-150ms entre teclas)
    5. Nao fazer requests paralelos
    6. Manter sessao do navegador entre leads (nao fechar/abrir)
    
    Se score cair abaixo de 0.5:
    - Pode aparecer desafio visual (checkbox ou imagens)
    - O agente deve detectar isso via Vision Module
    - Estrategia: pausar e pedir intervencao humana
    """,
}


# =============================================================================
# FLUXO DE LOGIN - Passo a Passo para o Agente
# =============================================================================

LOGIN_FLOW = {
    "steps": [
        {
            "step": 1,
            "action": "navigate",
            "target": LOGIN_PAGE["url"],
            "wait_for": "#username",
            "description": "Carregar pagina de login",
            "timeout_ms": 15000,
        },
        {
            "step": 2,
            "action": "wait",
            "duration_ms": 2000,
            "description": "Esperar reCAPTCHA v3 carregar + parecer humano",
        },
        {
            "step": 3,
            "action": "verify_page",
            "check": "title",
            "expected_text": "Acesso ao Sistema",
            "description": "Verificar que estamos na pagina de login correta",
        },
        {
            "step": 4,
            "action": "click",
            "target": "#username",
            "description": "Clicar no campo usuario",
        },
        {
            "step": 5,
            "action": "type_human",
            "target": "#username",
            "value": CREDENTIALS["username"],
            "delay_between_keys_ms": 80,
            "description": "Digitar CPF/usuario com velocidade humana",
        },
        {
            "step": 6,
            "action": "click",
            "target": "#rawpassword",
            "description": "Clicar no campo senha",
        },
        {
            "step": 7,
            "action": "type_human",
            "target": "#rawpassword",
            "value": CREDENTIALS["password"],
            "delay_between_keys_ms": 100,
            "description": "Digitar senha com velocidade humana",
        },
        {
            "step": 8,
            "action": "wait",
            "duration_ms": 1000,
            "description": "Pausa antes de clicar (parecer humano)",
        },
        {
            "step": 9,
            "action": "click",
            "target": "input[name='submit']",
            "description": "Clicar no botao Entrar",
            "nota": """
            IMPORTANTE: O click dispara o event listener do form que:
            1. Chama event.preventDefault()
            2. Executa grecaptcha.execute() para obter token
            3. Preenche #g-recaptcha-response com o token
            4. Criptografa a senha com crypt()
            5. Coloca hash em #password
            6. Desabilita #rawpassword
            7. Submete o form programaticamente
            
            O Playwright deve ESPERAR todo esse processo acontecer.
            Usar wait_for_navigation() ou wait_for_url() para detectar
            que o login foi concluido.
            """,
        },
        {
            "step": 10,
            "action": "wait_navigation",
            "timeout_ms": 30000,
            "description": "Aguardar redirecionamento pos-login",
            "success_indicators": [
                "dnabmg.help.com.br",  # URL do sistema principal apos login
            ],
            "failure_indicators": [
                "#erros > #msg",  # Mensagem de erro de login
                "Credenciais",
                "incorretas",
                "bloqueado",
            ],
        },
    ],
}


# =============================================================================
# DETECCAO DE ESTADO POS-LOGIN
# =============================================================================

POST_LOGIN_STATES = {
    "success": {
        "indicators": [
            "dnabmg.help.com.br",  # URL mudou para o sistema principal
        ],
        "next_action": "navigate_to_lead_activation",
    },
    "wrong_credentials": {
        "indicators": [
            "credenciais",
            "incorretas",
            "usuario ou senha",
            "invalido",
        ],
        "next_action": "stop_and_alert",
    },
    "account_blocked": {
        "indicators": [
            "bloqueado",
            "conta bloqueada",
            "excesso de tentativas",
        ],
        "next_action": "stop_immediately",
    },
    "captcha_challenge": {
        "indicators": [
            "recaptcha-checkbox",
            "rc-imageselect",
            "Selecione todas as imagens",
        ],
        "next_action": "pause_for_human",
    },
    "session_expired": {
        "indicators": [
            "sessao expirada",
            "session expired",
            "timeout",
        ],
        "next_action": "retry_login",
    },
    "system_error": {
        "indicators": [
            "erro interno",
            "500",
            "503",
            "indisponivel",
        ],
        "next_action": "wait_and_retry",
    },
    "password_change_required": {
        "indicators": [
            "alterar senha",
            "nova senha",
            "senha expirada",
        ],
        "next_action": "stop_and_alert",
    },
}


# =============================================================================
# CONFIGURACAO DO NAVEGADOR PARA ESTE PORTAL
# =============================================================================

BROWSER_CONFIG = {
    "browser": "chromium",
    "headless": False,  # IMPORTANTE: manter visivel para reCAPTCHA
    "slow_mo": 50,  # ms entre cada acao do Playwright
    "viewport": {
        "width": 1366,
        "height": 768,
    },
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "locale": "pt-BR",
    "timezone_id": "America/Sao_Paulo",
    "extra_http_headers": {
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    },
    "ignore_https_errors": True,
    "java_script_enabled": True,

    # Anti-deteccao
    "args": [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
    ],
}
