"""
=============================================================================
  LEAD ACTIVATOR AGENT - Orquestrador Principal (PRODUCAO)
=============================================================================
  Orquestrador que conecta todos os modulos:
  - BMGFlowExecutor (cerebro operacional)
  - VisionModule (GPT-4o Vision)
  - RuleEngine (20 regras BMG)
  - ExcelManager (BALDES.xlsx)
  - AntiDetection (evasao de bot)
  - AgentStateMachine (FSM 21 estados)
  - AgentLogger (logs detalhados)

  USO:
  ----------
  from agent_python.core.agent import LeadActivatorAgent, AgentConfig
  
  config = AgentConfig(
      openai_api_key="sk-...",
      baldes_path="BALDES.xlsx",
  )
  agent = LeadActivatorAgent(config)
  await agent.run()
=============================================================================
"""

import asyncio
import logging
import os
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

from .state_machine import AgentStateMachine, AgentState, AgentMode, StateContext
from ..modules.vision_module import VisionModule
from ..modules.excel_manager import ExcelManager
from ..modules.anti_detection import AntiDetection, HumanProfile
from ..modules.logger_module import AgentLogger, LogLevel
from ..rules.rule_engine import RuleEngine

logger = logging.getLogger("agent.orchestrator")


@dataclass
class AgentConfig:
    """Configuracao completa do agente"""
    # Modo de operacao
    mode: str = "supervised"          # "supervised" ou "autonomous"
    
    # Credenciais BMG
    login_url: str = (
        "https://portalfranqueado.help.com.br/cas/login"
        "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
    )
    username: str = ""
    password: str = ""
    
    # OpenAI
    openai_api_key: str = ""
    
    # Excel
    baldes_path: str = ""
    
    # Baldes
    balde_nivel_1: str = "Crédito na Conta"
    balde_nivel_2: str = "CNC Novo"
    
    # Limites
    max_clients: int = 100
    max_session_minutes: int = 85
    
    # Navegador
    headless: bool = False
    slow_mo: int = 50
    
    # Screenshots
    screenshot_dir: str = "agent_python/screenshots"
    
    # Anti-deteccao
    typing_speed_wpm: int = 45
    typing_variance: float = 0.3
    error_probability: float = 0.01


class LeadActivatorAgent:
    """
    Agente principal de ativacao de leads no portal BMG.
    
    ARQUITETURA:
    
    ┌─────────────────────────────────────────────────┐
    │           ORQUESTRADOR (este arquivo)            │
    │  Conecta e coordena todos os modulos             │
    └──────────────┬──────────────────────────────────┘
                   │
    ┌──────────────┼──────────────────────────────────┐
    │              │                                   │
    │  ┌───────────▼────────────┐                      │
    │  │ BMGFlowExecutor        │ ◄── Cerebro          │
    │  │ (fluxo completo BMG)   │     operacional      │
    │  └───────────┬────────────┘                      │
    │              │                                   │
    │  ┌───────────▼────────────┐                      │
    │  │ VisionModule (GPT-4o)  │ ◄── Interpreta       │
    │  │ + AntiDetection        │     tela + evasao    │
    │  └───────────┬────────────┘                      │
    │              │                                   │
    │  ┌───────────▼────────────┐                      │
    │  │ RuleEngine (20 regras) │ ◄── Decide acao      │
    │  │ + ExcelManager         │     + Excel          │
    │  └───────────┬────────────┘                      │
    │              │                                   │
    │  ┌───────────▼────────────┐                      │
    │  │ FSM + Logger           │ ◄── Estado + logs    │
    │  └────────────────────────┘                      │
    └──────────────────────────────────────────────────┘
    """

    def __init__(self, config: AgentConfig):
        self.config = config
        self.session_start = None
        self.is_running = False
        
        # Inicializar sub-modulos
        mode = (
            AgentMode.SUPERVISED
            if config.mode == "supervised"
            else AgentMode.AUTONOMOUS
        )
        self.fsm = AgentStateMachine(mode=mode)
        self.vision = VisionModule(api_key=config.openai_api_key)
        self.excel = ExcelManager(config.baldes_path)
        self.rule_engine = RuleEngine()
        self.agent_logger = AgentLogger()
        
        # Anti-deteccao
        profile = HumanProfile(
            typing_speed_wpm=config.typing_speed_wpm,
            typing_variance=config.typing_variance,
            error_probability=config.error_probability,
        )
        self.anti = AntiDetection(profile=profile)
        
        # Flow executor (sera criado quando browser estiver pronto)
        self.flow = None
        self.browser = None
        self.context = None
        self.page = None

    async def initialize(self):
        """Inicializa todos os modulos e o navegador"""
        logger.info("Inicializando agente...")
        self.session_start = datetime.now()
        
        # Criar backup do Excel
        if os.path.exists(self.config.baldes_path):
            backup = self.excel.create_backup()
            logger.info(f"Backup Excel: {backup}")

        # Inicializar Playwright
        from playwright.async_api import async_playwright
        
        self._playwright = await async_playwright().start()
        
        self.browser = await self._playwright.chromium.launch(
            headless=self.config.headless,
            slow_mo=self.config.slow_mo,
            args=self.anti.get_browser_args(),
        )
        
        context_opts = self.anti.get_context_options()
        context_opts["ignore_https_errors"] = True
        self.context = await self.browser.new_context(**context_opts)
        await self.context.add_init_script(self.anti.get_init_script())
        
        self.page = await self.context.new_page()
        
        # Criar config dict para BMGFlowExecutor
        flow_config = {
            "login_url": self.config.login_url,
            "username": self.config.username,
            "password": self.config.password,
            "max_session_minutes": self.config.max_session_minutes,
            "screenshot_dir": self.config.screenshot_dir,
        }
        
        # Criar executor de fluxo BMG
        from ..modules.bmg_flow_executor import BMGFlowExecutor
        
        self.flow = BMGFlowExecutor(
            page=self.page,
            vision_module=self.vision,
            excel_manager=self.excel,
            rule_engine=self.rule_engine,
            config=flow_config,
            anti_detection=self.anti,
        )
        
        self.is_running = True
        logger.info("Agente inicializado com sucesso!")
        
        # Stats
        rule_stats = self.rule_engine.get_stats()
        logger.info(
            f"  Regras: {rule_stats['total_rules']} "
            f"({rule_stats['bmg_rules']} BMG)"
        )
        logger.info(f"  Excel CPFs: {len(self.excel.get_existing_cpfs())}")
        logger.info(f"  Vision: {self.vision.model}")
        logger.info(f"  Modo: {self.config.mode}")

    async def run(self):
        """Executa o agente para a sessao completa"""
        if not self.flow:
            await self.initialize()
        
        try:
            # Transicionar FSM
            self.fsm.transition_to(AgentState.LOGGING_IN_MAIN)
            
            # Executar sessao via BMGFlowExecutor
            summary = await self.flow.execute_full_session(
                nivel_1=self.config.balde_nivel_1,
                nivel_2=self.config.balde_nivel_2,
                max_clients=self.config.max_clients,
            )
            
            # Log resumo
            self.fsm.transition_to(AgentState.SAVING_LOG)
            logger.info(f"Sessao concluida: {summary.get('total_processed', 0)} clientes")
            
            return summary
            
        except KeyboardInterrupt:
            logger.info("Agente interrompido pelo usuario")
        except Exception as e:
            logger.critical(f"Erro fatal: {e}", exc_info=True)
            self.fsm.transition_to(AgentState.HANDLING_ERROR)
        finally:
            self.fsm.transition_to(AgentState.IDLE)
            await self.shutdown()

    async def shutdown(self):
        """Finaliza o agente e libera recursos"""
        logger.info("Finalizando agente...")
        self.is_running = False
        
        try:
            if self.browser:
                await self.browser.close()
            if hasattr(self, '_playwright') and self._playwright:
                await self._playwright.stop()
        except Exception as e:
            logger.warning(f"Erro ao fechar browser: {e}")
        
        # Salvar estatisticas
        vision_stats = self.vision.get_stats()
        rule_stats = self.rule_engine.get_stats()
        
        logger.info("=== ESTATISTICAS FINAIS ===")
        logger.info(f"  Vision API calls: {vision_stats['api_calls']}")
        logger.info(f"  Vision tokens: {vision_stats['total_tokens']}")
        logger.info(f"  Vision custo: ${vision_stats['estimated_cost_usd']}")
        logger.info(f"  Regras ativadas: {rule_stats['rules_triggered']}")
        logger.info(f"  Nao reconhecidos: {rule_stats['unmatched_count']}")
        
        if self.session_start:
            from datetime import timedelta
            duration = datetime.now() - self.session_start
            logger.info(f"  Duracao total: {timedelta(seconds=int(duration.total_seconds()))}")
        
        logger.info("Agente finalizado.")

    def stop(self):
        """Para o agente"""
        self.is_running = False
        if self.fsm:
            self.fsm.stop()
        logger.warning("Agente parado pelo operador")

    def pause(self):
        """Pausa o agente"""
        if self.fsm:
            self.fsm.pause()
        logger.info("Agente pausado")

    def resume(self):
        """Retoma o agente"""
        if self.fsm:
            self.fsm.resume()
        logger.info("Agente retomado")

    def get_status(self) -> Dict[str, Any]:
        """Retorna status atual do agente para o dashboard"""
        status = {
            "is_running": self.is_running,
            "mode": self.config.mode,
            "state": self.fsm.current_state.name if self.fsm else "UNKNOWN",
            "session_start": self.session_start.isoformat() if self.session_start else None,
        }
        
        if self.flow:
            status.update({
                "is_logged_in": self.flow.is_logged_in,
                "clients_processed": self.flow.clients_processed,
                "clients_success": self.flow.clients_success,
                "clients_skipped": self.flow.clients_skipped,
                "clients_error": self.flow.clients_error,
                "vision_calls": self.flow.vision_calls,
            })
        
        if self.vision:
            status["vision_stats"] = self.vision.get_stats()
        
        if self.rule_engine:
            status["rule_stats"] = self.rule_engine.get_stats()
        
        return status
