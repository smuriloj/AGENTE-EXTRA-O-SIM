"""
=============================================================================
  MOTOR DE REGRAS - Portal BMG (PRODUCAO)
=============================================================================
  Avalia condicoes e decide acoes com base em:
  - Padroes de texto (regex) especificos do portal BMG
  - Tipo de popup
  - Estado atual do agente
  - Historico de acoes
  - Nivel de confianca da IA
  
  REGRAS BMG-ESPECIFICAS:
  - R010: Script de Atendimento → DISMISS
  - R011: Cliente Vulneravel → DISMISS
  - R012: Finalizar Atendimento → CONFIRM
  - R013: Oferta Disponivel → DISMISS
  - R014: Aviso de Produto Indisponivel → DISMISS
  - R015: Validacao Biometrica → SKIP (PULAR)
  - R016: Erro de Simulacao → RETRY
  - R017: Limite de Atendimento → STOP
  - R022: Campos Vermelhos - Banco Destino 318 → FILL_FIELD
  - R023: Protocolo em Atendimento → CONTINUAR + DESISTIR
  - R024: Cliente Vulneravel + Banco Destino → FECHAR + FILL 318
  - R025: UF do Beneficio Vazio → SELECIONAR SAO PAULO ou DESISTIR
  
  FILOSOFIA:
  - Se reconhece → executa a regra
  - Se NAO reconhece → PARA e pede ajuda
  - Na duvida → pede revisao humana
  - NUNCA adivinha ou chuta
=============================================================================
"""

import re
import logging
from enum import Enum, auto
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

logger = logging.getLogger("agent.rules")


class RuleAction(Enum):
    """Acoes que o motor de regras pode decidir"""
    CONTINUE = auto()          # Continuar o fluxo normalmente
    DISMISS_POPUP = auto()     # Fechar/dispensar popup (clicar Fechar)
    CLICK_YES = auto()         # Clicar em "Sim" / "OK" / "Confirmar"
    CLICK_NO = auto()          # Clicar em "Nao" / "Cancelar"
    RETRY = auto()             # Tentar novamente
    CONSULT_AUX = auto()       # Ir ao sistema auxiliar buscar dados
    FILL_FIELD = auto()        # Preencher campo que esta faltando
    MARK_NO_OFFER = auto()     # Marcar como sem oferta
    SEND_TO_REVIEW = auto()    # Enviar para revisao humana
    TAKE_SCREENSHOT = auto()   # Capturar tela (popup desconhecido)
    STOP_AND_LOG = auto()      # Parar e registrar erro
    RELOGIN = auto()           # Refazer login (sessao expirada)
    SKIP = auto()              # Pular esta etapa
    CLICK_FECHAR = auto()      # Clicar especificamente em "Fechar"
    CLICK_CONFIRMAR = auto()   # Clicar especificamente em "Confirmar"
    CLICK_PULAR = auto()       # Clicar especificamente em "Pular"
    CLICK_DESISTIR = auto()    # Clicar especificamente em "Desistir"
    CLICK_OUTSIDE = auto()     # Clicar fora do modal para fechar


@dataclass
class Rule:
    """Define uma regra de decisao"""
    id: str
    name: str
    description: str
    priority: int  # Maior = mais importante
    patterns: list[str]  # Regex patterns para match
    popup_types: list[str]  # Tipos de popup que ativa a regra
    action: RuleAction
    max_retries: int = 3
    is_active: bool = True
    times_triggered: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RuleEvaluation:
    """Resultado da avaliacao do motor de regras"""
    matched_rule: Optional[Rule] = None
    action: RuleAction = RuleAction.SEND_TO_REVIEW  # Default seguro
    confidence: float = 0.0
    reason: str = ""
    should_screenshot: bool = False
    should_log: bool = True
    needs_approval: bool = False


class RuleEngine:
    """
    Motor de regras do agente para o portal BMG.
    
    FILOSOFIA:
    - Se reconhece -> executa a regra
    - Se NAO reconhece -> PARA e pede ajuda
    - Na duvida -> pede revisao humana
    - NUNCA adivinha ou chuta
    """

    def __init__(self):
        self.rules: list[Rule] = []
        self.evaluation_history: list[RuleEvaluation] = []
        self._load_default_rules()
        self._load_bmg_rules()

    def _load_default_rules(self):
        """Carrega as regras padrao (genericas) do agente"""
        self.rules = [
            # ---- POPUPS GENERICOS ----
            Rule(
                id="R001",
                name="Popup de Confirmacao",
                description="Popup perguntando 'Deseja continuar?', 'Confirmar operacao?'",
                priority=10,
                patterns=[
                    r"deseja\s+continuar",
                    r"confirmar?\s+(operacao|simulacao|cadastro)",
                    r"prosseguir\s+com",
                    r"tem\s+certeza",
                ],
                popup_types=["confirmation"],
                action=RuleAction.CLICK_YES,
            ),
            Rule(
                id="R002",
                name="Sessao Expirada",
                description="Sessao ou token expirou, precisa relogar",
                priority=9,
                patterns=[
                    r"sess[aã]o\s+expirad[ao]",
                    r"session\s+expired",
                    r"timeout",
                    r"token\s+(expirado|invalido)",
                    r"fa[cç]a\s+login\s+novamente",
                    r"acesso\s+expirou",
                    r"reconectar",
                ],
                popup_types=["session_expired"],
                action=RuleAction.RELOGIN,
                max_retries=2,
            ),
            Rule(
                id="R003",
                name="Dados Incompletos",
                description="Faltam dados obrigatorios para continuar",
                priority=8,
                patterns=[
                    r"campo\s+obrigat[oó]rio",
                    r"dados\s+incompletos",
                    r"preencha\s+(todos?\s+)?os?\s+campos?",
                    r"informa[cç][aã]o\s+faltando",
                    r"falta(m)?\s+dados?",
                ],
                popup_types=["warning", "error"],
                action=RuleAction.CONSULT_AUX,
            ),
            Rule(
                id="R004",
                name="CPF Nao Encontrado",
                description="CPF do cliente nao foi localizado no sistema",
                priority=8,
                patterns=[
                    r"cpf\s+n[aã]o\s+(encontrado|localizado|cadastrado)",
                    r"cliente\s+n[aã]o\s+localizado",
                    r"registro\s+n[aã]o\s+encontrado",
                ],
                popup_types=["error", "warning"],
                action=RuleAction.CONSULT_AUX,
            ),
            Rule(
                id="R005",
                name="Sem Margem/Valor",
                description="Cliente nao tem valor disponivel",
                priority=7,
                patterns=[
                    r"sem\s+margem",
                    r"valor\s+indispon[ií]vel",
                    r"sem\s+oferta",
                    r"n[aã]o\s+(possui|tem)\s+(margem|valor|limite)",
                    r"limite\s+(zerado|indispon[ií]vel)",
                    r"opera[cç][aã]o\s+n[aã]o\s+dispon[ií]vel",
                ],
                popup_types=["info", "warning"],
                action=RuleAction.MARK_NO_OFFER,
            ),
            Rule(
                id="R006",
                name="Dados Divergentes",
                description="Dados do cliente divergem entre sistemas",
                priority=9,
                patterns=[
                    r"diverg[eê]ncia",
                    r"dados\s+inconsistentes",
                    r"n[aã]o\s+confere",
                    r"dados?\s+diferente",
                    r"inconsist[eê]ncia\s+(cadastral|de\s+dados)",
                ],
                popup_types=["error", "warning"],
                action=RuleAction.SEND_TO_REVIEW,
                metadata={"reason": "divergencia_dados"},
            ),
            Rule(
                id="R007",
                name="Erro de Sistema",
                description="Erro interno ou inesperado do sistema",
                priority=10,
                patterns=[
                    r"erro\s+interno",
                    r"erro\s+inesperado",
                    r"falha\s+(no\s+)?sistema",
                    r"internal\s+server\s+error",
                    r"500|503|504",
                    r"tente\s+(novamente\s+)?mais\s+tarde",
                ],
                popup_types=["error"],
                action=RuleAction.STOP_AND_LOG,
                max_retries=1,
            ),
            Rule(
                id="R008",
                name="Bloqueio de Seguranca",
                description="Sistema bloqueou por seguranca - NAO tentar burlar",
                priority=10,
                patterns=[
                    r"bloqueio\s+de\s+seguran[cç]a",
                    r"conta\s+bloqueada",
                    r"acesso\s+negado",
                    r"opera[cç][aã]o\s+bloqueada",
                    r"usu[aá]rio\s+bloqueado",
                ],
                popup_types=["error"],
                action=RuleAction.STOP_AND_LOG,
                metadata={"critical": True, "reason": "bloqueio_seguranca"},
            ),
            Rule(
                id="R009",
                name="Aviso Informativo",
                description="Popup meramente informativo, pode dispensar",
                priority=3,
                patterns=[
                    r"opera[cç][aã]o\s+realizada\s+com\s+sucesso",
                    r"cadastro\s+atualizado",
                    r"dados\s+salvos",
                ],
                popup_types=["info"],
                action=RuleAction.DISMISS_POPUP,
            ),
        ]

    def _load_bmg_rules(self):
        """Carrega regras ESPECIFICAS do portal BMG"""
        bmg_rules = [
            # ---- POPUPS BMG ----
            Rule(
                id="R010",
                name="Script de Atendimento BMG",
                description=(
                    "Popup grande com script de atendimento que aparece ao abrir cliente. "
                    "Contém texto 'Sr.(a) precisa...' ou 'script de atendimento'. "
                    "Tem botao 'Fechar' no rodape."
                ),
                priority=9,
                patterns=[
                    r"script\s+de\s+atendimento",
                    r"sr\.?\(a\)\s+precisa",
                    r"informar\s+ao?\s+cliente",
                    r"obrigat[oó]rio\s+ler\s+o\s+script",
                    r"leia\s+o\s+script",
                    r"procedimento\s+de\s+atendimento",
                    r"aten[cç][aã]o.*script",
                ],
                popup_types=["script", "info", "warning"],
                action=RuleAction.CLICK_FECHAR,
                metadata={"close_button": "Fechar", "bmg_popup": True},
            ),
            Rule(
                id="R011",
                name="Cliente Vulneravel BMG",
                description=(
                    "Popup de alerta sobre cliente vulneravel. "
                    "Aparece com icone de atencao e texto sobre cliente sensivel. "
                    "Tem botao 'Fechar'."
                ),
                priority=9,
                patterns=[
                    r"cliente\s+vulner[aá]vel",
                    r"vulner[aá]vel",
                    r"aten[cç][aã]o.*cliente\s+(sens[ií]vel|vulner)",
                    r"cuidado\s+(especial|redobrado)",
                    r"cliente\s+idoso",
                    r"necessidades\s+especiais",
                    r"pessoa\s+vulner",
                ],
                popup_types=["vulnerable", "warning"],
                action=RuleAction.CLICK_FECHAR,
                metadata={"close_button": "Fechar", "bmg_popup": True},
            ),
            Rule(
                id="R012",
                name="Finalizar Atendimento BMG",
                description=(
                    "Dialog de confirmacao que aparece ao clicar DESISTIR. "
                    "Pergunta se quer finalizar o atendimento. "
                    "Tem botoes 'Confirmar' e 'Fechar/Cancelar'."
                ),
                priority=10,
                patterns=[
                    r"finalizar\s+atendimento",
                    r"deseja\s+(desistir|finalizar)",
                    r"confirmar?\s+desist[eê]ncia",
                    r"encerrar\s+atendimento",
                    r"desistir\s+do\s+atendimento",
                    r"voc[eê]\s+deseja\s+desistir",
                ],
                popup_types=["confirmation"],
                action=RuleAction.CLICK_CONFIRMAR,
                metadata={"confirm_button": "Confirmar", "bmg_popup": True},
            ),
            Rule(
                id="R013",
                name="Oferta Disponivel BMG",
                description=(
                    "Popup informativo sobre ofertas disponiveis para o cliente. "
                    "Pode aparecer ao abrir os dados do cliente."
                ),
                priority=7,
                patterns=[
                    r"oferta\s+dispon[ií]vel",
                    r"produto\s+dispon[ií]vel",
                    r"nova\s+oferta",
                    r"oferta\s+especial",
                    r"oferta\s+pr[eé]-aprovada",
                ],
                popup_types=["info", "offer"],
                action=RuleAction.CLICK_FECHAR,
                metadata={"close_button": "Fechar", "bmg_popup": True},
            ),
            Rule(
                id="R014",
                name="Produto Indisponivel BMG",
                description=(
                    "Aviso de que um produto especifico nao esta disponivel. "
                    "Pode ser popup ou mensagem na tela."
                ),
                priority=6,
                patterns=[
                    r"produto\s+indispon[ií]vel",
                    r"n[aã]o\s+h[aá]\s+produto",
                    r"nenhum\s+produto\s+dispon",
                    r"produto\s+n[aã]o\s+compat",
                    r"sem\s+produto",
                ],
                popup_types=["info", "warning"],
                action=RuleAction.DISMISS_POPUP,
                metadata={"bmg_popup": True},
            ),
            Rule(
                id="R015",
                name="Validacao Biometrica BMG",
                description=(
                    "Tela de validacao biometrica pos-login. "
                    "Agente deve clicar em PULAR."
                ),
                priority=10,
                patterns=[
                    r"valida[cç][aã]o\s+biom[eé]trica",
                    r"biometria",
                    r"indicador\s+direito",
                    r"digital",
                    r"leitura\s+biom",
                ],
                popup_types=[],
                action=RuleAction.CLICK_PULAR,
                metadata={"button": "Pular", "bmg_screen": True},
            ),
            Rule(
                id="R016",
                name="Erro de Simulacao BMG",
                description=(
                    "Erro durante processamento da simulacao. "
                    "Pode ser timeout ou erro do servidor."
                ),
                priority=8,
                patterns=[
                    r"erro\s+(na|de)\s+simula",
                    r"simula[cç][aã]o\s+falhou",
                    r"n[aã]o\s+foi\s+poss[ií]vel\s+simular",
                    r"erro\s+ao\s+processar",
                    r"timeout\s+na\s+simula",
                ],
                popup_types=["error"],
                action=RuleAction.RETRY,
                max_retries=2,
                metadata={"bmg_popup": True},
            ),
            Rule(
                id="R017",
                name="Limite de Atendimento BMG",
                description=(
                    "Limite de atendimentos atingido. "
                    "Agente deve parar e reportar."
                ),
                priority=10,
                patterns=[
                    r"limite\s+de\s+atendimento",
                    r"m[aá]ximo\s+de\s+atendimento",
                    r"n[aã]o\s+pode\s+mais\s+atender",
                    r"cota\s+esgotada",
                    r"limite\s+di[aá]rio",
                ],
                popup_types=["warning", "error"],
                action=RuleAction.STOP_AND_LOG,
                metadata={"critical": True, "bmg_popup": True, "reason": "limite_atendimento"},
            ),
            Rule(
                id="R018",
                name="Popup Generico Fechar BMG",
                description=(
                    "Qualquer popup com botao 'Fechar' que nao se encaixa "
                    "nas regras anteriores. Acao segura: fechar."
                ),
                priority=2,
                patterns=[
                    r"fechar",
                    r"aten[cç][aã]o",
                    r"aviso",
                    r"informa[cç][aã]o",
                ],
                popup_types=["info", "warning"],
                action=RuleAction.CLICK_FECHAR,
                metadata={"bmg_popup": True, "generic_close": True},
            ),
            Rule(
                id="R019",
                name="Contrato/Proposta em Andamento",
                description=(
                    "Alerta que ja existe contrato ou proposta em andamento "
                    "para este cliente."
                ),
                priority=8,
                patterns=[
                    r"contrato\s+em\s+andamento",
                    r"proposta\s+em\s+andamento",
                    r"opera[cç][aã]o\s+em\s+andamento",
                    r"j[aá]\s+existe\s+(contrato|proposta)",
                    r"cliente\s+j[aá]\s+possui\s+(contrato|proposta)",
                ],
                popup_types=["warning", "info"],
                action=RuleAction.CLICK_FECHAR,
                metadata={"bmg_popup": True, "skip_client": True},
            ),
            Rule(
                id="R020",
                name="IN100/Dados Beneficio",
                description=(
                    "Popup sobre consulta IN100 ou dados de beneficio INSS."
                ),
                priority=7,
                patterns=[
                    r"in100",
                    r"consulta\s+in\s*100",
                    r"dados?\s+do?\s+benef[ií]cio",
                    r"benef[ií]cio\s+inss",
                    r"consulta\s+benef[ií]cio",
                ],
                popup_types=["info", "warning"],
                action=RuleAction.CLICK_FECHAR,
                metadata={"bmg_popup": True},
            ),
            Rule(
                id="R021",
                name="Selecao de Beneficios INSS (v6.5e)",
                description=(
                    "Popup 'Beneficios' que aparece quando o cliente tem multiplos "
                    "beneficios INSS ativos. Mostra cards lado a lado com: Matricula, "
                    "Entidade (INSS), Tipo de Beneficio, Renda Bruta, Base de Calculo, "
                    "e botao 'Selecionar' em cada card. "
                    "ACAO: Clicar 'Selecionar' no beneficio com MAIOR 'Renda Bruta'. "
                    "Se Renda Bruta igual, clicar no primeiro. "
                    "APRENDIZADO: Este popup pode aparecer ANTES de carregar dados "
                    "do cliente, APOS clicar Simular, ou durante espera da simulacao. "
                    "NUNCA ignorar — bloqueia toda a tela ate selecionar."
                ),
                priority=10,
                patterns=[
                    r"benef[ií]cios?\s*$",
                    r"selecionar\s*$",
                    r"renda\s+bruta",
                    r"base\s+de\s+c[aá]lculo",
                    r"matr[ií]cula.*selecionar",
                    r"entidade.*inss.*selecionar",
                    r"empr[eé]stimos?\s+consignados?",
                    r"sit\.?\s*funcional",
                    r"tipo\s+de\s+benef[ií]cio",
                ],
                popup_types=["beneficios", "info"],
                action=RuleAction.CLICK_CONFIRMAR,
                metadata={
                    "close_button": "Selecionar",
                    "bmg_popup": True,
                    "strategy": "select_highest_renda_bruta",
                    "auto_handle": True,
                    "never_ignore": True,
                    "learned_v6.5e": True,
                },
            ),

            # R022: Campos Vermelhos — Banco Destino (v6.6)
            Rule(
                id="R022",
                name="Campos Vermelhos - Banco Destino 318 (v6.6)",
                description=(
                    "Na tela de Identificacao do Cliente (simulacao), campos obrigatorios "
                    "nao preenchidos ficam com borda VERMELHA. "
                    "REGRA: Se 'Banco Destino' esta vermelho → preencher com 318 (BMG), "
                    "clicar fora, e continuar para Simular. "
                    "Se QUALQUER OUTRO campo esta vermelho → DESISTIR do cliente e ir "
                    "para o proximo. Campos vermelhos indicam dados obrigatorios faltando "
                    "que nao podem ser preenchidos automaticamente. "
                    "BANCO DESTINO EH SEMPRE 318. NUNCA usar outro valor."
                ),
                priority=9,
                patterns=[
                    r"banco.?destino",
                    r"campo.?obrigat[oó]rio",
                    r"campo.?vermelho",
                    r"identifica[cç][aã]o\s+do\s+cliente",
                    r"required",
                ],
                popup_types=["validation", "form_error"],
                action=RuleAction.FILL_FIELD,
                metadata={
                    "bmg_screen": True,
                    "auto_handle": True,
                    "never_ignore": True,
                    "banco_destino_value": "318",
                    "strategy": "fill_banco_destino_or_skip",
                    "learned_v6.6": True,
                },
            ),

            # R023: Protocolo em Atendimento — clicar CONTINUAR e depois DESISTIR (v6.6)
            Rule(
                id="R023",
                name="Protocolo em Atendimento (v6.6)",
                description=(
                    "Popup 'Protocolo em atendimento' aparece na tela de prospeccao "
                    "(dnabmg.help.com.br/#/proposta/prospeccao). "
                    "Texto: 'Voce ja possui o protocolo XXXXXXXXXX do tipo Venda em atendimento.' "
                    "Botao vermelho 'Continuar'. "
                    "ACAO: Clicar 'Continuar' para fechar o popup, e em seguida executar "
                    "DESISTIR do protocolo aberto para liberar e prosseguir com novo cliente. "
                    "O agente NUNCA deve ficar parado nessa tela. Sempre buscar saida."
                ),
                priority=10,
                patterns=[
                    r"protocolo\s+em\s+atendimento",
                    r"j[aá]\s+possui\s+o\s+protocolo",
                    r"protocolo\s+\d+\s+do\s+tipo",
                    r"do\s+tipo\s+venda\s+em\s+atendimento",
                    r"voc[eê]\s+j[aá]\s+possui",
                ],
                popup_types=["info", "warning", "protocol"],
                action=RuleAction.CONTINUE,
                metadata={
                    "bmg_popup": True,
                    "auto_handle": True,
                    "never_ignore": True,
                    "button_text": "Continuar",
                    "post_action": "desistir_then_continue",
                    "strategy": "click_continuar_then_desistir",
                    "learned_v6.6": True,
                },
            ),

            # R024: Atencao Cliente Vulneravel com Banco Destino (v6.6)
            Rule(
                id="R024",
                name="Atencao Cliente Vulneravel + Banco Destino (v6.6)",
                description=(
                    "Popup 'Atencao' com texto 'Este e um cliente vulneravel. "
                    "Ofereca um atendimento diferenciado.' Botao 'Fechar'. "
                    "APARECE na tela de simulacao/identificacao do cliente com dados "
                    "ja carregados e Banco Destino em VERMELHO visivel ao fundo. "
                    "ACAO: 1) Fechar popup clicando 'Fechar' ou clicando fora. "
                    "2) Identificar e preencher Banco Destino com 318. "
                    "3) Se nao conseguir preencher, DESISTIR do cliente. "
                    "NUNCA ficar parado — sempre buscar saida."
                ),
                priority=10,
                patterns=[
                    r"cliente\s+vulner[aá]vel.*atendimento\s+diferenciado",
                    r"atendimento\s+diferenciado",
                    r"este\s+[eé]\s+um\s+cliente\s+vulner",
                    r"ofere[cç]a\s+um\s+atendimento",
                ],
                popup_types=["vulnerable", "warning", "attention"],
                action=RuleAction.CLICK_FECHAR,
                metadata={
                    "bmg_popup": True,
                    "auto_handle": True,
                    "never_ignore": True,
                    "close_button": "Fechar",
                    "post_action": "check_banco_destino_318",
                    "strategy": "fechar_then_fill_banco_destino",
                    "learned_v6.6": True,
                },
            ),

            # R025: UF do Beneficio em vermelho — selecionar SAO PAULO (v6.7)
            Rule(
                id="R025",
                name="UF do Beneficio Vazio/Vermelho — SAO PAULO (v6.7)",
                description=(
                    "Campo 'UF do Beneficio' eh um SELECT dropdown que aparece em vermelho "
                    "com opcao '-- Selecione --' (vazio). Este campo fica na tela de "
                    "Identificacao do Cliente, entre 'Data Beneficio/Admissao' e 'Regra de Pagamento'. "
                    "ACAO: 1) Tentar selecionar 'SAO PAULO' no dropdown. "
                    "2) Se nao encontrar SAO PAULO, DESISTIR do cliente e seguir. "
                    "REGRA DO SERGIO: 'ele tenta achar SAO PAULO caso nao consiga desiste e segue a vida.' "
                    "NUNCA ficar parado em campo SELECT vazio."
                ),
                priority=9,
                patterns=[
                    r"uf\s+do\s+benef[ií]cio",
                    r"uf\s*benef",
                    r"selecione.*uf",
                    r"uf.*selecione",
                    r"campo.*uf.*vermelho",
                    r"campo.*uf.*obrigat",
                ],
                popup_types=["validation", "field_error", "red_field"],
                action=RuleAction.FILL_FIELD,
                metadata={
                    "bmg_field": True,
                    "auto_handle": True,
                    "field_type": "select",
                    "field_name": "UF do Beneficio",
                    "fill_value": "SAO PAULO",
                    "fallback_action": "desistir",
                    "strategy": "try_sao_paulo_or_desistir",
                    "learned_v6.7": True,
                },
            ),
        ]

        # Adicionar regras BMG ao motor
        self.rules.extend(bmg_rules)
        
        # Reordenar por prioridade
        self.rules.sort(key=lambda r: r.priority, reverse=True)
        
        logger.info(
            f"Motor de regras carregado: {len(self.rules)} regras "
            f"({len(bmg_rules)} BMG-especificas)"
        )

    def evaluate(
        self,
        text: str,
        popup_type: str = "",
        ai_confidence: float = 1.0,
    ) -> RuleEvaluation:
        """
        Avalia o texto/popup contra todas as regras e retorna a melhor acao.
        
        Args:
            text: Texto do popup ou conteudo da tela
            popup_type: Tipo do popup identificado pela IA
            ai_confidence: Confianca da IA na interpretacao
            
        Returns:
            RuleEvaluation com a acao decidida
        """
        text_lower = text.lower().strip()
        matched_rules: list[tuple[Rule, float]] = []

        for rule in self.rules:
            if not rule.is_active:
                continue

            score = 0.0

            # Match por padrao de texto (regex)
            pattern_matches = 0
            for pattern in rule.patterns:
                if re.search(pattern, text_lower, re.IGNORECASE):
                    pattern_matches += 1
            
            if pattern_matches > 0:
                # Mais patterns matched = mais confianca
                score += min(pattern_matches * 0.5, 1.5)

            # Match por tipo de popup
            if popup_type and popup_type in rule.popup_types:
                score += 0.5

            if score > 0:
                # Ajustar score pela prioridade da regra
                final_score = score * (rule.priority / 10.0)
                matched_rules.append((rule, final_score))

        # Ordenar por score (maior primeiro)
        matched_rules.sort(key=lambda x: x[1], reverse=True)

        if matched_rules:
            best_rule, best_score = matched_rules[0]
            best_rule.times_triggered += 1

            evaluation = RuleEvaluation(
                matched_rule=best_rule,
                action=best_rule.action,
                confidence=min(best_score * ai_confidence, 1.0),
                reason=f"Regra '{best_rule.name}' ativada (score: {best_score:.2f})",
                should_screenshot=(
                    best_rule.action in {RuleAction.STOP_AND_LOG, RuleAction.SEND_TO_REVIEW}
                ),
                needs_approval=(
                    best_rule.action in {RuleAction.SEND_TO_REVIEW, RuleAction.STOP_AND_LOG}
                    or ai_confidence < 0.7
                ),
            )
            
            logger.info(
                f"Regra matched: {best_rule.id} '{best_rule.name}' "
                f"→ {best_rule.action.name} (score: {best_score:.2f})"
            )
            
            # Log de regras alternativas (debug)
            if len(matched_rules) > 1:
                alt = matched_rules[1]
                logger.info(
                    f"  Alt: {alt[0].id} '{alt[0].name}' (score: {alt[1]:.2f})"
                )
                
        else:
            # NENHUMA REGRA RECONHECEU -> comportamento SEGURO
            evaluation = RuleEvaluation(
                matched_rule=None,
                action=RuleAction.TAKE_SCREENSHOT,
                confidence=0.0,
                reason="Popup/situacao NAO RECONHECIDA - capturando tela e enviando para revisao",
                should_screenshot=True,
                needs_approval=True,
            )
            logger.warning(
                f"NENHUMA REGRA MATCHED para texto: "
                f"'{text_lower[:100]}...' popup_type='{popup_type}'"
            )

        # Se confianca da IA muito baixa, sempre pedir revisao
        if ai_confidence < 0.5:
            evaluation.needs_approval = True
            evaluation.action = RuleAction.SEND_TO_REVIEW
            evaluation.reason += " [Confianca da IA muito baixa]"

        self.evaluation_history.append(evaluation)
        return evaluation

    def evaluate_vision_result(
        self, interpretation, text_override: str = ""
    ) -> RuleEvaluation:
        """
        Avalia resultado direto do VisionModule.
        Extrai texto e tipo do popup do ScreenInterpretation.
        
        Args:
            interpretation: ScreenInterpretation do VisionModule
            text_override: Texto adicional para avaliar
        """
        text = text_override or interpretation.popup_message or ""
        
        # Adicionar texto de notas e mensagens de erro
        if interpretation.error_message:
            text += " " + interpretation.error_message
        if hasattr(interpretation, 'extra_data') and interpretation.extra_data:
            notes = interpretation.extra_data.get("notes", "")
            if notes:
                text += " " + notes
        
        return self.evaluate(
            text=text,
            popup_type=interpretation.popup_type,
            ai_confidence=interpretation.confidence,
        )

    def add_rule(self, rule: Rule):
        """Adiciona nova regra ao motor"""
        self.rules.append(rule)
        self.rules.sort(key=lambda r: r.priority, reverse=True)
        logger.info(f"Nova regra adicionada: {rule.name} (prioridade: {rule.priority})")

    def disable_rule(self, rule_id: str):
        """Desativa uma regra"""
        for rule in self.rules:
            if rule.id == rule_id:
                rule.is_active = False
                logger.info(f"Regra desativada: {rule.name}")
                return

    def enable_rule(self, rule_id: str):
        """Reativa uma regra"""
        for rule in self.rules:
            if rule.id == rule_id:
                rule.is_active = True
                logger.info(f"Regra reativada: {rule.name}")
                return

    def get_rule_by_id(self, rule_id: str) -> Optional[Rule]:
        """Busca regra por ID"""
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        return None

    def get_bmg_rules(self) -> List[Rule]:
        """Retorna apenas regras BMG-especificas"""
        return [r for r in self.rules if r.metadata.get("bmg_popup") or r.metadata.get("bmg_screen")]

    def get_stats(self) -> Dict[str, Any]:
        """Retorna estatisticas do motor de regras"""
        return {
            "total_rules": len(self.rules),
            "active_rules": sum(1 for r in self.rules if r.is_active),
            "bmg_rules": len(self.get_bmg_rules()),
            "total_evaluations": len(self.evaluation_history),
            "rules_triggered": {
                r.name: r.times_triggered
                for r in self.rules
                if r.times_triggered > 0
            },
            "unmatched_count": sum(
                1 for e in self.evaluation_history
                if e.matched_rule is None
            ),
        }
