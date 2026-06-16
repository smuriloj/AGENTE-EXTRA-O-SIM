"""
=============================================================================
  BMG DRAINER v1.0 - Engine HTTP para Drenagem de Leads
=============================================================================

  Automatiza a extracao de leads do sistema DNA BMG via HTTP puro:
  1. Login CAS → obtem JSESSIONID + CSRF-TOKEN
  2. Descoberta de campanhas/filas disponiveis
  3. Consumo de leads em loop (consume → extract → desistir)
  4. Exportacao CSV/XLSX (26 colunas)
  5. Auto-renovacao de sessao

  NAO usa Playwright — tudo via requests.Session()

=============================================================================
"""

import csv
import hashlib
import json
import logging
import os
import re
import threading
import time
import random
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlencode

try:
    import requests
except ImportError:
    requests = None

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
except ImportError:
    openpyxl = None

logger = logging.getLogger("agent.drainer")


# =============================================================================
# COLUNAS DE EXTRACAO (26 colunas conforme briefing)
# =============================================================================
LEAD_COLUMNS = [
    "protocolo", "cpf", "nome", "data_nascimento", "id_cliente",
    "telefones", "qtd_telefones", "entidade_cod", "entidade_nome",
    "matricula", "beneficio_tipo", "data_beneficio", "uf_beneficio",
    "renda_bruta", "renda_liquida", "renda_reajustada",
    "emp_consignado", "margem_cartao", "possui_rmc", "possui_rcc",
    "banco_origem_nome", "vulneravel", "cliente_crm",
    "vendedor_nome", "fila_origem", "capturado_em",
]


# =============================================================================
# BMGDrainerEngine — Motor HTTP principal
# =============================================================================
class BMGDrainerEngine:
    """
    Motor de drenagem de leads do DNA BMG via HTTP.
    
    Fluxo:
      login() → get_campanhas() → drain_loop(filas) → export()
    
    Comunicacao com GUI:
      - log_callback(msg, level): envia logs em tempo real
      - lead_callback(lead_dict): envia cada lead extraido
      - status_callback(status, detail): atualiza status na GUI
    """

    BASE_URL = "https://dnabmg.help.com.br"
    CAS_LOGIN_URL = "https://portalfranqueado.help.com.br/cas/login"
    CAS_SERVICE = "https://dnabmg.help.com.br/login/cas"

    # Endpoints da API
    EP_PROSP_INIT = "/api/prospeccao/init/false/false"
    EP_CONSUMIR_LEAD = "/api/prospeccao/consumir-lead"
    EP_IDENT_INIT = "/api/proposta/simulacao/identificacao/init"
    EP_DESISTIR = "/api/proposta/simulacao/identificacao/desistirPreSimulacao"

    def __init__(self):
        self.session: Optional[requests.Session] = None
        self.csrf_token: str = ""
        self.username: str = ""
        self.password: str = ""
        self._logged_in: bool = False
        self._login_time: Optional[datetime] = None

        # Callbacks
        self.log_callback: Optional[Callable] = None
        self.lead_callback: Optional[Callable] = None
        self.status_callback: Optional[Callable] = None

        # Estado da drenagem
        self._running = False
        self._paused = False
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # Nao pausado inicialmente

        # Estatisticas
        self.stats = {
            "total_leads": 0,
            "total_erros": 0,
            "filas_drenadas": 0,
            "sessoes_renovadas": 0,
            "inicio": None,
            "leads_por_fila": {},
        }

        # Dados coletados
        self.all_leads: List[Dict] = []

        # Config
        self.delay_min: float = 3.0
        self.delay_max: float = 8.0
        self.save_interval: int = 50
        self.output_dir: str = ""
        self.max_consecutive_errors: int = 5

    def _log(self, msg: str, level: str = "INFO"):
        """Envia log para callback e logger."""
        logger.info(msg) if level == "INFO" else (
            logger.warning(msg) if level == "WARNING" else
            logger.error(msg) if level == "ERROR" else logger.info(msg)
        )
        if self.log_callback:
            try:
                self.log_callback(msg, level)
            except Exception:
                pass

    def _update_status(self, status: str, detail: str = ""):
        """Atualiza status na GUI."""
        if self.status_callback:
            try:
                self.status_callback(status, detail)
            except Exception:
                pass

    # =========================================================================
    # LOGIN CAS via HTTP
    # =========================================================================
    def login(self, username: str, password: str) -> bool:
        """
        Login no DNA BMG via CAS (HTTP puro, sem navegador).
        
        Fluxo CAS:
        1. GET pagina de login → extrai lt, execution tokens
        2. POST com username, password (SHA-256), lt, execution
        3. Segue redirects → obtem JSESSIONID + CSRF-TOKEN
        
        Returns: True se logou com sucesso
        """
        if requests is None:
            self._log("ERRO: pacote 'requests' nao instalado!", "ERROR")
            return False

        self.username = username
        self.password = password
        self._update_status("LOGANDO", "Conectando ao BMG...")
        self._log(f"Iniciando login CAS para usuario: {username[:8]}***")

        try:
            # Criar sessao limpa
            self.session = requests.Session()
            self.session.headers.update({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            })

            # PASSO 1: GET pagina de login CAS
            cas_url = f"{self.CAS_LOGIN_URL}?service={requests.utils.quote(self.CAS_SERVICE)}"
            self._log(f"GET {cas_url[:60]}...")
            resp = self.session.get(cas_url, timeout=30, allow_redirects=True)

            if resp.status_code != 200:
                self._log(f"Erro ao carregar pagina de login: HTTP {resp.status_code}", "ERROR")
                return False

            # PASSO 2: Extrair tokens do HTML (lt, execution)
            html = resp.text
            lt_match = re.search(r'name="lt"\s+value="([^"]+)"', html)
            exec_match = re.search(r'name="execution"\s+value="([^"]+)"', html)
            
            lt_token = lt_match.group(1) if lt_match else ""
            execution_token = exec_match.group(1) if exec_match else ""

            if not lt_token:
                self._log("AVISO: Token 'lt' nao encontrado — tentando sem ele", "WARNING")
            if not execution_token:
                self._log("AVISO: Token 'execution' nao encontrado — tentando sem ele", "WARNING")

            # PASSO 3: Hash SHA-256 da senha
            password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
            self._log(f"Senha hasheada (SHA-256): {password_hash[:12]}...")

            # PASSO 4: POST login
            login_data = {
                "username": username,
                "password": password_hash,
                "lt": lt_token,
                "execution": execution_token,
                "_eventId": "submit",
                "geolocation": "",
            }

            self._log("POST login CAS...")
            resp_login = self.session.post(
                cas_url,
                data=login_data,
                timeout=30,
                allow_redirects=True,
            )

            # PASSO 5: Verificar resultado
            final_url = resp_login.url
            self._log(f"URL final apos login: {final_url[:60]}...")

            # Sucesso: redirecionou para dnabmg.help.com.br (fora do /cas/login)
            if "dnabmg.help.com.br" in final_url and "cas/login" not in final_url:
                self._extract_csrf_token()
                self._logged_in = True
                self._login_time = datetime.now()
                self._log(f"LOGIN OK! CSRF-TOKEN: {self.csrf_token[:16]}..." if self.csrf_token else "LOGIN OK! (sem CSRF detectado)")
                self._update_status("CONECTADO", f"Logado como {username[:8]}***")
                return True

            # Falha: ainda no CAS
            if "cas/login" in final_url:
                # Tentar extrair mensagem de erro
                error_match = re.search(r'id="msg"[^>]*>([^<]+)', resp_login.text)
                error_msg = error_match.group(1).strip() if error_match else "Credenciais invalidas ou reCAPTCHA bloqueou"
                self._log(f"Login falhou: {error_msg}", "ERROR")
                self._update_status("ERRO LOGIN", error_msg)
                return False

            # Caso ambiguo: outro redirect
            self._log(f"Redirect inesperado: {final_url}", "WARNING")
            # Tentar verificar se ha sessao valida
            self._extract_csrf_token()
            if self.csrf_token:
                self._logged_in = True
                self._login_time = datetime.now()
                self._log("Login provavelmente OK (CSRF encontrado)")
                self._update_status("CONECTADO", "Sessao ativa")
                return True

            self._update_status("ERRO LOGIN", "Redirect inesperado")
            return False

        except requests.exceptions.ConnectionError:
            self._log("Erro de conexao — verifique sua internet", "ERROR")
            self._update_status("ERRO", "Sem conexao")
            return False
        except requests.exceptions.Timeout:
            self._log("Timeout na conexao — servidor BMG pode estar lento", "ERROR")
            self._update_status("ERRO", "Timeout")
            return False
        except Exception as e:
            self._log(f"Erro inesperado no login: {e}", "ERROR")
            self._update_status("ERRO", str(e)[:50])
            return False

    def _extract_csrf_token(self):
        """Extrai CSRF-TOKEN dos cookies da sessao."""
        if not self.session:
            return
        csrf = self.session.cookies.get("CSRF-TOKEN", "")
        if csrf:
            self.csrf_token = csrf
            self._log(f"CSRF-TOKEN extraido: {csrf[:16]}...")
        else:
            # Tentar XSRF-TOKEN (variacao)
            xsrf = self.session.cookies.get("XSRF-TOKEN", "")
            if xsrf:
                self.csrf_token = xsrf
                self._log(f"XSRF-TOKEN extraido: {xsrf[:16]}...")
            else:
                self._log("Nenhum CSRF token encontrado nos cookies", "WARNING")

    def _api_headers(self) -> Dict[str, str]:
        """Headers padrao para chamadas API."""
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json;charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
        }
        if self.csrf_token:
            headers["X-CSRF-TOKEN"] = self.csrf_token
        return headers

    def _cache_buster(self) -> str:
        """Gera cacheBuster timestamp."""
        return str(int(time.time() * 1000))

    # =========================================================================
    # RENOVACAO DE SESSAO
    # =========================================================================
    def _check_session_health(self) -> bool:
        """Verifica se a sessao ainda e valida. Se expirada, tenta renovar."""
        if not self._logged_in or not self.session:
            return False

        # Renovar preventivamente a cada 70 minutos
        if self._login_time:
            elapsed = (datetime.now() - self._login_time).total_seconds()
            if elapsed > 4200:  # 70 min
                self._log("Sessao com >70min — renovando preventivamente...")
                return self._renew_session()

        # Fazer um GET leve para verificar sessao
        try:
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            resp = self.session.get(url, headers=self._api_headers(), timeout=15)
            if resp.status_code in (401, 403):
                self._log("Sessao expirada (401/403) — renovando...", "WARNING")
                return self._renew_session()
            return resp.status_code == 200
        except Exception:
            return self._renew_session()

    def _renew_session(self) -> bool:
        """Refaz login automaticamente."""
        self._log("Renovando sessao...", "WARNING")
        self._update_status("RENOVANDO", "Re-autenticando...")
        result = self.login(self.username, self.password)
        if result:
            self.stats["sessoes_renovadas"] += 1
            self._log(f"Sessao renovada com sucesso (#{self.stats['sessoes_renovadas']})")
        else:
            self._log("FALHA ao renovar sessao!", "ERROR")
        return result

    # =========================================================================
    # DESCOBERTA DE CAMPANHAS
    # =========================================================================
    def get_campanhas(self) -> List[Dict]:
        """
        Busca lista de campanhas/filas disponiveis.
        
        Retorna lista de botoes com estrutura:
        [{"id": 466, "label": "CNC - Cliente Digital Tomador", 
          "tipo": {"id": 8, "descricao": "Campanha"}, ...}, ...]
        """
        if not self._logged_in or not self.session:
            self._log("Nao logado — faca login primeiro", "ERROR")
            return []

        self._update_status("BUSCANDO", "Carregando campanhas...")
        self._log("Buscando campanhas disponiveis...")

        try:
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            resp = self.session.get(url, headers=self._api_headers(), timeout=30)

            if resp.status_code in (401, 403):
                self._log("Sessao expirada ao buscar campanhas — renovando...", "WARNING")
                if not self._renew_session():
                    return []
                resp = self.session.get(url, headers=self._api_headers(), timeout=30)

            if resp.status_code != 200:
                self._log(f"Erro HTTP {resp.status_code} ao buscar campanhas", "ERROR")
                return []

            data = resp.json()

            # Verificar se ha protocolo em aberto (bloqueia lista de botoes)
            if data.get("protocoloId") or data.get("protocolo"):
                pid = data.get("protocoloId") or data.get("protocolo")
                self._log(f"Protocolo em aberto detectado (ID: {pid}) — desistindo para liberar filas...")
                self._desistir_protocolo_aberto(data, pid)
                # Retry
                time.sleep(2)
                resp = self.session.get(url, headers=self._api_headers(), timeout=30)
                if resp.status_code == 200:
                    data = resp.json()

            # Extrair botoes recursivamente
            botoes = self._extrair_botoes(data)
            self._log(f"Encontradas {len(botoes)} campanhas/filas")

            for i, b in enumerate(botoes):
                tipo_desc = b.get("tipo", {}).get("descricao", "?") if isinstance(b.get("tipo"), dict) else "?"
                label = b.get("label", "?")
                self._log(f"  [{i+1:03d}] {tipo_desc} > {label}")

            self._update_status("CONECTADO", f"{len(botoes)} campanhas encontradas")
            return botoes

        except Exception as e:
            self._log(f"Erro ao buscar campanhas: {e}", "ERROR")
            return []

    def _extrair_botoes(self, obj: Any, caminho: str = "") -> List[Dict]:
        """Extrai botoes de fila recursivamente da estrutura aninhada."""
        botoes = []
        if not isinstance(obj, (dict, list)):
            return botoes

        if isinstance(obj, list):
            for i, item in enumerate(obj):
                botoes.extend(self._extrair_botoes(item, f"{caminho}[{i}]"))
        elif isinstance(obj, dict):
            # Detecta padrao de botao de fila
            if "id" in obj and "label" in obj and "tipo" in obj:
                botoes.append({**obj, "_caminho": caminho})
            for k, v in obj.items():
                botoes.extend(self._extrair_botoes(v, f"{caminho}.{k}"))
        return botoes

    def _desistir_protocolo_aberto(self, data: Dict, protocolo_id: int):
        """Desiste de um protocolo em aberto para liberar a fila."""
        try:
            # Montar body minimo para desistir
            cliente = data.get("cliente", {})
            beneficio = {}
            beneficios = cliente.get("beneficios", []) if isinstance(cliente, dict) else []
            if beneficios and isinstance(beneficios, list):
                for b in beneficios:
                    if isinstance(b, dict) and (b.get("rendaBruta") or 0) > 0:
                        beneficio = b
                        break
                if not beneficio and beneficios:
                    beneficio = beneficios[0] if isinstance(beneficios[0], dict) else {}

            body = {
                "protocolo": protocolo_id,
                "semOferta": False,
                "motivoAceiteRecusa": None,
                "nomeCliente": cliente.get("nome", "") if isinstance(cliente, dict) else "",
                "cliente": cliente,
                "beneficio": beneficio,
            }

            url = f"{self.BASE_URL}{self.EP_DESISTIR}?cacheBuster={self._cache_buster()}"
            resp = self.session.post(url, headers=self._api_headers(),
                                     json=body, timeout=30)
            if resp.status_code == 200:
                self._log(f"Protocolo {protocolo_id} liberado com sucesso")
            else:
                self._log(f"Falha ao liberar protocolo {protocolo_id}: HTTP {resp.status_code}", "WARNING")
        except Exception as e:
            self._log(f"Erro ao desistir protocolo aberto: {e}", "WARNING")

    # =========================================================================
    # CONSUMIR LEAD
    # =========================================================================
    def _consumir_lead(self, botao: Dict) -> Optional[Dict]:
        """
        Consome proximo lead de uma fila.
        
        POST /prospeccao/consumir-lead
        Body: { "botao": { ...objeto botao completo... } }
        
        Retorna: {"urlRouter": "...", "cpf": "...", "protocoloId": N} ou None
        """
        try:
            # Limpar campos internos do botao que nao devem ir
            botao_clean = {k: v for k, v in botao.items() if not k.startswith("_")}
            body = {"botao": botao_clean}

            url = f"{self.BASE_URL}{self.EP_CONSUMIR_LEAD}?cacheBuster={self._cache_buster()}"
            resp = self.session.post(url, headers=self._api_headers(),
                                     json=body, timeout=30)

            if resp.status_code in (401, 403):
                self._log("Sessao expirada ao consumir lead — renovando...", "WARNING")
                if self._renew_session():
                    resp = self.session.post(url, headers=self._api_headers(),
                                             json=body, timeout=30)
                else:
                    return None

            if resp.status_code != 200:
                self._log(f"Erro HTTP {resp.status_code} ao consumir lead", "ERROR")
                return None

            data = resp.json()

            # Verificar erro no retorno
            if "error" in data and data.get("error"):
                err = data["error"]
                err_msg = err.get("mensagem", str(err)) if isinstance(err, dict) else str(err)
                self._log(f"API retornou erro: {err_msg}", "WARNING")
                return None

            # Verificar se tem protocoloId
            if not data.get("protocoloId"):
                self._log("Sem protocoloId — possivel fim da fila", "WARNING")
                return None

            return data

        except requests.exceptions.Timeout:
            self._log("Timeout ao consumir lead", "WARNING")
            return None
        except Exception as e:
            self._log(f"Erro ao consumir lead: {e}", "ERROR")
            return None

    # =========================================================================
    # BUSCAR DADOS DO CLIENTE
    # =========================================================================
    def _buscar_dados_cliente(self, protocolo_id: int) -> Optional[Dict]:
        """
        Busca dados completos do cliente.
        
        GET /proposta/simulacao/identificacao/init?protocoloid=X
        """
        try:
            url = (f"{self.BASE_URL}{self.EP_IDENT_INIT}"
                   f"?protocoloid={protocolo_id}"
                   f"&cacheBuster={self._cache_buster()}")
            resp = self.session.get(url, headers=self._api_headers(), timeout=30)

            if resp.status_code in (401, 403):
                if self._renew_session():
                    resp = self.session.get(url, headers=self._api_headers(), timeout=30)
                else:
                    return None

            if resp.status_code != 200:
                self._log(f"Erro HTTP {resp.status_code} ao buscar dados do cliente", "ERROR")
                return None

            return resp.json()

        except Exception as e:
            self._log(f"Erro ao buscar dados: {e}", "ERROR")
            return None

    # =========================================================================
    # DESISTIR DO LEAD (libera a fila)
    # =========================================================================
    def _desistir_lead(self, protocolo_id: int, dados_completos: Dict) -> bool:
        """
        Desiste do lead para liberar a fila para o proximo.
        
        POST /proposta/simulacao/identificacao/desistirPreSimulacao
        """
        try:
            cliente = dados_completos.get("cliente", {})
            beneficios = cliente.get("beneficios", []) if isinstance(cliente, dict) else []
            
            # Selecionar beneficio com rendaBruta > 0
            beneficio = {}
            if isinstance(beneficios, list):
                for b in beneficios:
                    if isinstance(b, dict) and (b.get("rendaBruta") or 0) > 0:
                        beneficio = b
                        break
                if not beneficio and beneficios:
                    beneficio = beneficios[0] if isinstance(beneficios[0], dict) else {}

            body = {
                "protocolo": protocolo_id,
                "semOferta": False,
                "motivoAceiteRecusa": None,
                "nomeCliente": cliente.get("nome", "") if isinstance(cliente, dict) else "",
                "cliente": cliente,
                "beneficio": beneficio,
            }

            url = f"{self.BASE_URL}{self.EP_DESISTIR}?cacheBuster={self._cache_buster()}"
            resp = self.session.post(url, headers=self._api_headers(),
                                     json=body, timeout=30)

            if resp.status_code in (401, 403):
                if self._renew_session():
                    resp = self.session.post(url, headers=self._api_headers(),
                                             json=body, timeout=30)
                else:
                    return False

            return resp.status_code == 200

        except Exception as e:
            self._log(f"Erro ao desistir: {e}", "ERROR")
            return False

    # =========================================================================
    # EXTRAIR DADOS DO LEAD (26 colunas)
    # =========================================================================
    def _extrair_dados_lead(self, lead_resp: Dict, dados_cliente: Dict,
                            fila: Dict) -> Dict:
        """
        Extrai os 26 campos do lead para exportacao.
        """
        cliente = dados_cliente.get("cliente", {}) or {}
        beneficios = cliente.get("beneficios", []) or []
        
        # Pegar primeiro beneficio com rendaBruta > 0
        beneficio = {}
        if isinstance(beneficios, list):
            for b in beneficios:
                if isinstance(b, dict) and (b.get("rendaBruta") or 0) > 0:
                    beneficio = b
                    break
            if not beneficio and beneficios:
                beneficio = beneficios[0] if isinstance(beneficios[0], dict) else {}

        # Formatar telefones
        telefones_raw = cliente.get("telefones", []) or []
        telefones_fmt = []
        if isinstance(telefones_raw, list):
            for t in telefones_raw:
                if isinstance(t, dict):
                    ddd = t.get("ddd", "")
                    tel = t.get("telefone", "")
                    if ddd and tel:
                        telefones_fmt.append(f"({ddd}) {tel}")
                    elif tel:
                        telefones_fmt.append(str(tel))

        # Extrair dados do beneficio
        entidade = beneficio.get("entidade", {}) or {}
        sit_func = beneficio.get("situacaoFuncional", {}) or {}
        banco_orig = beneficio.get("bancoOrigem", {}) or {}

        # Data de nascimento
        data_nasc = cliente.get("dataNascimento", "") or ""
        if data_nasc and len(data_nasc) >= 10:
            data_nasc = data_nasc[:10]

        # Data de beneficio
        data_benef = beneficio.get("dataBeneficio", "") or ""
        if data_benef and len(data_benef) >= 10:
            data_benef = data_benef[:10]

        # Tipo da fila
        tipo_fila = ""
        if isinstance(fila.get("tipo"), dict):
            tipo_fila = fila["tipo"].get("descricao", "")
        
        lead = {
            "protocolo": lead_resp.get("protocoloId", ""),
            "cpf": cliente.get("cpfSemFormatacao", lead_resp.get("cpf", "")),
            "nome": cliente.get("nome", ""),
            "data_nascimento": data_nasc,
            "id_cliente": cliente.get("id", ""),
            "telefones": " | ".join(telefones_fmt) if telefones_fmt else "",
            "qtd_telefones": len(telefones_fmt),
            "entidade_cod": entidade.get("id", "") if isinstance(entidade, dict) else "",
            "entidade_nome": entidade.get("nome", "") if isinstance(entidade, dict) else "",
            "matricula": beneficio.get("matricula", ""),
            "beneficio_tipo": sit_func.get("descricao", "") if isinstance(sit_func, dict) else "",
            "data_beneficio": data_benef,
            "uf_beneficio": beneficio.get("ufBeneficio", ""),
            "renda_bruta": beneficio.get("rendaBruta", 0) or 0,
            "renda_liquida": beneficio.get("rendaLiquida", 0) or 0,
            "renda_reajustada": beneficio.get("rendaReajustada", 0) or 0,
            "emp_consignado": beneficio.get("emprestimoConsignado", 0) or 0,
            "margem_cartao": beneficio.get("margemCartao", 0) or 0,
            "possui_rmc": "SIM" if beneficio.get("possuiRmc") else "NAO",
            "possui_rcc": "SIM" if beneficio.get("possuiRCC") else "NAO",
            "banco_origem_nome": banco_orig.get("descricao", "") if isinstance(banco_orig, dict) else "",
            "vulneravel": "SIM" if cliente.get("vulneravel") else "NAO",
            "cliente_crm": "SIM" if cliente.get("isClienteCrm") else "NAO",
            "vendedor_nome": dados_cliente.get("vendedorNome", ""),
            "fila_origem": fila.get("label", ""),
            "capturado_em": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        return lead

    # =========================================================================
    # RE-INIT (manter contexto entre leads)
    # =========================================================================
    def _reinit_prospeccao(self):
        """Chama init para manter contexto entre leads."""
        try:
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            self.session.get(url, headers=self._api_headers(), timeout=15)
        except Exception:
            pass

    # =========================================================================
    # LOOP DE DRENAGEM PRINCIPAL
    # =========================================================================
    def drain_filas(self, filas_selecionadas: List[Dict]):
        """
        Loop principal de drenagem. Roda em thread separada.
        
        Para cada fila selecionada:
          loop: consumir → extrair → desistir → reinit → sleep
        """
        self._running = True
        self._stop_event.clear()
        self.stats["inicio"] = datetime.now()
        total_filas = len(filas_selecionadas)

        self._log(f"{'='*55}")
        self._log(f"  DRENAGEM INICIADA — {total_filas} fila(s) selecionada(s)")
        self._log(f"  Delay: {self.delay_min}-{self.delay_max}s | Salvar a cada {self.save_interval} leads")
        self._log(f"{'='*55}")

        for fila_idx, fila in enumerate(filas_selecionadas):
            if self._stop_event.is_set():
                break

            fila_label = fila.get("label", f"Fila #{fila_idx+1}")
            tipo_desc = ""
            if isinstance(fila.get("tipo"), dict):
                tipo_desc = fila["tipo"].get("descricao", "")
            
            self._log(f"\n--- Fila {fila_idx+1}/{total_filas}: {tipo_desc} > {fila_label} ---")
            self._update_status("DRENANDO", f"Fila {fila_idx+1}/{total_filas}: {fila_label}")

            consecutive_errors = 0
            fila_leads = 0
            fila_leads_data = []

            while not self._stop_event.is_set():
                # Checar pausa
                self._pause_event.wait()
                if self._stop_event.is_set():
                    break

                # Checar saude da sessao periodicamente
                if self.stats["total_leads"] % 20 == 0 and self.stats["total_leads"] > 0:
                    if not self._check_session_health():
                        self._log("Sessao nao pode ser renovada — parando", "ERROR")
                        self._stop_event.set()
                        break

                # 1. CONSUMIR LEAD
                lead_resp = self._consumir_lead(fila)
                if lead_resp is None:
                    consecutive_errors += 1
                    if consecutive_errors >= self.max_consecutive_errors:
                        self._log(f"  {self.max_consecutive_errors} erros seguidos — pulando fila", "WARNING")
                        break
                    # Pode ser fim da fila
                    self._log(f"  Sem lead (erro #{consecutive_errors})", "WARNING")
                    time.sleep(2)
                    continue

                consecutive_errors = 0
                protocolo_id = lead_resp.get("protocoloId")
                cpf = lead_resp.get("cpf", "?")
                self._log(f"  Lead: CPF {cpf} | Protocolo {protocolo_id}")

                # 2. BUSCAR DADOS COMPLETOS
                dados = self._buscar_dados_cliente(protocolo_id)
                if dados is None:
                    self._log(f"  Dados nao encontrados — desistindo...", "WARNING")
                    self.stats["total_erros"] += 1
                    # Ainda precisa desistir para liberar fila
                    self._desistir_lead(protocolo_id, {"cliente": {"nome": ""}})
                    self._reinit_prospeccao()
                    time.sleep(2)
                    continue

                # 3. EXTRAIR 26 COLUNAS
                lead_data = self._extrair_dados_lead(lead_resp, dados, fila)
                nome = lead_data.get("nome", "?")
                phones = lead_data.get("qtd_telefones", 0)
                renda = lead_data.get("renda_bruta", 0)

                self.all_leads.append(lead_data)
                fila_leads_data.append(lead_data)
                fila_leads += 1
                self.stats["total_leads"] += 1
                self.stats["leads_por_fila"][fila_label] = fila_leads

                # Notificar GUI
                lead_num = self.stats["total_leads"]
                self._log(
                    f"  #{lead_num:04d} {nome[:25]:25s} | "
                    f"Tel:{phones:2d} | R${renda:>9.2f} | "
                    f"{lead_data.get('uf_beneficio', '??')}"
                )
                if self.lead_callback:
                    try:
                        self.lead_callback(lead_data)
                    except Exception:
                        pass

                # 4. DESISTIR (liberar fila)
                desistiu = self._desistir_lead(protocolo_id, dados)
                if not desistiu:
                    self._log("  AVISO: Falha ao desistir — fila pode travar!", "WARNING")

                # 5. RE-INIT
                self._reinit_prospeccao()

                # 6. SALVAR PARCIAL
                if lead_num % self.save_interval == 0:
                    self._salvar_parcial(fila_leads_data, fila)
                    self._log(f"  >>> Salvamento parcial: {lead_num} leads total")

                # 7. DELAY HUMANO
                delay = random.uniform(self.delay_min, self.delay_max)
                time.sleep(delay)

            # Fim da fila — salvar
            if fila_leads_data:
                self._salvar_fila(fila_leads_data, fila)
                self._log(f"  Fila '{fila_label}' concluida: {fila_leads} leads")
            else:
                self._log(f"  Fila '{fila_label}': nenhum lead encontrado")

            self.stats["filas_drenadas"] += 1

        # FIM — Consolidar
        self._running = False
        elapsed = ""
        if self.stats["inicio"]:
            delta = datetime.now() - self.stats["inicio"]
            mins = int(delta.total_seconds() // 60)
            secs = int(delta.total_seconds() % 60)
            elapsed = f"{mins}min {secs}s"

        self._log(f"\n{'='*55}")
        self._log(f"  DRENAGEM CONCLUIDA")
        self._log(f"  Total leads: {self.stats['total_leads']}")
        self._log(f"  Filas drenadas: {self.stats['filas_drenadas']}/{total_filas}")
        self._log(f"  Erros: {self.stats['total_erros']}")
        self._log(f"  Sessoes renovadas: {self.stats['sessoes_renovadas']}")
        self._log(f"  Duracao: {elapsed}")
        self._log(f"{'='*55}")

        # Salvar consolidado
        if self.all_leads:
            self._salvar_consolidado()

        self._update_status("CONCLUIDO", f"{self.stats['total_leads']} leads | {elapsed}")

    # =========================================================================
    # CONTROLES (Pausar / Parar)
    # =========================================================================
    def pause(self):
        """Pausa a drenagem."""
        self._pause_event.clear()
        self._log("DRENAGEM PAUSADA", "WARNING")
        self._update_status("PAUSADO", "Clique Retomar para continuar")

    def resume(self):
        """Retoma a drenagem."""
        self._pause_event.set()
        self._log("DRENAGEM RETOMADA")
        self._update_status("DRENANDO", "Retomado")

    def stop(self):
        """Para a drenagem."""
        self._stop_event.set()
        self._pause_event.set()  # Desbloquear se pausado
        self._log("DRENAGEM PARADA", "WARNING")
        self._update_status("PARADO", "Drenagem interrompida")

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return not self._pause_event.is_set()

    # =========================================================================
    # EXPORTACAO CSV / XLSX
    # =========================================================================
    def _sanitize_filename(self, name: str, max_len: int = 40) -> str:
        """Sanitiza nome para uso em arquivo."""
        safe = re.sub(r'[^\w\s-]', '-', name)
        safe = re.sub(r'[-\s]+', '-', safe).strip('-')
        return safe[:max_len]

    def _salvar_parcial(self, leads: List[Dict], fila: Dict):
        """Salva CSV parcial durante a drenagem."""
        if not leads or not self.output_dir:
            return
        try:
            tipo = self._sanitize_filename(
                fila.get("tipo", {}).get("descricao", "Fila") if isinstance(fila.get("tipo"), dict) else "Fila"
            )
            label = self._sanitize_filename(fila.get("label", "unknown"))
            date_str = datetime.now().strftime("%Y-%m-%d")
            filename = f"BMG_{tipo}_{label}_{date_str}_{len(leads)}leads_parcial.csv"
            filepath = os.path.join(self.output_dir, filename)

            self._write_csv(leads, filepath)
        except Exception as e:
            self._log(f"Erro ao salvar parcial: {e}", "WARNING")

    def _salvar_fila(self, leads: List[Dict], fila: Dict):
        """Salva CSV + XLSX para uma fila completa."""
        if not leads or not self.output_dir:
            return
        try:
            tipo = self._sanitize_filename(
                fila.get("tipo", {}).get("descricao", "Fila") if isinstance(fila.get("tipo"), dict) else "Fila"
            )
            label = self._sanitize_filename(fila.get("label", "unknown"))
            date_str = datetime.now().strftime("%Y-%m-%d")
            base = f"BMG_{tipo}_{label}_{date_str}_{len(leads)}leads"

            csv_path = os.path.join(self.output_dir, f"{base}.csv")
            xlsx_path = os.path.join(self.output_dir, f"{base}.xlsx")

            self._write_csv(leads, csv_path)
            self._write_xlsx(leads, xlsx_path, f"{tipo} > {label}")
            self._log(f"  Arquivos salvos: {base}.[csv|xlsx]")
        except Exception as e:
            self._log(f"Erro ao salvar fila: {e}", "ERROR")

    def _salvar_consolidado(self):
        """Salva XLSX consolidado com todos os leads."""
        if not self.all_leads or not self.output_dir:
            return
        try:
            date_str = datetime.now().strftime("%Y-%m-%d")
            filename = f"BMG_CONSOLIDADO_{date_str}_{len(self.all_leads)}leads.xlsx"
            filepath = os.path.join(self.output_dir, filename)

            self._write_xlsx(self.all_leads, filepath, "Consolidado")
            self._log(f"  CONSOLIDADO salvo: {filename}")
        except Exception as e:
            self._log(f"Erro ao salvar consolidado: {e}", "ERROR")

    def _write_csv(self, leads: List[Dict], filepath: str):
        """Escreve lista de leads em CSV."""
        try:
            os.makedirs(os.path.dirname(filepath) if os.path.dirname(filepath) else ".", exist_ok=True)
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=LEAD_COLUMNS, delimiter=";",
                                        extrasaction="ignore")
                writer.writeheader()
                writer.writerows(leads)
        except Exception as e:
            self._log(f"Erro CSV: {e}", "ERROR")

    def _write_xlsx(self, leads: List[Dict], filepath: str, sheet_name: str = "Leads"):
        """Escreve lista de leads em XLSX com formatacao."""
        if openpyxl is None:
            self._log("openpyxl nao disponivel — salvando apenas CSV", "WARNING")
            csv_path = filepath.replace(".xlsx", ".csv")
            self._write_csv(leads, csv_path)
            return

        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = sheet_name[:31]  # Excel limita a 31 chars

            # Header
            header_font = Font(bold=True, color="FFFFFF", size=10)
            header_fill = PatternFill(start_color="1565C0", end_color="1565C0",
                                      fill_type="solid")
            for col, name in enumerate(LEAD_COLUMNS, 1):
                cell = ws.cell(row=1, column=col, value=name)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center")

            # Dados
            for row_idx, lead in enumerate(leads, 2):
                for col_idx, col_name in enumerate(LEAD_COLUMNS, 1):
                    val = lead.get(col_name, "")
                    ws.cell(row=row_idx, column=col_idx, value=val)

            # Ajustar larguras
            col_widths = {
                "protocolo": 15, "cpf": 15, "nome": 30, "data_nascimento": 14,
                "id_cliente": 12, "telefones": 35, "qtd_telefones": 8,
                "entidade_cod": 10, "entidade_nome": 15, "matricula": 14,
                "beneficio_tipo": 25, "data_beneficio": 14, "uf_beneficio": 6,
                "renda_bruta": 12, "renda_liquida": 12, "renda_reajustada": 12,
                "emp_consignado": 12, "margem_cartao": 12,
                "possui_rmc": 8, "possui_rcc": 8,
                "banco_origem_nome": 18, "vulneravel": 8, "cliente_crm": 8,
                "vendedor_nome": 25, "fila_origem": 30, "capturado_em": 20,
            }
            for col_idx, col_name in enumerate(LEAD_COLUMNS, 1):
                letter = openpyxl.utils.get_column_letter(col_idx)
                ws.column_dimensions[letter].width = col_widths.get(col_name, 12)

            # Filtro auto
            ws.auto_filter.ref = ws.dimensions

            # Congelar primeira linha
            ws.freeze_panes = "A2"

            wb.save(filepath)
        except Exception as e:
            self._log(f"Erro XLSX: {e}", "ERROR")

    def export_manual(self, filepath: str):
        """Exporta dados acumulados manualmente."""
        if not self.all_leads:
            self._log("Nenhum lead para exportar", "WARNING")
            return False

        try:
            if filepath.endswith(".xlsx"):
                self._write_xlsx(self.all_leads, filepath, "BMG Drainer")
            else:
                self._write_csv(self.all_leads, filepath)
            self._log(f"Exportado: {filepath} ({len(self.all_leads)} leads)")
            return True
        except Exception as e:
            self._log(f"Erro ao exportar: {e}", "ERROR")
            return False

    # =========================================================================
    # LOGOUT / CLEANUP
    # =========================================================================
    def logout(self):
        """Fecha sessao."""
        self.stop()
        if self.session:
            try:
                self.session.close()
            except Exception:
                pass
        self.session = None
        self._logged_in = False
        self.csrf_token = ""
        self._log("Sessao encerrada")
        self._update_status("DESCONECTADO", "")

    def get_stats_summary(self) -> str:
        """Retorna resumo das estatisticas."""
        elapsed = ""
        if self.stats["inicio"]:
            delta = datetime.now() - self.stats["inicio"]
            mins = int(delta.total_seconds() // 60)
            elapsed = f"{mins}min"
        return (
            f"Leads: {self.stats['total_leads']} | "
            f"Erros: {self.stats['total_erros']} | "
            f"Filas: {self.stats['filas_drenadas']} | "
            f"Sessoes: {self.stats['sessoes_renovadas']} | "
            f"{elapsed}"
        )
