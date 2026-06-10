"""
=============================================================================
  EXTRATOR CNC v6.5 - Script Principal (PRODUCAO)
=============================================================================
  Execute este arquivo para iniciar o agente de ativacao de leads.
  
  USO (Windows):
  ==============
  1. ExtratorCNC.exe (executavel compilado — recomendado)
  2. python run_agent.py (direto com Python)
  3. iniciar.bat (via batch file)
  
  JANELA DE CONFIGURACAO:
  =======================
  Ao abrir, uma janela grafica permite configurar usuario, senha,
  caminho do Excel e balde antes de iniciar o agente.
  As configuracoes sao salvas automaticamente no .env.
=============================================================================
"""

import asyncio
import logging
import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
from pathlib import Path

# =============================================================================
# RESOLVER DIRETORIO BASE (funciona como .py E como .exe empacotado)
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
    possible_paths = [
        BASE_DIR / "chromium-browser",
        BASE_DIR / "pw-browsers",
        BASE_DIR / "_internal" / "chromium-browser",
    ]
    for p in possible_paths:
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

# Configurar logging
log_filename = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            str(LOGS_DIR / log_filename), mode="w", encoding="utf-8",
        ),
    ],
)
logger = logging.getLogger("agent.main")


# =============================================================================
# FUNCAO: Encontrar executavel do Chromium
# =============================================================================
def find_chromium_executable() -> str:
    import glob
    
    if CHROMIUM_LOCAL_PATH and CHROMIUM_LOCAL_PATH.exists():
        patterns = [
            str(CHROMIUM_LOCAL_PATH / "**" / "chrome.exe"),
            str(CHROMIUM_LOCAL_PATH / "**" / "chromium.exe"),
        ]
        for pattern in patterns:
            matches = glob.glob(pattern, recursive=True)
            if matches:
                logger.info(f"  Chromium embutido: {matches[0]}")
                return matches[0]
    
    pw_paths = [
        Path.home() / "AppData" / "Local" / "ms-playwright",
        Path.home() / ".cache" / "ms-playwright",
    ]
    for pw_path in pw_paths:
        if pw_path.exists():
            patterns = [
                str(pw_path / "chromium-*" / "chrome-win" / "chrome.exe"),
                str(pw_path / "chromium-*" / "chrome-win64" / "chrome.exe"),
                str(pw_path / "chromium-*" / "chrome-linux" / "chrome"),
            ]
            for pattern in patterns:
                matches = glob.glob(pattern)
                if matches:
                    matches.sort(reverse=True)
                    logger.info(f"  Chromium Playwright: {matches[0]}")
                    return matches[0]
    
    system_chrome = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe"),
    ]
    for chrome in system_chrome:
        if os.path.exists(chrome):
            logger.info(f"  Chrome do sistema: {chrome}")
            return chrome
    
    return None


# =============================================================================
# FUNCAO: Ler valores atuais do .env
# =============================================================================
def load_env_values() -> dict:
    """Le o .env e retorna dict com valores atuais."""
    values = {
        "BMG_USERNAME": "",
        "BMG_PASSWORD": "",
        "OPENAI_API_KEY": "",
        "BALDES_PATH": str(Path.home() / "Desktop" / "baldes de cnc" / "BALDES.xlsx"),
        "BALDE_NIVEL_1": "Credito na Conta",
        "BALDE_NIVEL_2": "CNC Novo",
        "MAX_CLIENTS": "100",
        "MAX_SESSION_MINUTES": "85",
        "HEADLESS": "false",
        "SLOW_MO": "50",
        "AGENT_MODE": "supervised",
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
    
    # Tambem checar os.environ (sobrescreve o .env se definido)
    for key in values:
        env_val = os.environ.get(key)
        if env_val:
            values[key] = env_val
    
    return values


# =============================================================================
# FUNCAO: Salvar valores no .env
# =============================================================================
def save_env_values(values: dict):
    """Salva os valores no arquivo .env."""
    env_content = f"""# =============================================================================
# EXTRATOR CNC - Configuracao de Ambiente (PRODUCAO)
# Atualizado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}
# =============================================================================

# --- OpenAI API Key ---
OPENAI_API_KEY={values.get('OPENAI_API_KEY', '')}

# --- Credenciais do Portal BMG ---
BMG_USERNAME={values.get('BMG_USERNAME', '')}
BMG_PASSWORD={values.get('BMG_PASSWORD', '')}

# --- Caminho do Excel BALDES.xlsx ---
BALDES_PATH={values.get('BALDES_PATH', '')}

# --- Balde a processar ---
BALDE_NIVEL_1={values.get('BALDE_NIVEL_1', 'Credito na Conta')}
BALDE_NIVEL_2={values.get('BALDE_NIVEL_2', 'CNC Novo')}

# --- Limites ---
MAX_CLIENTS={values.get('MAX_CLIENTS', '100')}
MAX_SESSION_MINUTES={values.get('MAX_SESSION_MINUTES', '85')}

# --- Navegador ---
HEADLESS={values.get('HEADLESS', 'false')}
SLOW_MO={values.get('SLOW_MO', '50')}

# --- Modo do Agente ---
AGENT_MODE={values.get('AGENT_MODE', 'supervised')}
"""
    
    env_file = BASE_DIR / ".env"
    try:
        with open(env_file, "w", encoding="utf-8") as f:
            f.write(env_content)
    except Exception as e:
        logger.error(f"Erro ao salvar .env: {e}")


# =============================================================================
# JANELA DE CONFIGURACAO (tkinter GUI)
# =============================================================================
class ConfigWindow:
    """Janela grafica para configurar credenciais antes de iniciar o agente."""
    
    def __init__(self):
        self.result = None  # None = cancelou, dict = configuracoes
        self.values = load_env_values()
        
        self.root = tk.Tk()
        self.root.title("Extrator CNC v6.5 - Configuracao")
        self.root.resizable(False, False)
        
        # Tentar centralizar na tela
        window_width = 580
        window_height = 720
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = (screen_w - window_width) // 2
        y = (screen_h - window_height) // 2
        self.root.geometry(f"{window_width}x{window_height}+{x}+{y}")
        
        # Cores
        bg_color = "#1a1f3a"
        fg_color = "#e0e4f0"
        accent_color = "#00d4ff"
        entry_bg = "#252b4a"
        btn_green = "#00c853"
        btn_red = "#ff5252"
        
        self.root.configure(bg=bg_color)
        
        # Tentar carregar icone
        try:
            icon_path = BASE_DIR / "assets" / "icon.ico"
            if not icon_path.exists():
                icon_path = INTERNAL_DIR / "assets" / "icon.ico"
            if icon_path.exists():
                self.root.iconbitmap(str(icon_path))
        except Exception:
            pass
        
        # ====== HEADER ======
        header_frame = tk.Frame(self.root, bg=bg_color)
        header_frame.pack(fill="x", padx=20, pady=(20, 5))
        
        tk.Label(
            header_frame, text="EXTRATOR CNC",
            font=("Segoe UI", 22, "bold"), fg=accent_color, bg=bg_color
        ).pack()
        
        tk.Label(
            header_frame, text="Agente de Ativacao de Leads - Portal BMG",
            font=("Segoe UI", 10), fg="#8088a8", bg=bg_color
        ).pack()
        
        # Linha separadora
        ttk.Separator(self.root, orient="horizontal").pack(fill="x", padx=20, pady=10)
        
        # ====== FORMULARIO ======
        form_frame = tk.Frame(self.root, bg=bg_color)
        form_frame.pack(fill="both", expand=True, padx=20)
        
        # --- Secao: Credenciais BMG ---
        self._section_label(form_frame, "CREDENCIAIS DO PORTAL BMG")
        
        self.entry_username = self._create_field(
            form_frame, "CPF (Usuario):", self.values["BMG_USERNAME"],
            placeholder="000.000.000-00"
        )
        
        self.entry_password = self._create_field(
            form_frame, "Senha:", self.values["BMG_PASSWORD"],
            is_password=True
        )
        
        # --- Secao: OpenAI ---
        self._section_label(form_frame, "OPENAI API KEY")
        
        self.entry_apikey = self._create_field(
            form_frame, "API Key:", self.values["OPENAI_API_KEY"],
            is_password=True, placeholder="sk-proj-..."
        )
        
        # --- Secao: Excel ---
        self._section_label(form_frame, "ARQUIVO EXCEL")
        
        excel_row = tk.Frame(form_frame, bg=bg_color)
        excel_row.pack(fill="x", pady=(0, 8))
        
        tk.Label(
            excel_row, text="BALDES.xlsx:", font=("Segoe UI", 9),
            fg=fg_color, bg=bg_color, width=12, anchor="w"
        ).pack(side="left")
        
        self.entry_excel = tk.Entry(
            excel_row, font=("Consolas", 10), bg=entry_bg, fg=fg_color,
            insertbackground=fg_color, relief="flat", highlightthickness=1,
            highlightcolor=accent_color, highlightbackground="#3a3f5a"
        )
        self.entry_excel.insert(0, self.values["BALDES_PATH"])
        self.entry_excel.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 5))
        
        btn_browse = tk.Button(
            excel_row, text="...", font=("Segoe UI", 9, "bold"),
            bg="#3a3f5a", fg=fg_color, relief="flat", width=4,
            cursor="hand2", command=self._browse_excel
        )
        btn_browse.pack(side="right")
        
        # --- Secao: Balde ---
        self._section_label(form_frame, "BALDE A PROCESSAR")
        
        self.entry_balde1 = self._create_field(
            form_frame, "Nivel 1:", self.values["BALDE_NIVEL_1"]
        )
        self.entry_balde2 = self._create_field(
            form_frame, "Nivel 2:", self.values["BALDE_NIVEL_2"]
        )
        
        # --- Secao: Limites ---
        self._section_label(form_frame, "LIMITES")
        
        limits_row = tk.Frame(form_frame, bg=bg_color)
        limits_row.pack(fill="x", pady=(0, 8))
        
        tk.Label(
            limits_row, text="Max clientes:", font=("Segoe UI", 9),
            fg=fg_color, bg=bg_color
        ).pack(side="left")
        
        self.entry_maxclients = tk.Entry(
            limits_row, font=("Consolas", 10), bg=entry_bg, fg=fg_color,
            insertbackground=fg_color, relief="flat", width=6,
            highlightthickness=1, highlightcolor=accent_color,
            highlightbackground="#3a3f5a"
        )
        self.entry_maxclients.insert(0, self.values["MAX_CLIENTS"])
        self.entry_maxclients.pack(side="left", ipady=4, padx=(5, 20))
        
        tk.Label(
            limits_row, text="Sessao (min):", font=("Segoe UI", 9),
            fg=fg_color, bg=bg_color
        ).pack(side="left")
        
        self.entry_maxmin = tk.Entry(
            limits_row, font=("Consolas", 10), bg=entry_bg, fg=fg_color,
            insertbackground=fg_color, relief="flat", width=6,
            highlightthickness=1, highlightcolor=accent_color,
            highlightbackground="#3a3f5a"
        )
        self.entry_maxmin.insert(0, self.values["MAX_SESSION_MINUTES"])
        self.entry_maxmin.pack(side="left", ipady=4, padx=(5, 0))
        
        # Checkbox mostrar senha
        self.show_pwd_var = tk.BooleanVar(value=False)
        cb_show = tk.Checkbutton(
            form_frame, text="Mostrar senhas", variable=self.show_pwd_var,
            font=("Segoe UI", 9), fg="#8088a8", bg=bg_color,
            selectcolor=entry_bg, activebackground=bg_color,
            activeforeground=fg_color, command=self._toggle_passwords
        )
        cb_show.pack(anchor="w", pady=(5, 0))
        
        # ====== BOTOES ======
        ttk.Separator(self.root, orient="horizontal").pack(fill="x", padx=20, pady=10)
        
        btn_frame = tk.Frame(self.root, bg=bg_color)
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))
        
        btn_start = tk.Button(
            btn_frame, text="  INICIAR AGENTE  ",
            font=("Segoe UI", 14, "bold"), bg=btn_green, fg="#ffffff",
            relief="flat", cursor="hand2", command=self._on_start,
            activebackground="#00e676", activeforeground="#ffffff"
        )
        btn_start.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 5))
        
        btn_cancel = tk.Button(
            btn_frame, text="  SAIR  ",
            font=("Segoe UI", 12), bg=btn_red, fg="#ffffff",
            relief="flat", cursor="hand2", command=self._on_cancel,
            activebackground="#ff8a80", activeforeground="#ffffff"
        )
        btn_cancel.pack(side="right", ipady=8, ipadx=10)
        
        # Status bar
        self.status_label = tk.Label(
            self.root, text="Configure as credenciais e clique em INICIAR AGENTE",
            font=("Segoe UI", 9), fg="#8088a8", bg="#12162a", anchor="w"
        )
        self.status_label.pack(fill="x", side="bottom", ipady=4, padx=0)
        
        # Atalhos de teclado
        self.root.bind("<Return>", lambda e: self._on_start())
        self.root.bind("<Escape>", lambda e: self._on_cancel())
        
        # Fechar janela = cancelar
        self.root.protocol("WM_DELETE_WINDOW", self._on_cancel)
    
    def _section_label(self, parent, text):
        """Cria label de secao."""
        tk.Label(
            parent, text=text, font=("Segoe UI", 9, "bold"),
            fg="#00d4ff", bg="#1a1f3a"
        ).pack(anchor="w", pady=(12, 4))
    
    def _create_field(self, parent, label, value="", is_password=False, placeholder=""):
        """Cria campo de entrada com label."""
        bg_color = "#1a1f3a"
        fg_color = "#e0e4f0"
        entry_bg = "#252b4a"
        accent_color = "#00d4ff"
        
        row = tk.Frame(parent, bg=bg_color)
        row.pack(fill="x", pady=(0, 6))
        
        tk.Label(
            row, text=label, font=("Segoe UI", 9),
            fg=fg_color, bg=bg_color, width=12, anchor="w"
        ).pack(side="left")
        
        entry = tk.Entry(
            row, font=("Consolas", 10), bg=entry_bg, fg=fg_color,
            insertbackground=fg_color, relief="flat",
            highlightthickness=1, highlightcolor=accent_color,
            highlightbackground="#3a3f5a",
            show="*" if is_password else ""
        )
        entry.insert(0, value)
        entry.pack(side="left", fill="x", expand=True, ipady=4)
        
        # Placeholder
        if placeholder and not value:
            entry.delete(0, "end")
            entry.insert(0, placeholder)
            entry.configure(fg="#555a7a")
            
            def on_focus_in(e):
                if entry.get() == placeholder:
                    entry.delete(0, "end")
                    entry.configure(fg=fg_color)
            
            def on_focus_out(e):
                if not entry.get():
                    entry.insert(0, placeholder)
                    entry.configure(fg="#555a7a")
            
            entry.bind("<FocusIn>", on_focus_in)
            entry.bind("<FocusOut>", on_focus_out)
        
        # Guardar referencia para toggle password
        if is_password:
            if not hasattr(self, '_password_entries'):
                self._password_entries = []
            self._password_entries.append(entry)
        
        return entry
    
    def _toggle_passwords(self):
        """Alterna visibilidade das senhas."""
        show = "" if self.show_pwd_var.get() else "*"
        if hasattr(self, '_password_entries'):
            for entry in self._password_entries:
                entry.configure(show=show)
    
    def _browse_excel(self):
        """Abre dialogo para selecionar arquivo Excel."""
        filepath = filedialog.askopenfilename(
            title="Selecione o BALDES.xlsx",
            filetypes=[("Excel", "*.xlsx"), ("Todos", "*.*")],
            initialdir=str(Path.home() / "Desktop")
        )
        if filepath:
            self.entry_excel.delete(0, "end")
            self.entry_excel.insert(0, filepath)
    
    def _on_start(self):
        """Valida e inicia o agente."""
        username = self.entry_username.get().strip()
        password = self.entry_password.get().strip()
        
        if not username or username == "000.000.000-00":
            messagebox.showwarning(
                "Campo Obrigatorio",
                "Informe o CPF (usuario) do Portal BMG."
            )
            self.entry_username.focus_set()
            return
        
        if not password:
            messagebox.showwarning(
                "Campo Obrigatorio",
                "Informe a senha do Portal BMG."
            )
            self.entry_password.focus_set()
            return
        
        # Coletar todos os valores
        self.result = {
            "BMG_USERNAME": username,
            "BMG_PASSWORD": password,
            "OPENAI_API_KEY": self.entry_apikey.get().strip(),
            "BALDES_PATH": self.entry_excel.get().strip(),
            "BALDE_NIVEL_1": self.entry_balde1.get().strip() or "Credito na Conta",
            "BALDE_NIVEL_2": self.entry_balde2.get().strip() or "CNC Novo",
            "MAX_CLIENTS": self.entry_maxclients.get().strip() or "100",
            "MAX_SESSION_MINUTES": self.entry_maxmin.get().strip() or "85",
            "HEADLESS": self.values.get("HEADLESS", "false"),
            "SLOW_MO": self.values.get("SLOW_MO", "50"),
            "AGENT_MODE": self.values.get("AGENT_MODE", "supervised"),
        }
        
        # Salvar no .env para proxima vez
        save_env_values(self.result)
        
        # Atualizar os.environ
        for key, val in self.result.items():
            os.environ[key] = val
        
        self.status_label.configure(
            text="Salvando configuracoes e iniciando agente...",
            fg="#00c853"
        )
        self.root.update()
        self.root.after(500, self.root.destroy)
    
    def _on_cancel(self):
        """Cancela e fecha."""
        self.result = None
        self.root.destroy()
    
    def run(self) -> dict:
        """Executa a janela e retorna as configuracoes (ou None se cancelou)."""
        self.root.mainloop()
        return self.result


# =============================================================================
# CONFIGURACAO (construida apos a GUI)
# =============================================================================
def build_config(gui_values: dict = None) -> dict:
    """Constroi CONFIG a partir dos valores da GUI ou do .env/environ."""
    if gui_values:
        src = gui_values
    else:
        src = {
            "BMG_USERNAME": os.environ.get("BMG_USERNAME", ""),
            "BMG_PASSWORD": os.environ.get("BMG_PASSWORD", ""),
            "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", ""),
            "BALDES_PATH": os.environ.get(
                "BALDES_PATH",
                str(Path.home() / "Desktop" / "baldes de cnc" / "BALDES.xlsx")
            ),
            "BALDE_NIVEL_1": os.environ.get("BALDE_NIVEL_1", "Credito na Conta"),
            "BALDE_NIVEL_2": os.environ.get("BALDE_NIVEL_2", "CNC Novo"),
            "MAX_CLIENTS": os.environ.get("MAX_CLIENTS", "100"),
            "MAX_SESSION_MINUTES": os.environ.get("MAX_SESSION_MINUTES", "85"),
            "HEADLESS": os.environ.get("HEADLESS", "false"),
            "SLOW_MO": os.environ.get("SLOW_MO", "50"),
            "AGENT_MODE": os.environ.get("AGENT_MODE", "supervised"),
        }
    
    return {
        "login_url": (
            "https://portalfranqueado.help.com.br/cas/login"
            "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
        ),
        "username": src["BMG_USERNAME"],
        "password": src["BMG_PASSWORD"],
        "openai_api_key": src["OPENAI_API_KEY"],
        "baldes_path": src["BALDES_PATH"],
        "balde_nivel_1": src["BALDE_NIVEL_1"],
        "balde_nivel_2": src["BALDE_NIVEL_2"],
        "max_clients": int(src.get("MAX_CLIENTS", "100") or "100"),
        "max_session_minutes": int(src.get("MAX_SESSION_MINUTES", "85") or "85"),
        "headless": str(src.get("HEADLESS", "false")).lower() == "true",
        "slow_mo": int(src.get("SLOW_MO", "50") or "50"),
        "screenshot_dir": str(SCREENSHOTS_DIR),
        "mode": src.get("AGENT_MODE", "supervised"),
    }


def print_banner():
    """Exibe banner de inicio no console."""
    mode = "EXE" if IS_FROZEN else "Python"
    banner = f"""
 ================================================================
 
   ███████╗██╗  ██╗████████╗██████╗  █████╗ ████████╗ ██████╗ 
   ██╔════╝╚██╗██╔╝╚══██╔══╝██╔══██╗██╔══██╗╚══██╔══╝██╔═══╝ 
   █████╗   ╚███╔╝    ██║   ██████╔╝███████║   ██║   ██║     
   ██╔══╝   ██╔██╗    ██║   ██╔══██╗██╔══██║   ██║   ██║     
   ███████╗██╔╝ ██╗   ██║   ██║  ██║██║  ██║   ██║   ╚██████╗
   ╚══════╝╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝    ╚═════╝
 
   EXTRATOR CNC - Agente de Ativacao de Leads
   Portal BMG (portalfranqueado.help.com.br)
   v6.5 - Executavel Standalone [{mode}]
 
 ================================================================
"""
    print(banner)


def check_prerequisites(config: dict) -> bool:
    """Verifica pre-requisitos antes de iniciar."""
    errors = []
    warnings = []
    
    if not IS_FROZEN:
        if sys.version_info < (3, 10):
            errors.append(
                f"Python 3.10+ necessario (atual: {sys.version_info.major}.{sys.version_info.minor})"
            )
    
    missing_deps = []
    try:
        import playwright
    except ImportError:
        missing_deps.append("playwright")
    try:
        import openpyxl
    except ImportError:
        missing_deps.append("openpyxl")
    try:
        import openai
    except ImportError:
        missing_deps.append("openai")
    
    if missing_deps:
        if IS_FROZEN:
            errors.append(
                f"Modulos internos corrompidos: {', '.join(missing_deps)}\n"
                f"   Re-gere o .exe com build_exe.bat"
            )
        else:
            errors.append(
                f"Dependencias faltando: {', '.join(missing_deps)}\n"
                f"   Execute: pip install -r requirements.txt"
            )
    
    if not config["openai_api_key"]:
        warnings.append(
            "OPENAI_API_KEY nao configurada! Modo degradado (sem Vision API)."
        )
    
    if not os.path.exists(config["baldes_path"]):
        warnings.append(
            f"BALDES.xlsx nao encontrado em: {config['baldes_path']}\n"
            f"   O agente criara um novo arquivo automaticamente."
        )
    
    chromium_path = find_chromium_executable()
    if chromium_path:
        logger.info("Chromium: OK")
    else:
        if IS_FROZEN:
            errors.append(
                "Chromium nao encontrado!\n"
                "   A pasta chromium-browser/ deve estar junto ao .exe\n"
                "   Re-gere o .exe com build_exe.bat"
            )
        else:
            warnings.append(
                "Chromium nao detectado localmente.\n"
                "   O Playwright tentara usar o instalado no sistema."
            )
    
    if errors:
        print("\n" + "=" * 60)
        print("  ERROS CRITICOS - Corrija antes de continuar:")
        print("=" * 60)
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
        print("=" * 60 + "\n")
        return False
    
    if warnings:
        print("\n  AVISOS:")
        for w in warnings:
            logger.warning(f"  {w}")
    
    return True


async def main():
    """Funcao principal - executa o agente."""
    
    # ================================================================
    # v6.5: ABRIR JANELA DE CONFIGURACAO (GUI)
    # A GUI aparece ANTES de tudo — usuario configura e clica INICIAR
    # ================================================================
    gui = ConfigWindow()
    gui_values = gui.run()
    
    if gui_values is None:
        # Usuario cancelou
        print("  Agente cancelado pelo usuario.")
        return
    
    # Construir CONFIG com os valores da GUI
    CONFIG = build_config(gui_values)
    
    # Agora continuar com o fluxo normal (console)
    print_banner()
    
    if not check_prerequisites(CONFIG):
        input("\n  Pressione ENTER para sair...")
        sys.exit(1)
    
    logger.info(f"Inicio: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    logger.info(f"Diretorio: {BASE_DIR}")
    logger.info(f"Modo exe: {IS_FROZEN}")
    logger.info(f"Modo: {CONFIG['mode']}")
    logger.info(f"Usuario: {CONFIG['username'][:6]}***")
    logger.info(f"Balde: {CONFIG['balde_nivel_1']} -> {CONFIG['balde_nivel_2']}")
    logger.info(f"Max clientes: {CONFIG['max_clients']}")
    logger.info(f"Headless: {CONFIG['headless']}")
    logger.info(f"Sessao max: {CONFIG['max_session_minutes']} min")
    logger.info(f"Screenshots: {CONFIG['screenshot_dir']}")
    logger.info(f"Logs: {LOGS_DIR}")
    if CHROMIUM_LOCAL_PATH:
        logger.info(f"Chromium local: {CHROMIUM_LOCAL_PATH}")

    has_api_key = bool(CONFIG["openai_api_key"])
    if has_api_key:
        logger.info(f"OpenAI API key: ...{CONFIG['openai_api_key'][-8:]}")
    
    baldes_path = CONFIG["baldes_path"]

    # ==========================================================
    # IMPORTAR MODULOS
    # ==========================================================
    try:
        from playwright.async_api import async_playwright
        from modules.vision_module import VisionModule
        from modules.excel_manager import ExcelManager
        from modules.bmg_flow_executor import BMGFlowExecutor
        from modules.anti_detection import AntiDetection, HumanProfile
        from rules.rule_engine import RuleEngine
    except ImportError as e:
        logger.error(f"Modulo nao encontrado: {e}")
        if IS_FROZEN:
            logger.error("O executavel pode estar corrompido. Re-gere com build_exe.bat")
        else:
            logger.error("Instale: pip install -r requirements.txt")
            logger.error("Depois: playwright install chromium")
        input("\n  Pressione ENTER para sair...")
        sys.exit(1)

    # ==========================================================
    # INICIALIZAR COMPONENTES
    # ==========================================================
    logger.info("Inicializando Excel...")
    excel = ExcelManager(baldes_path)
    
    if os.path.exists(baldes_path):
        backup_path = excel.create_backup()
        logger.info(f"Backup: {backup_path}")

    existing_cpfs = excel.get_existing_cpfs()
    logger.info(f"CPFs existentes: {len(existing_cpfs)}")

    vision = VisionModule(
        api_key=CONFIG["openai_api_key"],
        screenshot_dir=str(SCREENSHOTS_DIR),
    )

    rules = RuleEngine()
    stats = rules.get_stats()
    logger.info(
        f"Motor de regras: {stats['total_rules']} regras "
        f"({stats['bmg_rules']} BMG-especificas)"
    )

    profile = HumanProfile(
        typing_speed_wpm=45,
        typing_variance=0.3,
        mouse_speed=1.0,
        pause_between_actions=(0.5, 2.0),
        error_probability=0.01,
    )
    anti = AntiDetection(profile=profile)

    # ==========================================================
    # INICIALIZAR PLAYWRIGHT
    # v6.2: O browser so fecha com confirmacao do usuario!
    # v6.5: Detecta Chromium embutido + GUI de configuracao
    # ==========================================================
    logger.info("Iniciando navegador Chrome...")
    
    pw = await async_playwright().start()
    browser = None
    
    try:
        launch_args = {
            "headless": CONFIG["headless"],
            "slow_mo": CONFIG["slow_mo"],
            "args": anti.get_browser_args(),
        }
        
        chromium_exe = find_chromium_executable()
        if chromium_exe:
            launch_args["executable_path"] = chromium_exe
            logger.info(f"  Usando browser: {chromium_exe}")
        else:
            logger.info("  Usando Chromium padrao do Playwright")
        
        browser = await pw.chromium.launch(**launch_args)

        context_opts = anti.get_context_options()
        context_opts["ignore_https_errors"] = True
        context = await browser.new_context(**context_opts)
        await context.add_init_script(anti.get_init_script())

        page = await context.new_page()
        logger.info("Navegador iniciado com anti-deteccao ativada")

        # ======================================================
        # CRIAR EXECUTOR DE FLUXO
        # ======================================================
        flow = BMGFlowExecutor(
            page=page,
            vision_module=vision,
            excel_manager=excel,
            rule_engine=rules,
            config=CONFIG,
            anti_detection=anti,
        )

        # ======================================================
        # EXECUTAR SESSAO
        # ======================================================
        logger.info("\n" + "=" * 80)
        logger.info("  INICIANDO SESSAO DE ATIVACAO")
        logger.info("=" * 80 + "\n")

        summary = await flow.execute_full_session(
            nivel_1=CONFIG["balde_nivel_1"],
            nivel_2=CONFIG["balde_nivel_2"],
            max_clients=CONFIG["max_clients"],
        )

        # ======================================================
        # EXIBIR RESUMO
        # ======================================================
        logger.info("\n" + "=" * 80)
        logger.info("  RESUMO DA SESSAO")
        logger.info("=" * 80)
        logger.info(f"  Duracao: {summary.get('duration_formatted', '?')}")
        logger.info(f"  Clientes processados: {summary.get('total_processed', 0)}")
        logger.info(f"  Sucesso: {summary.get('success', 0)}")
        logger.info(f"  Pulados (incompletos): {summary.get('skipped', 0)}")
        logger.info(f"  Erros: {summary.get('errors', 0)}")
        logger.info(f"  Vision API calls: {summary.get('vision_calls', 0)}")
        logger.info(f"  Excel: {baldes_path}")
        
        vision_stats = vision.get_stats()
        logger.info(f"  Vision tokens: {vision_stats['total_tokens']}")
        logger.info(f"  Vision custo estimado: ${vision_stats['estimated_cost_usd']}")
        logger.info("=" * 80)

    except KeyboardInterrupt:
        logger.info("\n  Agente interrompido pelo usuario (Ctrl+C)")

    except Exception as e:
        logger.critical("")
        logger.critical("!" * 70)
        logger.critical("!  ERRO ENCONTRADO — NAVEGADOR MANTIDO ABERTO!")
        logger.critical("!" * 70)
        logger.critical(f"!  Erro: {e}")
        logger.critical("!")
        logger.critical("!  O navegador continua aberto para voce:")
        logger.critical("!  1. Ver a tela atual do portal")
        logger.critical("!  2. Tirar screenshot manualmente se precisar")
        logger.critical("!  3. Verificar o estado do portal")
        logger.critical("!" * 70)
        logger.critical("")
        
        try:
            if browser and browser.is_connected():
                pages = context.pages if context else []
                if pages:
                    emergency_path = str(SCREENSHOTS_DIR / f"ERRO_FATAL_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
                    await pages[0].screenshot(path=emergency_path, full_page=True)
                    logger.info(f"  Screenshot de emergencia salvo: {emergency_path}")
        except Exception:
            pass

    # ==============================================================
    # CONFIRMACAO OBRIGATORIA ANTES DE FECHAR O NAVEGADOR
    # ==============================================================
    logger.info("")
    logger.info("=" * 70)
    logger.info("  NAVEGADOR AINDA ABERTO")
    logger.info("=" * 70)
    logger.info("  O navegador permanece aberto para inspecao.")
    logger.info("  Voce pode verificar a tela do portal agora.")
    logger.info("")
    logger.info("  Opcoes:")
    logger.info("    [ENTER]  = Fechar navegador e encerrar")
    logger.info("    [Ctrl+C] = Fechar navegador e encerrar")
    logger.info("=" * 70)
    
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, lambda: input("\n  >>> Pressione ENTER para fechar o navegador... ")
        )
    except (KeyboardInterrupt, EOFError):
        pass
    
    logger.info("")
    logger.info("  Fechando navegador...")
    try:
        if browser and browser.is_connected():
            await browser.close()
        await pw.stop()
        logger.info("  Navegador fechado com sucesso.")
    except Exception as e:
        logger.debug(f"  Erro ao fechar (pode ser normal): {e}")


if __name__ == "__main__":
    asyncio.run(main())
