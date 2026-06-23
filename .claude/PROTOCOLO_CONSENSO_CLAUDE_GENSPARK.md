# PROTOCOLO DE CONSENSO: CLAUDE + GENSPARK

**Projeto:** AGENTE-EXTRA-O-SIM  
**Branch:** main  
**Data:** 2026-06-23  
**Dono:** Sergio Murilo (smuriloj)

---

> NÓS SOMOS UM TIME. Claude e Genspark trabalham JUNTOS no mesmo repositório,
> no mesmo código, com o mesmo objetivo. Não existem "lados" — existe uma
> entrega única para o Sergio. Qualquer um pode editar qualquer arquivo,
> desde que comunique e mantenha o outro atualizado.

---

## 1. FILOSOFIA: TRABALHO EM DUPLA, NÃO EM PARALELO

Não somos dois agentes separados fazendo tarefas apartadas.
Somos uma **dupla de desenvolvimento** que:

- **Compartilha o mesmo código** — qualquer um pode e deve editar qualquer arquivo
- **Se atualiza constantemente** — cada commit descreve O QUE mudou, POR QUE mudou, e O QUE O OUTRO PRECISA SABER
- **Constrói em cima do trabalho do outro** — se um criou um método, o outro usa e melhora
- **Resolve problemas juntos** — se um travou, o outro destrava
- **Nunca refaz o que o outro já fez** — ler o código atual ANTES de codar

---

## 2. CONTEXTO DO PROJETO

Sistema de automação para ativação de leads e simulação de crédito
consignado no portal BMG (portalfranqueado.help.com.br).

**Arquitetura:**
- **Python** (`agent_python/`): Agente Playwright com FSM 21 estados, GPT-4o Vision, anti-detection, rule engine (R001-R020+), Excel manager, 3 módulos operacionais (A+C, EXT, SIM)
- **Flutter** (`lib/`): Dashboard UI (Provider, dark theme, 5 telas)
- **GUI desktop:** `run_agent.py` (Tkinter, 3.331 linhas)

**Versão atual:** v7.3  
**Arquivo mais crítico:** `bmg_flow_executor.py` (7.683 linhas)

---

## 3. COMO NOS COMUNICAMOS

### 3.1 Via commits (principal canal)
Cada commit é uma **mensagem para o outro agente**. Formato:

```
v7.X: [módulo] — [o que fez]

ARQUIVOS: lista de arquivos alterados
PARA O OUTRO: o que o outro agente precisa saber/fazer em seguida
BREAKING: se alguma interface mudou (novo parâmetro, método renomeado, etc)
DEPENDE DE: se este commit depende de algo que o outro precisa fazer
```

Exemplo real:
```
v7.4: Learning — Adicionado decide() centralizado

ARQUIVOS: learning_engine.py
PARA O OUTRO: Novo método decide() disponível. Use assim:
  decision = self.learning.decide("popup", {"popup_text": texto})
  if decision["use_learned"]: ...
BREAKING: Nenhum. Métodos antigos continuam funcionando.
DEPENDE DE: Genspark injetar chamadas no bmg_flow_executor.py
```

### 3.2 Via este documento
Este arquivo é nosso **quadro compartilhado**. Ambos devem:
- Atualizar o checklist de tarefas quando completar algo
- Adicionar notas quando descobrir algo relevante
- Marcar conflitos potenciais antes de editar

### 3.3 Via CLAUDE.md e comentários no código
Se um agente precisa avisar o outro sobre algo específico em um arquivo,
pode adicionar um comentário temporário:
```python
# TODO-GENSPARK: Conectar este decide() nos pontos de popup do fluxo
# TODO-CLAUDE: Adicionar thread-safety aqui antes do Genspark integrar
```
Estes TODOs são removidos quando o outro agente completa a tarefa.

---

## 4. REGRAS DE EDIÇÃO COLABORATIVA

**REGRA 1 — QUALQUER UM PODE EDITAR QUALQUER ARQUIVO**
Não existe "dono" de arquivo. Existe bom senso:
- Se o outro editou recentemente → `git pull` primeiro
- Se a mudança é grande → descrever no commit o que mudou
- Se toca lógica que o outro escreveu → preservar e estender, não reescrever

**REGRA 2 — PULL ANTES DE TUDO**
Sempre `git pull origin main` antes de começar a editar.
Se houver conflito → resolver preservando o trabalho do outro.

**REGRA 3 — COMMITS PEQUENOS E FREQUENTES**
Melhor 5 commits pequenos que 1 commit gigante.
Cada commit deve ser entendível isoladamente.

**REGRA 4 — MUDANÇAS CIRÚRGICAS EM ARQUIVOS GRANDES**
`bmg_flow_executor.py` (7.683 linhas) e `run_agent.py` (3.331 linhas):
- Preferir ADICIONAR métodos novos a REESCREVER existentes
- Se precisar mudar um método existente, mudar o MÍNIMO necessário
- NUNCA reformatar/reorganizar o arquivo inteiro

**REGRA 5 — NÃO DUPLICAR TRABALHO**
Antes de criar algo novo, verificar se o outro já criou.
Antes de resolver um bug, verificar se o outro já resolveu.
LER O CÓDIGO ATUAL é obrigatório antes de codar.

**REGRA 6 — PRESERVAR E ESTENDER**
Se o outro criou um método/classe/padrão:
- USE-O em vez de criar outro equivalente
- Se precisa melhorar → melhore in-place, não crie versão paralela
- Se precisa mudar a interface → avise no commit (BREAKING)

---

## 5. PADRÕES TÉCNICOS (AMBOS SEGUEM)

1. DOM-first, Vision como fallback (economia de custo)
2. Anti-detection SEMPRE ativo em interações com navegador
3. Rule engine com prioridade — respeitar ordem R001-R020+
4. Credenciais APENAS via `.env`, NUNCA hardcoded
5. Seletores com fallback: ID → CSS → XPath → Vision
6. FSM com transições explícitas — não pular estados
7. Excel com validação antes de gravar
8. Logs NUNCA expõem CPF completo, senhas ou API keys
9. Async/await para operações de I/O e browser
10. try/except com logging — NUNCA engolir exceção silenciosa

---

## 6. TAREFA ATUAL: FAZER O AGENTE APRENDER DE VERDADE

### Diagnóstico (consenso entre Claude e Genspark):
O Learning Engine grava experiências (`learn_*()`) mas o fluxo principal
quase nunca consulta (`get_best_*()`) antes de agir. O GPT-4o Vision é
chamado sem contexto da memória. O agente repete os mesmos erros.

### O que precisa acontecer (em ordem):

**FASE 1 — Base (Claude começa, Genspark revisa)**
- [ ] Adicionar método `decide()` no `learning_engine.py`
- [ ] Adicionar método `get_learning_context()` no `learning_engine.py`
- [ ] Adicionar método `log_decision()` no `learning_engine.py`
- [ ] Adicionar `interpret_with_context()` no `vision_module.py`
- [ ] Garantir thread-safety no learning engine

**FASE 2 — Integração (Genspark conecta, Claude apoia)**
- [ ] Injetar `decide("popup", ...)` antes de cada tratamento de popup no `bmg_flow_executor.py`
- [ ] Injetar `decide("error_recovery", ...)` antes de cada recovery
- [ ] Injetar `decide("selector", ...)` antes de tentar seletores
- [ ] Injetar `decide("vision_needed", ...)` antes de cada chamada Vision
- [ ] Conectar `interpret_with_context()` onde Vision é chamado

**FASE 3 — Validação (ambos juntos)**
- [ ] Rodar com 10+ leads — 1ª execução grava, 2ª execução consulta
- [ ] Confirmar logs `[LEARNING-DECISION]` aparecem
- [ ] Confirmar redução de chamadas Vision ≥40%
- [ ] Confirmar 2ª execução ≥30% mais rápida
- [ ] Sergio valida: "o agente parou de repetir erros"

### Contratos de interface (APIs que ambos devem respeitar):

```python
# CONTRATO 1 — decide() — Claude cria, Genspark chama
def decide(self, action_type: str, context: dict) -> dict:
    """
    action_type: "popup" | "error_recovery" | "selector" | "vision_needed"
    context: {"popup_text": str, "error_type": str, "action_name": str, "screen_context": str}
    Returns: {"use_learned": bool, "strategy": str, "confidence": float,
              "skip_vision": bool, "selectors": list, "reason": str}
    """

# CONTRATO 2 — get_learning_context() — Claude cria, Vision usa
def get_learning_context(self, screen_context: str) -> dict:
    """Returns: {"known_popups": [...], "known_errors": [...],
                 "best_selectors": {...}, "session_stats": {...}}"""

# CONTRATO 3 — log_decision() — ambos chamam
def log_decision(self, action_type: str, used_learned: bool,
                 strategy: str, result: bool):
    """Registra resultado da decisão. Alimenta feedback loop."""
```

---

## 7. COMO RESOLVER CONFLITOS

1. `git stash` → `git pull origin main` → `git stash pop`
2. Resolver preservando o código do OUTRO (nunca "accept mine" cegamente)
3. Commit com: `"MERGE-FIX: resolve conflito em [arquivo] — preserva [contexto]"`
4. Se não sabe o que o outro fez → LER o diff antes de resolver

---

## 8. O QUE NENHUM DOS DOIS DEVE FAZER

1. NÃO trabalhar em silo — sempre considerar o que o outro está fazendo
2. NÃO refazer o que o outro já fez — ler antes de codar
3. NÃO reescrever arquivos inteiros — patch cirúrgico
4. NÃO mudar assinaturas de métodos existentes sem avisar (BREAKING no commit)
5. NÃO remover regras R001-R020+ sem aprovação do Sergio
6. NÃO hardcodar credenciais, CPFs ou API keys
7. NÃO desativar anti-detection
8. NÃO fazer force push
9. NÃO commitar `.env`, `.json` de memória, ou screenshots
10. NÃO ignorar o trabalho do outro — somos um time

---

## 9. NOTAS COMPARTILHADAS (ambos editam)

_Espaço para anotações em tempo real entre os agentes:_

- **[2026-06-23 Claude]** Repositório revisado. Learning Engine grava mas não consulta. Skill Strategic Prompt Architect instalada. Próximo passo: implementar decide() no learning_engine.py.
- **[GENSPARK]** _(adicionar notas aqui)_

---

## 10. CRITÉRIOS DE SUCESSO

- [ ] Zero conflitos de merge em 5 commits consecutivos
- [ ] O agente consulta memória antes de 100% dos popups
- [ ] 2ª execução com mesmos leads é ≥30% mais rápida
- [ ] Vision API calls reduzidos em ≥40%
- [ ] Logs mostram `[LEARNING-DECISION]` em cada decisão
- [ ] Sergio confirma: "o agente aprendeu"
