"""
=============================================================================
  CONFIGURACAO DO AGENTE - EXEMPLO
=============================================================================
  Copie este arquivo para config.py e preencha com seus dados reais.
  NUNCA commite o config.py com credenciais reais!
=============================================================================
"""

AGENT_CONFIG = {
    # Modo de operacao: "supervised" ou "autonomous"
    # RECOMENDACAO: Comece SEMPRE com "supervised"
    "mode": "supervised",

    # URLs dos sistemas
    "main_system_url": "https://seu-sistema-principal.com/login",
    "aux_system_url": "https://seu-sistema-auxiliar.com/consulta",

    # Chave da API OpenAI (para interpretacao de telas)
    "openai_api_key": "sk-...",

    # Credenciais do sistema principal
    "credentials": {
        "user": "seu_usuario",
        "pass": "sua_senha",
    },

    # Credenciais do sistema auxiliar (se diferente)
    "aux_credentials": {
        "user": "seu_usuario_aux",
        "pass": "sua_senha_aux",
    },

    # Configuracoes do navegador
    "headless": False,      # False = ver o navegador (bom para debug)
    "slow_mo": 100,         # Delay entre acoes em ms

    # Limites de seguranca
    "max_retries": 3,
    "max_leads_per_session": 100,
    "pause_between_leads_seconds": 2,

    # Logs e screenshots
    "screenshot_on_every_state": False,  # True = debug pesado
    "log_dir": "agent_python/logs",
    "screenshot_dir": "agent_python/screenshots",
}

# Seletores CSS do sistema principal (ajuste para seu sistema)
MAIN_SYSTEM_SELECTORS = {
    "login": {
        "username": "#username",
        "password": "#password",
        "submit": "#login-btn",
    },
    "form": {
        "cpf": "#cpf-field",
        "name": "#name-field",
        "phone": "#phone-field",
        "email": "#email-field",
    },
    "simulation": {
        "simulate_btn": "#simulate-btn",
        "result_value": "#result-value",
        "result_table": "#simulation-results",
    },
    "register": {
        "value_field": "#value-field",
        "register_btn": "#register-btn",
        "confirm_btn": "#confirm-btn",
    },
}

# Seletores do sistema auxiliar
AUX_SYSTEM_SELECTORS = {
    "search": {
        "cpf_input": "#cpf-search",
        "search_btn": "#search-btn",
        "result_table": "#client-data-table",
    },
}
