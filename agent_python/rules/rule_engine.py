"""
=============================================================================
  MOTOR DE REGRAS - Decisao Inteligente do Agente
=============================================================================
  Avalia condicoes e decide acoes com base em:
  - Padroes de texto (regex)
  - Tipo de popup
  - Estado atual do agente
  - Historico de acoes
  - Nivel de confianca da IA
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
    DISMISS_POPUP = auto()     # Fechar/dispensar popup
    CLICK_YES = auto()         # Clicar em "Sim" / "OK" / "Confirmar"
    CLICK_NO = auto()          # Clicar em "Nao" / "Cancelar"
    RETRY = auto()             # Tentar novamente (ex: login expirado)
    CONSULT_AUX = auto()       # Ir ao sistema auxiliar buscar dados
    FILL_FIELD = auto()        # Preencher campo que esta faltando
    MARK_NO_OFFER = auto()     # Marcar como sem oferta
    SEND_TO_REVIEW = auto()    # Enviar para revisao humana
    TAKE_SCREENSHOT = auto()   # Capturar tela (popup desconhecido)
    STOP_AND_LOG = auto()      # Parar e registrar erro
    RELOGIN = auto()           # Refazer login (sessao expirada)
    SKIP = auto()              # Pular esta etapa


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
    Motor de regras do agente.
    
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

    def _load_default_rules(self):
        """Carrega as regras padrao do agente"""
        self.rules = [
            # ---- POPUPS CONHECIDOS ----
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
            for pattern in rule.patterns:
                if re.search(pattern, text_lower, re.IGNORECASE):
                    score += 1.0
                    break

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

        # Se confianca da IA muito baixa, sempre pedir revisao
        if ai_confidence < 0.5:
            evaluation.needs_approval = True
            evaluation.action = RuleAction.SEND_TO_REVIEW
            evaluation.reason += " [Confianca da IA muito baixa]"

        self.evaluation_history.append(evaluation)
        logger.info(f"Regra avaliada: {evaluation.reason} -> {evaluation.action.name}")
        return evaluation

    def add_rule(self, rule: Rule):
        """Adiciona nova regra ao motor"""
        self.rules.append(rule)
        self.rules.sort(key=lambda r: r.priority, reverse=True)
        logger.info(f"Nova regra adicionada: {rule.name}")

    def disable_rule(self, rule_id: str):
        """Desativa uma regra"""
        for rule in self.rules:
            if rule.id == rule_id:
                rule.is_active = False
                logger.info(f"Regra desativada: {rule.name}")
                return

    def get_stats(self) -> Dict[str, Any]:
        """Retorna estatisticas do motor de regras"""
        return {
            "total_rules": len(self.rules),
            "active_rules": sum(1 for r in self.rules if r.is_active),
            "total_evaluations": len(self.evaluation_history),
            "rules_triggered": {
                r.name: r.times_triggered
                for r in self.rules
                if r.times_triggered > 0
            },
        }
