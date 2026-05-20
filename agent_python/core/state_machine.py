"""
=============================================================================
  LEAD ACTIVATOR - MAQUINA DE ESTADOS DO AGENTE
=============================================================================
  O coracao do agente. Opera por ESTADOS, nao por sequencia fixa.
  Cada estado observa o ambiente, decide e transiciona.
=============================================================================
"""

import asyncio
import logging
from enum import Enum, auto
from typing import Optional, Callable, Dict, Any
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger("agent.fsm")


class AgentState(Enum):
    """Todos os estados possiveis do agente"""
    IDLE = auto()
    READING_LEAD = auto()
    LOGGING_IN_MAIN = auto()
    FILLING_FORM = auto()
    CHECKING_POPUP = auto()
    INTERPRETING_SCREEN = auto()
    CONSULTING_AUX_SYSTEM = auto()
    FETCHING_CLIENT_DATA = auto()
    RETURNING_TO_MAIN = auto()
    RUNNING_SIMULATION = auto()
    READING_RESULT = auto()
    COPYING_VALUE = auto()
    REGISTERING_VALUE = auto()
    SAVING_LOG = auto()
    TAKING_SCREENSHOT = auto()
    MARKING_NO_OFFER = auto()
    SENDING_TO_REVIEW = auto()
    HANDLING_ERROR = auto()
    FINALIZING_LEAD = auto()
    PAUSED = auto()
    STOPPED = auto()


class AgentMode(Enum):
    STOPPED = "stopped"
    SUPERVISED = "supervised"
    AUTONOMOUS = "autonomous"


@dataclass
class StateContext:
    """Contexto compartilhado entre estados"""
    current_lead: Optional[Dict[str, Any]] = None
    page_content: str = ""
    popup_text: str = ""
    popup_detected: bool = False
    available_value: Optional[float] = None
    missing_fields: list = field(default_factory=list)
    error_message: str = ""
    screenshot_path: str = ""
    retry_count: int = 0
    max_retries: int = 3
    aux_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Transition:
    """Define uma transicao entre estados"""
    from_state: AgentState
    to_state: AgentState
    condition: Optional[Callable] = None
    action: Optional[Callable] = None
    description: str = ""


class AgentStateMachine:
    """
    Maquina de estados finita do agente.
    
    PRINCIPIO: O agente NUNCA executa acoes cegas.
    Cada estado:
      1. OBSERVA (captura tela, le conteudo)
      2. INTERPRETA (IA analisa o que ve)
      3. DECIDE (motor de regras escolhe acao)
      4. EXECUTA (Playwright faz a acao)
      5. VERIFICA (confirma resultado)
    """

    def __init__(self, mode: AgentMode = AgentMode.SUPERVISED):
        self.state = AgentState.IDLE
        self.mode = mode
        self.context = StateContext()
        self.transitions: list[Transition] = []
        self.state_handlers: Dict[AgentState, Callable] = {}
        self.history: list[tuple[AgentState, datetime]] = []
        self.is_running = False
        self._approval_event: Optional[asyncio.Event] = None
        
        self._register_default_transitions()
        self._register_state_handlers()

    def _register_default_transitions(self):
        """Registra todas as transicoes validas"""
        self.transitions = [
            # Fluxo principal (caminho feliz)
            Transition(AgentState.IDLE, AgentState.READING_LEAD,
                       description="Iniciar processamento do proximo lead"),
            Transition(AgentState.READING_LEAD, AgentState.LOGGING_IN_MAIN,
                       description="Lead lido, fazer login no sistema"),
            Transition(AgentState.LOGGING_IN_MAIN, AgentState.FILLING_FORM,
                       description="Login OK, preencher cadastro"),
            Transition(AgentState.FILLING_FORM, AgentState.CHECKING_POPUP,
                       description="Formulario preenchido, verificar popups"),
            Transition(AgentState.CHECKING_POPUP, AgentState.RUNNING_SIMULATION,
                       condition=lambda ctx: not ctx.popup_detected,
                       description="Sem popup, iniciar simulacao"),
            Transition(AgentState.RUNNING_SIMULATION, AgentState.READING_RESULT,
                       description="Simulacao completa, ler resultado"),
            Transition(AgentState.READING_RESULT, AgentState.COPYING_VALUE,
                       condition=lambda ctx: ctx.available_value is not None and ctx.available_value > 0,
                       description="Valor encontrado, copiar"),
            Transition(AgentState.COPYING_VALUE, AgentState.REGISTERING_VALUE,
                       description="Valor copiado, registrar no sistema"),
            Transition(AgentState.REGISTERING_VALUE, AgentState.SAVING_LOG,
                       description="Valor registrado, salvar log"),
            Transition(AgentState.SAVING_LOG, AgentState.FINALIZING_LEAD,
                       description="Log salvo, finalizar lead"),

            # Fluxo alternativo: popup detectado
            Transition(AgentState.CHECKING_POPUP, AgentState.INTERPRETING_SCREEN,
                       condition=lambda ctx: ctx.popup_detected,
                       description="Popup detectado, interpretar com IA"),

            # Fluxo alternativo: dados faltando
            Transition(AgentState.INTERPRETING_SCREEN, AgentState.CONSULTING_AUX_SYSTEM,
                       condition=lambda ctx: len(ctx.missing_fields) > 0,
                       description="Dados faltando, consultar sistema auxiliar"),
            Transition(AgentState.CONSULTING_AUX_SYSTEM, AgentState.FETCHING_CLIENT_DATA,
                       description="Acessando sistema auxiliar"),
            Transition(AgentState.FETCHING_CLIENT_DATA, AgentState.RETURNING_TO_MAIN,
                       description="Dados obtidos, voltar ao principal"),
            Transition(AgentState.RETURNING_TO_MAIN, AgentState.FILLING_FORM,
                       description="Voltou ao principal, completar cadastro"),

            # Fluxo alternativo: sem oferta
            Transition(AgentState.READING_RESULT, AgentState.MARKING_NO_OFFER,
                       condition=lambda ctx: ctx.available_value is None or ctx.available_value <= 0,
                       description="Sem valor disponivel"),
            Transition(AgentState.MARKING_NO_OFFER, AgentState.FINALIZING_LEAD,
                       description="Marcado sem oferta, finalizar"),

            # Fluxo de erro
            Transition(AgentState.INTERPRETING_SCREEN, AgentState.SENDING_TO_REVIEW,
                       condition=lambda ctx: "__UNKNOWN__" in ctx.popup_text,
                       description="Popup desconhecido, enviar para revisao"),
            Transition(AgentState.SENDING_TO_REVIEW, AgentState.FINALIZING_LEAD,
                       description="Enviado para revisao, finalizar"),

            # Finalizar e voltar ao inicio
            Transition(AgentState.FINALIZING_LEAD, AgentState.IDLE,
                       description="Lead finalizado, voltar ao inicio"),
        ]

    def _register_state_handlers(self):
        """
        Registra os handlers de cada estado.
        Em producao, cada handler usa Playwright + IA.
        """
        self.state_handlers = {
            AgentState.IDLE: self._handle_idle,
            AgentState.READING_LEAD: self._handle_reading_lead,
            AgentState.LOGGING_IN_MAIN: self._handle_logging_in,
            AgentState.FILLING_FORM: self._handle_filling_form,
            AgentState.CHECKING_POPUP: self._handle_checking_popup,
            AgentState.INTERPRETING_SCREEN: self._handle_interpreting,
            AgentState.CONSULTING_AUX_SYSTEM: self._handle_consulting_aux,
            AgentState.FETCHING_CLIENT_DATA: self._handle_fetching_data,
            AgentState.RETURNING_TO_MAIN: self._handle_returning,
            AgentState.RUNNING_SIMULATION: self._handle_simulation,
            AgentState.READING_RESULT: self._handle_reading_result,
            AgentState.COPYING_VALUE: self._handle_copying_value,
            AgentState.REGISTERING_VALUE: self._handle_registering,
            AgentState.SAVING_LOG: self._handle_saving_log,
            AgentState.MARKING_NO_OFFER: self._handle_no_offer,
            AgentState.SENDING_TO_REVIEW: self._handle_send_review,
            AgentState.FINALIZING_LEAD: self._handle_finalize,
        }

    # ---- Transicao de estado ----

    def transition_to(self, new_state: AgentState):
        """Transiciona para um novo estado com validacao"""
        valid = any(
            t.from_state == self.state and t.to_state == new_state
            for t in self.transitions
        )
        if not valid:
            logger.warning(
                f"Transicao invalida: {self.state.name} -> {new_state.name}"
            )
            return False

        old_state = self.state
        self.state = new_state
        self.history.append((new_state, datetime.now()))
        logger.info(f"Transicao: {old_state.name} -> {new_state.name}")
        return True

    def get_valid_transitions(self) -> list[Transition]:
        """Retorna transicoes validas a partir do estado atual"""
        valid = []
        for t in self.transitions:
            if t.from_state == self.state:
                if t.condition is None or t.condition(self.context):
                    valid.append(t)
        return valid

    # ---- Handlers de cada estado (esqueleto para implementacao) ----

    async def _handle_idle(self):
        """Estado ocioso - verifica se ha leads na fila"""
        logger.info("Agente ocioso, verificando fila de leads...")

    async def _handle_reading_lead(self):
        """Le os dados do proximo lead da fila"""
        logger.info(f"Lendo lead: {self.context.current_lead}")

    async def _handle_logging_in(self):
        """
        Faz login no sistema principal.
        USA: Playwright para navegar e preencher credenciais.
        """
        logger.info("Fazendo login no sistema principal...")
        # Em producao:
        # await self.browser.goto(MAIN_SYSTEM_URL)
        # await self.browser.fill("#username", credentials.user)
        # await self.browser.fill("#password", credentials.password)
        # await self.browser.click("#login-btn")

    async def _handle_filling_form(self):
        """
        Preenche o formulario de cadastro/simulacao.
        USA: Playwright para preencher campos.
        INTELIGENTE: Verifica quais campos ja estao preenchidos.
        """
        logger.info("Preenchendo formulario com dados do lead...")

    async def _handle_checking_popup(self):
        """
        Verifica se apareceu algum popup ou mensagem.
        USA: Playwright para detectar elementos modais.
        """
        logger.info("Verificando presenca de pop-ups...")
        # Em producao:
        # popup = await self.browser.query_selector(".modal, .popup, .alert")
        # if popup:
        #     self.context.popup_detected = True
        #     self.context.popup_text = await popup.text_content()

    async def _handle_interpreting(self):
        """
        CORACAO DA IA: Interpreta o que esta na tela.
        USA: Screenshot + GPT-4 Vision para entender popups.
        """
        logger.info("IA interpretando conteudo da tela...")
        # Em producao:
        # screenshot = await self.browser.screenshot()
        # interpretation = await self.vision_module.interpret(screenshot)
        # self.context = self.rule_engine.evaluate(interpretation)

    async def _handle_consulting_aux(self):
        """Navega ate o sistema auxiliar"""
        logger.info("Acessando sistema auxiliar para buscar dados...")

    async def _handle_fetching_data(self):
        """Busca dados do cliente no sistema auxiliar"""
        logger.info("Buscando dados do cliente no sistema auxiliar...")

    async def _handle_returning(self):
        """Volta ao sistema principal com os dados obtidos"""
        logger.info("Retornando ao sistema principal...")

    async def _handle_simulation(self):
        """Executa a simulacao de valores"""
        logger.info("Executando simulacao de valores...")

    async def _handle_reading_result(self):
        """
        Le o resultado da simulacao.
        USA: IA para extrair o valor numerico da tela.
        """
        logger.info("Lendo resultado da simulacao...")

    async def _handle_copying_value(self):
        """Copia o valor disponivel"""
        logger.info(f"Copiando valor: R$ {self.context.available_value}")

    async def _handle_registering(self):
        """Registra o valor no sistema operacional"""
        logger.info("Registrando valor no sistema...")

    async def _handle_saving_log(self):
        """Salva log e screenshot do resultado"""
        logger.info("Salvando log e screenshot...")

    async def _handle_no_offer(self):
        """Marca o lead como sem oferta"""
        logger.info("Lead sem oferta disponivel")

    async def _handle_send_review(self):
        """Envia para revisao humana"""
        logger.info("Enviando para revisao humana...")

    async def _handle_finalize(self):
        """Finaliza o processamento do lead"""
        logger.info("Lead finalizado")

    # ---- Loop principal ----

    async def run(self):
        """Loop principal do agente"""
        self.is_running = True
        logger.info(f"Agente iniciado em modo {self.mode.value}")

        while self.is_running:
            if self.state == AgentState.STOPPED:
                break

            if self.state == AgentState.PAUSED:
                await asyncio.sleep(1)
                continue

            # Executar handler do estado atual
            handler = self.state_handlers.get(self.state)
            if handler:
                try:
                    await handler()
                except Exception as e:
                    logger.error(f"Erro no estado {self.state.name}: {e}")
                    self.context.error_message = str(e)
                    self.transition_to(AgentState.HANDLING_ERROR)

            # Se modo supervisionado e acao critica, aguardar aprovacao
            if self.mode == AgentMode.SUPERVISED and self._is_critical_state():
                logger.info("AGUARDANDO APROVACAO DO OPERADOR...")
                self._approval_event = asyncio.Event()
                await self._approval_event.wait()

            # Selecionar proxima transicao
            valid_transitions = self.get_valid_transitions()
            if valid_transitions:
                self.transition_to(valid_transitions[0].to_state)
            else:
                logger.warning(f"Sem transicoes validas em {self.state.name}")
                await asyncio.sleep(1)

            await asyncio.sleep(0.5)  # Throttle

    def _is_critical_state(self) -> bool:
        return self.state in {
            AgentState.REGISTERING_VALUE,
            AgentState.COPYING_VALUE,
            AgentState.SENDING_TO_REVIEW,
        }

    def approve(self):
        if self._approval_event:
            self._approval_event.set()

    def stop(self):
        self.is_running = False
        self.state = AgentState.STOPPED

    def pause(self):
        self.state = AgentState.PAUSED

    def resume(self):
        self.state = AgentState.IDLE
