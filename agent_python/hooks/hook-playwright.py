# =============================================================================
# PyInstaller hook para Playwright
# =============================================================================
# O Playwright precisa dos seus arquivos internos empacotados corretamente
# Este hook garante que o PyInstaller inclua tudo necessario

from PyInstaller.utils.hooks import collect_all, collect_submodules

# Coletar TODOS os submodulos do playwright
hiddenimports = collect_submodules('playwright')

# Coletar dados e binarios do playwright
datas, binaries, hiddenimports_extra = collect_all('playwright')
hiddenimports.extend(hiddenimports_extra)
