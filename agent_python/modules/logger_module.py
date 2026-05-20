"""
=============================================================================
  MODULO DE LOGS - Registro Completo de Atividades
=============================================================================
  Registra tudo que o agente faz:
  - Logs textuais com niveis (INFO, WARNING, ERROR, SUCCESS)
  - Screenshots automaticos em pontos criticos
  - Status de cada lead processado
  - Metricas de desempenho
  - Exportacao para arquivo/banco de dados
=============================================================================
"""

import json
import logging
import os
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field, asdict
from pathlib import Path
from enum import Enum

logger = logging.getLogger("agent.logger")


class LogLevel(Enum):
    DEBUG = "debug"
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class AgentLogEntry:
    """Uma entrada de log do agente"""
    timestamp: str
    level: str
    message: str
    lead_id: Optional[str] = None
    state: Optional[str] = None
    screenshot_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LeadReport:
    """Relatorio completo de um lead processado"""
    lead_id: str
    name: str
    cpf: str
    status: str  # "success", "no_offer", "error", "human_review"
    started_at: str
    finished_at: Optional[str] = None
    duration_seconds: float = 0
    available_value: Optional[float] = None
    error_message: Optional[str] = None
    states_visited: List[str] = field(default_factory=list)
    screenshots: List[str] = field(default_factory=list)
    logs: List[AgentLogEntry] = field(default_factory=list)
    rules_triggered: List[str] = field(default_factory=list)
    aux_system_consulted: bool = False
    retry_count: int = 0


class AgentLogger:
    """
    Sistema de logging completo do agente.
    
    REGISTRA:
    - Cada acao executada
    - Cada transicao de estado
    - Cada popup encontrado
    - Cada decisao do motor de regras
    - Screenshots de erros e pontos criticos
    - Metricas de tempo e desempenho
    """

    def __init__(self, log_dir: str = "agent_python/logs"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.screenshot_dir = Path("agent_python/screenshots")
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)

        self.current_session_logs: List[AgentLogEntry] = []
        self.lead_reports: List[LeadReport] = []
        self.current_lead_report: Optional[LeadReport] = None

        # Configurar logging do Python
        self._setup_file_logging()

        # Metricas da sessao
        self.session_stats = {
            "started_at": datetime.now().isoformat(),
            "total_processed": 0,
            "success_count": 0,
            "error_count": 0,
            "no_offer_count": 0,
            "human_review_count": 0,
            "total_value_found": 0.0,
            "avg_processing_time": 0.0,
        }

    def _setup_file_logging(self):
        """Configura logging para arquivo"""
        date_str = datetime.now().strftime("%Y%m%d")
        log_file = self.log_dir / f"agent_{date_str}.log"

        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)-15s | %(message)s"
        )
        file_handler.setFormatter(formatter)

        root_logger = logging.getLogger("agent")
        root_logger.addHandler(file_handler)
        root_logger.setLevel(logging.DEBUG)

    def log(
        self,
        level: LogLevel,
        message: str,
        lead_id: Optional[str] = None,
        state: Optional[str] = None,
        screenshot_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """Registra uma entrada de log"""
        entry = AgentLogEntry(
            timestamp=datetime.now().isoformat(),
            level=level.value,
            message=message,
            lead_id=lead_id,
            state=state,
            screenshot_path=screenshot_path,
            metadata=metadata or {},
        )

        self.current_session_logs.append(entry)

        # Log no Python logger tambem
        log_func = {
            LogLevel.DEBUG: logger.debug,
            LogLevel.INFO: logger.info,
            LogLevel.SUCCESS: logger.info,
            LogLevel.WARNING: logger.warning,
            LogLevel.ERROR: logger.error,
            LogLevel.CRITICAL: logger.critical,
        }
        prefix = f"[{lead_id or 'AGENT'}] " if lead_id else ""
        log_func[level](f"{prefix}{message}")

        # Adicionar ao relatorio do lead atual
        if self.current_lead_report and lead_id:
            self.current_lead_report.logs.append(entry)

    def start_lead(self, lead_id: str, name: str, cpf: str):
        """Inicia o tracking de um novo lead"""
        self.current_lead_report = LeadReport(
            lead_id=lead_id,
            name=name,
            cpf=cpf,
            status="processing",
            started_at=datetime.now().isoformat(),
        )
        self.log(LogLevel.INFO, f"Iniciando lead: {name} ({cpf})",
                 lead_id=lead_id, state="READING_LEAD")

    def finish_lead(
        self,
        status: str,
        value: Optional[float] = None,
        error: Optional[str] = None,
    ):
        """Finaliza o tracking do lead atual"""
        if not self.current_lead_report:
            return

        report = self.current_lead_report
        report.status = status
        report.finished_at = datetime.now().isoformat()
        report.available_value = value
        report.error_message = error

        # Calcular duracao
        start = datetime.fromisoformat(report.started_at)
        end = datetime.fromisoformat(report.finished_at)
        report.duration_seconds = (end - start).total_seconds()

        # Atualizar metricas
        self.session_stats["total_processed"] += 1
        if status == "success":
            self.session_stats["success_count"] += 1
            if value:
                self.session_stats["total_value_found"] += value
        elif status == "error":
            self.session_stats["error_count"] += 1
        elif status == "no_offer":
            self.session_stats["no_offer_count"] += 1
        elif status == "human_review":
            self.session_stats["human_review_count"] += 1

        self.lead_reports.append(report)

        # Salvar relatorio individual
        self._save_lead_report(report)

        self.log(
            LogLevel.SUCCESS if status == "success" else LogLevel.WARNING,
            f"Lead finalizado: {status}" +
            (f" - R$ {value:.2f}" if value else "") +
            (f" - Erro: {error}" if error else ""),
            lead_id=report.lead_id,
            state="FINALIZING_LEAD",
        )

        self.current_lead_report = None

    def record_state_transition(self, from_state: str, to_state: str, lead_id: str):
        """Registra transicao de estado"""
        if self.current_lead_report:
            self.current_lead_report.states_visited.append(to_state)

        self.log(
            LogLevel.DEBUG,
            f"Transicao: {from_state} -> {to_state}",
            lead_id=lead_id,
            state=to_state,
        )

    def record_rule_triggered(self, rule_name: str, action: str, lead_id: str):
        """Registra quando uma regra e ativada"""
        if self.current_lead_report:
            self.current_lead_report.rules_triggered.append(rule_name)

        self.log(
            LogLevel.INFO,
            f"Regra ativada: '{rule_name}' -> Acao: {action}",
            lead_id=lead_id,
        )

    def record_screenshot(self, screenshot_path: str, lead_id: str, reason: str):
        """Registra um screenshot capturado"""
        if self.current_lead_report:
            self.current_lead_report.screenshots.append(screenshot_path)

        self.log(
            LogLevel.INFO,
            f"Screenshot capturado: {reason}",
            lead_id=lead_id,
            screenshot_path=screenshot_path,
        )

    def _save_lead_report(self, report: LeadReport):
        """Salva relatorio do lead em arquivo JSON"""
        date_str = datetime.now().strftime("%Y%m%d")
        report_dir = self.log_dir / "reports" / date_str
        report_dir.mkdir(parents=True, exist_ok=True)

        filepath = report_dir / f"{report.lead_id}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(asdict(report), f, indent=2, ensure_ascii=False)

    def export_session_summary(self) -> Dict[str, Any]:
        """Exporta resumo da sessao"""
        total = self.session_stats["total_processed"]
        return {
            **self.session_stats,
            "success_rate": (
                self.session_stats["success_count"] / total * 100
                if total > 0
                else 0
            ),
            "avg_processing_time": (
                sum(r.duration_seconds for r in self.lead_reports) / total
                if total > 0
                else 0
            ),
            "total_leads_in_session": len(self.lead_reports),
            "total_log_entries": len(self.current_session_logs),
        }

    def save_session_summary(self):
        """Salva resumo da sessao em arquivo"""
        summary = self.export_session_summary()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = self.log_dir / f"session_{timestamp}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        logger.info(f"Resumo da sessao salvo: {filepath}")
