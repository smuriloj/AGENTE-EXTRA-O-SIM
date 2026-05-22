"""
=============================================================================
  GERENCIADOR DE EXCEL - BALDES.xlsx
=============================================================================
  Leitura e escrita da planilha BALDES.xlsx
  
  ESTRUTURA DA PLANILHA:
  ======================
  Sheet: "Planilha1"
  
  Col A: NOME
  Col B: CPF
  Col C: Crédito na Conta - Super Conta BMG - INSS
  Col D: Crédito na Conta - Novo
  Col E: Crédito na Conta - Refinanciamento
  Col F: Crédito na Conta - Refin Mesma PMT
  Col G: Cartão BMG - Cartão na Conta
  Col H: Crédito na Conta - Histórico Menor 12 Meses
  Col I: Crédito na Conta - Fideliza 12 Mais
  Col J: Antecipação em Conta - Antecipação de Benefício
  Col K: Crédito na Conta - Refin Super Conta BMG
  
  FORMATO DOS VALORES:
  ====================
  Ex: "3.819,02 em 15x de 716,67"
  Ex: "480,16 em 1x de 524,23"
  
  REGRAS:
  =======
  1. Se CPF ja existe na planilha, ATUALIZA a linha existente
  2. Se CPF nao existe, ADICIONA nova linha
  3. Nome vai na Col A, CPF na Col B
  4. Produto vai na coluna correspondente (C-K) baseado no mapeamento
  5. Salva apos cada escrita (pra nao perder dados se der erro)
=============================================================================
"""

import os
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger("agent.excel")

try:
    import openpyxl
    from openpyxl.utils import get_column_letter, column_index_from_string
except ImportError:
    logger.error("openpyxl nao instalado! Execute: pip install openpyxl")
    raise


@dataclass
class ClientData:
    """Dados de um cliente extraidos do portal"""
    nome: str
    cpf: str
    produtos: Dict[str, str]  # {nome_produto: "valor em Nx de parcela"}


@dataclass
class WriteResult:
    """Resultado de uma operacao de escrita"""
    success: bool
    row: int
    action: str  # "created" ou "updated"
    message: str
    columns_written: List[str]


class ExcelManager:
    """
    Gerencia leitura e escrita do BALDES.xlsx
    """

    # Mapeamento header → coluna (baseado na analise do arquivo real)
    COLUMN_MAP = {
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

    # Mapeamento de variantes de nome do produto → nome oficial no header
    PRODUCT_ALIASES = {
        # Credito na Conta - Super Conta BMG
        "Crédito na Conta": "Crédito na Conta - Super Conta BMG - INSS",
        "Credito na Conta": "Crédito na Conta - Super Conta BMG - INSS",
        "Super Conta BMG": "Crédito na Conta - Super Conta BMG - INSS",
        "Super Conta BMG - INSS": "Crédito na Conta - Super Conta BMG - INSS",
        "Superconta BMG": "Crédito na Conta - Super Conta BMG - INSS",
        "Crédito Na conta – Superconta BMG – INSS": "Crédito na Conta - Super Conta BMG - INSS",
        
        # CNC Novo
        "CNC Novo": "Crédito na Conta - Novo",
        "Credito na Conta - Novo": "Crédito na Conta - Novo",
        
        # Refinanciamento
        "CNC Refinanciamento": "Crédito na Conta - Refinanciamento",
        "Refinanciamento": "Crédito na Conta - Refinanciamento",
        
        # Refin Mesma PMT
        "Refin Mesma PMT": "Crédito na Conta - Refin Mesma PMT",
        
        # Cartao BMG
        "Cartão BMG": "Cartão BMG - Cartão na Conta",
        "Cartao BMG": "Cartão BMG - Cartão na Conta",
        "BMG Multi": "Cartão BMG - Cartão na Conta",
        
        # Historico Menor 12 Meses
        "Histórico Menor 12 Meses": "Crédito na Conta - Histórico Menor 12 Meses",
        
        # Fideliza 12 Mais
        "Fideliza 12 Mais": "Crédito na Conta - Fideliza 12 Mais",
        
        # Antecipacao
        "Antecipação em Conta": "Antecipação em Conta - Antecipação de Benefício",
        "Antecipação de Benefício": "Antecipação em Conta - Antecipação de Benefício",
        
        # Refin Super Conta BMG
        "Refin Super Conta BMG": "Crédito na Conta - Refin Super Conta BMG",
    }

    def __init__(self, file_path: str):
        """
        Args:
            file_path: Caminho absoluto para o BALDES.xlsx
        """
        self.file_path = file_path
        self.sheet_name = "Planilha1"
        self.wb = None
        self.ws = None
        self._load()

    def _load(self):
        """Carrega o arquivo Excel"""
        if not os.path.exists(self.file_path):
            logger.warning(f"Arquivo nao encontrado: {self.file_path}")
            logger.info("Criando novo arquivo BALDES.xlsx...")
            self._create_new_file()
        else:
            self.wb = openpyxl.load_workbook(self.file_path)
            if self.sheet_name in self.wb.sheetnames:
                self.ws = self.wb[self.sheet_name]
            else:
                self.ws = self.wb.active
            logger.info(
                f"Excel carregado: {self.file_path} "
                f"({self.ws.max_row} linhas, {self.ws.max_column} colunas)"
            )

    def _create_new_file(self):
        """Cria arquivo BALDES.xlsx novo com headers"""
        # Garantir que o diretorio pai existe
        parent_dir = os.path.dirname(self.file_path)
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
            logger.info(f"Diretorio criado: {parent_dir}")

        self.wb = openpyxl.Workbook()
        self.ws = self.wb.active
        self.ws.title = self.sheet_name

        # Escrever headers
        for header, col_letter in self.COLUMN_MAP.items():
            col_idx = column_index_from_string(col_letter)
            self.ws.cell(row=1, column=col_idx, value=header)

        self.wb.save(self.file_path)
        logger.info(f"Novo arquivo criado: {self.file_path}")

    def _normalize_cpf(self, cpf: str) -> str:
        """Remove formatacao do CPF para comparacao"""
        if not cpf:
            return ""
        return cpf.replace(".", "").replace("-", "").replace(" ", "").strip()

    def _find_cpf_row(self, cpf: str) -> Optional[int]:
        """
        Procura o CPF na coluna B e retorna o numero da linha.
        Retorna None se nao encontrar.
        """
        cpf_clean = self._normalize_cpf(cpf)
        col_b = column_index_from_string("B")

        for row in range(2, self.ws.max_row + 1):
            cell_value = self.ws.cell(row=row, column=col_b).value
            if cell_value:
                cell_clean = self._normalize_cpf(str(cell_value))
                if cell_clean == cpf_clean:
                    return row
        return None

    def _get_next_empty_row(self) -> int:
        """Retorna a proxima linha vazia (apos os dados)"""
        # Percorrer de baixo pra cima ate achar linha com dados
        col_b = column_index_from_string("B")
        for row in range(self.ws.max_row + 1, 1, -1):
            if self.ws.cell(row=row, column=col_b).value is not None:
                return row + 1
        return 2  # Se planilha vazia, comeca na linha 2

    def _resolve_product_column(self, product_name: str) -> Optional[str]:
        """
        Dado o nome de um produto, retorna a letra da coluna no Excel.
        Tenta match exato, depois alias, depois fuzzy.
        """
        # 1. Match exato no COLUMN_MAP
        if product_name in self.COLUMN_MAP:
            return self.COLUMN_MAP[product_name]

        # 2. Match nos aliases
        if product_name in self.PRODUCT_ALIASES:
            official_name = self.PRODUCT_ALIASES[product_name]
            return self.COLUMN_MAP.get(official_name)

        # 3. Match fuzzy (case-insensitive, parcial)
        name_lower = product_name.lower().strip()
        
        # Tentar nos aliases primeiro
        for alias, official in self.PRODUCT_ALIASES.items():
            if alias.lower() in name_lower or name_lower in alias.lower():
                return self.COLUMN_MAP.get(official)
        
        # Tentar direto no COLUMN_MAP
        for header, col in self.COLUMN_MAP.items():
            if header.lower() in name_lower or name_lower in header.lower():
                return col

        logger.warning(f"Produto nao mapeado para coluna: '{product_name}'")
        return None

    def write_client_data(self, client: ClientData) -> WriteResult:
        """
        Escreve dados de um cliente na planilha.
        
        Se CPF ja existe: atualiza a linha existente
        Se CPF nao existe: cria nova linha
        
        Args:
            client: ClientData com nome, cpf e produtos
            
        Returns:
            WriteResult com detalhes da operacao
        """
        columns_written = []
        
        try:
            # Verificar se CPF ja existe
            existing_row = self._find_cpf_row(client.cpf)
            
            if existing_row:
                row = existing_row
                action = "updated"
                logger.info(f"CPF {client.cpf} encontrado na linha {row} - atualizando")
            else:
                row = self._get_next_empty_row()
                action = "created"
                logger.info(f"CPF {client.cpf} novo - criando linha {row}")

            # Escrever NOME (coluna A)
            col_a = column_index_from_string("A")
            self.ws.cell(row=row, column=col_a, value=client.nome)
            columns_written.append("A (NOME)")

            # Escrever CPF (coluna B) - SEM formatacao
            col_b = column_index_from_string("B")
            cpf_clean = self._normalize_cpf(client.cpf)
            self.ws.cell(row=row, column=col_b, value=cpf_clean)
            columns_written.append("B (CPF)")

            # Escrever produtos nas colunas correspondentes
            for product_name, value_text in client.produtos.items():
                col_letter = self._resolve_product_column(product_name)
                if col_letter:
                    col_idx = column_index_from_string(col_letter)
                    self.ws.cell(row=row, column=col_idx, value=value_text)
                    columns_written.append(f"{col_letter} ({product_name})")
                    logger.info(
                        f"  Produto '{product_name}' → Col {col_letter}: '{value_text}'"
                    )
                else:
                    logger.warning(
                        f"  Produto '{product_name}' NAO MAPEADO - valor perdido: '{value_text}'"
                    )

            # SALVAR IMEDIATAMENTE (nao perder dados)
            self.wb.save(self.file_path)
            logger.info(f"Excel salvo: {self.file_path}")

            return WriteResult(
                success=True,
                row=row,
                action=action,
                message=f"Cliente {client.nome} ({client.cpf}) {action} na linha {row}",
                columns_written=columns_written,
            )

        except Exception as e:
            logger.error(f"Erro ao escrever no Excel: {e}")
            return WriteResult(
                success=False,
                row=0,
                action="error",
                message=f"Erro: {str(e)}",
                columns_written=[],
            )

    def get_existing_cpfs(self) -> List[str]:
        """Retorna lista de CPFs ja existentes na planilha"""
        cpfs = []
        col_b = column_index_from_string("B")
        for row in range(2, self.ws.max_row + 1):
            cell_value = self.ws.cell(row=row, column=col_b).value
            if cell_value:
                cpfs.append(self._normalize_cpf(str(cell_value)))
        return cpfs

    def get_row_count(self) -> int:
        """Retorna numero de linhas com dados (excluindo header)"""
        count = 0
        col_b = column_index_from_string("B")
        for row in range(2, self.ws.max_row + 1):
            if self.ws.cell(row=row, column=col_b).value is not None:
                count += 1
        return count

    def get_all_data(self) -> List[Dict[str, str]]:
        """Retorna todos os dados da planilha como lista de dicts"""
        data = []
        headers = {}
        
        # Ler headers
        for col in range(1, self.ws.max_column + 1):
            header = self.ws.cell(row=1, column=col).value
            if header:
                headers[col] = header
        
        # Ler dados
        for row in range(2, self.ws.max_row + 1):
            row_data = {}
            has_data = False
            for col, header in headers.items():
                value = self.ws.cell(row=row, column=col).value
                if value is not None:
                    row_data[header] = str(value)
                    has_data = True
            if has_data:
                row_data["_row"] = str(row)
                data.append(row_data)
        
        return data

    def create_backup(self) -> str:
        """Cria backup do arquivo antes de modificar"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = os.path.dirname(self.file_path)
        backup_name = f"BALDES_backup_{timestamp}.xlsx"
        backup_path = os.path.join(backup_dir, backup_name)
        
        import shutil
        shutil.copy2(self.file_path, backup_path)
        logger.info(f"Backup criado: {backup_path}")
        return backup_path
