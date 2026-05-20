"""
=============================================================================
  LEAD ACTIVATOR AGENT - Orquestrador Principal
=============================================================================
  Este e o arquivo principal que conecta todos os modulos:
  - Maquina de Estados (FSM)
  - Modulo de Visao (IA)
  - Motor de Regras
  - Executor de Navegador (Playwright)
  - Sistema de Logs

  COMO USAR:
  ----------
  from agent_python.core.agent import LeadActivatorAgent, AgentConfig
  
  config = AgentConfig(
      mode="supervised",
      main_system_url="https://seu-sistema.com",
      aux_system_url="https://sistema-auxiliar.com",
      openai_api_key="sk-...",
  )
  agent = LeadActivatorAgent(config)
  await agent.run()
=============================================================================
"""

import asyncio
import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

from .state_machine import AgentStateMachine, AgentState, AgentMode, StateContext
from ..modules.vision_module import VisionModule, ScreenInterpretation
from ..modules.browser_executor import BrowserExecutor, BrowserConfig
from ..modules.logger_module import AgentLogger, LogLevel
from ..rules.rule_engine import RuleEngine, RuleAction

logger = logging.getLogger("agent.main")


@dataclass
class AgentConfig:
    """Configuracao completa do agente"""
    mode: str = "supervised"          # "supervised" ou "autonomous"
    main_system_url: str = ""
    aux_system_url: str = ""
    openai_api_key: str = ""
    headless: bool = False            # False = ver navegador
    slow_mo: int = 100                # Delay entre acoes (ms)
    max_retries: int = 3
    screenshot_on_every_state: bool = False  # True = debug pesado
    lead_file: str = "leads.csv"
    credentials: Dict[str, str] = field(default_factory=dict)


class LeadActivatorAgent:
    """
    Agente principal de ativacao de leads.
    
    ARQUITETURA:
    
    ┌─────────────────────────────────────────────┐
    │              ORQUESTRADOR (este arquivo)     │
    │  Conecta todos os modulos e gerencia o loop  │
    └──────────────┬──────────────────────────────┘
                   │
    ┌──────────────┼──────────────────────────────┐
    │              │                               │
    │  ┌───────────▼───────────┐                   │
    │  │  MAQUINA DE ESTADOS   │◄── Decide o fluxo │
    │  │  (state_machine.py)   │                   │
    │  └───────────┬───────────┘                   │
    │              │                               │
    │  ┌───────────▼───────────┐                   │
    │  │  EXECUTOR NAVEGADOR   │◄── Faz as acoes   │
    │  │  (browser_executor.py)│                   │
    │  └───────────┬───────────┘                   │
    │              │                               │
    │  ┌───────────▼───────────┐                   │
    │  │  MODULO DE VISAO (IA) │◄── Interpreta     │
    │  │  (vision_module.py)   │    a tela         │
    │  └───────────┬───────────┘                   │
    │              │                               │
    │  ┌───────────▼───────────┐                   │
    │  │  MOTOR DE REGRAS      │◄── Decide a acao  │
    │  │  (rule_engine.py)     │                   │
    │  └───────────┬───────────┘                   │
    │              │                               │
    │  ┌───────────▼───────────┐                   │
    │  │  LOGGER / SCREENSHOTS │◄── Registra tudo  │
    │  │  (logger_module.py)   │                   │
    │  └───────────────────────┘                   │
    └──────────────────────────────────────────────┘
    """

    def __init__(self, config: AgentConfig):
        self.config = config

        # Inicializar modulos
        mode = (
            AgentMode.SUPERVISED
            if config.mode == "supervised"
            else AgentMode.AUTONOMOUS
        )
        self.fsm = AgentStateMachine(mode=mode)
        self.vision = VisionModule(api_key=config.openai_api_key)
        self.browser = BrowserExecutor(
            BrowserConfig(
                headless=config.headless,
                slow_mo=config.slow_mo,
                main_system_url=config.main_system_url,
                aux_system_url=config.aux_system_url,
            )
        )
        self.rule_engine = RuleEngine()
        self.logger = AgentLogger()

        # Fila de leads
        self.lead_queue: List[Dict[str, Any]] = []

    async def initialize(self):
        """Inicializa todos os modulos"""
        self.logger.log(LogLevel.INFO, "Inicializando agente...")
        await self.browser.initialize()
        self.logger.log(LogLevel.SUCCESS, "Agente inicializado com sucesso")

    async def load_leads(self, leads: List[Dict[str, Any]]):
        """Carrega leads na fila"""
        self.lead_queue = leads
        self.logger.log(
            LogLevel.INFO,
            f"{len(leads)} leads carregados na fila",
        )

    async def process_lead(self, lead: Dict[str, Any]):
        """
        Processa um unico lead usando a maquina de estados.
        
        FLUXO COMPLETO:
        1. Ler dados do lead
        2. Login no sistema principal
        3. Preencher cadastro
        4. Verificar popups (loop de verificacao)
        5. Executar simulacao
        6. Ler resultado
        7. Copiar valor (se houver)
        8. Registrar no sistema
        9. Salvar log e screenshot
        10. Finalizar
        """
        lead_id = lead.get("id", "UNKNOWN")
        self.logger.start_lead(lead_id, lead.get("name", ""), lead.get("cpf", ""))
        self.fsm.context = StateContext(current_lead=lead)

        try:
            # ESTADO 1: Ler lead
            self.fsm.transition_to(AgentState.READING_LEAD)
            self.logger.record_state_transition("IDLE", "READING_LEAD", lead_id)

            # ESTADO 2: Login
            self.fsm.transition_to(AgentState.LOGGING_IN_MAIN)
            await self.browser.navigate(self.config.main_system_url)
            await self._perform_login()
            self.logger.record_state_transition(
                "READING_LEAD", "LOGGING_IN_MAIN", lead_id
            )

            # ESTADO 3: Preencher formulario
            self.fsm.transition_to(AgentState.FILLING_FORM)
            await self._fill_form(lead)
            self.logger.record_state_transition(
                "LOGGING_IN_MAIN", "FILLING_FORM", lead_id
            )

            # ESTADO 4: Verificar popups (LOOP INTELIGENTE)
            self.fsm.transition_to(AgentState.CHECKING_POPUP)
            popup_result = await self._check_and_handle_popups(lead_id)

            if popup_result == "needs_aux_data":
                # DESVIO: Consultar sistema auxiliar
                self.fsm.transition_to(AgentState.CONSULTING_AUX_SYSTEM)
                aux_data = await self._consult_auxiliary_system(lead)
                self.fsm.context.aux_data = aux_data

                # Voltar ao sistema principal
                self.fsm.transition_to(AgentState.RETURNING_TO_MAIN)
                await self.browser.navigate(self.config.main_system_url)

                # Completar formulario com dados obtidos
                self.fsm.transition_to(AgentState.FILLING_FORM)
                await self._fill_form(lead, aux_data)

            elif popup_result == "stop":
                self.logger.finish_lead("error", error="Popup critico detectado")
                return

            elif popup_result == "human_review":
                self.logger.finish_lead("human_review", error="Requer revisao humana")
                return

            # ESTADO 5: Simulacao
            self.fsm.transition_to(AgentState.RUNNING_SIMULATION)
            await self._run_simulation()

            # ESTADO 6: Ler resultado
            self.fsm.transition_to(AgentState.READING_RESULT)
            value = await self._read_simulation_result()

            if value and value > 0:
                # ESTADO 7: Copiar valor
                self.fsm.transition_to(AgentState.COPYING_VALUE)
                self.fsm.context.available_value = value

                # Se modo supervisionado, pedir aprovacao
                if self.fsm.mode == AgentMode.SUPERVISED:
                    self.logger.log(
                        LogLevel.WARNING,
                        f"AGUARDANDO APROVACAO: Copiar R$ {value:.2f}",
                        lead_id=lead_id,
                    )
                    # Em producao: await self.wait_for_human_approval()

                # ESTADO 8: Registrar
                self.fsm.transition_to(AgentState.REGISTERING_VALUE)
                await self._register_value(value)

                # ESTADO 9: Salvar log
                self.fsm.transition_to(AgentState.SAVING_LOG)
                screenshot = await self.browser.take_screenshot()
                if screenshot:
                    path = await self.vision.save_screenshot(
                        screenshot, lead_id, "result"
                    )
                    self.logger.record_screenshot(path, lead_id, "Resultado final")

                # Finalizar com sucesso
                self.logger.finish_lead("success", value=value)

            else:
                # Sem oferta
                self.fsm.transition_to(AgentState.MARKING_NO_OFFER)
                self.logger.finish_lead("no_offer")

        except Exception as e:
            self.fsm.transition_to(AgentState.HANDLING_ERROR)
            self.logger.log(
                LogLevel.ERROR,
                f"Erro ao processar lead: {str(e)}",
                lead_id=lead_id,
            )

            # Capturar screenshot do erro
            try:
                screenshot = await self.browser.take_screenshot()
                if screenshot:
                    path = await self.vision.save_screenshot(
                        screenshot, lead_id, "error"
                    )
                    self.logger.record_screenshot(path, lead_id, f"Erro: {str(e)}")
            except Exception:
                pass

            self.logger.finish_lead("error", error=str(e))

        finally:
            self.fsm.transition_to(AgentState.FINALIZING_LEAD)
            self.fsm.transition_to(AgentState.IDLE)

    async def _perform_login(self):
        """Realiza login no sistema"""
        creds = self.config.credentials
        await self.browser.fill_field("#username", creds.get("user", ""))
        await self.browser.fill_field("#password", creds.get("pass", ""))
        await self.browser.click_button("#login-btn")
        await self.browser.wait_for_navigation()

    async def _fill_form(
        self, lead: Dict[str, Any], extra_data: Optional[Dict] = None
    ):
        """Preenche formulario com dados do lead"""
        data = {**lead, **(extra_data or {})}
        for field_name, value in data.items():
            if field_name in ("id", "status"):
                continue
            selector = f"#field-{field_name}"
            await self.browser.fill_field(selector, str(value))

    async def _check_and_handle_popups(self, lead_id: str) -> str:
        """
        LOOP INTELIGENTE de verificacao de popups.
        Continua verificando ate nao ter mais popups.
        """
        max_popup_checks = 5
        for _ in range(max_popup_checks):
            popup = await self.browser.detect_popup()
            if not popup:
                return "ok"

            # Interpretar popup com IA
            self.fsm.transition_to(AgentState.INTERPRETING_SCREEN)
            screenshot = await self.browser.take_screenshot()
            interpretation = await self.vision.interpret_screenshot(screenshot)

            # Avaliar com motor de regras
            evaluation = self.rule_engine.evaluate(
                text=popup.get("text", ""),
                popup_type=interpretation.popup_type,
                ai_confidence=interpretation.confidence,
            )

            self.logger.record_rule_triggered(
                evaluation.matched_rule.name if evaluation.matched_rule else "NENHUMA",
                evaluation.action.name,
                lead_id,
            )

            # Executar acao decidida
            match evaluation.action:
                case RuleAction.CLICK_YES | RuleAction.DISMISS_POPUP:
                    await self.browser.dismiss_popup("Sim")
                    continue

                case RuleAction.CLICK_NO:
                    await self.browser.dismiss_popup("Nao")
                    continue

                case RuleAction.RELOGIN:
                    await self._perform_login()
                    return "ok"

                case RuleAction.CONSULT_AUX:
                    return "needs_aux_data"

                case RuleAction.MARK_NO_OFFER:
                    return "no_offer"

                case RuleAction.SEND_TO_REVIEW | RuleAction.TAKE_SCREENSHOT:
                    path = await self.vision.save_screenshot(
                        screenshot, lead_id, "unknown_popup"
                    )
                    self.logger.record_screenshot(
                        path, lead_id, "Popup desconhecido"
                    )
                    return "human_review"

                case RuleAction.STOP_AND_LOG:
                    path = await self.vision.save_screenshot(
                        screenshot, lead_id, "critical_error"
                    )
                    self.logger.record_screenshot(
                        path, lead_id, "Erro critico"
                    )
                    return "stop"

                case _:
                    continue

        return "ok"

    async def _consult_auxiliary_system(
        self, lead: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Consulta sistema auxiliar para buscar dados do cliente"""
        self.logger.log(
            LogLevel.INFO,
            "Consultando sistema auxiliar...",
            lead_id=lead.get("id"),
        )
        await self.browser.navigate(self.config.aux_system_url)
        await self.browser.fill_field("#cpf-search", lead.get("cpf", ""))
        await self.browser.click_button("#search-btn")
        await self.browser.wait_for_navigation()

        # Extrair dados da tabela
        data = await self.browser.extract_table_data("#client-data-table")
        return {"aux_data": data}

    async def _run_simulation(self):
        """Executa simulacao de valores"""
        await self.browser.click_button("#simulate-btn")
        await self.browser.wait_for_navigation()

    async def _read_simulation_result(self) -> Optional[float]:
        """Le resultado da simulacao usando IA"""
        screenshot = await self.browser.take_screenshot()
        if screenshot:
            return await self.vision.extract_value_from_screen(screenshot)
        return None

    async def _register_value(self, value: float):
        """Registra valor no sistema operacional"""
        await self.browser.fill_field("#value-field", str(value))
        await self.browser.click_button("#register-btn")

    # ---- Loop principal ----

    async def run(self):
        """Executa o agente para todos os leads na fila"""
        await self.initialize()
        self.logger.log(
            LogLevel.INFO,
            f"Agente iniciado em modo {self.config.mode} "
            f"com {len(self.lead_queue)} leads",
        )

        for lead in self.lead_queue:
            if not self.fsm.is_running:
                break
            await self.process_lead(lead)
            await asyncio.sleep(1)  # Pausa entre leads

        # Salvar resumo da sessao
        self.logger.save_session_summary()
        await self.browser.close()
        self.logger.log(LogLevel.SUCCESS, "Sessao finalizada")

    def stop(self):
        """Para o agente"""
        self.fsm.stop()
        self.logger.log(LogLevel.WARNING, "Agente parado pelo operador")

    def pause(self):
        """Pausa o agente"""
        self.fsm.pause()

    def resume(self):
        """Retoma o agente"""
        self.fsm.resume()
