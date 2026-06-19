# CLAUDE.md — AGENTE-EXTRA-O-SIM

## Regra principal

Para TODAS as solicitacoes do usuario, utilize a skill **Strategic Prompt Architect** (`.claude/skills/strategic-prompt-architect.md`) como framework de pensamento:

1. Diagnostique a dor real por tras do pedido.
2. Identifique o modelo mental errado vs. o correto.
3. Produza especificacao estrategica com logica tecnica, restricoes e criterios de aceite.
4. Quando o prompt sera enviado a outro agente (Genspark, etc.), gere o prompt mestre completo e autocontido.

## Contexto do projeto

Sistema hibrido **Flutter + Python** para automacao de ativacao de leads e simulacao de credito no portal BMG.

- **Flutter** (`lib/`): Dashboard UI (Provider, dark theme, 5 telas)
- **Python** (`agent_python/`): Agente Playwright com FSM de 21 estados, GPT-4o Vision, anti-detection, rule engine (R001-R020), Excel manager
- **3 modulos**: A+C (acionamento), EXT (extracao), SIM (simulacao por CPF)
- **GUI desktop**: `run_agent.py` (Tkinter, 3.331 linhas)

## Regras tecnicas inegociaveis

1. DOM-first, Vision como fallback (economia de custo)
2. Anti-detection SEMPRE ativo
3. Rule engine com prioridade — respeitar ordem R001-R020
4. Credenciais apenas via `.env`, nunca hardcoded
5. Seletores com fallback (ID -> CSS -> XPath -> Vision)
6. FSM com transicoes explicitas
7. Excel com validacao antes de gravar

## Coordenacao multi-agente

- **Genspark** tambem atua na mesma branch
- Sempre considerar risco de conflito de merge
- Preferir mudancas cirurgicas em arquivos grandes (`run_agent.py`)
- Comunicar claramente quais arquivos foram alterados

## Problemas conhecidos

- Credenciais expostas no historico Git (precisam ser rotacionadas)
- `run_agent.py` e um monolito de 3.331 linhas
- Sem testes unitarios
- Logs podem conter dados sensiveis (CPF, senhas)
- Learning engine nao e thread-safe
