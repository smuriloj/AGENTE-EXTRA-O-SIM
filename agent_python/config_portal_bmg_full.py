"""
=============================================================================
  MAPEAMENTO COMPLETO DO PORTAL BMG - TODAS AS TELAS POS-LOGIN
=============================================================================
  Analisado a partir de 11 screenshots do PDF "BALDES CNC"
  Sistema: portalfranqueado.help.com.br → dnabmg.help.com.br
  Versao: 6.2.386.0 / 6.2.389.0
  Login: 046960.195-78 | Perfil: Supervisor 1 | Tipo: Loja
  Franquia: 54359

  FLUXO COMPLETO DO AGENTE:
  ========================
  LOGIN → PULAR biometria → Selecionar BALDE → Sub-balde →
  Cliente carrega → Fechar popups → Verificar preenchimento →
  SIMULAR → Ler produtos → Copiar pra Excel → DESISTIR → Proximo

=============================================================================
"""

# =============================================================================
# URLS DO SISTEMA
# =============================================================================

URLS = {
    "login": (
        "https://portalfranqueado.help.com.br/cas/login"
        "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
    ),
    "main_system": "https://dnabmg.help.com.br",
    "atendimento": "https://dnabmg.help.com.br/atendimento",
}

# =============================================================================
# CREDENCIAIS
# =============================================================================

CREDENTIALS = {
    "username": "046960.195-78",
    "password": "Pedro2801**",
}

# =============================================================================
# TELA 1: LOGIN (page_01.png) - Ja mapeado em config_portal_bmg.py
# =============================================================================
# Ver config_portal_bmg.py para seletores detalhados

# =============================================================================
# TELA 2: VALIDACAO BIOMETRICA (page_02.png)
# =============================================================================
# Aparece APOS login bem-sucedido
# Tela: "Validacao Biometrica"
# Dropdown: "Indicador Direito"
# 3 botoes: VOLTAR, PULAR, ENTRAR
# ACAO DO AGENTE: Clicar em "PULAR"

BIOMETRIC_SCREEN = {
    "detection": {
        # Como detectar que estamos nesta tela
        "text_indicators": [
            "Validacao Biometrica",
            "Validação Biométrica",
            "validacao biometrica",
            "Indicador Direito",
        ],
        "url_indicators": [
            "biometri",
            "validacao",
        ],
    },

    "buttons": {
        "pular": {
            # Botao PULAR - o que o agente deve clicar
            "text": "Pular",
            "selectors": [
                "button:has-text('Pular')",
                "button:has-text('PULAR')",
                "a:has-text('Pular')",
                "input[value='Pular']",
                # Seletor por posicao (meio dos 3 botoes)
                ".btn:has-text('Pular')",
                "//button[contains(text(),'Pular')]",
            ],
            "action": "click",
            "description": "Pular validacao biometrica",
        },
        "voltar": {
            "text": "Voltar",
            "selectors": ["button:has-text('Voltar')"],
        },
        "entrar": {
            "text": "Entrar",
            "selectors": ["button:has-text('Entrar')"],
        },
    },

    "dropdown": {
        "selector": "select",
        "default_value": "Indicador Direito",
    },
}


# =============================================================================
# TELA 3: ATENDIMENTO - MENU DE BALDES (page_03.png)
# =============================================================================
# Tela principal apos login
# Header: Logo BMG | Sino notificacao | "Sua sessao expira em 1:29:30" | Nome usuario
# Menu nav: Home | Principal | Indicadores | Cadastro | Consultas | Manutencao | Servicos | Sistemas
# Rodape: "Franquia: 54359 | Login: 046960.195-78 | Perfil: Supervisor 1 | Tipo: Loja | Versao: 6.2.386.0"
#
# LADO ESQUERDO - "Atendimento"
#   Titulo: "Escolha uma base de prospecção"
#   Lista de baldes (cada um com botao "+"):
#     - Credito na Conta        +
#     - Antecipacao de Beneficio +
#     - Campanha                +
#     - FGTS                    +
#     - BMG Card                +
#     - Cartao Beneficio        +
#     - Cobranca                +
#
# LADO DIREITO - "Atender"
#   CPF: [campo] [icone busca]
#   Radio: Presencial | Ativo | Receptivo | Whatsapp
#   Checkbox: "Cliente possui representante legal"
#   Botoes: [Negociar] [Simular] (laranja)

ATENDIMENTO_SCREEN = {
    "detection": {
        "text_indicators": [
            "Atendimento",
            "Escolha uma base de prospecção",
            "Escolha uma base de prospeccao",
        ],
        "url_indicators": ["atendimento", "dnabmg"],
    },

    "header": {
        "session_timer": {
            "selector": "text=Sua sessão expira em",
            "description": "Timer de sessao. Quando zerar, sessao expira.",
        },
        "user_name": {
            "selector": ".user-name, [class*='user']",
            "expected": "GEISA PACHECO NUNES",
        },
        "notification_bell": {
            "selector": ".notification, .bell, [class*='notif']",
        },
    },

    "navigation_menu": {
        "items": [
            "Home", "Principal", "Indicadores", "Cadastro",
            "Consultas", "Manutenção", "Serviços", "Sistemas",
        ],
        "selector": "nav a, .navbar a, .menu a",
    },

    # ----- MENU DE BALDES (lado esquerdo) -----
    "baldes_menu": {
        "container": {
            "title": "Escolha uma base de prospecção",
            "selector": "[class*='prospecc'], [class*='atendimento']",
        },

        # Baldes visiveis na tela (nivel 1 - cada um expande ao clicar no "+")
        "baldes_nivel_1": {
            "credito_na_conta": {
                "text": "Crédito na Conta",
                "selectors": [
                    "text=Crédito na Conta",
                    "text=Credito na Conta",
                    "//span[contains(text(),'Crédito na Conta')]",
                    "//td[contains(text(),'Crédito na Conta')]",
                ],
                "expand_button": "+",  # Botao "+" ao lado
                "description": "Balde principal para CNC",
            },
            "antecipacao_beneficio": {
                "text": "Antecipação de Benefício",
                "selectors": ["text=Antecipação de Benefício"],
            },
            "campanha": {
                "text": "Campanha",
                "selectors": ["text=Campanha"],
            },
            "fgts": {
                "text": "FGTS",
                "selectors": ["text=FGTS"],
            },
            "bmg_card": {
                "text": "BMG Card",
                "selectors": ["text=BMG Card"],
            },
            "cartao_beneficio": {
                "text": "Cartão Benefício",
                "selectors": ["text=Cartão Benefício"],
            },
            "cobranca": {
                "text": "Cobrança",
                "selectors": ["text=Cobrança"],
            },
            "credito_consignado_itau": {
                "text": "Crédito Consignado Itaú",
                "selectors": ["text=Crédito Consignado Itaú"],
            },
        },
    },

    # ----- PAINEL "ATENDER" (lado direito) -----
    "atender_panel": {
        "cpf_field": {
            "selector": "input[placeholder*='CPF'], #cpf",
            "description": "Campo CPF para busca manual",
        },
        "cpf_search_icon": {
            "selector": ".search-icon, button[class*='search']",
        },
        "tipo_atendimento": {
            "presencial": "input[value='Presencial'], label:has-text('Presencial')",
            "ativo": "input[value='Ativo'], label:has-text('Ativo')",
            "receptivo": "input[value='Receptivo'], label:has-text('Receptivo')",
            "whatsapp": "input[value='Whatsapp'], label:has-text('Whatsapp')",
        },
        "representante_legal": {
            "selector": "input[type='checkbox']",
            "label": "Cliente possui representante legal",
        },
        "buttons": {
            "negociar": {
                "selector": "button:has-text('Negociar'), input[value='Negociar']",
            },
            "simular": {
                "selector": "button:has-text('Simular'), input[value='Simular']",
                "color": "orange",  # Botao laranja
                "description": "Botao SIMULAR - so fica habilitado se cliente preenchido",
            },
        },
    },
}


# =============================================================================
# TELA 4: SUB-MENU DO BALDE (page_04.png)
# =============================================================================
# Ao clicar no "+" do balde "Credito na Conta", abre sub-menu ao lado
# O sub-menu tem scrollbar (pode ter itens fora da tela)
# Sub-baldes vistos:
#   - CNC Refinanciamento
#   - CNC Novo
#   - Cliente Inativo
#   - CNC + Comprometimento
# No lado direito, CPF ja aparece preenchido: 42223271820_2

SUB_BALDE_MENU = {
    "detection": {
        "description": "Sub-menu aparece ao lado do balde nivel 1",
        "has_scrollbar": True,
        "nota": "Pode precisar rolar pra achar o sub-balde certo",
    },

    # Sub-baldes do "Credito na Conta" (observados no screenshot)
    "credito_na_conta_sub_baldes": {
        "cnc_refinanciamento": {
            "text": "CNC Refinanciamento",
            "selectors": [
                "text=CNC Refinanciamento",
                "//a[contains(text(),'CNC Refinanciamento')]",
                "//span[contains(text(),'CNC Refinanciamento')]",
            ],
        },
        "cnc_novo": {
            "text": "CNC Novo",
            "selectors": [
                "text=CNC Novo",
                "//a[contains(text(),'CNC Novo')]",
                "//span[contains(text(),'CNC Novo')]",
            ],
            "description": "Balde alvo para estrategia atual",
        },
        "cliente_inativo": {
            "text": "Cliente Inativo",
            "selectors": ["text=Cliente Inativo"],
        },
        "cnc_comprometimento": {
            "text": "CNC + Comprometimento",
            "selectors": ["text=CNC + Comprometimento"],
        },
    },

    # Estrategia atual (conforme instrucoes do usuario)
    "estrategia_atual": {
        "baldes_para_processar": [
            {
                "nivel_1": "Crédito na Conta",
                "nivel_2": "CNC Novo",
                "descricao": "CNC Novo - clientes novos",
            },
            # "Credito na Conta" como balde principal tambem
            # O usuario mencionou "Credito na Conta" e "CNC Novo"
        ],
        "ordem": [
            "Crédito na Conta",  # Balde principal (clica no + primeiro)
            "CNC Novo",          # Sub-balde dentro de Credito na Conta
        ],
    },
}


# =============================================================================
# TELA 5: DADOS DO CLIENTE COM POPUPS (page_05.png)
# =============================================================================
# Apos selecionar sub-balde, carrega dados do cliente
# NESTE CASO: Tem 2 popups sobrepostos
#
# POPUP 1 (topo): "Atenção"
#   "Atenção: Este é um cliente vulnerável. Ofereça um atendimento diferenciado."
#   Botao: [Fechar]
#
# POPUP 2 (embaixo): Script de atendimento
#   "O(A) Sr.(a) precisa de alguma coisa que esteja ao nosso alcance?"
#   Em verde: "Aproveitando o contato, deseja que eu verifique se há oferta disponível para o Sr.(a)?"
#   Em verde: "Se resposta for positiva, [OFERTA]"
#   Em verde: "Se resposta for negativa: Lojas Help! Agradece a atenção, tenha um(a) bom dia/tarde/noite"
#   Botao: [Fechar]
#
# FUNDO: Tela de "Identificação do Cliente" com dados preenchidos
# Dados visiveis:
#   Protocolo: 1004322597
#   CPF: 062.739.218-06 | Nome: ADELIA L...
#   Data de Nascimento: 15/10/1957
#   Entidade: 1581 | Nome: INSS - IN...
#   Matricula/Beneficio: 1027679185
#   Sit. Funcional: 21 - Pensão por morte previdenciária (LOPS)
#   Renda Bruta: 2.369,16 | Base de Calculo: 1.303,04 | Mensalidade Reajustada: 2.369,16
#   Banco Origem: 33 - BANCO SANTANDER (BRASIL) S.A.
#   Banco Destino: 33 - BANCO SANTANDER (BRASIL) S.A.
#   Consultor Produção: 046960.195-78 - GEISA PACHECO NUNES
#   Botoes rodape: [Script] [Desistir] [CSC] [Simular] (laranja)

CLIENT_POPUPS = {
    "popup_atencao": {
        "title": "Atenção",
        "content_patterns": [
            "cliente vulnerável",
            "cliente vulneravel",
            "atendimento diferenciado",
        ],
        "close_button": {
            "selectors": [
                "button:has-text('Fechar')",
                ".modal button:has-text('Fechar')",
                ".modal-footer button:has-text('Fechar')",
                "//button[text()='Fechar']",
            ],
        },
        "action": "FECHAR",
        "description": "Aviso de cliente vulneravel - fechar e continuar",
    },

    "popup_script": {
        "title": "Script de Atendimento",
        "content_patterns": [
            "Sr.(a) precisa de alguma coisa",
            "oferta disponível",
            "oferta disponivel",
            "resposta for positiva",
            "resposta for negativa",
            "Lojas Help",
            "[OFERTA]",
        ],
        "close_button": {
            "selectors": [
                "button:has-text('Fechar')",
                # Segundo botao Fechar na tela
                "(//button[text()='Fechar'])[last()]",
                "(//button[text()='Fechar'])[2]",
            ],
        },
        "action": "FECHAR",
        "description": "Script de atendimento - fechar e continuar",
    },

    # Estrategia geral para popups
    "estrategia_popups": {
        "max_tentativas": 5,
        "acao_padrao": "fechar",
        "metodos_fechar": [
            "clicar_botao_fechar",
            "clicar_fora_modal",
            "pressionar_escape",
        ],
        "nota": """
        Conforme instrucoes do usuario:
        "para fechar essas janelas é só clicar no FECHAR ou dar cliques fora 
        da caixa que ele retira. A cada 1 clique ele fecha uma caixa"
        
        Ou seja: cada clique fecha UMA caixa. Se tem 2 popups, precisa 
        fechar 2 vezes.
        """,
    },
}


# =============================================================================
# TELA 6: CLIENTE PREENCHIDO - SIMULAR HABILITADO (page_06.png)
# =============================================================================
# Mesmo cliente de antes, sem popups
# Todos campos preenchidos
# Botao SIMULAR (laranja) HABILITADO no canto inferior direito
#
# Dados completos:
#   Protocolo: 1004322600
#   CPF: 116.287.218-71 | Nome: PAULO HENRIQUE DE MENESES
#   Data Nascimento: 25/07/1971
#   Entidade: 1581 | INSS - INSTITUTO NACIONAL SEGURIDADE SOCIAL
#   Matricula: 1759594331
#   Sit. Funcional: 42 - Aposentadoria por tempo de contribuição previdenciária
#   Data Beneficio/Admissao: 12/04/2016 | UF: SAO PAULO
#   Renda Bruta: 2.017,87 | Base Calculo: 1.109,83 | Mensalidade: 2.017,87
#   Margem RMC: 104,64
#   Banco Origem: 104 - CAIXA ECONOMICA FEDERAL
#   Banco Destino: 318 - BANCO BMG S.A.
#   Margem Disponivel: -295,32
#   Possui RMC: checked
#   Emprestimos Consignados: 900,68
#   Formalizacao: SMS
#   Consultor: 046960.195-78 - GEISA PACHECO NUNES

CLIENT_DATA_SCREEN = {
    "detection": {
        "text_indicators": [
            "Identificação do Cliente",
            "Identificacao do Cliente",
            "Protocolo:",
        ],
    },

    "header_info": {
        "protocolo": {
            "selector": "text=Protocolo:",
            "description": "Numero do protocolo do atendimento",
        },
        "selecionar_ramal": {
            "selector": "button:has-text('Selecionar Ramal')",
            "color": "orange",
        },
        "whatsapp_button": {
            "selector": "button:has-text('WhatsApp')",
            "color": "green",
        },
    },

    # Campos do cliente (dados que o agente precisa LER)
    "client_fields": {
        "cpf": {
            "label": "CPF:",
            "selector": "input[id*='cpf'], input[name*='cpf']",
            "alt_selector": "//label[contains(text(),'CPF')]/following::input[1]",
            "coluna_excel": "B",
        },
        "nome": {
            "label": "Nome:",
            "selector": "input[id*='nome'], input[name*='nome']",
            "alt_selector": "//label[contains(text(),'Nome')]/following::input[1]",
            "coluna_excel": "A",
        },
        "data_nascimento": {
            "label": "Data de Nascimento:",
            "selector": "input[id*='nascimento'], input[name*='nascimento']",
        },
        "entidade": {
            "label": "Entidade:",
            "selector": "input[id*='entidade'], input[name*='entidade']",
        },
        "entidade_nome": {
            "label": "Nome (entidade):",
            "description": "Ex: INSS - INSTITUTO NACIONAL SEGURIDADE SOCIAL",
        },
        "matricula": {
            "label": "Matrícula/Benefício:",
            "selector": "input[id*='matricula'], input[name*='matricula']",
        },
        "sit_funcional": {
            "label": "Sit. Funcional / Tipo de Benefício:",
            "selector": "select[id*='funcional'], select[name*='funcional']",
        },
        "renda_bruta": {
            "label": "Renda Bruta:",
            "selector": "input[id*='renda'], input[name*='renda']",
        },
        "base_calculo": {
            "label": "Base de Cálculo:",
        },
        "margem_rmc": {
            "label": "Margem RMC:",
        },
        "banco_origem": {
            "label": "Banco Origem:",
        },
        "banco_destino": {
            "label": "Banco Destino:",
        },
        "margem_disponivel": {
            "label": "Margem Disponível:",
        },
        "emprestimos_consignados": {
            "label": "Empréstimos Consignados:",
        },
    },

    # Checkboxes
    "checkboxes": {
        "possui_rmc": "Possui RMC",
        "possui_rcc": "Possui RCC",
        "cartao_magnetico": "Cartão Magnético",
        "alterar_valores": "Alterar valores",
    },

    # Dropdowns
    "dropdowns": {
        "formalizacao": {
            "label": "Formalização",
            "options": ["SMS"],
        },
    },

    # Botoes na parte inferior
    "bottom_buttons": {
        "script": {
            "selector": "button:has-text('Script'), input[value='Script']",
            "description": "Abre script de atendimento",
        },
        "desistir": {
            "selector": "button:has-text('Desistir'), input[value='Desistir']",
            "description": "DESISTIR - volta para tela de baldes",
            "action": "click_to_go_back",
        },
        "csc": {
            "selector": "button:has-text('CSC'), input[value='CSC']",
        },
        "simular": {
            "selector": "button:has-text('Simular'), input[value='Simular']",
            "color": "orange",
            "description": "SIMULAR - so habilitado se dados completos",
            "enabled_check": """
            O botao SIMULAR fica HABILITADO (laranja brilhante) quando 
            todos os campos obrigatorios estao preenchidos.
            Se campos faltam, o botao fica DESABILITADO (cinza/apagado).
            """,
        },
    },
}


# =============================================================================
# TELA 7: CLIENTE NAO PREENCHIDO - SIMULAR DESABILITADO (page_07.png)
# =============================================================================
# Mesma tela do cliente, mas com campo "Banco Destino" VAZIO
# O botao SIMULAR fica DESABILITADO quando dados faltam
# ACAO DO AGENTE: Clicar DESISTIR e ir pro proximo cliente

CLIENT_INCOMPLETE = {
    "detection": {
        "description": """
        Verificar se botao SIMULAR esta habilitado ou desabilitado.
        Se desabilitado = cliente incompleto = PULAR (clicar DESISTIR).
        
        Sinais de cliente incompleto (observados):
        - Campo "Banco Destino" vazio
        - Campo "Nome" do banco destino vazio
        - Botao Simular com aparencia desabilitada (cinza, sem cor laranja)
        """,
    },

    "simular_disabled_check": {
        "selectors": [
            "button:has-text('Simular'):disabled",
            "button:has-text('Simular')[disabled]",
            "input[value='Simular']:disabled",
            "input[value='Simular'][disabled]",
        ],
        "visual_check": """
        Usar Vision API para verificar se o botao SIMULAR aparece:
        - LARANJA BRILHANTE = habilitado → pode simular
        - CINZA/APAGADO = desabilitado → pular cliente
        """,
    },

    "action_when_incomplete": {
        "step_1": "Detectar que SIMULAR esta desabilitado",
        "step_2": "Clicar DESISTIR",
        "step_3": "Confirmar no dialog (se aparecer)",
        "step_4": "Voltar para tela de baldes",
        "step_5": "Selecionar proximo cliente do balde",
    },
}


# =============================================================================
# TELA 8: RESULTADO DA SIMULACAO (page_08.png)
# =============================================================================
# Apos clicar SIMULAR com sucesso
# Tela: "Simulação completa"
#
# TOPO:
#   Protocolo: 1004322597
#   "Simulação completa"
#   ADELIA LUCIA BRUSTROLIN RIBEIRO (icone pessoa)
#   CPF: 062.739.218-06    Matrícula/Benefício: 1027679185
#
# LADO ESQUERDO:
#   "Crédito Selecionado"
#   3.819,02 (valor grande)
#   "Crédito Total Disponível: 3.819,02"
#
# CENTRO-DIREITA (QUADRO AZUL no screenshot - AREA PRINCIPAL):
#   PRODUTO 1: [check verde] Crédito na Conta
#              Super Conta BMG - INSS           3.819,02
#                                               em 15x de 716,67    [Configurar]
#
#   PRODUTO 2: [check verde] Cartão BMG
#              BMG Multi                        Somente débito       [Configurar]
#
# BOTOES:
#   [Mostrar Produtos Indisponiveis] (checkbox marcado)
#   [Script] [Desistir] [Agendar] [CSC] [Ressimular] [Continuar] (verde)
#
# TABELA PRODUTOS INDISPONIVEIS:
#   Crédito na Conta - Fideliza 12 Mais: "Há restrição de oferta..."
#   Crédito na Conta - Histórico Menor 12 Meses: "Há restrição..."
#   Crédito na Conta - Novo: "Há restrição..."
#   Crédito na Conta - Refinanciamento: "Cliente não possui contrato elegível para refin"
#   BMG Card - INSS: "Produto inativo"
#   BMG Card - Saque Complementar: "Produto inativo"
#   ... etc

SIMULATION_RESULT_SCREEN = {
    "detection": {
        "text_indicators": [
            "Simulação completa",
            "Simulacao completa",
            "Crédito Selecionado",
            "Credito Selecionado",
        ],
    },

    # Dados do cliente no topo
    "client_header": {
        "nome": {
            "description": "Nome completo do cliente no topo da tela",
            "selector": "h1, h2, .client-name, [class*='nome']",
            "coluna_excel": "A",
        },
        "cpf": {
            "label": "CPF:",
            "selector": "text=CPF:",
            "coluna_excel": "B",
        },
        "matricula": {
            "label": "Matrícula/Benefício:",
        },
    },

    # Credito total (lado esquerdo)
    "credito_total": {
        "valor": {
            "selector": "[class*='credito'], [class*='valor'], .total",
            "description": "Valor grande exibido (ex: 3.819,02)",
        },
        "disponivel": {
            "label": "Crédito Total Disponível:",
        },
    },

    # AREA DE PRODUTOS DISPONIVEIS (o que o agente precisa extrair)
    "produtos_disponiveis": {
        "container": {
            "description": """
            Area central-direita com os produtos que TEM oferta.
            Cada produto tem:
            - Icone de check verde
            - Nome do produto (ex: "Crédito na Conta")
            - Sub-nome (ex: "Super Conta BMG - INSS")
            - Valor (ex: "3.819,02")
            - Parcelas (ex: "em 15x de 716,67")
            - Botao [Configurar]
            """,
        },
        
        "extraction_pattern": {
            "produto_nome": "Nome do produto (ex: Crédito na Conta)",
            "produto_sub": "Sub-tipo (ex: Super Conta BMG - INSS)",
            "valor": "Valor total (ex: 3.819,02)",
            "parcelas": "Parcelas (ex: em 15x de 716,67)",
            "formato_excel": "{valor} em {parcelas}",
            "exemplo": "3.819,02 em 15x de 716,67",
            "coluna_excel_dinamica": True,
            "nota": """
            A coluna do Excel depende do nome do produto.
            Ver EXCEL_COLUMN_MAP abaixo.
            """,
        },
    },

    # Botoes desta tela
    "buttons": {
        "script": "button:has-text('Script')",
        "desistir": "button:has-text('Desistir'), input[value='Desistir']",
        "agendar": "button:has-text('Agendar')",
        "csc": "button:has-text('CSC')",
        "ressimular": "button:has-text('Ressimular')",
        "continuar": "button:has-text('Continuar')",
    },

    # Checkbox de produtos indisponiveis
    "mostrar_indisponiveis": {
        "selector": "input[type='checkbox']:near(text='Mostrar Produtos Indisponíveis')",
        "label": "Mostrar Produtos Indisponíveis",
    },
}


# =============================================================================
# TELA 9: RESULTADO - DESTAQUE NOME/CPF (page_09.png)
# =============================================================================
# Mesma tela do resultado, mas com destaque amarelo no nome/CPF
# Destaca onde pegar Nome e CPF para a planilha:
#   Nome: ADELIA LUCIA BRUSTROLIN RIBEIRO → Coluna A
#   CPF: 062.739.218-06 → Coluna B
# (Mesma tela que page_08, so com marcacao visual diferente)


# =============================================================================
# TELA 10: PLANILHA EXCEL (page_10.png)
# =============================================================================
# Screenshot da planilha BALDES.xlsx
# Headers visiveis (cortados no screenshot, mas vistos colunas E-K):
#   E: Crédito na Conta - Refinanciamento
#   F: Crédito na Conta - Refin Mesma PMT
#   G: Cartão BMG - Cartão na Conta
#   H: Crédito na Conta - Histórico Menor 12 Meses
#   I: Crédito na Conta - Fideliza 12 Mais
#   J: Antecipação em Conta - Antecipação de Benefício
#   K: Crédito na Conta - Refin Super Conta BMG
#
# Dados:
#   Row 2: B=42223271820, J="480,16 em 1x de 524,23"

# =============================================================================
# TELA 11: DIALOG "FINALIZAR ATENDIMENTO" (page_11.png)
# =============================================================================
# Ao clicar DESISTIR, aparece dialog:
# Titulo: "Finalizar Atendimento"
# Texto: "Tem certeza que deseja desistir desta proposta?"
#        "Este atendimento será finalizado."
# Campo: "Observação:" [textarea]
# Botoes: [Fechar] [Confirmar] (laranja)

DESISTIR_DIALOG = {
    "detection": {
        "text_indicators": [
            "Finalizar Atendimento",
            "deseja desistir desta proposta",
            "atendimento será finalizado",
        ],
    },

    "title": "Finalizar Atendimento",
    "content": "Tem certeza que deseja desistir desta proposta?",
    "sub_text": "Este atendimento será finalizado.",

    "observacao_field": {
        "selector": "textarea, input[name*='observ']",
        "label": "Observação:",
        "required": False,
        "agent_value": "",  # Agente deixa vazio
    },

    "buttons": {
        "fechar": {
            "selector": "button:has-text('Fechar')",
            "action": "cancela_desistencia",
        },
        "confirmar": {
            "selector": "button:has-text('Confirmar')",
            "color": "orange",
            "action": "confirma_desistencia_volta_para_baldes",
            "description": "Confirma desistir → volta para tela de baldes",
        },
    },
}


# =============================================================================
# MAPEAMENTO PLANILHA EXCEL - PRODUTO → COLUNA
# =============================================================================
# Baseado na analise do BALDES.xlsx

EXCEL_COLUMN_MAP = {
    # Header da planilha → Letra da coluna
    "NOME": "A",
    "CPF": "B",
    "Crédito na Conta - Super Conta BMG - INSS": "C",
    "Crédito na Conta - Novo": "D",
    "Crédito na Conta - Refinanciamento": "E",
    "Crédito na Conta - Refin Mesma PMT": "F",
    "Cartão BMG - Cartão na Conta": "G",
    "Crédito na Conta - Histórico Menor 12 Meses": "H",
    "Crédito na Conta - Fideliza 12 Mais": "I",
    "Antecipação em Conta - Antecipação de Benefício": "J",
    "Crédito na Conta - Refin Super Conta BMG": "K",
}

# Mapeamento PRODUTO da simulacao → nome do header no Excel
# O produto no portal pode ter nome ligeiramente diferente do header
PRODUCT_TO_EXCEL_HEADER = {
    # Formato: "Nome no portal": "Nome no header do Excel"
    "Crédito na Conta - Super Conta BMG - INSS": "Crédito na Conta - Super Conta BMG - INSS",
    "Crédito Na conta – Superconta BMG – INSS": "Crédito na Conta - Super Conta BMG - INSS",
    "Credito na Conta Super Conta BMG INSS": "Crédito na Conta - Super Conta BMG - INSS",
    
    "Crédito na Conta - Novo": "Crédito na Conta - Novo",
    "CNC Novo": "Crédito na Conta - Novo",
    
    "Crédito na Conta - Refinanciamento": "Crédito na Conta - Refinanciamento",
    "CNC Refinanciamento": "Crédito na Conta - Refinanciamento",
    
    "Crédito na Conta - Refin Mesma PMT": "Crédito na Conta - Refin Mesma PMT",
    
    "Cartão BMG": "Cartão BMG - Cartão na Conta",
    "Cartão na Conta": "Cartão BMG - Cartão na Conta",
    
    "Crédito na Conta - Histórico Menor 12 Meses": "Crédito na Conta - Histórico Menor 12 Meses",
    
    "Crédito na Conta - Fideliza 12 Mais": "Crédito na Conta - Fideliza 12 Mais",
    
    "Antecipação em Conta - Antecipação de Benefício": "Antecipação em Conta - Antecipação de Benefício",
    "Antecipação em Conta": "Antecipação em Conta - Antecipação de Benefício",
    
    "Crédito na Conta - Refin Super Conta BMG": "Crédito na Conta - Refin Super Conta BMG",
}

# Funcao helper para encontrar coluna do Excel
def get_excel_column(product_name: str) -> str:
    """
    Dado o nome de um produto da simulacao, retorna a letra da coluna no Excel.
    Usa matching fuzzy para lidar com variacoes de nome.
    """
    # Match exato primeiro
    if product_name in PRODUCT_TO_EXCEL_HEADER:
        header = PRODUCT_TO_EXCEL_HEADER[product_name]
        return EXCEL_COLUMN_MAP.get(header, "")
    
    # Match parcial (case-insensitive)
    name_lower = product_name.lower().strip()
    for portal_name, excel_header in PRODUCT_TO_EXCEL_HEADER.items():
        if portal_name.lower() in name_lower or name_lower in portal_name.lower():
            return EXCEL_COLUMN_MAP.get(excel_header, "")
    
    # Nao encontrou
    return ""


# =============================================================================
# CONFIGURACAO DO EXCEL
# =============================================================================

EXCEL_CONFIG = {
    "file_path": "BALDES.xlsx",  # Caminho relativo (sera resolvido no runtime)
    "sheet_name": "Planilha1",
    "header_row": 1,
    "data_start_row": 2,
    "columns": {
        "nome": "A",
        "cpf": "B",
    },
}


# =============================================================================
# FLUXO COMPLETO DO AGENTE - PASSO A PASSO
# =============================================================================

AGENT_FLOW = {
    "fase_1_login": {
        "steps": [
            {"action": "navigate", "url": URLS["login"]},
            {"action": "fill", "selector": "#username", "value": CREDENTIALS["username"]},
            {"action": "fill", "selector": "#rawpassword", "value": CREDENTIALS["password"]},
            {"action": "click", "selector": "input[name='submit']"},
            {"action": "wait_navigation", "url_contains": "dnabmg"},
        ],
    },

    "fase_2_pular_biometria": {
        "steps": [
            {"action": "detect_screen", "expected": "biometria"},
            {"action": "click", "text": "Pular"},
            {"action": "wait_navigation"},
        ],
    },

    "fase_3_selecionar_balde": {
        "steps": [
            {"action": "detect_screen", "expected": "atendimento"},
            {"action": "click", "text": "Crédito na Conta"},  # Nivel 1
            {"action": "wait", "ms": 1000},  # Esperar sub-menu abrir
            {"action": "click", "text": "CNC Novo"},  # Nivel 2 (dentro do sub-menu)
            {"action": "wait", "ms": 2000},  # Esperar cliente carregar
        ],
    },

    "fase_4_processar_cliente": {
        "steps": [
            # 4.1 Fechar popups (loop)
            {"action": "close_popups_loop", "max": 5},
            
            # 4.2 Verificar se dados estao completos
            {"action": "check_simular_enabled"},
            
            # 4.3a Se HABILITADO: clicar SIMULAR
            {"action": "click", "selector": "button:has-text('Simular')"},
            {"action": "wait", "ms": 3000},  # Esperar simulacao
            
            # 4.3b Se DESABILITADO: clicar DESISTIR → proximo
        ],
    },

    "fase_5_extrair_dados": {
        "steps": [
            # 5.1 Ler nome e CPF do cliente
            {"action": "extract", "field": "nome", "for": "excel_col_A"},
            {"action": "extract", "field": "cpf", "for": "excel_col_B"},
            
            # 5.2 Ler produtos disponiveis
            {"action": "extract_products", "for": "excel_dynamic_column"},
            
            # 5.3 Escrever no Excel
            {"action": "write_excel"},
        ],
    },

    "fase_6_desistir_e_proximo": {
        "steps": [
            {"action": "click", "text": "Desistir"},
            {"action": "wait", "ms": 1000},
            # Dialog "Finalizar Atendimento" aparece
            {"action": "click", "text": "Confirmar"},  # Confirmar desistencia
            {"action": "wait_navigation"},
            # Volta para tela de baldes → selecionar proximo cliente
        ],
    },

    "recovery": {
        "on_error": [
            {"action": "screenshot"},
            {"action": "reload_page"},
            {"action": "wait", "ms": 3000},
            {"action": "check_if_logged_in"},
            # Se nao logado, refazer login
            {"action": "re_login_if_needed"},
        ],
    },
}


# =============================================================================
# TIMEOUTS E DELAYS
# =============================================================================

TIMEOUTS = {
    "page_load": 15000,         # 15s para carregar pagina
    "navigation": 30000,        # 30s para redirecionamento
    "element_visible": 10000,   # 10s para elemento aparecer
    "simulation": 20000,        # 20s para simulacao completar
    "popup_check": 3000,        # 3s para verificar se popup apareceu
    "between_clients": 2000,    # 2s entre processar clientes
    "typing_delay_cpf": 80,     # 80ms entre teclas (CPF)
    "typing_delay_pass": 100,   # 100ms entre teclas (senha)
    "human_pause_min": 500,     # 0.5s pausa minima
    "human_pause_max": 2000,    # 2s pausa maxima
}

SESSION_CONFIG = {
    "max_session_time_minutes": 85,  # Sessao expira em ~1:29:30 (90min)
    "relogin_before_expiry_minutes": 5,  # Re-logar 5min antes de expirar
    "max_clients_per_session": 100,
    "max_errors_before_stop": 10,
}
