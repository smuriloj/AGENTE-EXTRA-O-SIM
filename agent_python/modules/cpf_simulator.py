"""
=============================================================================
  CPF SIMULATOR v1.0 - Motor de Simulacao por CPF
=============================================================================

  MODOS DE INPUT:
  1. CPFs MANUAIS: lista digitada pelo usuario (separados por virgula/linha)
  2. UPLOAD PLANILHA: coluna A = CPFs (xlsx, xls, csv)

  FLUXO:
  1. Recebe lista de CPFs
  2. Navega para tela de prospeccao
  3. Digita CPF no campo #id-txt-cpf (so numeros, mascara auto-formata)
  4. Aguarda ficha do cliente carregar
  5. Verifica Banco Destino: vazio → preenche 318; preenchido → mantem
  6. Clica em SIMULAR
  7. Coleta dados dos produtos
  8. Desiste da pre-simulacao
  9. Proximo CPF

  INTEGRACAO:
  - Usa Playwright (mesmo browser do A+C)
  - Compartilha AgentBrain e FlowExecutor
  - Export Excel/CSV dos resultados

=============================================================================
"""

import csv
import logging
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("agent.simulator")


# =============================================================================
# COLUNAS DE RESULTADO DA SIMULACAO
# =============================================================================
SIM_COLUMNS = [
    "num", "cpf", "nome", "status", "produtos", "valores",
    "banco_destino", "uf_beneficio", "renda_bruta",
    "erro_detalhe", "tempo_segundos", "simulado_em",
]


# =============================================================================
# PARSER DE CPFs
# =============================================================================
class CPFParser:
    """Faz parse de CPFs de diversas fontes."""

    @staticmethod
    def from_text(text: str) -> List[str]:
        """Extrai CPFs de texto livre (separados por virgula, linha, espaco, ponto-virgula)."""
        # Remover caracteres de formatacao e separar
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Separar por virgula, ponto-virgula, linha
        parts = re.split(r"[,;\n\t]+", text)
        cpfs = []
        for part in parts:
            cleaned = re.sub(r"[^0-9]", "", part.strip())
            if len(cleaned) == 11:
                cpfs.append(cleaned)
            elif len(cleaned) > 11:
                # Pode ter multiplos CPFs grudados
                for i in range(0, len(cleaned) - 10, 11):
                    candidate = cleaned[i:i+11]
                    if len(candidate) == 11:
                        cpfs.append(candidate)
        return cpfs

    @staticmethod
    def from_file(filepath: str) -> List[str]:
        """Extrai CPFs de arquivo (xlsx, xls, csv). Coluna A = CPF."""
        cpfs = []
        ext = Path(filepath).suffix.lower()

        if ext == ".csv":
            try:
                with open(filepath, "r", encoding="utf-8-sig") as f:
                    reader = csv.reader(f)
                    for row in reader:
                        if row:
                            cleaned = re.sub(r"[^0-9]", "", str(row[0]).strip())
                            if len(cleaned) == 11:
                                cpfs.append(cleaned)
            except Exception as e:
                logger.error(f"Erro ao ler CSV: {e}")

        elif ext in (".xlsx", ".xls"):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
                ws = wb.active
                for row in ws.iter_rows(min_col=1, max_col=1, values_only=True):
                    if row[0] is not None:
                        cleaned = re.sub(r"[^0-9]", "", str(row[0]).strip())
                        if len(cleaned) == 11:
                            cpfs.append(cleaned)
                wb.close()
            except ImportError:
                logger.error("openpyxl nao instalado! pip install openpyxl")
            except Exception as e:
                logger.error(f"Erro ao ler Excel: {e}")

        # Remover duplicados mantendo ordem
        seen = set()
        unique = []
        for cpf in cpfs:
            if cpf not in seen:
                seen.add(cpf)
                unique.append(cpf)

        return unique

    @staticmethod
    def format_cpf(cpf_numbers: str) -> str:
        """Formata CPF para exibicao: 123.456.789-01"""
        if len(cpf_numbers) == 11:
            return f"{cpf_numbers[:3]}.{cpf_numbers[3:6]}.{cpf_numbers[6:9]}-{cpf_numbers[9:]}"
        return cpf_numbers


# =============================================================================
# CPF SIMULATOR ENGINE
# =============================================================================
class CPFSimulatorEngine:
    """
    Motor de simulacao por CPF.
    
    Usa Playwright page para:
    1. Digitar CPF no campo #id-txt-cpf
    2. Carregar ficha do cliente
    3. Preencher banco destino 318 (se vazio)
    4. Simular
    5. Coletar resultados
    6. Desistir e proximo CPF
    """

    PROSPECCAO_URL = "https://dnabmg.help.com.br/#/proposta/prospeccao"
    CPF_FIELD_SELECTOR = "#id-txt-cpf"
    SEARCH_ICON_SELECTOR = "#id-txt-cpf + span, .input-group-addon, button[type='submit']"

    def __init__(self):
        # Callbacks
        self.log_callback: Optional[Callable] = None
        self.result_callback: Optional[Callable] = None
        self.status_callback: Optional[Callable] = None

        # Estado
        self._running = False
        self._paused = False
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()

        # Stats
        self.stats = {
            "total_cpfs": 0,
            "processados": 0,
            "sucesso": 0,
            "erros": 0,
            "pulados": 0,
            "inicio": None,
        }
        self.all_results: List[Dict] = []

        # Config
        self.delay_between: float = 3.0
        self.output_dir: str = ""

    def _log(self, msg: str, level: str = "INFO"):
        if level == "ERROR":
            logger.error(msg)
        elif level == "WARNING":
            logger.warning(msg)
        else:
            logger.info(msg)
        if self.log_callback:
            try:
                self.log_callback(msg, level)
            except Exception:
                pass

    def _update_status(self, status: str, detail: str = ""):
        if self.status_callback:
            try:
                self.status_callback(status, detail)
            except Exception:
                pass

    @property
    def is_paused(self):
        return self._paused

    def pause(self):
        self._paused = True
        self._pause_event.clear()
        self._update_status("PAUSADO")
        self._log("Simulacao PAUSADA", "WARNING")

    def resume(self):
        self._paused = False
        self._pause_event.set()
        self._update_status("SIMULANDO")
        self._log("Simulacao RETOMADA", "INFO")

    def stop(self):
        self._stop_event.set()
        self._pause_event.set()
        self._running = False
        self._update_status("PARADO")
        self._log("Simulacao PARADA pelo usuario", "WARNING")

    def get_stats_summary(self) -> str:
        s = self.stats
        elapsed = ""
        if s["inicio"]:
            delta = datetime.now() - s["inicio"]
            mins = int(delta.total_seconds() // 60)
            secs = int(delta.total_seconds() % 60)
            elapsed = f" | Tempo: {mins:02d}:{secs:02d}"
        return (
            f"CPFs: {s['processados']}/{s['total_cpfs']} | "
            f"OK: {s['sucesso']} | Erros: {s['erros']} | "
            f"Pulados: {s['pulados']}{elapsed}"
        )

    def export_results(self, filepath: str) -> bool:
        """Exporta resultados para XLSX ou CSV."""
        if not self.all_results:
            self._log("Nenhum resultado para exportar", "WARNING")
            return False

        try:
            ext = Path(filepath).suffix.lower()
            if ext == ".csv":
                return self._export_csv(filepath)
            else:
                return self._export_xlsx(filepath)
        except Exception as e:
            self._log(f"Erro ao exportar: {e}", "ERROR")
            return False

    def _export_csv(self, filepath: str) -> bool:
        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=SIM_COLUMNS)
            writer.writeheader()
            for r in self.all_results:
                writer.writerow({k: r.get(k, "") for k in SIM_COLUMNS})
        self._log(f"CSV exportado: {filepath} ({len(self.all_results)} resultados)")
        return True

    def _export_xlsx(self, filepath: str) -> bool:
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
        except ImportError:
            self._log("openpyxl nao instalado — exportando como CSV", "WARNING")
            return self._export_csv(filepath.replace(".xlsx", ".csv"))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Simulacao CPF"

        # Header
        header_fill = PatternFill(start_color="7B1FA2", end_color="7B1FA2", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=10)
        headers_display = ["#", "CPF", "Nome", "Status", "Produtos", "Valores",
                           "Banco Dest.", "UF", "Renda Bruta",
                           "Erro", "Tempo(s)", "Simulado Em"]

        for col, h in enumerate(headers_display, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")

        # Dados
        for i, r in enumerate(self.all_results, 2):
            for j, key in enumerate(SIM_COLUMNS, 1):
                ws.cell(row=i, column=j, value=r.get(key, ""))

        # Larguras
        widths = [6, 16, 30, 12, 40, 40, 10, 6, 14, 30, 8, 18]
        for idx, w in enumerate(widths, 1):
            ws.column_dimensions[chr(64 + idx)].width = w

        wb.save(filepath)
        self._log(f"XLSX exportado: {filepath} ({len(self.all_results)} resultados)")
        return True
