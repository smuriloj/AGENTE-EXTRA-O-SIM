"""
=============================================================================
  EXTRATOR CNC v6.5c - Lancador GUI (sem console)
=============================================================================
  Arquivo .pyw = Python roda com pythonw.exe automaticamente
  Resultado: ZERO janela CMD. Apenas a GUI tkinter aparece.
  
  DUPLO-CLIQUE neste arquivo para iniciar o Extrator CNC.
=============================================================================
"""
import os
import sys

# Garantir que estamos no diretorio correto
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)
sys.path.insert(0, script_dir)

# Importar e executar o main do run_agent
from run_agent import main
main()
