"""
=============================================================================
  EXTRATOR CNC v7.1 - Desktop GUI + Learning Engine + BMG Drainer
=============================================================================
  - Tela 1: Login/credenciais
  - Tela 2: Dashboard com TRES ABAS:
    * LOGS: logs em tempo real do agente
    * CLIENTES: tabela de clientes extraidos
    * BMG DRAINER: drenagem de leads via HTTP (sem navegador)
  - Botoes: LOGIN, PULAR BIOMETRIA, SELECIONAR BALDE, PROCESSAR,
            FECHAR POPUPS, RECARREGAR, SESSAO COMPLETA
  - NUNCA fecha sozinho — sempre espera comando do usuario
  - Zero janela CMD (console=False no .spec)
=============================================================================
"""

import asyncio
import json
import logging
import os
import sys
import threading
import queue
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from datetime import datetime
from pathlib import Path

# =============================================================================
# RESOLVER DIRETORIO BASE
# =============================================================================
IS_FROZEN = getattr(sys, 'frozen', False)

if IS_FROZEN:
    BASE_DIR = Path(sys.executable).resolve().parent
    INTERNAL_DIR = Path(sys._MEIPASS)
    sys.path.insert(0, str(INTERNAL_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent
    INTERNAL_DIR = BASE_DIR

os.chdir(BASE_DIR)
sys.path.insert(0, str(BASE_DIR))

# =============================================================================
# CHROMIUM EMBUTIDO
# =============================================================================
CHROMIUM_LOCAL_PATH = None

if IS_FROZEN:
    for p in [BASE_DIR / "chromium-browser", BASE_DIR / "pw-browsers",
              BASE_DIR / "_internal" / "chromium-browser"]:
        if p.exists():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(p)
            CHROMIUM_LOCAL_PATH = p
            break
else:
    local_chromium = BASE_DIR / "chromium-browser"
    if local_chromium.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(local_chromium)
        CHROMIUM_LOCAL_PATH = local_chromium

# Criar diretorios
LOGS_DIR = BASE_DIR / "logs"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

# Carregar .env
try:
    from dotenv import load_dotenv
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    elif Path(".env").exists():
        load_dotenv()
except ImportError:
    pass


# =============================================================================
# ENCONTRAR CHROMIUM
# =============================================================================
def find_chromium_executable() -> str:
    import glob
    
    if CHROMIUM_LOCAL_PATH and CHROMIUM_LOCAL_PATH.exists():
        for pattern in [str(CHROMIUM_LOCAL_PATH / "**" / "chrome.exe"),
                        str(CHROMIUM_LOCAL_PATH / "**" / "chromium.exe")]:
            matches = glob.glob(pattern, recursive=True)
            if matches:
                return matches[0]
    
    for pw_path in [Path.home() / "AppData" / "Local" / "ms-playwright",
                    Path.home() / ".cache" / "ms-playwright"]:
        if pw_path.exists():
            for pattern in [str(pw_path / "chromium-*" / "chrome-win" / "chrome.exe"),
                            str(pw_path / "chromium-*" / "chrome-win64" / "chrome.exe"),
                            str(pw_path / "chromium-*" / "chrome-linux" / "chrome")]:
                matches = glob.glob(pattern)
                if matches:
                    matches.sort(reverse=True)
                    return matches[0]
    
    for chrome in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                   r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                   str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe")]:
        if os.path.exists(chrome):
            return chrome
    
    return None


# =============================================================================
# LER / SALVAR .ENV
# =============================================================================
def load_env_values() -> dict:
    values = {
        "BMG_USERNAME": "", "BMG_PASSWORD": "", "OPENAI_API_KEY": "",
        "BALDES_PATH": str(Path.home() / "Desktop" / "baldes de cnc" / "BALDES.xlsx"),
        "BALDE_NIVEL_1": "Credito na Conta", "BALDE_NIVEL_2": "CNC Novo",
        "MAX_CLIENTS": "100", "MAX_SESSION_MINUTES": "85",
        "HEADLESS": "false", "SLOW_MO": "50", "AGENT_MODE": "supervised",
    }
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, _, val = line.partition("=")
                        key = key.strip()
                        val = val.strip()
                        if key in values:
                            values[key] = val
        except Exception:
            pass
    for key in values:
        env_val = os.environ.get(key)
        if env_val:
            values[key] = env_val
    return values


def save_env_values(values: dict):
    env_content = f"""# EXTRATOR CNC - Configuracao (atualizado {datetime.now().strftime('%d/%m/%Y %H:%M:%S')})
OPENAI_API_KEY={values.get('OPENAI_API_KEY', '')}
BMG_USERNAME={values.get('BMG_USERNAME', '')}
BMG_PASSWORD={values.get('BMG_PASSWORD', '')}
BALDES_PATH={values.get('BALDES_PATH', '')}
BALDE_NIVEL_1={values.get('BALDE_NIVEL_1', 'Credito na Conta')}
BALDE_NIVEL_2={values.get('BALDE_NIVEL_2', 'CNC Novo')}
MAX_CLIENTS={values.get('MAX_CLIENTS', '100')}
MAX_SESSION_MINUTES={values.get('MAX_SESSION_MINUTES', '85')}
HEADLESS={values.get('HEADLESS', 'false')}
SLOW_MO={values.get('SLOW_MO', '50')}
AGENT_MODE={values.get('AGENT_MODE', 'supervised')}
"""
    try:
        with open(BASE_DIR / ".env", "w", encoding="utf-8") as f:
            f.write(env_content)
    except Exception:
        pass


def build_config(src: dict) -> dict:
    return {
        "login_url": (
            "https://portalfranqueado.help.com.br/cas/login"
            "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
        ),
        "username": src["BMG_USERNAME"], "password": src["BMG_PASSWORD"],
        "openai_api_key": src["OPENAI_API_KEY"], "baldes_path": src["BALDES_PATH"],
        "balde_nivel_1": src["BALDE_NIVEL_1"], "balde_nivel_2": src["BALDE_NIVEL_2"],
        "max_clients": int(src.get("MAX_CLIENTS", "100") or "100"),
        "max_session_minutes": int(src.get("MAX_SESSION_MINUTES", "85") or "85"),
        "headless": str(src.get("HEADLESS", "false")).lower() == "true",
        "slow_mo": int(src.get("SLOW_MO", "50") or "50"),
        "screenshot_dir": str(SCREENSHOTS_DIR),
        "mode": src.get("AGENT_MODE", "supervised"),
    }


# =============================================================================
# CORES DO TEMA
# =============================================================================
BG = "#0f1328"
BG2 = "#1a1f3a"
BG3 = "#252b4a"
FG = "#e0e4f0"
FG2 = "#8088a8"
ACCENT = "#00d4ff"
GREEN = "#00c853"
RED = "#ff5252"
ORANGE = "#ff9800"
YELLOW = "#ffc107"
PURPLE = "#ab47bc"
CYAN = "#00bcd4"


# =============================================================================
# TELA 1: CONFIGURACAO (Login/Senha)
# =============================================================================
class ConfigWindow:
    def __init__(self):
        self.result = None
        self.values = load_env_values()
        
        self.root = tk.Tk()
        self.root.title("Extrator CNC v7.1")
        self.root.resizable(False, False)
        
        w, h = 560, 680
        sx = (self.root.winfo_screenwidth() - w) // 2
        sy = (self.root.winfo_screenheight() - h) // 2
        self.root.geometry(f"{w}x{h}+{sx}+{sy}")
        self.root.configure(bg=BG)
        
        self._set_icon()
        self._password_entries = []
        
        # Header
        hf = tk.Frame(self.root, bg=BG)
        hf.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(hf, text="EXTRATOR CNC", font=("Segoe UI", 22, "bold"),
                 fg=ACCENT, bg=BG).pack()
        tk.Label(hf, text="Agente de Ativacao de Leads - Portal BMG",
                 font=("Segoe UI", 10), fg=FG2, bg=BG).pack()
        
        ttk.Separator(self.root).pack(fill="x", padx=24, pady=10)
        
        ff = tk.Frame(self.root, bg=BG)
        ff.pack(fill="both", expand=True, padx=24)
        
        self._sec(ff, "CREDENCIAIS DO PORTAL BMG")
        self.e_user = self._field(ff, "CPF (Usuario):", self.values["BMG_USERNAME"])
        self.e_pass = self._field(ff, "Senha:", self.values["BMG_PASSWORD"], pw=True)
        
        self._sec(ff, "OPENAI API KEY")
        self.e_api = self._field(ff, "API Key:", self.values["OPENAI_API_KEY"], pw=True)
        
        self._sec(ff, "ARQUIVO EXCEL")
        er = tk.Frame(ff, bg=BG)
        er.pack(fill="x", pady=(0, 6))
        tk.Label(er, text="BALDES.xlsx:", font=("Segoe UI", 9), fg=FG, bg=BG,
                 width=12, anchor="w").pack(side="left")
        self.e_excel = tk.Entry(er, font=("Consolas", 10), bg=BG3, fg=FG,
                                insertbackground=FG, relief="flat",
                                highlightthickness=1, highlightcolor=ACCENT,
                                highlightbackground="#3a3f5a")
        self.e_excel.insert(0, self.values["BALDES_PATH"])
        self.e_excel.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 5))
        tk.Button(er, text="...", font=("Segoe UI", 9, "bold"), bg="#3a3f5a",
                  fg=FG, relief="flat", width=4, cursor="hand2",
                  command=self._browse).pack(side="right")
        
        self._sec(ff, "BALDE A PROCESSAR")
        self.e_b1 = self._field(ff, "Nivel 1:", self.values["BALDE_NIVEL_1"])
        self.e_b2 = self._field(ff, "Nivel 2:", self.values["BALDE_NIVEL_2"])
        
        self._sec(ff, "LIMITES")
        lr = tk.Frame(ff, bg=BG)
        lr.pack(fill="x", pady=(0, 6))
        tk.Label(lr, text="Max clientes:", font=("Segoe UI", 9), fg=FG, bg=BG).pack(side="left")
        self.e_mc = tk.Entry(lr, font=("Consolas", 10), bg=BG3, fg=FG,
                             insertbackground=FG, relief="flat", width=6,
                             highlightthickness=1, highlightcolor=ACCENT,
                             highlightbackground="#3a3f5a")
        self.e_mc.insert(0, self.values["MAX_CLIENTS"])
        self.e_mc.pack(side="left", ipady=4, padx=(5, 20))
        tk.Label(lr, text="Sessao (min):", font=("Segoe UI", 9), fg=FG, bg=BG).pack(side="left")
        self.e_mm = tk.Entry(lr, font=("Consolas", 10), bg=BG3, fg=FG,
                             insertbackground=FG, relief="flat", width=6,
                             highlightthickness=1, highlightcolor=ACCENT,
                             highlightbackground="#3a3f5a")
        self.e_mm.insert(0, self.values["MAX_SESSION_MINUTES"])
        self.e_mm.pack(side="left", ipady=4, padx=(5, 0))
        
        self.show_var = tk.BooleanVar(value=False)
        tk.Checkbutton(ff, text="Mostrar senhas", variable=self.show_var,
                       font=("Segoe UI", 9), fg=FG2, bg=BG, selectcolor=BG3,
                       activebackground=BG, command=self._toggle_pw).pack(anchor="w", pady=(5, 0))
        
        ttk.Separator(self.root).pack(fill="x", padx=24, pady=8)
        
        bf = tk.Frame(self.root, bg=BG)
        bf.pack(fill="x", padx=24, pady=(0, 16))
        tk.Button(bf, text="  INICIAR AGENTE  ", font=("Segoe UI", 14, "bold"),
                  bg=GREEN, fg="#fff", relief="flat", cursor="hand2",
                  command=self._start, activebackground="#00e676").pack(
            side="left", fill="x", expand=True, ipady=8, padx=(0, 5))
        tk.Button(bf, text="  SAIR  ", font=("Segoe UI", 12), bg=RED, fg="#fff",
                  relief="flat", cursor="hand2", command=self._cancel,
                  activebackground="#ff8a80").pack(side="right", ipady=8, ipadx=10)
        
        self.root.bind("<Return>", lambda e: self._start())
        self.root.bind("<Escape>", lambda e: self._cancel())
        self.root.protocol("WM_DELETE_WINDOW", self._cancel)
    
    def _set_icon(self):
        try:
            for p in [BASE_DIR / "assets" / "icon.ico", INTERNAL_DIR / "assets" / "icon.ico"]:
                if p.exists():
                    self.root.iconbitmap(str(p))
                    break
        except Exception:
            pass
    
    def _sec(self, parent, text):
        tk.Label(parent, text=text, font=("Segoe UI", 9, "bold"),
                 fg=ACCENT, bg=BG).pack(anchor="w", pady=(10, 3))
    
    def _field(self, parent, label, value="", pw=False):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(0, 5))
        tk.Label(row, text=label, font=("Segoe UI", 9), fg=FG, bg=BG,
                 width=12, anchor="w").pack(side="left")
        e = tk.Entry(row, font=("Consolas", 10), bg=BG3, fg=FG,
                     insertbackground=FG, relief="flat", highlightthickness=1,
                     highlightcolor=ACCENT, highlightbackground="#3a3f5a",
                     show="*" if pw else "")
        e.insert(0, value)
        e.pack(side="left", fill="x", expand=True, ipady=4)
        if pw:
            self._password_entries.append(e)
        return e
    
    def _toggle_pw(self):
        s = "" if self.show_var.get() else "*"
        for e in self._password_entries:
            e.configure(show=s)
    
    def _browse(self):
        fp = filedialog.askopenfilename(title="Selecione BALDES.xlsx",
                                        filetypes=[("Excel", "*.xlsx"), ("Todos", "*.*")])
        if fp:
            self.e_excel.delete(0, "end")
            self.e_excel.insert(0, fp)
    
    def _start(self):
        u = self.e_user.get().strip()
        p = self.e_pass.get().strip()
        if not u:
            messagebox.showwarning("Obrigatorio", "Informe o CPF (usuario).")
            return
        if not p:
            messagebox.showwarning("Obrigatorio", "Informe a senha.")
            return
        self.result = {
            "BMG_USERNAME": u, "BMG_PASSWORD": p,
            "OPENAI_API_KEY": self.e_api.get().strip(),
            "BALDES_PATH": self.e_excel.get().strip(),
            "BALDE_NIVEL_1": self.e_b1.get().strip() or "Credito na Conta",
            "BALDE_NIVEL_2": self.e_b2.get().strip() or "CNC Novo",
            "MAX_CLIENTS": self.e_mc.get().strip() or "100",
            "MAX_SESSION_MINUTES": self.e_mm.get().strip() or "85",
            "HEADLESS": self.values.get("HEADLESS", "false"),
            "SLOW_MO": self.values.get("SLOW_MO", "50"),
            "AGENT_MODE": self.values.get("AGENT_MODE", "supervised"),
        }
        save_env_values(self.result)
        for k, v in self.result.items():
            os.environ[k] = v
        self.root.destroy()
    
    def _cancel(self):
        self.result = None
        self.root.destroy()
    
    def run(self):
        self.root.mainloop()
        return self.result


# =============================================================================
# HANDLER DE LOG QUE ENVIA PARA FILA (GUI le a fila)
# =============================================================================
class QueueLogHandler(logging.Handler):
    def __init__(self, log_queue):
        super().__init__()
        self.log_queue = log_queue
    
    def emit(self, record):
        try:
            msg = self.format(record)
            self.log_queue.put(("log", record.levelno, msg))
        except Exception:
            pass


# =============================================================================
# TELA 2: JANELA PRINCIPAL (logs + controle + aba clientes)
# =============================================================================
class MainWindow:
    """
    Dashboard v7.1 com:
    - Top bar: titulo + status
    - Cards de metricas
    - PAINEL DE CONTROLE com botoes de acao
    - TRES ABAS: Logs | Clientes | BMG Drainer
    - Exportar Excel dos clientes
    - Modo AUTOMATICO por padrao (sessao completa ao iniciar)
    - Botoes sempre disponiveis para intervencao manual
    - NUNCA fecha sozinho
    """
    
    def __init__(self, config: dict, log_queue: queue.Queue, cmd_queue: queue.Queue):
        self.config = config
        self.log_queue = log_queue
        self.cmd_queue = cmd_queue
        self.running = False
        self.agent_thread = None
        self._busy = False
        self._clients_data = []  # Lista de dicts com dados dos clientes
        self._client_counter = 0  # Contador real de clientes
        
        # BMG Drainer
        self._drainer_engine = None
        self._drainer_thread = None
        self._drainer_leads = []  # Leads do drainer
        self._drainer_lead_counter = 0
        self._drainer_accepted_terms = False
        
        self.root = tk.Tk()
        self.root.title("Extrator CNC v7.1")
        
        w, h = 1100, 750
        sx = (self.root.winfo_screenwidth() - w) // 2
        sy = (self.root.winfo_screenheight() - h) // 2
        self.root.geometry(f"{w}x{h}+{sx}+{sy}")
        self.root.configure(bg=BG)
        self.root.minsize(850, 600)
        
        try:
            for p in [BASE_DIR / "assets" / "icon.ico", INTERNAL_DIR / "assets" / "icon.ico"]:
                if p.exists():
                    self.root.iconbitmap(str(p))
                    break
        except Exception:
            pass
        
        # ====== TOP BAR ======
        top = tk.Frame(self.root, bg=BG2, height=70)
        top.pack(fill="x")
        top.pack_propagate(False)
        
        tl = tk.Frame(top, bg=BG2)
        tl.pack(side="left", padx=16, pady=8)
        tk.Label(tl, text="EXTRATOR CNC", font=("Segoe UI", 16, "bold"),
                 fg=ACCENT, bg=BG2).pack(anchor="w")
        tk.Label(tl, text=f"Portal BMG | {config['balde_nivel_1']} > {config['balde_nivel_2']}",
                 font=("Segoe UI", 9), fg=FG2, bg=BG2).pack(anchor="w")
        
        tr = tk.Frame(top, bg=BG2)
        tr.pack(side="right", padx=16, pady=8)
        
        self.lbl_status = tk.Label(tr, text="  AUTOMATICO  ",
                                   font=("Segoe UI", 11, "bold"), fg="#000",
                                   bg=GREEN, relief="flat", padx=8, pady=2)
        self.lbl_status.pack(anchor="e")
        
        self.lbl_info = tk.Label(tr, text=f"Usuario: {config['username'][:8]}***",
                                 font=("Segoe UI", 9), fg=FG2, bg=BG2)
        self.lbl_info.pack(anchor="e")
        
        # ====== CARDS ======
        cards_frame = tk.Frame(self.root, bg=BG)
        cards_frame.pack(fill="x", padx=16, pady=(10, 6))
        
        self.card_fase = self._card(cards_frame, "FASE", "Iniciando...")
        self.card_cliente = self._card(cards_frame, "CLIENTE", "0")
        self.card_total = self._card(cards_frame, "PROCESSADOS", "0")
        self.card_ok = self._card(cards_frame, "SUCESSO", "0")
        self.card_erro = self._card(cards_frame, "ERROS", "0")
        
        # ====== AREA CENTRAL: CONTROLE (esquerda) + TABS (direita) ======
        center = tk.Frame(self.root, bg=BG)
        center.pack(fill="both", expand=True, padx=16, pady=(6, 8))
        
        # --- PAINEL DE CONTROLE (esquerda) ---
        ctrl_frame = tk.Frame(center, bg=BG2, width=200)
        ctrl_frame.pack(side="left", fill="y", padx=(0, 10))
        ctrl_frame.pack_propagate(False)
        
        tk.Label(ctrl_frame, text="CONTROLE",
                 font=("Segoe UI", 10, "bold"), fg=ACCENT, bg=BG2).pack(
            anchor="w", padx=12, pady=(12, 8))
        
        btn_defs = [
            ("sessao",    "SESSAO COMPLETA", "#00c853"),
            ("login",     "FAZER LOGIN",     "#2196f3"),
            ("pular",     "PULAR BIOMETRIA", "#ff9800"),
            ("balde",     "SELECIONAR BALDE","#9c27b0"),
            ("processar", "PROCESSAR CLIENTE","#4caf50"),
            ("popup",     "FECHAR POPUPS",   "#f44336"),
            ("recarregar","RECARREGAR PAG.", "#607d8b"),
            ("screenshot","TIRAR SCREENSHOT","#795548"),
        ]
        
        self.action_buttons = {}
        for cmd_name, label, color in btn_defs:
            btn = tk.Button(
                ctrl_frame, text=f"  {label}  ",
                font=("Segoe UI", 9, "bold"), bg=color, fg="#fff",
                relief="flat", cursor="hand2", anchor="w",
                activebackground=color,
                command=lambda c=cmd_name: self._send_command(c)
            )
            btn.pack(fill="x", padx=12, pady=2, ipady=3)
            self.action_buttons[cmd_name] = btn
        
        tk.Frame(ctrl_frame, bg="#3a3f5a", height=1).pack(fill="x", padx=12, pady=6)
        
        # Botao Exportar Excel
        self.btn_export = tk.Button(
            ctrl_frame, text="  EXPORTAR EXCEL  ",
            font=("Segoe UI", 9, "bold"), bg="#ff6f00", fg="#fff",
            relief="flat", cursor="hand2", anchor="w",
            command=self._export_excel
        )
        self.btn_export.pack(fill="x", padx=12, pady=2, ipady=3)
        
        tk.Frame(ctrl_frame, bg="#3a3f5a", height=1).pack(fill="x", padx=12, pady=6)
        
        self.lbl_cmd_status = tk.Label(ctrl_frame, text="Modo automatico ativado",
                                        font=("Segoe UI", 8), fg=FG2, bg=BG2,
                                        wraplength=176, justify="left")
        self.lbl_cmd_status.pack(anchor="w", padx=12)
        
        # --- ABAS: LOGS + CLIENTES (direita) ---
        right_frame = tk.Frame(center, bg=BG)
        right_frame.pack(side="right", fill="both", expand=True)
        
        # Tab buttons
        tab_bar = tk.Frame(right_frame, bg=BG)
        tab_bar.pack(fill="x")
        
        self.tab_logs_btn = tk.Button(tab_bar, text="  LOGS  ", font=("Segoe UI", 9, "bold"),
                                       bg=ACCENT, fg="#000", relief="flat", cursor="hand2",
                                       command=lambda: self._switch_tab("logs"))
        self.tab_logs_btn.pack(side="left", padx=(0, 2))
        
        self.tab_clients_btn = tk.Button(tab_bar, text="  CLIENTES (0)  ",
                                          font=("Segoe UI", 9, "bold"),
                                          bg=BG3, fg=FG2, relief="flat", cursor="hand2",
                                          command=lambda: self._switch_tab("clients"))
        self.tab_clients_btn.pack(side="left")
        
        self.tab_drainer_btn = tk.Button(tab_bar, text="  BMG DRAINER  ",
                                          font=("Segoe UI", 9, "bold"),
                                          bg=BG3, fg=FG2, relief="flat", cursor="hand2",
                                          command=lambda: self._switch_tab("drainer"))
        self.tab_drainer_btn.pack(side="left", padx=(2, 0))
        
        # Tab: LOGS
        self.tab_logs = tk.Frame(right_frame, bg=BG)
        self.tab_logs.pack(fill="both", expand=True, pady=(4, 0))
        
        self.log_text = scrolledtext.ScrolledText(
            self.tab_logs, font=("Consolas", 9), bg="#0a0d1a", fg="#70789a",
            insertbackground=FG, relief="flat", highlightthickness=1,
            highlightbackground="#252b4a", wrap="word", state="disabled"
        )
        self.log_text.pack(fill="both", expand=True)
        
        self.log_text.tag_configure("INFO", foreground="#70a0d0")
        self.log_text.tag_configure("WARNING", foreground=ORANGE)
        self.log_text.tag_configure("ERROR", foreground=RED)
        self.log_text.tag_configure("CRITICAL", foreground="#ff5252", font=("Consolas", 9, "bold"))
        self.log_text.tag_configure("SUCCESS", foreground=GREEN)
        self.log_text.tag_configure("PHASE", foreground=ACCENT, font=("Consolas", 10, "bold"))
        self.log_text.tag_configure("CMD", foreground="#e040fb", font=("Consolas", 9, "bold"))
        
        # Tab: CLIENTES (hidden initially)
        self.tab_clients = tk.Frame(right_frame, bg=BG)
        
        # Treeview (tabela) para clientes
        cols = ("num", "cpf", "nome", "status", "produtos", "valores")
        self.client_tree = ttk.Treeview(self.tab_clients, columns=cols, show="headings",
                                         height=20)
        self.client_tree.heading("num", text="#")
        self.client_tree.heading("cpf", text="CPF")
        self.client_tree.heading("nome", text="Nome")
        self.client_tree.heading("status", text="Status")
        self.client_tree.heading("produtos", text="Produtos")
        self.client_tree.heading("valores", text="Valores")
        
        self.client_tree.column("num", width=40, anchor="center")
        self.client_tree.column("cpf", width=130)
        self.client_tree.column("nome", width=200)
        self.client_tree.column("status", width=80, anchor="center")
        self.client_tree.column("produtos", width=200)
        self.client_tree.column("valores", width=200)
        
        # Style for dark theme
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#0a0d1a", foreground=FG,
                        fieldbackground="#0a0d1a", font=("Consolas", 9))
        style.configure("Treeview.Heading", background=BG3, foreground=ACCENT,
                        font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", "#2a3050")])
        
        scrollbar = ttk.Scrollbar(self.tab_clients, orient="vertical",
                                   command=self.client_tree.yview)
        self.client_tree.configure(yscrollcommand=scrollbar.set)
        self.client_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Tab: BMG DRAINER (hidden initially)
        self.tab_drainer = tk.Frame(right_frame, bg=BG)
        self._build_drainer_tab()
        
        # ====== BOTTOM BAR ======
        bot = tk.Frame(self.root, bg=BG2, height=50)
        bot.pack(fill="x", side="bottom")
        bot.pack_propagate(False)
        
        self.btn_close = tk.Button(bot, text="  FECHAR TUDO  ",
                                   font=("Segoe UI", 10, "bold"), bg=RED, fg="#fff",
                                   relief="flat", cursor="hand2",
                                   command=self._on_close)
        self.btn_close.pack(side="right", padx=16, pady=8)
        
        self.lbl_time = tk.Label(bot, text="", font=("Segoe UI", 9), fg=FG2, bg=BG2)
        self.lbl_time.pack(side="left", padx=16)
        
        self.lbl_nav_status = tk.Label(bot, text="Navegador: iniciando...",
                                        font=("Segoe UI", 9), fg=FG2, bg=BG2)
        self.lbl_nav_status.pack(side="left", padx=16)
        
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_x)
        
        self.start_time = datetime.now()
        self._poll_queue()
        self._update_time()
    
    def _card(self, parent, title, value):
        f = tk.Frame(parent, bg=BG3, padx=14, pady=8)
        f.pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Label(f, text=title, font=("Segoe UI", 8), fg=FG2, bg=BG3).pack(anchor="w")
        lbl = tk.Label(f, text=value, font=("Segoe UI", 13, "bold"), fg=FG, bg=BG3)
        lbl.pack(anchor="w")
        return lbl
    
    def _show_tooltip(self, event, text):
        self.lbl_cmd_status.configure(text=text)
    
    def _hide_tooltip(self):
        if not self._busy:
            self.lbl_cmd_status.configure(text="Pronto para comandos")
    
    # ---- METODOS DE ABA (TAB) ----
    
    def _switch_tab(self, tab_name):
        """Alterna entre abas LOGS, CLIENTES e DRAINER."""
        # Esconder todas
        for frame in (self.tab_logs, self.tab_clients, self.tab_drainer):
            frame.pack_forget()
        # Reset cores de todos os botoes
        for btn in (self.tab_logs_btn, self.tab_clients_btn, self.tab_drainer_btn):
            btn.configure(bg=BG3, fg=FG2)
        
        # Mostrar a selecionada
        if tab_name == "logs":
            self.tab_logs.pack(fill="both", expand=True, pady=(4, 0))
            self.tab_logs_btn.configure(bg=ACCENT, fg="#000")
        elif tab_name == "clients":
            self.tab_clients.pack(fill="both", expand=True, pady=(4, 0))
            self.tab_clients_btn.configure(bg=ACCENT, fg="#000")
        elif tab_name == "drainer":
            self.tab_drainer.pack(fill="both", expand=True, pady=(4, 0))
            self.tab_drainer_btn.configure(bg=PURPLE, fg="#fff")
    
    def _add_client_row(self, data):
        """Adiciona linha na tabela de clientes e na lista interna.
        
        v6.6: Protecao contra duplicatas — verifica CPF antes de inserir.
        """
        # Extrair dados do dict
        cpf = data.get("cpf", "-")
        
        # v6.6: ANTI-DUPLICATA — se CPF ja existe, ignora
        if cpf and cpf != "-":
            for existing in self._clients_data:
                if existing.get("cpf") == cpf:
                    return  # Ja registrado, pular
        
        self._client_counter += 1
        nome = data.get("nome", "-")
        status = data.get("status", "-")
        
        # Montar produtos e valores como strings
        produtos_list = data.get("produtos", [])
        if isinstance(produtos_list, list):
            prod_names = []
            prod_values = []
            for p in produtos_list:
                if isinstance(p, dict):
                    prod_names.append(p.get("nome", p.get("name", "-")))
                    val = p.get("valor_formatado", p.get("value", "-"))
                    prod_values.append(str(val))
                elif isinstance(p, str):
                    prod_names.append(p)
            produtos_str = "; ".join(prod_names) if prod_names else str(produtos_list)
            valores_str = "; ".join(prod_values) if prod_values else "-"
        else:
            produtos_str = str(produtos_list)
            valores_str = "-"
        
        # Inserir na Treeview
        row_vals = (str(self._client_counter), cpf, nome, status, produtos_str, valores_str)
        tag = "ok" if status in ("simulated", "sucesso", "success") else "err"
        self.client_tree.insert("", "end", values=row_vals, tags=(tag,))
        self.client_tree.tag_configure("ok", foreground=GREEN)
        self.client_tree.tag_configure("err", foreground=ORANGE)
        
        # Guardar na lista interna
        self._clients_data.append({
            "num": self._client_counter,
            "cpf": cpf, "nome": nome, "status": status,
            "produtos": produtos_str, "valores": valores_str,
        })
        
        # Atualizar card CLIENTE e botao da aba
        self.card_cliente.configure(text=str(self._client_counter))
        self.tab_clients_btn.configure(text=f"  CLIENTES ({self._client_counter})  ")
    
    # ================================================================
    # BMG DRAINER — Construir aba completa
    # ================================================================
    def _build_drainer_tab(self):
        """Constroi toda a interface da aba BMG Drainer."""
        parent = self.tab_drainer
        
        # Canvas + Scrollbar para conteudo scrollavel
        canvas = tk.Canvas(parent, bg=BG, highlightthickness=0)
        scrollbar_d = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg=BG)
        
        scroll_frame.bind("<Configure>",
                          lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar_d.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar_d.pack(side="right", fill="y")
        
        # Bind mousewheel
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel, add="+")
        
        # ---- SECAO 1: LOGIN BMG ----
        sec_login = tk.LabelFrame(scroll_frame, text=" LOGIN BMG ",
                                   font=("Segoe UI", 10, "bold"),
                                   fg=ACCENT, bg=BG, labelanchor="nw",
                                   bd=1, relief="groove",
                                   highlightbackground="#3a3f5a")
        sec_login.pack(fill="x", padx=8, pady=(8, 4))
        
        row_user = tk.Frame(sec_login, bg=BG)
        row_user.pack(fill="x", padx=8, pady=(8, 3))
        tk.Label(row_user, text="Usuario:", font=("Segoe UI", 9),
                 fg=FG, bg=BG, width=10, anchor="w").pack(side="left")
        self.dr_user = tk.Entry(row_user, font=("Consolas", 10), bg=BG3, fg=FG,
                                insertbackground=FG, relief="flat",
                                highlightthickness=1, highlightcolor=ACCENT,
                                highlightbackground="#3a3f5a")
        self.dr_user.insert(0, self.config.get("username", ""))
        self.dr_user.pack(side="left", fill="x", expand=True, ipady=3)
        
        row_pass = tk.Frame(sec_login, bg=BG)
        row_pass.pack(fill="x", padx=8, pady=(0, 3))
        tk.Label(row_pass, text="Senha:", font=("Segoe UI", 9),
                 fg=FG, bg=BG, width=10, anchor="w").pack(side="left")
        self.dr_pass = tk.Entry(row_pass, font=("Consolas", 10), bg=BG3, fg=FG,
                                insertbackground=FG, relief="flat", show="*",
                                highlightthickness=1, highlightcolor=ACCENT,
                                highlightbackground="#3a3f5a")
        self.dr_pass.insert(0, self.config.get("password", ""))
        self.dr_pass.pack(side="left", fill="x", expand=True, ipady=3)
        
        self.dr_show_pw = tk.BooleanVar(value=False)
        tk.Button(row_pass, text="O", font=("Segoe UI", 8), bg="#3a3f5a",
                  fg=FG, relief="flat", width=3, cursor="hand2",
                  command=self._dr_toggle_password).pack(side="left", padx=(3, 0))
        
        row_login_btns = tk.Frame(sec_login, bg=BG)
        row_login_btns.pack(fill="x", padx=8, pady=(3, 8))
        
        self.dr_btn_login = tk.Button(row_login_btns, text="  LOGAR  ",
                                       font=("Segoe UI", 9, "bold"), bg=GREEN, fg="#fff",
                                       relief="flat", cursor="hand2",
                                       command=self._dr_do_login)
        self.dr_btn_login.pack(side="left")
        
        self.dr_btn_logout = tk.Button(row_login_btns, text="  DESCONECTAR  ",
                                        font=("Segoe UI", 9, "bold"), bg=RED, fg="#fff",
                                        relief="flat", cursor="hand2", state="disabled",
                                        command=self._dr_do_logout)
        self.dr_btn_logout.pack(side="left", padx=(5, 0))
        
        self.dr_status = tk.Label(row_login_btns, text="  DESCONECTADO  ",
                                   font=("Segoe UI", 9, "bold"), fg="#fff",
                                   bg="#555", padx=6, pady=1)
        self.dr_status.pack(side="right")
        
        # ---- SECAO 2: CAMPANHAS ----
        sec_camp = tk.LabelFrame(scroll_frame, text=" CAMPANHAS DISPONIVEIS ",
                                  font=("Segoe UI", 10, "bold"),
                                  fg=ACCENT, bg=BG, labelanchor="nw",
                                  bd=1, relief="groove",
                                  highlightbackground="#3a3f5a")
        sec_camp.pack(fill="x", padx=8, pady=4)
        
        row_camp_btns = tk.Frame(sec_camp, bg=BG)
        row_camp_btns.pack(fill="x", padx=8, pady=(8, 4))
        
        self.dr_btn_refresh = tk.Button(row_camp_btns, text="  ATUALIZAR LISTA  ",
                                         font=("Segoe UI", 9, "bold"), bg=CYAN, fg="#000",
                                         relief="flat", cursor="hand2", state="disabled",
                                         command=self._dr_refresh_campanhas)
        self.dr_btn_refresh.pack(side="left")
        
        self.dr_btn_sel_all = tk.Button(row_camp_btns, text="Sel. Tudo",
                                         font=("Segoe UI", 8), bg=BG3, fg=FG,
                                         relief="flat", cursor="hand2",
                                         command=lambda: self._dr_select_all(True))
        self.dr_btn_sel_all.pack(side="left", padx=(8, 2))
        
        self.dr_btn_sel_none = tk.Button(row_camp_btns, text="Limpar",
                                          font=("Segoe UI", 8), bg=BG3, fg=FG,
                                          relief="flat", cursor="hand2",
                                          command=lambda: self._dr_select_all(False))
        self.dr_btn_sel_none.pack(side="left")
        
        self.dr_lbl_camp_count = tk.Label(row_camp_btns, text="0 campanhas",
                                           font=("Segoe UI", 8), fg=FG2, bg=BG)
        self.dr_lbl_camp_count.pack(side="right")
        
        # Frame para lista de campanhas com checkboxes
        camp_list_frame = tk.Frame(sec_camp, bg="#0a0d1a")
        camp_list_frame.pack(fill="x", padx=8, pady=(0, 8))
        
        camp_canvas = tk.Canvas(camp_list_frame, bg="#0a0d1a", height=120,
                                highlightthickness=0)
        camp_sb = ttk.Scrollbar(camp_list_frame, orient="vertical",
                                command=camp_canvas.yview)
        self.dr_camp_inner = tk.Frame(camp_canvas, bg="#0a0d1a")
        
        self.dr_camp_inner.bind("<Configure>",
                                lambda e: camp_canvas.configure(scrollregion=camp_canvas.bbox("all")))
        camp_canvas.create_window((0, 0), window=self.dr_camp_inner, anchor="nw")
        camp_canvas.configure(yscrollcommand=camp_sb.set)
        
        camp_canvas.pack(side="left", fill="both", expand=True)
        camp_sb.pack(side="right", fill="y")
        
        self.dr_campanhas_vars = []  # Lista de (BooleanVar, botao_dict)
        self.dr_campanhas_raw = []   # Lista de botao_dict originais
        
        # Placeholder
        self.dr_camp_placeholder = tk.Label(
            self.dr_camp_inner, text="Faca login e clique 'Atualizar Lista'",
            font=("Segoe UI", 9), fg=FG2, bg="#0a0d1a")
        self.dr_camp_placeholder.pack(padx=10, pady=10)
        
        # ---- SECAO 3: CONFIGURACOES ----
        sec_cfg = tk.LabelFrame(scroll_frame, text=" CONFIGURACOES ",
                                 font=("Segoe UI", 10, "bold"),
                                 fg=ACCENT, bg=BG, labelanchor="nw",
                                 bd=1, relief="groove",
                                 highlightbackground="#3a3f5a")
        sec_cfg.pack(fill="x", padx=8, pady=4)
        
        row_cfg1 = tk.Frame(sec_cfg, bg=BG)
        row_cfg1.pack(fill="x", padx=8, pady=(8, 3))
        
        tk.Label(row_cfg1, text="Delay (s):", font=("Segoe UI", 9),
                 fg=FG, bg=BG).pack(side="left")
        self.dr_delay_min = tk.Entry(row_cfg1, font=("Consolas", 10), bg=BG3, fg=FG,
                                      insertbackground=FG, relief="flat", width=4,
                                      highlightthickness=1, highlightcolor=ACCENT,
                                      highlightbackground="#3a3f5a")
        self.dr_delay_min.insert(0, "3")
        self.dr_delay_min.pack(side="left", ipady=2, padx=(3, 0))
        tk.Label(row_cfg1, text="a", font=("Segoe UI", 9),
                 fg=FG2, bg=BG).pack(side="left", padx=3)
        self.dr_delay_max = tk.Entry(row_cfg1, font=("Consolas", 10), bg=BG3, fg=FG,
                                      insertbackground=FG, relief="flat", width=4,
                                      highlightthickness=1, highlightcolor=ACCENT,
                                      highlightbackground="#3a3f5a")
        self.dr_delay_max.insert(0, "8")
        self.dr_delay_max.pack(side="left", ipady=2)
        
        tk.Label(row_cfg1, text="  Salvar a cada:", font=("Segoe UI", 9),
                 fg=FG, bg=BG).pack(side="left", padx=(15, 0))
        self.dr_save_interval = tk.Entry(row_cfg1, font=("Consolas", 10), bg=BG3, fg=FG,
                                          insertbackground=FG, relief="flat", width=5,
                                          highlightthickness=1, highlightcolor=ACCENT,
                                          highlightbackground="#3a3f5a")
        self.dr_save_interval.insert(0, "50")
        self.dr_save_interval.pack(side="left", ipady=2, padx=(3, 0))
        tk.Label(row_cfg1, text="leads", font=("Segoe UI", 9),
                 fg=FG2, bg=BG).pack(side="left", padx=(3, 0))
        
        row_cfg2 = tk.Frame(sec_cfg, bg=BG)
        row_cfg2.pack(fill="x", padx=8, pady=(0, 8))
        
        tk.Label(row_cfg2, text="Pasta destino:", font=("Segoe UI", 9),
                 fg=FG, bg=BG).pack(side="left")
        self.dr_output_dir = tk.Entry(row_cfg2, font=("Consolas", 9), bg=BG3, fg=FG,
                                       insertbackground=FG, relief="flat",
                                       highlightthickness=1, highlightcolor=ACCENT,
                                       highlightbackground="#3a3f5a")
        default_output = str(Path.home() / "Desktop" / "BMG_Leads")
        self.dr_output_dir.insert(0, default_output)
        self.dr_output_dir.pack(side="left", fill="x", expand=True, ipady=2, padx=(3, 3))
        tk.Button(row_cfg2, text="...", font=("Segoe UI", 9, "bold"), bg="#3a3f5a",
                  fg=FG, relief="flat", width=4, cursor="hand2",
                  command=self._dr_browse_output).pack(side="right")
        
        # ---- SECAO 4: CONTROLES ----
        sec_ctrl = tk.Frame(scroll_frame, bg=BG)
        sec_ctrl.pack(fill="x", padx=8, pady=4)
        
        self.dr_btn_start = tk.Button(sec_ctrl, text="  INICIAR DRENAGEM  ",
                                       font=("Segoe UI", 11, "bold"), bg=GREEN, fg="#fff",
                                       relief="flat", cursor="hand2", state="disabled",
                                       command=self._dr_start)
        self.dr_btn_start.pack(side="left", ipady=4)
        
        self.dr_btn_pause = tk.Button(sec_ctrl, text="  PAUSAR  ",
                                       font=("Segoe UI", 10, "bold"), bg=ORANGE, fg="#fff",
                                       relief="flat", cursor="hand2", state="disabled",
                                       command=self._dr_pause)
        self.dr_btn_pause.pack(side="left", padx=(8, 0), ipady=4)
        
        self.dr_btn_stop = tk.Button(sec_ctrl, text="  PARAR  ",
                                      font=("Segoe UI", 10, "bold"), bg=RED, fg="#fff",
                                      relief="flat", cursor="hand2", state="disabled",
                                      command=self._dr_stop)
        self.dr_btn_stop.pack(side="left", padx=(8, 0), ipady=4)
        
        self.dr_btn_export = tk.Button(sec_ctrl, text="  EXPORTAR XLSX  ",
                                        font=("Segoe UI", 9, "bold"), bg="#ff6f00", fg="#fff",
                                        relief="flat", cursor="hand2",
                                        command=self._dr_export_manual)
        self.dr_btn_export.pack(side="right", ipady=4)
        
        # Stats label
        self.dr_lbl_stats = tk.Label(scroll_frame, text="Leads: 0 | Erros: 0 | Filas: 0",
                                      font=("Consolas", 9), fg=FG2, bg=BG)
        self.dr_lbl_stats.pack(fill="x", padx=8, pady=(2, 4))
        
        # ---- SECAO 5: LOG DRAINER ----
        sec_log = tk.LabelFrame(scroll_frame, text=" LOG DRENAGEM ",
                                 font=("Segoe UI", 10, "bold"),
                                 fg=ACCENT, bg=BG, labelanchor="nw",
                                 bd=1, relief="groove",
                                 highlightbackground="#3a3f5a")
        sec_log.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        
        self.dr_log_text = scrolledtext.ScrolledText(
            sec_log, font=("Consolas", 9), bg="#0a0d1a", fg="#70789a",
            insertbackground=FG, relief="flat", highlightthickness=0,
            wrap="word", state="disabled", height=10
        )
        self.dr_log_text.pack(fill="both", expand=True, padx=4, pady=4)
        
        self.dr_log_text.tag_configure("INFO", foreground="#70a0d0")
        self.dr_log_text.tag_configure("WARNING", foreground=ORANGE)
        self.dr_log_text.tag_configure("ERROR", foreground=RED)
        self.dr_log_text.tag_configure("SUCCESS", foreground=GREEN)
        self.dr_log_text.tag_configure("HEADER", foreground=ACCENT,
                                        font=("Consolas", 9, "bold"))
    
    # ================================================================
    # BMG DRAINER — Metodos auxiliares
    # ================================================================
    def _dr_toggle_password(self):
        """Alterna visibilidade da senha do drainer."""
        self.dr_show_pw.set(not self.dr_show_pw.get())
        self.dr_pass.configure(show="" if self.dr_show_pw.get() else "*")
    
    def _dr_browse_output(self):
        """Seleciona pasta de destino dos arquivos."""
        d = filedialog.askdirectory(title="Selecione pasta para salvar leads")
        if d:
            self.dr_output_dir.delete(0, "end")
            self.dr_output_dir.insert(0, d)
    
    def _dr_append_log(self, text, tag="INFO"):
        """Adiciona texto ao log do drainer."""
        self.dr_log_text.configure(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        self.dr_log_text.insert("end", f"[{ts}] {text}\n", tag)
        self.dr_log_text.see("end")
        self.dr_log_text.configure(state="disabled")
    
    def _dr_log_callback(self, msg, level="INFO"):
        """Callback do engine drainer → GUI (thread-safe via after)."""
        def _do():
            tag = level.upper() if level.upper() in ("INFO", "WARNING", "ERROR", "SUCCESS") else "INFO"
            if "===" in msg:
                tag = "HEADER"
            elif "OK" in msg or "sucesso" in msg.lower():
                tag = "SUCCESS"
            self._dr_append_log(msg, tag)
        try:
            self.root.after(0, _do)
        except Exception:
            pass
    
    def _dr_lead_callback(self, lead_dict):
        """Callback quando um lead e extraido (thread-safe)."""
        def _do():
            self._drainer_leads.append(lead_dict)
            self._drainer_lead_counter += 1
            # Atualizar stats
            if self._drainer_engine:
                stats = self._drainer_engine.get_stats_summary()
                self.dr_lbl_stats.configure(text=stats)
            # Atualizar botao da tab
            self.tab_drainer_btn.configure(
                text=f"  BMG DRAINER ({self._drainer_lead_counter})  ")
        try:
            self.root.after(0, _do)
        except Exception:
            pass
    
    def _dr_status_callback(self, status, detail=""):
        """Callback de status do drainer (thread-safe)."""
        def _do():
            color_map = {
                "CONECTADO": GREEN, "LOGANDO": YELLOW, "DRENANDO": GREEN,
                "PAUSADO": ORANGE, "PARADO": RED, "ERRO": RED,
                "ERRO LOGIN": RED, "RENOVANDO": YELLOW,
                "CONCLUIDO": ACCENT, "DESCONECTADO": "#555",
                "BUSCANDO": YELLOW,
            }
            bg_color = color_map.get(status, "#555")
            self.dr_status.configure(text=f"  {status}  ", bg=bg_color)
            if status == "CONECTADO":
                self.dr_btn_login.configure(state="disabled")
                self.dr_btn_logout.configure(state="normal")
                self.dr_btn_refresh.configure(state="normal")
                self.dr_btn_start.configure(state="normal")
            elif status in ("DESCONECTADO", "ERRO LOGIN", "ERRO"):
                self.dr_btn_login.configure(state="normal")
                self.dr_btn_logout.configure(state="disabled")
                self.dr_btn_refresh.configure(state="disabled")
                self.dr_btn_start.configure(state="disabled")
                self.dr_btn_pause.configure(state="disabled")
                self.dr_btn_stop.configure(state="disabled")
            elif status == "DRENANDO":
                self.dr_btn_start.configure(state="disabled")
                self.dr_btn_pause.configure(state="normal")
                self.dr_btn_stop.configure(state="normal")
            elif status == "PAUSADO":
                self.dr_btn_pause.configure(text="  RETOMAR  ")
            elif status in ("PARADO", "CONCLUIDO"):
                self.dr_btn_start.configure(state="normal")
                self.dr_btn_pause.configure(state="disabled", text="  PAUSAR  ")
                self.dr_btn_stop.configure(state="disabled")
        try:
            self.root.after(0, _do)
        except Exception:
            pass
    
    def _dr_show_terms(self) -> bool:
        """Mostra modal de termos de uso. Retorna True se aceito."""
        if self._drainer_accepted_terms:
            return True
        
        terms_text = (
            "TERMOS DE USO — BMG Drainer\n\n"
            "Esta ferramenta automatiza o acesso ao sistema BMG.\n"
            "O uso requer:\n\n"
            "  1. Autorizacao formal por escrito do BMG\n"
            "  2. Conformidade com LGPD para os dados extraidos\n"
            "  3. Os dados sao responsabilidade exclusiva do usuario\n\n"
            "Ao prosseguir, voce declara ter autorizacao e\n"
            "responsabilidade legal pelo uso desta ferramenta."
        )
        
        result = messagebox.askyesno(
            "Termos de Uso — BMG Drainer",
            terms_text + "\n\nVoce aceita os termos?",
            icon="warning"
        )
        
        if result:
            self._drainer_accepted_terms = True
        return result
    
    def _dr_do_login(self):
        """Executa login do drainer em thread separada."""
        if not self._dr_show_terms():
            return
        
        username = self.dr_user.get().strip()
        password = self.dr_pass.get().strip()
        
        if not username:
            messagebox.showwarning("Drainer", "Informe o usuario.")
            return
        if not password:
            messagebox.showwarning("Drainer", "Informe a senha.")
            return
        
        self.dr_btn_login.configure(state="disabled")
        self._dr_append_log("Iniciando login...", "INFO")
        
        def _login_thread():
            try:
                from modules.bmg_drainer import BMGDrainerEngine
            except ImportError as e:
                self._dr_log_callback(f"Erro ao importar drainer: {e}", "ERROR")
                self._dr_status_callback("ERRO", str(e))
                return
            
            if self._drainer_engine is None:
                self._drainer_engine = BMGDrainerEngine()
                self._drainer_engine.log_callback = self._dr_log_callback
                self._drainer_engine.lead_callback = self._dr_lead_callback
                self._drainer_engine.status_callback = self._dr_status_callback
            
            result = self._drainer_engine.login(username, password)
            if not result:
                try:
                    self.root.after(0, lambda: self.dr_btn_login.configure(state="normal"))
                except Exception:
                    pass
        
        t = threading.Thread(target=_login_thread, daemon=True)
        t.start()
    
    def _dr_do_logout(self):
        """Desconecta do BMG."""
        if self._drainer_engine:
            self._drainer_engine.logout()
        self.dr_btn_login.configure(state="normal")
        self.dr_btn_logout.configure(state="disabled")
        self.dr_btn_refresh.configure(state="disabled")
        self.dr_btn_start.configure(state="disabled")
        self._dr_append_log("Desconectado.", "WARNING")
    
    def _dr_refresh_campanhas(self):
        """Busca lista de campanhas em thread."""
        self._dr_append_log("Buscando campanhas...", "INFO")
        self.dr_btn_refresh.configure(state="disabled")
        
        def _refresh_thread():
            if not self._drainer_engine:
                return
            campanhas = self._drainer_engine.get_campanhas()
            self.dr_campanhas_raw = campanhas
            # Atualizar GUI na main thread
            try:
                self.root.after(0, lambda: self._dr_populate_campanhas(campanhas))
            except Exception:
                pass
        
        t = threading.Thread(target=_refresh_thread, daemon=True)
        t.start()
    
    def _dr_populate_campanhas(self, campanhas):
        """Popula lista de campanhas com checkboxes (main thread)."""
        # Limpar antigos
        for widget in self.dr_camp_inner.winfo_children():
            widget.destroy()
        self.dr_campanhas_vars.clear()
        
        if not campanhas:
            tk.Label(self.dr_camp_inner,
                     text="Nenhuma campanha encontrada (tente novamente)",
                     font=("Segoe UI", 9), fg=FG2, bg="#0a0d1a").pack(padx=10, pady=10)
            self.dr_lbl_camp_count.configure(text="0 campanhas")
            self.dr_btn_refresh.configure(state="normal")
            return
        
        for i, camp in enumerate(campanhas):
            var = tk.BooleanVar(value=False)
            tipo_desc = ""
            if isinstance(camp.get("tipo"), dict):
                tipo_desc = camp["tipo"].get("descricao", "")
            label = camp.get("label", f"Fila #{i+1}")
            text = f"[{i+1:03d}] {tipo_desc} > {label}"
            
            cb = tk.Checkbutton(self.dr_camp_inner, text=text,
                                variable=var, font=("Consolas", 9),
                                fg=FG, bg="#0a0d1a", selectcolor=BG3,
                                activebackground="#0a0d1a", activeforeground=FG,
                                anchor="w")
            cb.pack(fill="x", padx=4, pady=1)
            self.dr_campanhas_vars.append((var, camp))
        
        self.dr_lbl_camp_count.configure(text=f"{len(campanhas)} campanhas")
        self.dr_btn_refresh.configure(state="normal")
        self._dr_append_log(f"{len(campanhas)} campanhas carregadas", "SUCCESS")
    
    def _dr_select_all(self, select: bool):
        """Seleciona ou limpa todas as campanhas."""
        for var, _ in self.dr_campanhas_vars:
            var.set(select)
    
    def _dr_start(self):
        """Inicia drenagem em thread separada."""
        # Coletar filas selecionadas
        filas = [camp for var, camp in self.dr_campanhas_vars if var.get()]
        if not filas:
            messagebox.showwarning("Drainer", "Selecione pelo menos uma campanha.")
            return
        
        if not self._drainer_engine or not self._drainer_engine._logged_in:
            messagebox.showwarning("Drainer", "Faca login antes de iniciar.")
            return
        
        # Configurar engine
        try:
            self._drainer_engine.delay_min = float(self.dr_delay_min.get() or "3")
            self._drainer_engine.delay_max = float(self.dr_delay_max.get() or "8")
            self._drainer_engine.save_interval = int(self.dr_save_interval.get() or "50")
        except ValueError:
            pass
        
        output_dir = self.dr_output_dir.get().strip()
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            self._drainer_engine.output_dir = output_dir
        
        self._dr_append_log(f"Iniciando drenagem de {len(filas)} fila(s)...", "HEADER")
        
        # Iniciar thread
        self._drainer_thread = threading.Thread(
            target=self._drainer_engine.drain_filas,
            args=(filas,),
            daemon=True
        )
        self._drainer_thread.start()
    
    def _dr_pause(self):
        """Pausa/retoma drenagem."""
        if not self._drainer_engine:
            return
        if self._drainer_engine.is_paused:
            self._drainer_engine.resume()
            self.dr_btn_pause.configure(text="  PAUSAR  ")
        else:
            self._drainer_engine.pause()
            self.dr_btn_pause.configure(text="  RETOMAR  ")
    
    def _dr_stop(self):
        """Para drenagem."""
        if self._drainer_engine:
            self._drainer_engine.stop()
    
    def _dr_export_manual(self):
        """Exporta leads do drainer manualmente."""
        if not self._drainer_leads:
            messagebox.showinfo("Drainer", "Nenhum lead para exportar.")
            return
        
        fp = filedialog.asksaveasfilename(
            title="Salvar Leads",
            defaultextension=".xlsx",
            initialfile=f"BMG_Drainer_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
            filetypes=[("Excel", "*.xlsx"), ("CSV", "*.csv"), ("Todos", "*.*")]
        )
        if not fp:
            return
        
        if self._drainer_engine:
            if self._drainer_engine.export_manual(fp):
                messagebox.showinfo("Exportar",
                                    f"Exportado com sucesso!\n{len(self._drainer_leads)} leads\n{fp}")
            else:
                messagebox.showerror("Erro", "Falha ao exportar.")
        else:
            messagebox.showwarning("Drainer", "Engine nao inicializado.")
    
    def _export_excel(self):
        """Exporta dados dos clientes para Excel (.xlsx)."""
        if not self._clients_data:
            messagebox.showinfo("Exportar", "Nenhum cliente para exportar.")
            return
        
        try:
            fp = filedialog.asksaveasfilename(
                title="Salvar Excel",
                defaultextension=".xlsx",
                initialfile=f"clientes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                filetypes=[("Excel", "*.xlsx"), ("Todos", "*.*")]
            )
            if not fp:
                return
            
            try:
                import openpyxl
            except ImportError:
                messagebox.showerror("Erro", "Pacote openpyxl nao encontrado.\nInstale: pip install openpyxl")
                return
            
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Clientes"
            
            # Header
            headers = ["#", "CPF", "Nome", "Status", "Produtos", "Valores"]
            for col, h in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=h)
                cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
                cell.fill = openpyxl.styles.PatternFill(start_color="2196F3",
                                                         end_color="2196F3",
                                                         fill_type="solid")
            
            # Dados
            for i, cli in enumerate(self._clients_data, 2):
                ws.cell(row=i, column=1, value=cli["num"])
                ws.cell(row=i, column=2, value=cli["cpf"])
                ws.cell(row=i, column=3, value=cli["nome"])
                ws.cell(row=i, column=4, value=cli["status"])
                ws.cell(row=i, column=5, value=cli["produtos"])
                ws.cell(row=i, column=6, value=cli["valores"])
            
            # Ajustar larguras
            ws.column_dimensions['A'].width = 6
            ws.column_dimensions['B'].width = 18
            ws.column_dimensions['C'].width = 30
            ws.column_dimensions['D'].width = 14
            ws.column_dimensions['E'].width = 40
            ws.column_dimensions['F'].width = 40
            
            wb.save(fp)
            self._append_log(f">>> Excel exportado: {fp}", "SUCCESS")
            messagebox.showinfo("Exportar", f"Arquivo salvo com sucesso!\n{fp}")
        except Exception as e:
            self._append_log(f">>> Erro ao exportar Excel: {e}", "ERROR")
            messagebox.showerror("Erro", f"Erro ao exportar:\n{e}")
    
    def _send_command(self, cmd_name):
        """Envia comando para a thread do agente."""
        if self._busy:
            self._append_log(f">>> Aguarde... comando anterior em execucao", "WARNING")
            return
        
        self._busy = True
        self._set_buttons_state("disabled")
        self.lbl_cmd_status.configure(text=f"Executando: {cmd_name.upper()}...")
        self._append_log(f">>> COMANDO: {cmd_name.upper()}", "CMD")
        
        # Enviar para a thread do agente
        self.cmd_queue.put(cmd_name)
    
    def _set_buttons_state(self, state):
        for btn in self.action_buttons.values():
            btn.configure(state=state)
    
    def _on_command_done(self, result_text):
        """Chamado quando um comando termina."""
        self._busy = False
        self._set_buttons_state("normal")
        self.lbl_cmd_status.configure(text="Pronto para comandos")
        if result_text:
            self._append_log(f">>> Resultado: {result_text}", "SUCCESS")
    
    def _on_command_error(self, error_text):
        """Chamado quando um comando falha."""
        self._busy = False
        self._set_buttons_state("normal")
        self.lbl_cmd_status.configure(text="ERRO - Tente outro comando")
        if error_text:
            self._append_log(f">>> ERRO: {error_text}", "ERROR")
    
    def _append_log(self, text, tag="INFO"):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text + "\n", tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
    
    def _poll_queue(self):
        """Le mensagens da fila de log e exibe na GUI."""
        try:
            while True:
                msg_type, level, text = self.log_queue.get_nowait()
                
                if msg_type == "log":
                    if level >= logging.CRITICAL:
                        tag = "CRITICAL"
                    elif level >= logging.ERROR:
                        tag = "ERROR"
                    elif level >= logging.WARNING:
                        tag = "WARNING"
                    else:
                        tag = "INFO"
                    
                    txt_lower = text.lower()
                    if "fase" in txt_lower or "====" in text:
                        tag = "PHASE"
                    elif "sucesso" in txt_lower or "ok!" in txt_lower:
                        tag = "SUCCESS"
                    
                    self._append_log(text, tag)
                    self._parse_log_for_cards(text)
                    
                    # Detectar ClientResult em logs para captura
                    if "ClientResult(" in text:
                        try:
                            parsed = _parse_client_result_str(text)
                            if parsed and parsed.get("cpf", "-") != "-":
                                self._add_client_row(parsed)
                        except Exception:
                            pass
                
                elif msg_type == "cmd_done":
                    # Comando concluido com sucesso
                    self._on_command_done(text)
                
                elif msg_type == "cmd_error":
                    # Comando falhou
                    self._on_command_error(text)
                
                elif msg_type == "status":
                    self._set_status(text, level)
                
                elif msg_type == "client_data":
                    # Dados de um cliente processado
                    try:
                        if isinstance(text, dict):
                            self._add_client_row(text)
                        elif isinstance(text, str):
                            # Tentar parsear string como resultado
                            self._add_client_row({"cpf": text, "nome": "-", "status": "-", "produtos": []})
                    except Exception:
                        pass
                
                elif msg_type == "nav_status":
                    self.lbl_nav_status.configure(text=f"Navegador: {text}")
                
                elif msg_type == "done":
                    self._on_agent_done(text)
                
        except queue.Empty:
            pass
        
        if self.root.winfo_exists():
            self.root.after(100, self._poll_queue)
    
    def _parse_log_for_cards(self, text):
        tl = text.lower()
        
        # ---- FASE ----
        if "fase 1" in tl or ("login" in tl and "iniciando" in tl):
            self.card_fase.configure(text="Login")
            self.lbl_status.configure(text="  LOGIN  ", bg=YELLOW)
        elif "fase 2" in tl or "biometr" in tl:
            self.card_fase.configure(text="Biometria")
        elif "fase 3" in tl or ("balde" in tl and "selecionar" in tl):
            self.card_fase.configure(text="Sel. Balde")
        elif "fase 4" in tl or "sessao de ativacao" in tl:
            self.card_fase.configure(text="Processando")
            self.lbl_status.configure(text="  EXECUTANDO  ", bg=GREEN)
        
        # ---- CLIENTE (formato "cliente X/Y") ----
        if "cliente " in tl and "/" in text:
            try:
                for part in text.split():
                    if "/" in part and part.replace("/", "").isdigit():
                        self.card_cliente.configure(text=part)
                        num = int(part.split("/")[0])
                        self.card_total.configure(text=str(num - 1))
                        break
            except Exception:
                pass
        
        # ---- CLIENTE PROCESSADO ----
        # Detecta "Cliente processado em Xs" nos logs
        if "cliente processado" in tl:
            try:
                cur_total = int(self.card_total.cget("text") or "0")
                self.card_total.configure(text=str(cur_total + 1))
            except Exception:
                self.card_total.configure(text="1")
        
        # ---- SUCESSO (varios formatos) ----
        if "sucesso:" in tl:
            try:
                for part in text.split():
                    if part.isdigit():
                        self.card_ok.configure(text=part)
                        break
            except Exception:
                pass
        
        # Detectar status simulated / success como sucesso
        if ("status: simulated" in tl or "status: success" in tl or
                "desistencia confirmada" in tl):
            try:
                cur_ok = int(self.card_ok.cget("text") or "0")
                self.card_ok.configure(text=str(cur_ok + 1))
            except Exception:
                self.card_ok.configure(text="1")
        
        # ---- ERROS ----
        if "erro" in tl and ("encontrado" in tl or "fatal" in tl or "credenciais" in tl):
            try:
                cur = int(self.card_erro.cget("text") or "0")
                self.card_erro.configure(text=str(cur + 1))
            except Exception:
                self.card_erro.configure(text="1")
        
        if "status: error" in tl or "status: failed" in tl:
            try:
                cur = int(self.card_erro.cget("text") or "0")
                self.card_erro.configure(text=str(cur + 1))
            except Exception:
                self.card_erro.configure(text="1")
        
        # ---- CONCLUSAO ----
        if "resumo da sessao" in tl or "resumo:" in tl:
            self.card_fase.configure(text="Concluido")
            self.lbl_status.configure(text="  CONCLUIDO  ", bg=GREEN)
        
        if "login ok" in tl or "login concluido" in tl:
            self.card_fase.configure(text="Login OK")
            self.lbl_status.configure(text="  CONECTADO  ", bg=GREEN)
        
        if "navegador iniciado" in tl:
            self.lbl_status.configure(text="  NAVEGADOR OK  ", bg=ACCENT)
    
    def _set_status(self, text, color_code=0):
        colors = {0: YELLOW, 1: GREEN, 2: RED, 3: ORANGE}
        self.lbl_status.configure(text=f"  {text}  ",
                                  bg=colors.get(color_code, YELLOW))
    
    def _on_agent_done(self, summary_text):
        """Agente terminou — mas NAO fecha. Botoes continuam disponiveis."""
        self._busy = False
        self._set_buttons_state("normal")
        self.lbl_status.configure(text="  PRONTO  ", bg=GREEN)
        self.card_fase.configure(text="Pronto")
        self.lbl_cmd_status.configure(text="Pronto para novo comando")
        self._append_log("", "INFO")
        self._append_log("=" * 55, "PHASE")
        self._append_log("  AGENTE PRONTO — Escolha um comando ou feche", "SUCCESS")
        self._append_log("=" * 55, "PHASE")
        if summary_text:
            self._append_log(summary_text, "SUCCESS")
    
    def _update_time(self):
        elapsed = datetime.now() - self.start_time
        mins = int(elapsed.total_seconds() // 60)
        secs = int(elapsed.total_seconds() % 60)
        self.lbl_time.configure(text=f"Tempo: {mins:02d}:{secs:02d}")
        if self.root.winfo_exists():
            self.root.after(1000, self._update_time)
    
    def _on_close_x(self):
        """Fechar pelo X — pede confirmacao se navegador ativo."""
        if self._busy:
            if not messagebox.askyesno("Fechar", "Um comando esta em execucao.\nDeseja fechar mesmo assim?"):
                return
        self.cmd_queue.put("quit")
        self.root.after(1500, self.root.destroy)
    
    def _on_close(self):
        """Botao FECHAR TUDO."""
        self.cmd_queue.put("quit")
        self.root.after(1500, self.root.destroy)
    
    def run(self):
        self.root.mainloop()


# =============================================================================
# HELPER: Extrair e enviar dados de cliente para GUI
# =============================================================================
def _send_client_data(result, log_queue, logger):
    """Extrai dados de um ClientResult e envia para a GUI via fila."""
    try:
        if result is None:
            return
        
        client_dict = {}
        
        # result pode ser ClientResult (object) ou dict ou string
        if hasattr(result, 'cpf'):
            # ClientResult object
            client_dict = {
                "cpf": getattr(result, 'cpf', '-'),
                "nome": getattr(result, 'nome', '-'),
                "status": getattr(result, 'status', '-'),
                "produtos": [],
            }
            # Extrair produtos
            prods = getattr(result, 'produtos', []) or []
            for p in prods:
                if hasattr(p, 'nome'):
                    client_dict["produtos"].append({
                        "nome": getattr(p, 'nome', getattr(p, 'name', '-')),
                        "valor_formatado": getattr(p, 'valor_formatado', getattr(p, 'value', '-')),
                    })
                elif isinstance(p, dict):
                    client_dict["produtos"].append(p)
        elif isinstance(result, dict):
            client_dict = {
                "cpf": result.get("cpf", "-"),
                "nome": result.get("nome", result.get("name", "-")),
                "status": result.get("status", "-"),
                "produtos": result.get("produtos", result.get("products", [])),
            }
        elif isinstance(result, str):
            # Tentar parsear de string de log
            # "ClientResult(success=True, cpf='706.430.917-34', nome='EDSON...', ...)"
            client_dict = _parse_client_result_str(result)
        else:
            return
        
        # v6.6-fix: Rejeitar CPF vazio, "-", None ou whitespace
        cpf_val = (client_dict or {}).get("cpf", "") or ""
        if client_dict and cpf_val.strip() and cpf_val.strip() != "-":
            log_queue.put(("client_data", 0, client_dict))
    except Exception as e:
        if logger:
            logger.warning(f"Erro ao enviar dados do cliente para GUI: {e}")


def _parse_client_result_str(text):
    """Tenta extrair CPF, nome, status de uma string de ClientResult."""
    import re
    result = {"cpf": "-", "nome": "-", "status": "-", "produtos": []}
    
    # cpf='706.430.917-34'
    cpf_m = re.search(r"cpf='([^']+)'", text)
    if cpf_m:
        result["cpf"] = cpf_m.group(1)
    
    # nome='EDSON ALMEIDA GOMES'
    nome_m = re.search(r"nome='([^']+)'", text)
    if nome_m:
        result["nome"] = nome_m.group(1)
    
    # status='simulated'
    status_m = re.search(r"status='([^']+)'", text)
    if status_m:
        result["status"] = status_m.group(1)
    
    # Extrair produtos do texto (simplificado)
    prod_matches = re.findall(r"ProductInfo\(nome='([^']*)'.*?valor_formatado='([^']*)'", text)
    for pname, pval in prod_matches:
        result["produtos"].append({"nome": pname, "valor_formatado": pval})
    
    return result


# =============================================================================
# THREAD DO AGENTE — Loop de comandos
# =============================================================================
def run_agent_thread(config: dict, log_queue: queue.Queue,
                     cmd_queue: queue.Queue, main_window: MainWindow):
    """
    Thread separada que:
    1. Inicializa Playwright + componentes
    2. Fica num LOOP infinito esperando comandos da GUI
    3. Executa o comando pedido
    4. Reporta resultado de volta para a GUI
    5. NUNCA termina sozinha (exceto 'quit')
    """
    
    async def _agent_loop():
        # ---- Configurar logging ----
        log_file = str(LOGS_DIR / f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
        
        logger = logging.getLogger("agent.main")
        logger.setLevel(logging.INFO)
        logger.handlers.clear()
        
        gui_handler = QueueLogHandler(log_queue)
        gui_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s",
                                                    datefmt="%H:%M:%S"))
        logger.addHandler(gui_handler)
        
        try:
            file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
            file_handler.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S"))
            logger.addHandler(file_handler)
        except Exception:
            pass
        
        for name in ["agent", "agent.flow", "agent.vision", "agent.excel",
                      "agent.anti", "agent.rules", "agent.learning",
                      "agent.bmg_flow"]:
            sub = logging.getLogger(name)
            sub.setLevel(logging.INFO)
            if not any(isinstance(h, QueueLogHandler) for h in sub.handlers):
                sub.addHandler(gui_handler)
        
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        if not any(isinstance(h, QueueLogHandler) for h in root_logger.handlers):
            root_logger.addHandler(gui_handler)
        
        logger.info(f"Inicio: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        logger.info(f"Diretorio: {BASE_DIR}")
        logger.info(f"Usuario: {config['username'][:8]}***")
        logger.info(f"Balde: {config['balde_nivel_1']} -> {config['balde_nivel_2']}")
        
        # ---- Importar modulos ----
        try:
            from playwright.async_api import async_playwright
            from modules.vision_module import VisionModule
            from modules.excel_manager import ExcelManager
            from modules.bmg_flow_executor import BMGFlowExecutor
            from modules.anti_detection import AntiDetection, HumanProfile
            from rules.rule_engine import RuleEngine
            from modules.learning_engine import LearningEngine
            from modules.agent_brain import AgentBrain
        except ImportError as e:
            logger.error(f"Modulo nao encontrado: {e}")
            log_queue.put(("cmd_error", 0, f"Modulo {e} nao encontrado"))
            log_queue.put(("done", 0, f"Erro: modulo {e}"))
            return
        
        # ---- Inicializar componentes ----
        logger.info("Inicializando componentes...")
        
        baldes_path = config["baldes_path"]
        excel = ExcelManager(baldes_path)
        if os.path.exists(baldes_path):
            excel.create_backup()
        
        vision = VisionModule(api_key=config["openai_api_key"],
                              screenshot_dir=str(SCREENSHOTS_DIR))
        
        rules = RuleEngine()
        stats = rules.get_stats()
        logger.info(f"Motor de regras: {stats['total_rules']} regras")
        
        # v6.6: LEARNING ENGINE — aprendizado persistente
        learning = LearningEngine(data_dir=str(BASE_DIR / "data"))
        logger.info(learning.get_intelligence_summary())
        
        # v7.0: AGENT BRAIN — cerebro autonomo (3 niveis: DOM→Memoria→GPT)
        brain = AgentBrain(data_dir=str(BASE_DIR / "data"), learning_engine=learning)
        logger.info(f"[v7.1] AgentBrain v{brain.VERSION} inicializado")
        logger.info(f"[v7.1] {len(brain.SERGIO_RULES)} regras Sergio | "
                     f"{len(brain.memory.get('situacoes', {}))} situacoes memorizadas | "
                     f"{len(brain.memory.get('regras_aprendidas', []))} regras aprendidas")
        
        profile = HumanProfile(typing_speed_wpm=45, typing_variance=0.3,
                               mouse_speed=1.0, pause_between_actions=(0.5, 2.0),
                               error_probability=0.01)
        anti = AntiDetection(profile=profile)
        
        # ---- Iniciar Playwright ----
        logger.info("Iniciando navegador...")
        pw = await async_playwright().start()
        browser = None
        context = None
        page = None
        flow = None
        
        try:
            launch_args = {
                "headless": config["headless"],
                "slow_mo": config["slow_mo"],
                "args": anti.get_browser_args(),
            }
            
            chromium_exe = find_chromium_executable()
            if chromium_exe:
                launch_args["executable_path"] = chromium_exe
                logger.info(f"Browser: {Path(chromium_exe).name}")
            
            browser = await pw.chromium.launch(**launch_args)
            
            context_opts = anti.get_context_options()
            context_opts["ignore_https_errors"] = True
            context = await browser.new_context(**context_opts)
            await context.add_init_script(anti.get_init_script())
            
            page = await context.new_page()
            logger.info("Navegador iniciado com anti-deteccao")
            log_queue.put(("nav_status", 0, "conectado"))
            
            flow = BMGFlowExecutor(page=page, vision_module=vision,
                                   excel_manager=excel, rule_engine=rules,
                                   config=config, anti_detection=anti,
                                   learning_engine=learning,
                                   agent_brain=brain)
            
            # v6.6: CALLBACK — envia dados de cada cliente em TEMPO REAL para GUI
            def _on_client_done(result):
                """Callback chamado pelo BMGFlowExecutor apos cada cliente."""
                _send_client_data(result, log_queue, logger)
            
            flow.set_client_callback(_on_client_done)
            
            main_window.running = True
            
            logger.info("=" * 55)
            logger.info("  NAVEGADOR PRONTO — Iniciando sessao automatica (v7.1)...")
            logger.info("=" * 55)
            log_queue.put(("cmd_done", 0, "Navegador pronto. Iniciando modo automatico..."))
            
            # AUTO-START: Envia comando sessao automaticamente
            import time
            time.sleep(2)  # Pequena pausa para GUI estabilizar
            cmd_queue.put("sessao")
            logger.info(">>> MODO AUTOMATICO: sessao completa iniciada automaticamente")
            
        except Exception as e:
            logger.critical(f"Erro ao iniciar navegador: {e}")
            log_queue.put(("cmd_error", 0, f"Navegador: {e}"))
            log_queue.put(("nav_status", 0, "ERRO"))
            # Nao retorna — fica no loop para tentar de novo se necessario
        
        # ============================================================
        # LOOP PRINCIPAL — Espera comandos da GUI
        # ============================================================
        while True:
            try:
                # Esperar comando (timeout para nao travar)
                try:
                    cmd = await asyncio.get_event_loop().run_in_executor(
                        None, lambda: cmd_queue.get(timeout=0.5)
                    )
                except queue.Empty:
                    continue
                
                if cmd == "quit":
                    logger.info("Encerrando agente...")
                    break
                
                # Verificar se browser ainda esta vivo
                if flow is None or browser is None or not browser.is_connected():
                    logger.error("Navegador nao esta conectado!")
                    log_queue.put(("cmd_error", 0, "Navegador desconectado. Feche e reabra."))
                    continue
                
                # ---- EXECUTAR COMANDO ----
                logger.info(f"--- Executando: {cmd.upper()} ---")
                
                if cmd == "login":
                    try:
                        result = await flow.execute_login()
                        if result:
                            log_queue.put(("cmd_done", 0, "Login realizado com sucesso!"))
                        else:
                            log_queue.put(("cmd_error", 0, "Login falhou. Verifique credenciais."))
                    except Exception as e:
                        logger.error(f"Erro no login: {e}")
                        log_queue.put(("cmd_error", 0, f"Login: {e}"))
                
                elif cmd == "pular":
                    try:
                        result = await flow.skip_biometric()
                        if result:
                            log_queue.put(("cmd_done", 0, "Biometria pulada!"))
                        else:
                            log_queue.put(("cmd_error", 0, "Nao encontrou botao pular."))
                    except Exception as e:
                        logger.error(f"Erro pular biometria: {e}")
                        log_queue.put(("cmd_error", 0, f"Pular: {e}"))
                
                elif cmd == "balde":
                    try:
                        result = await flow.select_balde(
                            config["balde_nivel_1"], config["balde_nivel_2"]
                        )
                        if result:
                            log_queue.put(("cmd_done", 0, "Balde selecionado!"))
                        else:
                            log_queue.put(("cmd_error", 0, "Nao conseguiu selecionar balde."))
                    except Exception as e:
                        logger.error(f"Erro selecionar balde: {e}")
                        log_queue.put(("cmd_error", 0, f"Balde: {e}"))
                
                elif cmd == "processar":
                    try:
                        result = await flow.process_current_client()
                        # Enviar dados do cliente para GUI
                        _send_client_data(result, log_queue, logger)
                        log_queue.put(("cmd_done", 0, f"Cliente processado: {result}"))
                    except Exception as e:
                        logger.error(f"Erro processar cliente: {e}")
                        log_queue.put(("cmd_error", 0, f"Processar: {e}"))
                
                elif cmd == "popup":
                    try:
                        closed = await flow._close_bmg_known_popups()
                        if closed > 0:
                            log_queue.put(("cmd_done", 0, f"{closed} popup(s) fechado(s)!"))
                        else:
                            # Tentar estrategias genericas
                            closed2 = await flow._close_all_popups()
                            if closed2 > 0:
                                log_queue.put(("cmd_done", 0, f"{closed2} popup(s) fechado(s) (generico)!"))
                            else:
                                log_queue.put(("cmd_done", 0, "Nenhum popup encontrado."))
                    except Exception as e:
                        logger.error(f"Erro fechar popups: {e}")
                        log_queue.put(("cmd_error", 0, f"Popup: {e}"))
                
                elif cmd == "recarregar":
                    try:
                        await page.reload(wait_until="networkidle", timeout=30000)
                        log_queue.put(("cmd_done", 0, "Pagina recarregada!"))
                    except Exception as e:
                        logger.error(f"Erro recarregar: {e}")
                        log_queue.put(("cmd_error", 0, f"Recarregar: {e}"))
                
                elif cmd == "screenshot":
                    try:
                        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                        ss_path = str(SCREENSHOTS_DIR / f"manual_{ts}.png")
                        await page.screenshot(path=ss_path, full_page=True)
                        logger.info(f"Screenshot salvo: {ss_path}")
                        log_queue.put(("cmd_done", 0, f"Screenshot: {ss_path}"))
                    except Exception as e:
                        logger.error(f"Erro screenshot: {e}")
                        log_queue.put(("cmd_error", 0, f"Screenshot: {e}"))
                
                elif cmd == "sessao":
                    try:
                        logger.info("=" * 55)
                        logger.info("  SESSAO COMPLETA — Modo automatico (v7.1)")
                        logger.info("=" * 55)
                        log_queue.put(("status", 1, "EXECUTANDO"))
                        
                        summary = await flow.execute_full_session(
                            nivel_1=config["balde_nivel_1"],
                            nivel_2=config["balde_nivel_2"],
                            max_clients=config["max_clients"],
                        )
                        
                        # v6.6: Os dados ja foram enviados em TEMPO REAL via callback
                        # Mas como fallback, verificamos se ficou algo pendente
                        client_results = summary.get("client_results", [])
                        if not client_results:
                            # Fallback: tentar chave "results" (compatibilidade)
                            client_results = summary.get("results", [])
                        
                        # Enviar qualquer resultado que o callback pode ter perdido
                        for cr in client_results:
                            _send_client_data(cr, log_queue, logger)
                        
                        resume = (
                            f"Processados: {summary.get('total_processed', 0)} | "
                            f"Sucesso: {summary.get('success', 0)} | "
                            f"Erros: {summary.get('errors', 0)} | "
                            f"Duracao: {summary.get('duration_formatted', '?')}"
                        )
                        logger.info("=" * 55)
                        logger.info("  RESUMO: " + resume)
                        logger.info("=" * 55)
                        log_queue.put(("cmd_done", 0, resume))
                    except Exception as e:
                        logger.error(f"Erro sessao completa: {e}")
                        log_queue.put(("cmd_error", 0, f"Sessao: {e}"))
                
                else:
                    logger.warning(f"Comando desconhecido: {cmd}")
                    log_queue.put(("cmd_error", 0, f"Comando desconhecido: {cmd}"))
            
            except Exception as loop_err:
                logger.error(f"Erro no loop: {loop_err}")
                log_queue.put(("cmd_error", 0, f"Loop: {loop_err}"))
        
        # ---- Limpeza ao sair do loop ----
        logger.info("Encerrando...")
        try:
            if browser and browser.is_connected():
                await browser.close()
            await pw.stop()
            logger.info("Navegador fechado.")
        except Exception:
            pass
        log_queue.put(("nav_status", 0, "desconectado"))
    
    # Rodar o asyncio loop
    try:
        asyncio.run(_agent_loop())
    except Exception as e:
        log_queue.put(("log", logging.CRITICAL, f"Erro fatal: {e}"))
        log_queue.put(("done", 0, f"Erro fatal: {e}"))


# =============================================================================
# MAIN
# =============================================================================
def main():
    # TELA 1: Configuracao
    gui = ConfigWindow()
    gui_values = gui.run()
    
    if gui_values is None:
        return
    
    config = build_config(gui_values)
    
    # Filas de comunicacao
    log_queue = queue.Queue()   # agente -> GUI (logs, status)
    cmd_queue = queue.Queue()   # GUI -> agente (comandos)
    
    # TELA 2: Janela principal com controle manual
    main_win = MainWindow(config, log_queue, cmd_queue)
    
    # Iniciar agente em thread daemon
    agent_thread = threading.Thread(
        target=run_agent_thread,
        args=(config, log_queue, cmd_queue, main_win),
        daemon=True
    )
    agent_thread.start()
    main_win.agent_thread = agent_thread
    
    # GUI roda na main thread (bloqueia ate fechar)
    main_win.run()


if __name__ == "__main__":
    main()
