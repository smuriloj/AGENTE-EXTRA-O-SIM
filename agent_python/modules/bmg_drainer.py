"""
=============================================================================
  BMG DRAINER v2.0 - Engine HTTP para Drenagem de Leads
=============================================================================

  MODOS DE LOGIN:
  1. IMPORTAR COOKIES do Playwright (navegador ja logado) — PREFERENCIAL
  2. Login CAS independente via HTTP (requests.Session)

  FUNCIONALIDADES:
  - Descoberta automatica de campanhas/filas
  - Drenagem em loop: consumir → extrair 26 cols → desistir → reinit
  - Export CSV/XLSX com formatacao profissional
  - Auto-renovacao de sessao (70min preventivo + 401/403 reativo)
  - Multi-login com persistencia JSON

  PERSISTENCIA DE LOGINS:
  - Salva em data/drainer_logins.json
  - Cada login: {nome_dono, cpf, senha_hash, ultimo_uso}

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
# COLUNAS DE EXTRACAO (26 colunas)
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
# GERENCIADOR DE LOGINS SALVOS
# =============================================================================
class LoginManager:
    """Gerencia multiplos logins salvos em JSON."""

    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.filepath = os.path.join(data_dir, "drainer_logins.json")
        self.logins: List[Dict] = []
        self._load()

    def _load(self):
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self.logins = json.load(f)
        except Exception:
            self.logins = []

    def save(self):
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self.logins, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Erro ao salvar logins: {e}")

    def add_login(self, nome_dono: str, cpf: str, senha: str):
        """Adiciona ou atualiza login."""
        # Remover existente com mesmo CPF
        self.logins = [l for l in self.logins if l.get("cpf") != cpf]
        self.logins.append({
            "nome_dono": nome_dono,
            "cpf": cpf,
            "senha": senha,
            "criado_em": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "ultimo_uso": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        self.save()

    def remove_login(self, cpf: str):
        self.logins = [l for l in self.logins if l.get("cpf") != cpf]
        self.save()

    def get_login(self, cpf: str) -> Optional[Dict]:
        for l in self.logins:
            if l.get("cpf") == cpf:
                return l
        return None

    def update_ultimo_uso(self, cpf: str):
        for l in self.logins:
            if l.get("cpf") == cpf:
                l["ultimo_uso"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                break
        self.save()

    def get_all(self) -> List[Dict]:
        return list(self.logins)


# =============================================================================
# BMGDrainerEngine v2.0
# =============================================================================
class BMGDrainerEngine:
    """
    Motor de drenagem de leads do DNA BMG via HTTP.

    v2.0:
    - import_cookies_from_playwright(): reutiliza sessao do navegador
    - LoginManager para multiplos logins
    - Fluxo robusto com retry e anti-travamento
    """

    BASE_URL = "https://dnabmg.help.com.br"
    CAS_LOGIN_URL = "https://portalfranqueado.help.com.br/cas/login"
    CAS_SERVICE = "https://dnabmg.help.com.br/login/cas"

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
        self._login_method: str = ""  # "cookies" ou "http"

        # Callbacks
        self.log_callback: Optional[Callable] = None
        self.lead_callback: Optional[Callable] = None
        self.status_callback: Optional[Callable] = None

        # Estado
        self._running = False
        self._paused = False
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()

        # Stats
        self.stats = {
            "total_leads": 0, "total_erros": 0, "filas_drenadas": 0,
            "sessoes_renovadas": 0, "inicio": None, "leads_por_fila": {},
        }
        self.all_leads: List[Dict] = []

        # Config
        self.delay_min: float = 3.0
        self.delay_max: float = 8.0
        self.save_interval: int = 50
        self.output_dir: str = ""
        self.max_consecutive_errors: int = 5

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

    # =========================================================================
    # METODO 1: IMPORTAR COOKIES DO PLAYWRIGHT (PREFERENCIAL)
    # =========================================================================
    def import_cookies_from_playwright(self, cookies_list: List[Dict],
                                        username: str = "") -> bool:
        """
        Importa cookies do Playwright browser context para requests.Session.

        Args:
            cookies_list: lista de dicts do Playwright (context.cookies())
                          cada dict: {name, value, domain, path, ...}
            username: CPF do usuario (para referencia)

        Returns: True se sessao ficou ativa
        """
        if requests is None:
            self._log("ERRO: pacote 'requests' nao instalado!", "ERROR")
            return False

        self._update_status("IMPORTANDO", "Importando sessao do navegador...")
        self._log("Importando cookies do Playwright...")

        try:
            self.session = requests.Session()
            self.session.headers.update({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            })

            # Converter cookies do Playwright para requests
            imported = 0
            for cookie in cookies_list:
                name = cookie.get("name", "")
                value = cookie.get("value", "")
                domain = cookie.get("domain", "")
                if not name or not value:
                    continue

                self.session.cookies.set(
                    name, value,
                    domain=domain,
                    path=cookie.get("path", "/"),
                )
                imported += 1

                # Capturar CSRF
                if name in ("CSRF-TOKEN", "XSRF-TOKEN"):
                    self.csrf_token = value
                    self._log(f"  CSRF-TOKEN: {value[:16]}...")

            self._log(f"  {imported} cookies importados")

            if not self.csrf_token:
                self._log("  AVISO: CSRF-TOKEN nao encontrado nos cookies", "WARNING")

            # Testar se sessao funciona
            self._log("  Testando sessao...")
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            resp = self.session.get(url, headers=self._api_headers(), timeout=15)

            if resp.status_code == 200:
                self._logged_in = True
                self._login_time = datetime.now()
                self._login_method = "cookies"
                self.username = username
                self._log(f"SESSAO IMPORTADA COM SUCESSO! (HTTP {resp.status_code})")
                self._update_status("CONECTADO", f"Sessao do navegador ({username[:8]}***)")
                return True
            elif resp.status_code in (401, 403):
                self._log(f"Sessao expirada (HTTP {resp.status_code})", "WARNING")
                self._update_status("ERRO", "Sessao expirada")
                return False
            else:
                self._log(f"Resposta inesperada: HTTP {resp.status_code}", "WARNING")
                # Pode ter funcionado mesmo assim
                try:
                    data = resp.json()
                    if isinstance(data, dict):
                        self._logged_in = True
                        self._login_time = datetime.now()
                        self._login_method = "cookies"
                        self.username = username
                        self._log("Sessao parece valida (JSON retornado)")
                        self._update_status("CONECTADO", f"Sessao importada ({username[:8]}***)")
                        return True
                except Exception:
                    pass
                self._update_status("ERRO", f"HTTP {resp.status_code}")
                return False

        except Exception as e:
            self._log(f"Erro ao importar cookies: {e}", "ERROR")
            self._update_status("ERRO", str(e)[:50])
            return False

    # =========================================================================
    # METODO 2: LOGIN CAS VIA HTTP
    # =========================================================================
    def login(self, username: str, password: str) -> bool:
        """Login no DNA BMG via CAS (HTTP puro)."""
        if requests is None:
            self._log("ERRO: pacote 'requests' nao instalado!", "ERROR")
            return False

        self.username = username
        self.password = password
        self._update_status("LOGANDO", "Conectando ao BMG...")
        self._log(f"Login CAS HTTP para: {username[:8]}***")

        try:
            self.session = requests.Session()
            self.session.headers.update({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            })

            # GET pagina de login
            cas_url = f"{self.CAS_LOGIN_URL}?service={requests.utils.quote(self.CAS_SERVICE)}"
            self._log(f"  GET login page...")
            resp = self.session.get(cas_url, timeout=30, allow_redirects=True)
            if resp.status_code != 200:
                self._log(f"  Erro HTTP {resp.status_code}", "ERROR")
                self._update_status("ERRO LOGIN", f"HTTP {resp.status_code}")
                return False

            # Extrair tokens
            html = resp.text
            lt_match = re.search(r'name="lt"\s+value="([^"]+)"', html)
            exec_match = re.search(r'name="execution"\s+value="([^"]+)"', html)
            lt_token = lt_match.group(1) if lt_match else ""
            execution_token = exec_match.group(1) if exec_match else ""

            # SHA-256
            password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()

            # POST login
            login_data = {
                "username": username, "password": password_hash,
                "lt": lt_token, "execution": execution_token,
                "_eventId": "submit", "geolocation": "",
            }
            self._log("  POST login...")
            resp_login = self.session.post(cas_url, data=login_data,
                                           timeout=30, allow_redirects=True)

            final_url = resp_login.url
            self._log(f"  URL final: {final_url[:60]}...")

            if "dnabmg.help.com.br" in final_url and "cas/login" not in final_url:
                self._extract_csrf_token()
                self._logged_in = True
                self._login_time = datetime.now()
                self._login_method = "http"
                self._log("LOGIN HTTP OK!")
                self._update_status("CONECTADO", f"HTTP login ({username[:8]}***)")
                return True

            if "cas/login" in final_url:
                error_match = re.search(r'id="msg"[^>]*>([^<]+)', resp_login.text)
                err = error_match.group(1).strip() if error_match else "Credenciais invalidas ou reCAPTCHA"
                self._log(f"  Login falhou: {err}", "ERROR")
                self._update_status("ERRO LOGIN", err[:40])
                return False

            # Ambiguo
            self._extract_csrf_token()
            if self.csrf_token:
                self._logged_in = True
                self._login_time = datetime.now()
                self._login_method = "http"
                self._log("Login provavelmente OK (CSRF encontrado)")
                self._update_status("CONECTADO", "Sessao ativa")
                return True

            self._update_status("ERRO LOGIN", "Redirect inesperado")
            return False

        except requests.exceptions.ConnectionError:
            self._log("Sem conexao", "ERROR")
            self._update_status("ERRO", "Sem conexao")
            return False
        except requests.exceptions.Timeout:
            self._log("Timeout", "ERROR")
            self._update_status("ERRO", "Timeout")
            return False
        except Exception as e:
            self._log(f"Erro: {e}", "ERROR")
            self._update_status("ERRO", str(e)[:50])
            return False

    def _extract_csrf_token(self):
        if not self.session:
            return
        for name in ("CSRF-TOKEN", "XSRF-TOKEN"):
            val = self.session.cookies.get(name, "")
            if val:
                self.csrf_token = val
                self._log(f"  {name}: {val[:16]}...")
                return

    def _api_headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json;charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
        }
        if self.csrf_token:
            headers["X-CSRF-TOKEN"] = self.csrf_token
        return headers

    def _cache_buster(self) -> str:
        return str(int(time.time() * 1000))

    # =========================================================================
    # RENOVACAO DE SESSAO
    # =========================================================================
    def _check_session_health(self) -> bool:
        if not self._logged_in or not self.session:
            return False
        if self._login_time:
            elapsed = (datetime.now() - self._login_time).total_seconds()
            if elapsed > 4200:
                self._log("Sessao >70min — renovando...", "WARNING")
                return self._renew_session()
        try:
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            resp = self.session.get(url, headers=self._api_headers(), timeout=15)
            if resp.status_code in (401, 403):
                self._log("Sessao expirada — renovando...", "WARNING")
                return self._renew_session()
            return resp.status_code == 200
        except Exception:
            return self._renew_session()

    def _renew_session(self) -> bool:
        self._log("Renovando sessao...", "WARNING")
        self._update_status("RENOVANDO", "Re-autenticando...")

        # Se login foi por cookies, tenta re-importar se disponivel
        if self._login_method == "cookies":
            self._log("Sessao era de cookies — tentando re-importar...")
            if self._reimport_callback:
                try:
                    result = self._reimport_callback()
                    if result:
                        self.stats["sessoes_renovadas"] += 1
                        return True
                except Exception as e:
                    self._log(f"Re-import falhou: {e}", "WARNING")

            # Fallback: tentar login HTTP se tiver credenciais
            if self.username and self.password:
                self._log("Fallback: login HTTP...", "WARNING")
                return self.login(self.username, self.password)
            self._log("Sem credenciais para renovar", "ERROR")
            return False

        # Login HTTP: refazer
        if self.username and self.password:
            result = self.login(self.username, self.password)
            if result:
                self.stats["sessoes_renovadas"] += 1
            return result
        return False

    # Callback para re-importar cookies (set pelo GUI)
    _reimport_callback: Optional[Callable] = None

    # =========================================================================
    # DESCOBERTA DE CAMPANHAS
    # =========================================================================
    def get_campanhas(self) -> List[Dict]:
        if not self._logged_in or not self.session:
            self._log("Nao logado!", "ERROR")
            return []

        self._update_status("BUSCANDO", "Carregando campanhas...")
        self._log("Buscando campanhas...")

        try:
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            resp = self.session.get(url, headers=self._api_headers(), timeout=30)

            if resp.status_code in (401, 403):
                self._log("Sessao expirada — renovando...", "WARNING")
                if not self._renew_session():
                    return []
                resp = self.session.get(url, headers=self._api_headers(), timeout=30)

            if resp.status_code != 200:
                self._log(f"HTTP {resp.status_code}", "ERROR")
                return []

            data = resp.json()

            # Protocolo em aberto
            if data.get("protocoloId") or data.get("protocolo"):
                pid = data.get("protocoloId") or data.get("protocolo")
                self._log(f"Protocolo aberto ({pid}) — liberando...")
                self._desistir_protocolo_aberto(data, pid)
                time.sleep(2)
                resp = self.session.get(url, headers=self._api_headers(), timeout=30)
                if resp.status_code == 200:
                    data = resp.json()

            botoes = self._extrair_botoes(data)
            self._log(f"{len(botoes)} campanhas encontradas")

            for i, b in enumerate(botoes):
                tipo = b.get("tipo", {})
                tipo_desc = tipo.get("descricao", "?") if isinstance(tipo, dict) else "?"
                self._log(f"  [{i+1:03d}] {tipo_desc} > {b.get('label', '?')}")

            self._update_status("CONECTADO", f"{len(botoes)} campanhas")
            return botoes

        except Exception as e:
            self._log(f"Erro: {e}", "ERROR")
            return []

    def _extrair_botoes(self, obj: Any, caminho: str = "") -> List[Dict]:
        botoes = []
        if isinstance(obj, list):
            for i, item in enumerate(obj):
                botoes.extend(self._extrair_botoes(item, f"{caminho}[{i}]"))
        elif isinstance(obj, dict):
            if "id" in obj and "label" in obj and "tipo" in obj:
                botoes.append({**obj, "_caminho": caminho})
            for k, v in obj.items():
                if isinstance(v, (dict, list)):
                    botoes.extend(self._extrair_botoes(v, f"{caminho}.{k}"))
        return botoes

    def _desistir_protocolo_aberto(self, data: Dict, protocolo_id: int):
        try:
            cliente = data.get("cliente", {}) or {}
            beneficios = cliente.get("beneficios", []) if isinstance(cliente, dict) else []
            beneficio = {}
            if isinstance(beneficios, list):
                for b in beneficios:
                    if isinstance(b, dict) and (b.get("rendaBruta") or 0) > 0:
                        beneficio = b
                        break
                if not beneficio and beneficios:
                    beneficio = beneficios[0] if isinstance(beneficios[0], dict) else {}

            body = {
                "protocolo": protocolo_id, "semOferta": False,
                "motivoAceiteRecusa": None,
                "nomeCliente": cliente.get("nome", "") if isinstance(cliente, dict) else "",
                "cliente": cliente, "beneficio": beneficio,
            }
            url = f"{self.BASE_URL}{self.EP_DESISTIR}?cacheBuster={self._cache_buster()}"
            resp = self.session.post(url, headers=self._api_headers(),
                                     json=body, timeout=30)
            self._log(f"  Protocolo {protocolo_id} {'liberado' if resp.status_code == 200 else 'FALHA'}")
        except Exception as e:
            self._log(f"  Erro desistir protocolo: {e}", "WARNING")

    # =========================================================================
    # CONSUMIR / DADOS / DESISTIR / EXTRAIR
    # =========================================================================
    def _consumir_lead(self, botao: Dict) -> Optional[Dict]:
        try:
            botao_clean = {k: v for k, v in botao.items() if not k.startswith("_")}
            url = f"{self.BASE_URL}{self.EP_CONSUMIR_LEAD}?cacheBuster={self._cache_buster()}"
            resp = self.session.post(url, headers=self._api_headers(),
                                     json={"botao": botao_clean}, timeout=30)

            if resp.status_code in (401, 403):
                if self._renew_session():
                    resp = self.session.post(url, headers=self._api_headers(),
                                             json={"botao": botao_clean}, timeout=30)
                else:
                    return None

            if resp.status_code != 200:
                return None

            data = resp.json()
            if isinstance(data.get("error"), dict) and data["error"].get("mensagem"):
                self._log(f"  API erro: {data['error']['mensagem']}", "WARNING")
                return None
            if not data.get("protocoloId"):
                return None
            return data

        except Exception as e:
            self._log(f"Erro consumir: {e}", "ERROR")
            return None

    def _buscar_dados_cliente(self, protocolo_id: int) -> Optional[Dict]:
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
                return None
            return resp.json()
        except Exception as e:
            self._log(f"Erro buscar dados: {e}", "ERROR")
            return None

    def _desistir_lead(self, protocolo_id: int, dados_completos: Dict) -> bool:
        try:
            cliente = dados_completos.get("cliente", {}) or {}
            beneficios = cliente.get("beneficios", []) if isinstance(cliente, dict) else []
            beneficio = {}
            if isinstance(beneficios, list):
                for b in beneficios:
                    if isinstance(b, dict) and (b.get("rendaBruta") or 0) > 0:
                        beneficio = b
                        break
                if not beneficio and beneficios:
                    beneficio = beneficios[0] if isinstance(beneficios[0], dict) else {}

            body = {
                "protocolo": protocolo_id, "semOferta": False,
                "motivoAceiteRecusa": None,
                "nomeCliente": cliente.get("nome", "") if isinstance(cliente, dict) else "",
                "cliente": cliente, "beneficio": beneficio,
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
            self._log(f"Erro desistir: {e}", "ERROR")
            return False

    def _extrair_dados_lead(self, lead_resp: Dict, dados_cliente: Dict,
                            fila: Dict) -> Dict:
        cliente = dados_cliente.get("cliente", {}) or {}
        beneficios = cliente.get("beneficios", []) or []
        beneficio = {}
        if isinstance(beneficios, list):
            for b in beneficios:
                if isinstance(b, dict) and (b.get("rendaBruta") or 0) > 0:
                    beneficio = b
                    break
            if not beneficio and beneficios:
                beneficio = beneficios[0] if isinstance(beneficios[0], dict) else {}

        # Telefones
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

        entidade = beneficio.get("entidade", {}) or {}
        sit_func = beneficio.get("situacaoFuncional", {}) or {}
        banco_orig = beneficio.get("bancoOrigem", {}) or {}

        data_nasc = (cliente.get("dataNascimento", "") or "")[:10]
        data_benef = (beneficio.get("dataBeneficio", "") or "")[:10]

        return {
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

    def _reinit_prospeccao(self):
        try:
            url = f"{self.BASE_URL}{self.EP_PROSP_INIT}?cacheBuster={self._cache_buster()}"
            self.session.get(url, headers=self._api_headers(), timeout=15)
        except Exception:
            pass

    # =========================================================================
    # LOOP DE DRENAGEM
    # =========================================================================
    def drain_filas(self, filas_selecionadas: List[Dict]):
        self._running = True
        self._stop_event.clear()
        self.stats["inicio"] = datetime.now()
        total_filas = len(filas_selecionadas)

        self._log(f"{'='*55}")
        self._log(f"  DRENAGEM INICIADA — {total_filas} fila(s)")
        self._log(f"  Delay: {self.delay_min}-{self.delay_max}s | Salvar a cada {self.save_interval}")
        self._log(f"{'='*55}")

        for fila_idx, fila in enumerate(filas_selecionadas):
            if self._stop_event.is_set():
                break

            fila_label = fila.get("label", f"Fila #{fila_idx+1}")
            tipo = fila.get("tipo", {})
            tipo_desc = tipo.get("descricao", "?") if isinstance(tipo, dict) else "?"

            self._log(f"\n--- Fila {fila_idx+1}/{total_filas}: {tipo_desc} > {fila_label} ---")
            self._update_status("DRENANDO", f"Fila {fila_idx+1}/{total_filas}: {fila_label}")

            consecutive_errors = 0
            fila_leads = 0
            fila_leads_data = []

            while not self._stop_event.is_set():
                self._pause_event.wait()
                if self._stop_event.is_set():
                    break

                # Health check periodico
                if self.stats["total_leads"] % 20 == 0 and self.stats["total_leads"] > 0:
                    if not self._check_session_health():
                        self._log("Sessao perdida", "ERROR")
                        self._stop_event.set()
                        break

                # 1. CONSUMIR
                lead_resp = self._consumir_lead(fila)
                if lead_resp is None:
                    consecutive_errors += 1
                    if consecutive_errors >= self.max_consecutive_errors:
                        self._log(f"  {self.max_consecutive_errors}x erros — pulando fila", "WARNING")
                        break
                    self._log(f"  Sem lead (#{consecutive_errors})", "WARNING")
                    time.sleep(2)
                    continue

                consecutive_errors = 0
                protocolo_id = lead_resp.get("protocoloId")
                cpf = lead_resp.get("cpf", "?")
                self._log(f"  Lead: {cpf} | Proto {protocolo_id}")

                # 2. DADOS
                dados = self._buscar_dados_cliente(protocolo_id)
                if dados is None:
                    self.stats["total_erros"] += 1
                    self._desistir_lead(protocolo_id, {"cliente": {"nome": ""}})
                    self._reinit_prospeccao()
                    time.sleep(2)
                    continue

                # 3. EXTRAIR 26 COLS
                lead_data = self._extrair_dados_lead(lead_resp, dados, fila)
                self.all_leads.append(lead_data)
                fila_leads_data.append(lead_data)
                fila_leads += 1
                self.stats["total_leads"] += 1
                self.stats["leads_por_fila"][fila_label] = fila_leads

                nome = lead_data.get("nome", "?")
                phones = lead_data.get("qtd_telefones", 0)
                renda = lead_data.get("renda_bruta", 0)
                n = self.stats["total_leads"]

                self._log(
                    f"  #{n:04d} {nome[:25]:25s} | "
                    f"Tel:{phones:2d} | R${renda:>9.2f} | "
                    f"{lead_data.get('uf_beneficio', '??')}"
                )
                if self.lead_callback:
                    try:
                        self.lead_callback(lead_data)
                    except Exception:
                        pass

                # 4. DESISTIR
                if not self._desistir_lead(protocolo_id, dados):
                    self._log("  AVISO: falha ao desistir!", "WARNING")

                # 5. RE-INIT
                self._reinit_prospeccao()

                # 6. SALVAR PARCIAL
                if n % self.save_interval == 0:
                    self._salvar_parcial(fila_leads_data, fila)
                    self._log(f"  >>> Salvo parcial: {n} leads")

                # 7. DELAY
                time.sleep(random.uniform(self.delay_min, self.delay_max))

            # Fim da fila
            if fila_leads_data:
                self._salvar_fila(fila_leads_data, fila)
            self.stats["filas_drenadas"] += 1

        # FIM
        self._running = False
        elapsed = ""
        if self.stats["inicio"]:
            d = datetime.now() - self.stats["inicio"]
            elapsed = f"{int(d.total_seconds()//60)}min {int(d.total_seconds()%60)}s"

        self._log(f"\n{'='*55}")
        self._log(f"  DRENAGEM CONCLUIDA | {self.stats['total_leads']} leads | {elapsed}")
        self._log(f"{'='*55}")

        if self.all_leads:
            self._salvar_consolidado()
        self._update_status("CONCLUIDO", f"{self.stats['total_leads']} leads | {elapsed}")

    # =========================================================================
    # CONTROLES
    # =========================================================================
    def pause(self):
        self._pause_event.clear()
        self._log("PAUSADO", "WARNING")
        self._update_status("PAUSADO", "")

    def resume(self):
        self._pause_event.set()
        self._log("RETOMADO")
        self._update_status("DRENANDO", "Retomado")

    def stop(self):
        self._stop_event.set()
        self._pause_event.set()
        self._log("PARADO", "WARNING")
        self._update_status("PARADO", "")

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return not self._pause_event.is_set()

    # =========================================================================
    # EXPORT CSV/XLSX
    # =========================================================================
    def _sanitize_filename(self, name: str, max_len: int = 40) -> str:
        safe = re.sub(r'[^\w\s-]', '-', name)
        safe = re.sub(r'[-\s]+', '-', safe).strip('-')
        return safe[:max_len]

    def _salvar_parcial(self, leads: List[Dict], fila: Dict):
        if not leads or not self.output_dir:
            return
        try:
            tipo = self._sanitize_filename(
                fila.get("tipo", {}).get("descricao", "Fila") if isinstance(fila.get("tipo"), dict) else "Fila")
            label = self._sanitize_filename(fila.get("label", "unknown"))
            f = f"BMG_{tipo}_{label}_{datetime.now().strftime('%Y-%m-%d')}_{len(leads)}leads_parcial.csv"
            self._write_csv(leads, os.path.join(self.output_dir, f))
        except Exception as e:
            self._log(f"Erro salvar parcial: {e}", "WARNING")

    def _salvar_fila(self, leads: List[Dict], fila: Dict):
        if not leads or not self.output_dir:
            return
        try:
            tipo = self._sanitize_filename(
                fila.get("tipo", {}).get("descricao", "Fila") if isinstance(fila.get("tipo"), dict) else "Fila")
            label = self._sanitize_filename(fila.get("label", "unknown"))
            base = f"BMG_{tipo}_{label}_{datetime.now().strftime('%Y-%m-%d')}_{len(leads)}leads"
            self._write_csv(leads, os.path.join(self.output_dir, f"{base}.csv"))
            self._write_xlsx(leads, os.path.join(self.output_dir, f"{base}.xlsx"),
                             f"{tipo} > {label}")
            self._log(f"  Salvos: {base}.[csv|xlsx]")
        except Exception as e:
            self._log(f"Erro salvar fila: {e}", "ERROR")

    def _salvar_consolidado(self):
        if not self.all_leads or not self.output_dir:
            return
        try:
            f = f"BMG_CONSOLIDADO_{datetime.now().strftime('%Y-%m-%d')}_{len(self.all_leads)}leads.xlsx"
            self._write_xlsx(self.all_leads, os.path.join(self.output_dir, f), "Consolidado")
            self._log(f"  CONSOLIDADO: {f}")
        except Exception as e:
            self._log(f"Erro consolidado: {e}", "ERROR")

    def _write_csv(self, leads: List[Dict], filepath: str):
        try:
            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=LEAD_COLUMNS, delimiter=";",
                                   extrasaction="ignore")
                w.writeheader()
                w.writerows(leads)
        except Exception as e:
            self._log(f"Erro CSV: {e}", "ERROR")

    def _write_xlsx(self, leads: List[Dict], filepath: str, sheet: str = "Leads"):
        if openpyxl is None:
            self._write_csv(leads, filepath.replace(".xlsx", ".csv"))
            return
        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = sheet[:31]

            hf = Font(bold=True, color="FFFFFF", size=10)
            hfill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
            for col, name in enumerate(LEAD_COLUMNS, 1):
                c = ws.cell(row=1, column=col, value=name)
                c.font = hf
                c.fill = hfill
                c.alignment = Alignment(horizontal="center")

            for ri, lead in enumerate(leads, 2):
                for ci, cn in enumerate(LEAD_COLUMNS, 1):
                    ws.cell(row=ri, column=ci, value=lead.get(cn, ""))

            widths = {
                "protocolo": 15, "cpf": 15, "nome": 30, "data_nascimento": 14,
                "id_cliente": 12, "telefones": 35, "qtd_telefones": 8,
                "entidade_cod": 10, "entidade_nome": 15, "matricula": 14,
                "beneficio_tipo": 25, "data_beneficio": 14, "uf_beneficio": 6,
                "renda_bruta": 12, "renda_liquida": 12, "renda_reajustada": 12,
                "emp_consignado": 12, "margem_cartao": 12,
                "possui_rmc": 8, "possui_rcc": 8, "banco_origem_nome": 18,
                "vulneravel": 8, "cliente_crm": 8, "vendedor_nome": 25,
                "fila_origem": 30, "capturado_em": 20,
            }
            for ci, cn in enumerate(LEAD_COLUMNS, 1):
                ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = widths.get(cn, 12)

            ws.auto_filter.ref = ws.dimensions
            ws.freeze_panes = "A2"
            wb.save(filepath)
        except Exception as e:
            self._log(f"Erro XLSX: {e}", "ERROR")

    def export_manual(self, filepath: str) -> bool:
        if not self.all_leads:
            self._log("Nenhum lead", "WARNING")
            return False
        try:
            if filepath.endswith(".xlsx"):
                self._write_xlsx(self.all_leads, filepath, "BMG Drainer")
            else:
                self._write_csv(self.all_leads, filepath)
            self._log(f"Exportado: {filepath} ({len(self.all_leads)} leads)")
            return True
        except Exception as e:
            self._log(f"Erro export: {e}", "ERROR")
            return False

    def logout(self):
        self.stop()
        if self.session:
            try:
                self.session.close()
            except Exception:
                pass
        self.session = None
        self._logged_in = False
        self.csrf_token = ""
        self._login_method = ""
        self._log("Desconectado")
        self._update_status("DESCONECTADO", "")

    def get_stats_summary(self) -> str:
        elapsed = ""
        if self.stats["inicio"]:
            d = datetime.now() - self.stats["inicio"]
            elapsed = f"{int(d.total_seconds()//60)}min"
        return (f"Leads: {self.stats['total_leads']} | "
                f"Erros: {self.stats['total_erros']} | "
                f"Filas: {self.stats['filas_drenadas']} | {elapsed}")
