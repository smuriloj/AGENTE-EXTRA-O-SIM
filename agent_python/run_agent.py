"""
=============================================================================
  EXTRATOR CNC v6.5d - Desktop 100% GUI com CONTROLE MANUAL
=============================================================================
  - Tela 1: Login/credenciais
  - Tela 2: Dashboard com logs + BOTOES DE CONTROLE
  - Botoes: LOGIN, PULAR BIOMETRIA, SELECIONAR BALDE, PROCESSAR,
            FECHAR POPUPS, RECARREGAR, SESSAO COMPLETA
  - NUNCA fecha sozinho — sempre espera comando do usuario
  - Zero janela CMD (console=False no .spec)
=============================================================================
"""

import asyncio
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


# =============================================================================
# TELA 1: CONFIGURACAO (Login/Senha)
# =============================================================================
class ConfigWindow:
    def __init__(self):
        self.result = None
        self.values = load_env_values()
        
        self.root = tk.Tk()
        self.root.title("Extrator CNC v6.5d")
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
# TELA 2: JANELA PRINCIPAL (logs + status + CONTROLE MANUAL)
# =============================================================================
class MainWindow:
    """
    Dashboard com:
    - Top bar: titulo + status
    - Cards de metricas
    - PAINEL DE CONTROLE com botoes de acao
    - Area de logs em tempo real
    - Bottom bar: timer + fechar
    
    O agente NUNCA fecha sozinho. Apos erro ou conclusao,
    os botoes ficam disponiveis para retry.
    """
    
    def __init__(self, config: dict, log_queue: queue.Queue, cmd_queue: queue.Queue):
        self.config = config
        self.log_queue = log_queue
        self.cmd_queue = cmd_queue
        self.running = False
        self.agent_thread = None
        self._busy = False  # True enquanto um comando esta executando
        
        self.root = tk.Tk()
        self.root.title("Extrator CNC v6.5d - Controle Manual")
        
        w, h = 1050, 720
        sx = (self.root.winfo_screenwidth() - w) // 2
        sy = (self.root.winfo_screenheight() - h) // 2
        self.root.geometry(f"{w}x{h}+{sx}+{sy}")
        self.root.configure(bg=BG)
        self.root.minsize(800, 550)
        
        # Icon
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
        
        self.lbl_status = tk.Label(tr, text="  AGUARDANDO  ",
                                   font=("Segoe UI", 11, "bold"), fg="#000",
                                   bg=YELLOW, relief="flat", padx=8, pady=2)
        self.lbl_status.pack(anchor="e")
        
        self.lbl_info = tk.Label(tr, text=f"Usuario: {config['username'][:8]}***",
                                 font=("Segoe UI", 9), fg=FG2, bg=BG2)
        self.lbl_info.pack(anchor="e")
        
        # ====== CARDS ======
        cards_frame = tk.Frame(self.root, bg=BG)
        cards_frame.pack(fill="x", padx=16, pady=(10, 6))
        
        self.card_fase = self._card(cards_frame, "FASE", "Aguardando...")
        self.card_cliente = self._card(cards_frame, "CLIENTE", "-")
        self.card_total = self._card(cards_frame, "PROCESSADOS", "0")
        self.card_ok = self._card(cards_frame, "SUCESSO", "0")
        self.card_erro = self._card(cards_frame, "ERROS", "0")
        
        # ====== AREA CENTRAL: CONTROLE (esquerda) + LOGS (direita) ======
        center = tk.Frame(self.root, bg=BG)
        center.pack(fill="both", expand=True, padx=16, pady=(6, 8))
        
        # --- PAINEL DE CONTROLE (esquerda) ---
        ctrl_frame = tk.Frame(center, bg=BG2, width=200)
        ctrl_frame.pack(side="left", fill="y", padx=(0, 10))
        ctrl_frame.pack_propagate(False)
        
        tk.Label(ctrl_frame, text="CONTROLE MANUAL",
                 font=("Segoe UI", 10, "bold"), fg=ACCENT, bg=BG2).pack(
            anchor="w", padx=12, pady=(12, 8))
        
        # Botoes de acao — cada um envia um comando para a cmd_queue
        btn_defs = [
            ("sessao",   "SESSAO COMPLETA", "#00c853", "Executa login + balde + processar tudo automaticamente"),
            ("login",    "FAZER LOGIN",     "#2196f3", "Navega para o portal e faz login"),
            ("pular",    "PULAR BIOMETRIA", "#ff9800", "Clica no botao 'Pular' da biometria"),
            ("balde",    "SELECIONAR BALDE","#9c27b0", "Seleciona o balde configurado"),
            ("processar","PROCESSAR CLIENTE","#4caf50", "Processa o cliente atual na tela"),
            ("popup",    "FECHAR POPUPS",   "#f44336", "Tenta fechar todos os popups"),
            ("recarregar","RECARREGAR PAG.", "#607d8b", "Recarrega a pagina do portal"),
            ("screenshot","TIRAR SCREENSHOT","#795548", "Captura a tela atual"),
        ]
        
        self.action_buttons = {}
        for cmd_name, label, color, tooltip in btn_defs:
            btn = tk.Button(
                ctrl_frame, text=f"  {label}  ",
                font=("Segoe UI", 9, "bold"), bg=color, fg="#fff",
                relief="flat", cursor="hand2", anchor="w",
                activebackground=color,
                command=lambda c=cmd_name: self._send_command(c)
            )
            btn.pack(fill="x", padx=12, pady=3, ipady=4)
            self.action_buttons[cmd_name] = btn
            
            # Tooltip simples via bind
            btn.bind("<Enter>", lambda e, t=tooltip: self._show_tooltip(e, t))
            btn.bind("<Leave>", lambda e: self._hide_tooltip())
        
        # Separador visual
        tk.Frame(ctrl_frame, bg="#3a3f5a", height=1).pack(fill="x", padx=12, pady=8)
        
        # Status do comando
        self.lbl_cmd_status = tk.Label(ctrl_frame, text="Pronto para comandos",
                                        font=("Segoe UI", 8), fg=FG2, bg=BG2,
                                        wraplength=176, justify="left")
        self.lbl_cmd_status.pack(anchor="w", padx=12)
        
        # Tooltip label (hidden by default)
        self._tooltip_label = None
        
        # --- LOGS (direita) ---
        log_frame = tk.Frame(center, bg=BG)
        log_frame.pack(side="right", fill="both", expand=True)
        
        tk.Label(log_frame, text="LOGS EM TEMPO REAL",
                 font=("Segoe UI", 9, "bold"), fg=ACCENT, bg=BG).pack(anchor="w")
        
        self.log_text = scrolledtext.ScrolledText(
            log_frame, font=("Consolas", 9), bg="#0a0d1a", fg="#70789a",
            insertbackground=FG, relief="flat", highlightthickness=1,
            highlightbackground="#252b4a", wrap="word", state="disabled"
        )
        self.log_text.pack(fill="both", expand=True, pady=(4, 0))
        
        self.log_text.tag_configure("INFO", foreground="#70a0d0")
        self.log_text.tag_configure("WARNING", foreground=ORANGE)
        self.log_text.tag_configure("ERROR", foreground=RED)
        self.log_text.tag_configure("CRITICAL", foreground="#ff5252", font=("Consolas", 9, "bold"))
        self.log_text.tag_configure("SUCCESS", foreground=GREEN)
        self.log_text.tag_configure("PHASE", foreground=ACCENT, font=("Consolas", 10, "bold"))
        self.log_text.tag_configure("CMD", foreground="#e040fb", font=("Consolas", 9, "bold"))
        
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
                
                elif msg_type == "cmd_done":
                    # Comando concluido com sucesso
                    self._on_command_done(text)
                
                elif msg_type == "cmd_error":
                    # Comando falhou
                    self._on_command_error(text)
                
                elif msg_type == "status":
                    self._set_status(text, level)
                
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
        
        if "sucesso:" in tl:
            try:
                for part in text.split():
                    if part.isdigit():
                        self.card_ok.configure(text=part)
                        break
            except Exception:
                pass
        
        if "erro" in tl and ("encontrado" in tl or "fatal" in tl or "credenciais" in tl):
            try:
                cur = int(self.card_erro.cget("text"))
                self.card_erro.configure(text=str(cur + 1))
            except Exception:
                self.card_erro.configure(text="1")
        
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
                      "agent.anti", "agent.rules"]:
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
                                   config=config, anti_detection=anti)
            
            main_window.running = True
            
            logger.info("=" * 55)
            logger.info("  PRONTO — Use os botoes para controlar o agente")
            logger.info("=" * 55)
            log_queue.put(("cmd_done", 0, "Navegador pronto. Escolha um comando."))
            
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
                        logger.info("  SESSAO COMPLETA — Modo automatico")
                        logger.info("=" * 55)
                        summary = await flow.execute_full_session(
                            nivel_1=config["balde_nivel_1"],
                            nivel_2=config["balde_nivel_2"],
                            max_clients=config["max_clients"],
                        )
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
