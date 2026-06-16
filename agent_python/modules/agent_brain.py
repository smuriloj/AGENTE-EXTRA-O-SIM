"""
=============================================================================
  AGENT BRAIN v7.0 — Cerebro Autonomo do Robot
=============================================================================
  Sistema de decisao inteligente em 3 niveis:
  
  NIVEL 1: DOM/JS (GRATIS, ~5ms)
    → Resolve 90% das situacoes via JavaScript direto no browser
    → Popups conhecidos, campos, botoes, navegacao
  
  NIVEL 2: MEMORIA (GRATIS, ~10ms)  
    → Consulta experiencias passadas salvas em disco
    → Situacoes ja vistas + solucoes que funcionaram
  
  NIVEL 3: GPT-4o VISION ($0.03, ~3-5s)
    → Situacoes NOVAS nunca vistas antes
    → Analisa screenshot + SERGIO_BRAIN → decide → APRENDE
    → Proxima vez = Nivel 2 (nunca mais paga)
  
  LOOP AUTONOMO: Observe → Think → Act → Verify → Learn
  
  PERSISTENCIA: agent_python/data/brain_memory.json
  
  FILOSOFIA: "Voce ensina 1x, robot nunca mais erra"
=============================================================================
"""

import json
import os
import hashlib
import logging
import asyncio
import time
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger("agent.brain")


class AgentBrain:
    """Cerebro autonomo do robot — decide, executa, aprende.
    
    Centraliza TODAS as regras do Sergio + experiencias aprendidas
    num unico ponto de decisao consultado em TEMPO REAL.
    """

    VERSION = "7.0"

    # =========================================================================
    # SERGIO_RULES: Regras absolutas (NUNCA violadas)
    # Formato: lista de dicts com {id, regra, acao, prioridade}
    # Estas sao as regras IMUTAVEIS do Sergio.
    # Regras APRENDIDAS ficam no memory.json separadamente.
    # =========================================================================

    SERGIO_RULES = [
        {
            "id": "S01",
            "regra": "Banco Destino VAZIO → preencher com 318 (BMG)",
            "detectar": ["banco destino", "bancodestino", "banco_destino"],
            "condicao": "campo_vazio",
            "acao": "fill_banco_destino_318",
            "prioridade": 10,
        },
        {
            "id": "S02",
            "regra": "Banco Destino JA PREENCHIDO com qualquer codigo → NAO MEXER, seguir para Simular",
            "detectar": ["banco destino", "bancodestino"],
            "condicao": "campo_preenchido",
            "acao": "click_simular",
            "prioridade": 10,
        },
        {
            "id": "S03",
            "regra": "TODO popup que nao e da ficha do cliente → FECHAR imediatamente",
            "detectar": ["modal", "popup", "dialog", "alert"],
            "condicao": "popup_visivel",
            "acao": "close_all_popups",
            "prioridade": 9,
        },
        {
            "id": "S04",
            "regra": "Em hipotese nenhuma fica sozinho travado",
            "detectar": ["travado", "stuck", "timeout", "sem_acao"],
            "condicao": "sem_progresso",
            "acao": "emergency_escape",
            "prioridade": 10,
        },
        {
            "id": "S05",
            "regra": "Encontrou erro busca o DESISTIR a qualquer custo",
            "detectar": ["erro", "error", "falha", "exception"],
            "condicao": "erro_irrecuperavel",
            "acao": "desistir_e_proximo",
            "prioridade": 8,
        },
        {
            "id": "S06",
            "regra": "UF do Beneficio vazio → selecionar SAO PAULO, se nao achar desistir e seguir a vida",
            "detectar": ["uf do beneficio", "uf beneficio", "uf_beneficio"],
            "condicao": "campo_vazio",
            "acao": "fill_uf_sao_paulo",
            "prioridade": 7,
        },
        {
            "id": "S07",
            "regra": "Botao SIMULAR tem prioridade. NUNCA confundir com Desistir",
            "detectar": ["simular", "desistir"],
            "condicao": "escolher_botao",
            "acao": "click_simular",
            "prioridade": 9,
        },
        {
            "id": "S08",
            "regra": "Protocolo em atendimento → Continuar, depois Desistir",
            "detectar": ["protocolo em atendimento", "ja possui o protocolo", "tipo venda"],
            "condicao": "popup_protocolo",
            "acao": "click_continuar",
            "prioridade": 9,
        },
        {
            "id": "S09",
            "regra": "Beneficios INSS multiplos → selecionar o de MAIOR Renda Bruta",
            "detectar": ["beneficios", "benefícios", "selecionar", "renda bruta"],
            "condicao": "popup_beneficios",
            "acao": "click_selecionar_maior_renda",
            "prioridade": 8,
        },
        {
            "id": "S10",
            "regra": "Biometria → PULAR",
            "detectar": ["biometria", "biometrica", "prova de vida"],
            "condicao": "popup_biometria",
            "acao": "click_pular",
            "prioridade": 7,
        },
        {
            "id": "S11",
            "regra": "Sessao expirada ou acesso simultaneo → fechar popup e re-login",
            "detectar": ["sessao expirada", "acesso simultaneo", "sessão expirada", "acesso simultâneo"],
            "condicao": "sessao_invalida",
            "acao": "relogin",
            "prioridade": 10,
        },
        {
            "id": "S12",
            "regra": "Cliente vulneravel → popup Fechar, depois continuar normalmente",
            "detectar": ["cliente vulneravel", "cliente vulnerável", "atendimento diferenciado"],
            "condicao": "popup_vulneravel",
            "acao": "click_fechar",
            "prioridade": 8,
        },
    ]

    # =========================================================================
    # GPT SYSTEM PROMPT — montado dinamicamente com REGRAS + MEMORIA
    # =========================================================================

    BRAIN_PROMPT_TEMPLATE = """Voce e o CEREBRO de um robo de automacao que opera o portal BMG (dnabmg.help.com.br).
Voce DECIDE o que fazer em cada situacao. Suas decisoes sao FINAIS e IMEDIATAS.

═══ REGRAS ABSOLUTAS DO SERGIO (NUNCA VIOLAR) ═══
{sergio_rules}

═══ EXPERIENCIAS APRENDIDAS (memoria) ═══
{learned_experiences}

═══ CONTEXTO DA SESSAO ATUAL ═══
{session_context}

═══ ACOES DISPONIVEIS ═══
- close_popup: Fechar popup (Fechar/OK/Confirmar/X)
- click_simular: Clicar botao Simular
- click_desistir: Clicar botao Desistir
- click_continuar: Clicar botao Continuar
- click_pular: Clicar botao Pular
- click_selecionar: Clicar botao Selecionar
- fill_banco_destino_318: Preencher Banco Destino com 318
- fill_uf_sao_paulo: Selecionar SAO PAULO na UF
- scroll_down: Rolar pagina para baixo
- press_tab: Tab (blur para AngularJS)
- press_escape: Pressionar Escape
- wait_seconds_N: Esperar N segundos (ex: wait_seconds_3)
- navigate_prospeccao: Ir para tela de prospeccao
- reload_page: Recarregar pagina
- relogin: Fazer logout e login novamente
- desistir_e_proximo: Desistir do cliente e ir pro proximo
- nothing: Tudo OK, nenhuma acao necessaria

═══ FORMATO DE RESPOSTA (JSON) ═══
{{
    "situacao": "descricao do que vejo (1 frase)",
    "acoes": ["acao_1", "acao_2"],
    "raciocinio": "por que decidi isso (1 frase)",
    "confianca": 0.0 a 1.0,
    "aprender": "regra nova para memorizar (ou null se nao ha nada novo)"
}}

REGRAS DE RESPOSTA:
- SEMPRE JSON valido
- "acoes" e uma LISTA ordenada (executa na sequencia)
- Se confianca < 0.5: inclua "desistir_e_proximo" como ultima acao
- Se tela normal sem problema: {{"situacao":"tela ok","acoes":["nothing"],"raciocinio":"sem popup/erro","confianca":1.0,"aprender":null}}
"""

    def __init__(self, data_dir: str = "agent_python/data",
                 learning_engine=None):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

        self.memory_file = os.path.join(data_dir, "brain_memory.json")
        self.memory: Dict[str, Any] = self._load_memory()
        self.learning = learning_engine

        # Sessao atual
        self.session_log: List[Dict[str, Any]] = []
        self.decisions_made = 0
        self.decisions_dom = 0
        self.decisions_memory = 0
        self.decisions_gpt = 0
        self.total_cost = 0.0
        self.session_start = time.time()

        logger.info(f"[BRAIN] AgentBrain v{self.VERSION} inicializado")
        logger.info(f"[BRAIN] Regras Sergio: {len(self.SERGIO_RULES)}")
        logger.info(f"[BRAIN] Situacoes aprendidas: {len(self.memory.get('situacoes', {}))}")
        logger.info(f"[BRAIN] Regras aprendidas: {len(self.memory.get('regras_aprendidas', []))}")

    # =========================================================================
    # MEMORIA PERSISTENTE
    # =========================================================================

    def _load_memory(self) -> Dict[str, Any]:
        """Carrega memoria do disco."""
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                logger.info(f"[BRAIN] Memoria carregada: {os.path.getsize(self.memory_file)} bytes")
                return data
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"[BRAIN] Erro ao carregar memoria: {e}")
        return self._create_empty_memory()

    def _create_empty_memory(self) -> Dict[str, Any]:
        """Cria memoria vazia."""
        return {
            "version": self.VERSION,
            "created_at": datetime.now().isoformat(),
            "total_decisions": 0,
            "total_decisions_dom": 0,
            "total_decisions_memory": 0,
            "total_decisions_gpt": 0,
            "total_cost_usd": 0.0,

            # Situacoes ja vistas: {hash_da_situacao: {acao, sucesso, vezes_vista}}
            "situacoes": {},

            # Regras aprendidas pelo GPT (complementam SERGIO_RULES)
            "regras_aprendidas": [],

            # Popups aprendidos: {texto_popup: {acao, sucesso_pct, vezes_vista}}
            "popups": {},

            # Historico de sessoes
            "sessoes": [],
        }

    def save_memory(self):
        """Salva memoria no disco (atomic write)."""
        try:
            self.memory["last_saved"] = datetime.now().isoformat()
            self.memory["total_decisions"] = (
                self.memory.get("total_decisions", 0) + self.decisions_made
            )
            self.memory["total_decisions_dom"] = (
                self.memory.get("total_decisions_dom", 0) + self.decisions_dom
            )
            self.memory["total_decisions_memory"] = (
                self.memory.get("total_decisions_memory", 0) + self.decisions_memory
            )
            self.memory["total_decisions_gpt"] = (
                self.memory.get("total_decisions_gpt", 0) + self.decisions_gpt
            )
            self.memory["total_cost_usd"] = (
                self.memory.get("total_cost_usd", 0.0) + self.total_cost
            )

            tmp = self.memory_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.memory, f, ensure_ascii=False, indent=2, default=str)
            os.replace(tmp, self.memory_file)
            logger.info(f"[BRAIN] Memoria salva ({os.path.getsize(self.memory_file)} bytes)")
        except Exception as e:
            logger.error(f"[BRAIN] Erro ao salvar memoria: {e}")

    # =========================================================================
    # HASH DE SITUACAO — identifica telas ja vistas
    # =========================================================================

    def _hash_situation(self, page_text: str, visible_buttons: List[str],
                        popup_text: str = "") -> str:
        """Gera hash unico para uma situacao de tela.

        Usa texto do popup (se houver) + botoes visiveis.
        Assim, mesma tela + mesmos botoes = mesma situacao = mesma solucao.
        """
        normalized = (popup_text.lower().strip()[:200]
                      + "|" + ",".join(sorted(b.lower().strip() for b in visible_buttons))
                      + "|" + page_text.lower().strip()[:300])
        return hashlib.md5(normalized.encode()).hexdigest()[:16]

    # =========================================================================
    # NIVEL 1: DECISAO POR DOM/JS (gratis, ~5ms)
    # =========================================================================

    async def decide_by_dom(self, page) -> Optional[Dict[str, Any]]:
        """Analisa a pagina via DOM/JS e decide sem chamar GPT.

        Retorna dict com decisao ou None se nao conseguiu decidir.
        """
        try:
            dom_state = await page.evaluate("""
                () => {
                    const result = {
                        url: location.href,
                        has_modal: false,
                        modal_texts: [],
                        visible_buttons: [],
                        red_fields: [],
                        banco_destino_value: '',
                        banco_destino_valid: false,
                        uf_beneficio_value: '',
                        has_simular: false,
                        has_desistir: false,
                        page_text_snippet: (document.body.innerText || '').substring(0, 500).toLowerCase(),
                    };

                    // Detectar modais
                    const modalSels = [
                        '.modal.show', '.modal.in', '.modal[style*="display: block"]',
                        '[role="dialog"]', '.swal2-container', '.bootbox.modal',
                    ];
                    for (const sel of modalSels) {
                        for (const m of document.querySelectorAll(sel)) {
                            const rect = m.getBoundingClientRect();
                            if (rect.width > 50 && rect.height > 50) {
                                result.has_modal = true;
                                const txt = (m.innerText || '').substring(0, 300);
                                if (txt.trim()) result.modal_texts.push(txt.trim());
                            }
                        }
                    }

                    // Botoes visiveis
                    const btns = document.querySelectorAll('button, a.btn, input[type="button"]');
                    for (const b of btns) {
                        const rect = b.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            const t = (b.textContent || b.value || '').trim();
                            if (t && t.length < 50) result.visible_buttons.push(t);
                        }
                    }

                    // Banco Destino
                    const bd = document.getElementById('bancoDestino');
                    if (bd) {
                        result.banco_destino_value = (bd.value || '').trim();
                        result.banco_destino_valid = bd.classList.contains('ng-valid');
                    }

                    // UF Beneficio
                    const selects = document.querySelectorAll('select');
                    for (const s of selects) {
                        let label = '';
                        let p = s.parentElement;
                        for (let i = 0; i < 5 && p; i++) {
                            if (/uf.*benef/i.test(p.textContent || '')) { label = 'uf_beneficio'; break; }
                            p = p.parentElement;
                        }
                        if (label === 'uf_beneficio') {
                            result.uf_beneficio_value = s.value || '';
                        }
                    }

                    // Campos vermelhos
                    const ngInvalids = document.querySelectorAll('.ng-invalid:not(form):not(fieldset)');
                    for (const el of ngInvalids) {
                        const rect = el.getBoundingClientRect();
                        if (rect.width > 20 && rect.height > 10) {
                            let label = '';
                            let p = el.parentElement;
                            for (let i = 0; i < 3 && p; i++) {
                                const lt = (p.textContent || '').trim().substring(0, 50);
                                if (lt) { label = lt; break; }
                                p = p.parentElement;
                            }
                            result.red_fields.push({tag: el.tagName, label: label});
                        }
                    }

                    // Simular / Desistir
                    for (const b of btns) {
                        const t = (b.textContent || '').trim().toLowerCase();
                        if (t === 'simular') result.has_simular = true;
                        if (t === 'desistir') result.has_desistir = true;
                    }

                    return result;
                }
            """)

            if not dom_state:
                return None

            # ------------------------------------------------------------------
            # DECIDIR com base no DOM
            # ------------------------------------------------------------------

            acoes = []
            situacao = ""
            raciocinio = ""

            # POPUP DETECTADO → FECHAR
            if dom_state.get("has_modal") and dom_state.get("modal_texts"):
                modal_text = " | ".join(dom_state["modal_texts"]).lower()

                # Verificar regras do Sergio para este popup
                popup_acao = self._match_sergio_rule_for_text(modal_text)
                if popup_acao:
                    acoes.append(popup_acao)
                    situacao = f"Popup detectado: {modal_text[:80]}"
                    raciocinio = f"Regra Sergio aplicada → {popup_acao}"
                else:
                    # Popup desconhecido — tentar fechar genericamente
                    acoes.append("close_popup")
                    situacao = f"Popup desconhecido: {modal_text[:80]}"
                    raciocinio = "Popup nao reconhecido, fechando genericamente"

                # Verificar se ha MAIS popups (multi-popup)
                if len(dom_state.get("modal_texts", [])) > 1:
                    acoes.append("close_popup")  # Segundo popup
                    raciocinio += " (multiplos popups detectados)"

            # BANCO DESTINO
            elif (dom_state.get("banco_destino_value") == "" and
                  not dom_state.get("banco_destino_valid")):
                # Campo vazio → preencher 318
                acoes.append("fill_banco_destino_318")
                situacao = "Banco Destino vazio"
                raciocinio = "Regra S01: campo vazio → 318"

            elif (dom_state.get("banco_destino_value") and
                  dom_state.get("banco_destino_valid")):
                # Ja preenchido e valido → nao mexer
                pass  # Nada a fazer

            elif (dom_state.get("banco_destino_value") and
                  not dom_state.get("banco_destino_valid")):
                # Preenchido mas sem validacao → forcar blur
                acoes.append("press_tab")
                situacao = f"Banco Destino={dom_state['banco_destino_value']} sem ng-valid"
                raciocinio = "Regra S02: preenchido → Tab para validar"

            # UF BENEFICIO VAZIO
            if (not dom_state.get("uf_beneficio_value") or
                dom_state.get("uf_beneficio_value") == ""):
                # Verificar se tem campo de UF visivel e vazio
                for rf in dom_state.get("red_fields", []):
                    if "uf" in rf.get("label", "").lower() and "benef" in rf.get("label", "").lower():
                        acoes.append("fill_uf_sao_paulo")
                        situacao = (situacao + " + " if situacao else "") + "UF Beneficio vazio"
                        raciocinio = (raciocinio + " + " if raciocinio else "") + "Regra S06: UF vazio → SAO PAULO"
                        break

            if acoes:
                self.decisions_dom += 1
                self.decisions_made += 1
                return {
                    "nivel": 1,
                    "nivel_nome": "DOM/JS",
                    "situacao": situacao,
                    "acoes": acoes,
                    "raciocinio": raciocinio,
                    "confianca": 0.95,
                    "custo": 0.0,
                    "aprender": None,
                }

            return None  # DOM nao encontrou nada para decidir

        except Exception as e:
            logger.debug(f"[BRAIN-DOM] Erro: {e}")
            return None

    def _match_sergio_rule_for_text(self, text: str) -> Optional[str]:
        """Verifica se o texto bate com alguma regra do Sergio."""
        text_lower = text.lower()
        for rule in self.SERGIO_RULES:
            for keyword in rule.get("detectar", []):
                if keyword.lower() in text_lower:
                    return rule["acao"]
        return None

    # =========================================================================
    # NIVEL 2: DECISAO POR MEMORIA (gratis, ~10ms)
    # =========================================================================

    def decide_by_memory(self, page_text: str, visible_buttons: List[str],
                         popup_text: str = "") -> Optional[Dict[str, Any]]:
        """Consulta memoria de situacoes ja vistas.

        Se a mesma situacao (hash) ja foi resolvida com sucesso antes,
        retorna a mesma acao sem chamar GPT.
        """
        sit_hash = self._hash_situation(page_text, visible_buttons, popup_text)
        saved = self.memory.get("situacoes", {}).get(sit_hash)

        if saved and saved.get("sucesso_pct", 0) > 0.6 and saved.get("vezes_vista", 0) >= 1:
            self.decisions_memory += 1
            self.decisions_made += 1
            logger.info(
                f"[BRAIN-MEM] Situacao ja vista {saved['vezes_vista']}x "
                f"(sucesso {saved['sucesso_pct']:.0%}) → {saved['acoes']}"
            )
            return {
                "nivel": 2,
                "nivel_nome": "MEMORIA",
                "situacao": saved.get("situacao", "situacao memorizada"),
                "acoes": saved["acoes"],
                "raciocinio": f"Ja vi isso {saved['vezes_vista']}x, sucesso {saved['sucesso_pct']:.0%}",
                "confianca": min(saved["sucesso_pct"], 0.95),
                "custo": 0.0,
                "aprender": None,
                "_hash": sit_hash,
            }

        # Verificar popups memorizados
        if popup_text:
            popup_key = popup_text.lower().strip()[:100]
            popup_saved = self.memory.get("popups", {}).get(popup_key)
            if popup_saved and popup_saved.get("sucesso_pct", 0) > 0.6:
                self.decisions_memory += 1
                self.decisions_made += 1
                return {
                    "nivel": 2,
                    "nivel_nome": "MEMORIA-POPUP",
                    "situacao": f"Popup memorizado: {popup_key[:60]}",
                    "acoes": [popup_saved["acao"]],
                    "raciocinio": f"Popup ja visto {popup_saved.get('vezes_vista', 1)}x",
                    "confianca": min(popup_saved["sucesso_pct"], 0.95),
                    "custo": 0.0,
                    "aprender": None,
                }

        return None  # Memoria nao tem essa situacao

    # =========================================================================
    # NIVEL 3: DECISAO POR GPT-4o VISION ($0.03, ~3-5s)
    # =========================================================================

    async def decide_by_gpt(self, vision_module, screenshot_bytes: bytes,
                            context: str = "",
                            dom_state: Dict = None) -> Dict[str, Any]:
        """Chama GPT-4o Vision com SERGIO_BRAIN + memoria para decidir.

        CUSTO: ~$0.03 por chamada
        OBJETIVO: Resolver situacoes NOVAS e APRENDER para a proxima vez.
        """
        import base64

        try:
            # Montar prompt dinamico
            prompt = self._build_dynamic_prompt(context, dom_state)

            client = vision_module._get_client() if vision_module else None
            if not client:
                logger.warning("[BRAIN-GPT] Sem cliente OpenAI")
                return self._fallback_decision("API indisponivel")

            img_b64 = base64.b64encode(screenshot_bytes).decode("utf-8")

            messages = [
                {"role": "system", "content": prompt},
                {"role": "user", "content": [
                    {"type": "text", "text": f"SITUACAO: {context}\nDECIDA a acao."},
                    {"type": "image_url", "image_url": {
                        "url": f"data:image/png;base64,{img_b64}",
                        "detail": "high",
                    }},
                ]},
            ]

            response = await client.chat.completions.create(
                model="gpt-4o",
                messages=messages,
                max_tokens=400,
                temperature=0.1,
                response_format={"type": "json_object"},
            )

            raw = response.choices[0].message.content
            result = json.loads(raw)

            self.decisions_gpt += 1
            self.decisions_made += 1
            self.total_cost += 0.03

            decision = {
                "nivel": 3,
                "nivel_nome": "GPT-4o",
                "situacao": result.get("situacao", "?"),
                "acoes": result.get("acoes", ["nothing"]),
                "raciocinio": result.get("raciocinio", "?"),
                "confianca": result.get("confianca", 0.5),
                "custo": 0.03,
                "aprender": result.get("aprender"),
            }

            logger.info(
                f"[BRAIN-GPT] Decisao: {decision['acoes']} | "
                f"Confianca: {decision['confianca']:.0%} | "
                f"Raciocinio: {decision['raciocinio']}"
            )

            # AUTO-APRENDIZADO: salvar nova regra se GPT sugeriu
            if result.get("aprender"):
                self._learn_new_rule(result["aprender"])

            return decision

        except Exception as e:
            logger.error(f"[BRAIN-GPT] Erro: {e}")
            return self._fallback_decision(str(e))

    def _build_dynamic_prompt(self, context: str = "",
                              dom_state: Dict = None) -> str:
        """Monta o prompt GPT com regras + memoria + contexto."""

        # Regras do Sergio em texto
        sergio_text = "\n".join(
            f"  {r['id']}: {r['regra']}" for r in self.SERGIO_RULES
        )

        # Regras aprendidas
        learned = self.memory.get("regras_aprendidas", [])
        if learned:
            learned_text = "\n".join(
                f"  [APRENDIDA {i+1}]: {r}" for i, r in enumerate(learned[-20:])
            )
        else:
            learned_text = "  (nenhuma experiencia ainda — primeira sessao)"

        # Popups conhecidos da memoria
        popups = self.memory.get("popups", {})
        if popups:
            popup_lines = []
            for txt, info in list(popups.items())[:15]:
                popup_lines.append(
                    f"  '{txt[:50]}' → {info.get('acao', '?')} "
                    f"(visto {info.get('vezes_vista', 0)}x, "
                    f"sucesso {info.get('sucesso_pct', 0):.0%})"
                )
            learned_text += "\n\nPopups ja aprendidos:\n" + "\n".join(popup_lines)

        # Contexto da sessao
        elapsed = time.time() - self.session_start
        session_text = (
            f"  Tempo de sessao: {elapsed/60:.0f} min\n"
            f"  Decisoes esta sessao: {self.decisions_made} "
            f"(DOM: {self.decisions_dom}, Mem: {self.decisions_memory}, GPT: {self.decisions_gpt})\n"
            f"  Custo acumulado: ${self.total_cost:.3f}\n"
            f"  Situacao atual: {context}\n"
        )

        if dom_state:
            session_text += (
                f"  URL: {dom_state.get('url', '?')}\n"
                f"  Banco Destino: '{dom_state.get('banco_destino_value', '?')}' "
                f"(valid={dom_state.get('banco_destino_valid', '?')})\n"
                f"  Botoes visiveis: {dom_state.get('visible_buttons', [])[:10]}\n"
                f"  Campos vermelhos: {len(dom_state.get('red_fields', []))}\n"
            )

        return self.BRAIN_PROMPT_TEMPLATE.format(
            sergio_rules=sergio_text,
            learned_experiences=learned_text,
            session_context=session_text,
        )

    def _fallback_decision(self, reason: str) -> Dict[str, Any]:
        """Decisao de fallback seguro quando GPT falha."""
        return {
            "nivel": 3,
            "nivel_nome": "FALLBACK",
            "situacao": f"fallback: {reason}",
            "acoes": ["close_popup", "desistir_e_proximo"],
            "raciocinio": f"GPT indisponivel ({reason}), usando fallback seguro",
            "confianca": 0.3,
            "custo": 0.0,
            "aprender": None,
        }

    # =========================================================================
    # AUTO-APRENDIZADO
    # =========================================================================

    def _learn_new_rule(self, rule_text: str):
        """Salva nova regra aprendida pelo GPT."""
        learned = self.memory.setdefault("regras_aprendidas", [])

        # Evitar duplicatas
        if rule_text in learned:
            return

        learned.append(rule_text)
        logger.info(f"[BRAIN-LEARN] Nova regra aprendida: {rule_text}")

        # Manter maximo 100 regras (FIFO)
        if len(learned) > 100:
            self.memory["regras_aprendidas"] = learned[-100:]

        self.save_memory()

    def learn_situation_result(self, page_text: str, visible_buttons: List[str],
                               popup_text: str, acoes: List[str],
                               success: bool, situacao_desc: str = ""):
        """Registra resultado de uma decisao para aprendizado futuro.

        Chamado APOS executar as acoes, com o resultado (sucesso/falha).
        Proxima vez que a mesma situacao aparecer → Nivel 2 resolve.
        """
        sit_hash = self._hash_situation(page_text, visible_buttons, popup_text)
        situacoes = self.memory.setdefault("situacoes", {})

        if sit_hash in situacoes:
            entry = situacoes[sit_hash]
            entry["vezes_vista"] = entry.get("vezes_vista", 0) + 1
            old_pct = entry.get("sucesso_pct", 0.5)
            n = entry["vezes_vista"]
            # Media movel exponencial
            entry["sucesso_pct"] = old_pct * 0.7 + (1.0 if success else 0.0) * 0.3
            if success and acoes:
                entry["acoes"] = acoes  # Atualizar com acao que funcionou
            entry["last_seen"] = datetime.now().isoformat()
        else:
            situacoes[sit_hash] = {
                "situacao": situacao_desc[:200],
                "acoes": acoes,
                "sucesso_pct": 1.0 if success else 0.0,
                "vezes_vista": 1,
                "first_seen": datetime.now().isoformat(),
                "last_seen": datetime.now().isoformat(),
            }

        # Aprender popup especificamente
        if popup_text and acoes:
            popup_key = popup_text.lower().strip()[:100]
            popups = self.memory.setdefault("popups", {})
            if popup_key in popups:
                entry = popups[popup_key]
                entry["vezes_vista"] = entry.get("vezes_vista", 0) + 1
                old_pct = entry.get("sucesso_pct", 0.5)
                entry["sucesso_pct"] = old_pct * 0.7 + (1.0 if success else 0.0) * 0.3
                if success:
                    entry["acao"] = acoes[0]
            else:
                popups[popup_key] = {
                    "acao": acoes[0],
                    "sucesso_pct": 1.0 if success else 0.0,
                    "vezes_vista": 1,
                }

        # Auto-save periodicamente (a cada 10 decisoes)
        if self.decisions_made % 10 == 0:
            self.save_memory()

    # =========================================================================
    # DECISAO PRINCIPAL: 3 NIVEIS ESCALONADOS
    # =========================================================================

    async def decide(self, page, vision_module=None,
                     context: str = "",
                     force_gpt: bool = False) -> Dict[str, Any]:
        """DECISAO PRINCIPAL — 3 niveis escalonados.

        1. DOM/JS (gratis, 5ms) → resolve 90%
        2. Memoria (gratis, 10ms) → resolve 8%
        3. GPT-4o Vision ($0.03, 3-5s) → resolve 2% restantes + APRENDE

        Args:
            page: Playwright page object
            vision_module: VisionModule (para nivel 3)
            context: Descricao textual da situacao
            force_gpt: Forcar nivel 3 (ignorar 1 e 2)

        Returns:
            Dict com decisao: {nivel, acoes, raciocinio, confianca, custo}
        """

        # NIVEL 1: DOM/JS
        if not force_gpt:
            dom_decision = await self.decide_by_dom(page)
            if dom_decision:
                logger.info(
                    f"[BRAIN] NIVEL 1 (DOM): {dom_decision['acoes']} "
                    f"| {dom_decision['raciocinio']}"
                )
                return dom_decision

        # NIVEL 2: MEMORIA
        if not force_gpt:
            try:
                # Extrair info para hash
                dom_info = await page.evaluate("""
                    () => ({
                        text: (document.body.innerText || '').substring(0, 500),
                        buttons: Array.from(document.querySelectorAll('button, a.btn'))
                            .filter(b => { const r = b.getBoundingClientRect(); return r.width > 0; })
                            .map(b => (b.textContent || '').trim())
                            .filter(t => t.length > 0 && t.length < 50)
                            .slice(0, 15),
                        popup: (() => {
                            const m = document.querySelector('.modal.show, .modal.in, [role="dialog"]');
                            return m ? (m.innerText || '').substring(0, 200) : '';
                        })(),
                    })
                """)
                if dom_info:
                    mem_decision = self.decide_by_memory(
                        dom_info.get("text", ""),
                        dom_info.get("buttons", []),
                        dom_info.get("popup", ""),
                    )
                    if mem_decision:
                        logger.info(
                            f"[BRAIN] NIVEL 2 (MEM): {mem_decision['acoes']} "
                            f"| {mem_decision['raciocinio']}"
                        )
                        return mem_decision
            except Exception as e:
                logger.debug(f"[BRAIN] Nivel 2 falhou: {e}")

        # NIVEL 3: GPT-4o VISION
        if vision_module:
            try:
                screenshot = await page.screenshot(type="png")

                # Pegar DOM state para incluir no prompt
                dom_state = None
                try:
                    dom_state = await page.evaluate("""
                        () => ({
                            url: location.href,
                            banco_destino_value: (document.getElementById('bancoDestino') || {}).value || '',
                            banco_destino_valid: (document.getElementById('bancoDestino') || {}).classList
                                ? document.getElementById('bancoDestino').classList.contains('ng-valid')
                                : false,
                            visible_buttons: Array.from(document.querySelectorAll('button, a.btn'))
                                .filter(b => { const r = b.getBoundingClientRect(); return r.width > 0; })
                                .map(b => (b.textContent || '').trim())
                                .filter(t => t.length > 0 && t.length < 50)
                                .slice(0, 15),
                            red_fields: document.querySelectorAll('.ng-invalid:not(form)').length,
                        })
                    """)
                except Exception:
                    pass

                gpt_decision = await self.decide_by_gpt(
                    vision_module, screenshot, context, dom_state
                )
                logger.info(
                    f"[BRAIN] NIVEL 3 (GPT): {gpt_decision['acoes']} "
                    f"| {gpt_decision['raciocinio']} "
                    f"| custo=${gpt_decision['custo']:.3f}"
                )
                return gpt_decision

            except Exception as e:
                logger.error(f"[BRAIN] Nivel 3 falhou: {e}")

        # FALLBACK ABSOLUTO: Fechar popups + seguir
        return self._fallback_decision("todos os 3 niveis falharam")

    # =========================================================================
    # LOOP AUTONOMO: Observe → Think → Act → Verify → Learn
    # =========================================================================

    async def autonomous_loop(self, page, vision_module, flow_executor,
                              context: str = "",
                              max_iterations: int = 15,
                              timeout_seconds: float = 60.0) -> Dict[str, Any]:
        """LOOP AUTONOMO — O coracao do agente inteligente.

        Ciclo:
        1. OBSERVE  — lê DOM, detecta modais/botoes/campos
        2. THINK    — decide() com 3 niveis (DOM→Memoria→GPT)
        3. ACT      — executa as acoes decididas
        4. VERIFY   — verifica se a acao funcionou
        5. LEARN    — registra resultado na memoria

        Roda ate:
        - Acao = "nothing" (tela ok, nada a fazer) → return sucesso
        - Acao = "desistir_e_proximo" → return desistir
        - max_iterations esgotadas → return timeout
        - timeout_seconds atingido → return timeout

        Args:
            page: Playwright page object
            vision_module: VisionModule para nivel 3
            flow_executor: BMGFlowExecutor para executar acoes complexas
            context: Contexto descritivo (ex: "processando cliente CPF xxx")
            max_iterations: Maximo de iteracoes do loop
            timeout_seconds: Timeout total em segundos

        Returns:
            Dict com resultado: {success, iterations, acoes_executadas, reason}
        """
        loop_start = time.time()
        iterations = 0
        acoes_executadas = []
        last_situation = ""

        logger.info(f"[BRAIN-LOOP] Iniciando loop autonomo: {context} "
                     f"(max {max_iterations} iteracoes, timeout {timeout_seconds}s)")

        while iterations < max_iterations:
            iterations += 1
            elapsed = time.time() - loop_start

            if elapsed > timeout_seconds:
                logger.warning(f"[BRAIN-LOOP] Timeout! {elapsed:.0f}s > {timeout_seconds}s")
                break

            logger.info(f"[BRAIN-LOOP] === Iteracao {iterations}/{max_iterations} "
                         f"({elapsed:.0f}s) ===")

            # ---- 1. OBSERVE: Capturar estado da pagina ----
            try:
                dom_info = await page.evaluate("""
                    () => ({
                        text: (document.body.innerText || '').substring(0, 500),
                        buttons: Array.from(document.querySelectorAll('button, a.btn'))
                            .filter(b => { const r = b.getBoundingClientRect(); return r.width > 0; })
                            .map(b => (b.textContent || '').trim())
                            .filter(t => t.length > 0 && t.length < 50)
                            .slice(0, 15),
                        popup: (() => {
                            const m = document.querySelector('.modal.show, .modal.in, [role="dialog"]');
                            return m ? (m.innerText || '').substring(0, 200) : '';
                        })(),
                        url: location.href,
                    })
                """)
            except Exception as e:
                logger.error(f"[BRAIN-LOOP] Erro ao observar pagina: {e}")
                acoes_executadas.append("observe_failed")
                await asyncio.sleep(1)
                continue

            # ---- 2. THINK: Decidir acao ----
            decision = await self.decide(
                page=page,
                vision_module=vision_module,
                context=f"{context} | iter={iterations} | {last_situation}",
                force_gpt=False,
            )

            acoes = decision.get("acoes", ["nothing"])
            situacao = decision.get("situacao", "?")
            nivel = decision.get("nivel_nome", "?")
            confianca = decision.get("confianca", 0.0)

            logger.info(f"[BRAIN-LOOP] Decisao [{nivel}]: {acoes} "
                         f"| Sit: {situacao} | Conf: {confianca:.0%}")

            # Checar condicoes de parada
            if acoes == ["nothing"] or (len(acoes) == 1 and acoes[0] == "nothing"):
                logger.info("[BRAIN-LOOP] Tela OK — nada a fazer. Saindo do loop.")
                return {
                    "success": True,
                    "iterations": iterations,
                    "acoes_executadas": acoes_executadas,
                    "reason": "tela_ok",
                    "last_situation": situacao,
                }

            if "desistir_e_proximo" in acoes:
                logger.info("[BRAIN-LOOP] Decisao: desistir_e_proximo. Saindo do loop.")
                # Executar desistir via flow_executor
                try:
                    await flow_executor._smart_desistir()
                except Exception:
                    pass
                return {
                    "success": False,
                    "iterations": iterations,
                    "acoes_executadas": acoes_executadas + ["desistir_e_proximo"],
                    "reason": "desistir",
                    "last_situation": situacao,
                }

            # ---- 3. ACT: Executar acoes decididas ----
            action_success = True
            for acao in acoes:
                try:
                    ok = await self._execute_brain_action(
                        acao, page, flow_executor
                    )
                    acoes_executadas.append(acao)
                    if not ok:
                        action_success = False
                        logger.warning(f"[BRAIN-LOOP] Acao '{acao}' falhou")
                except Exception as e:
                    logger.error(f"[BRAIN-LOOP] Erro executando '{acao}': {e}")
                    action_success = False
                    acoes_executadas.append(f"{acao}:ERRO")

            # Esperar breve para o portal processar
            await asyncio.sleep(0.5)

            # ---- 4. VERIFY: Verificar se funcionou ----
            try:
                post_dom = await page.evaluate("""
                    () => ({
                        has_modal: !!(document.querySelector('.modal.show, .modal.in, [role="dialog"]')),
                        page_text: (document.body.innerText || '').substring(0, 300).toLowerCase(),
                    })
                """)
                # Verificar se popup foi fechado (se era popup)
                if "popup" in situacao.lower() or "modal" in situacao.lower():
                    if not post_dom.get("has_modal", True):
                        action_success = True
                        logger.info("[BRAIN-LOOP] ✅ Popup fechado com sucesso!")
                    else:
                        action_success = False
                        logger.warning("[BRAIN-LOOP] ⚠ Popup ainda visivel apos acao")
            except Exception:
                pass  # Verify falhou, seguir com o resultado anterior

            # ---- 5. LEARN: Registrar resultado ----
            if dom_info:
                self.learn_situation_result(
                    page_text=dom_info.get("text", ""),
                    visible_buttons=dom_info.get("buttons", []),
                    popup_text=dom_info.get("popup", ""),
                    acoes=acoes,
                    success=action_success,
                    situacao_desc=situacao,
                )

            last_situation = situacao

            # Se mesma situacao 3x seguidas → escalar
            recent_sits = [a for a in acoes_executadas[-6:]]
            if len(recent_sits) >= 6 and len(set(recent_sits)) <= 2:
                logger.warning("[BRAIN-LOOP] Loop detectado! Mesma acao 3x seguidas → escalando")
                # Forcar GPT na proxima iteracao
                force_decision = await self.decide(
                    page=page,
                    vision_module=vision_module,
                    context=f"LOOP DETECTADO: mesma acao repetida 3x. {context}",
                    force_gpt=True,
                )
                if force_decision.get("acoes", ["nothing"]) != ["nothing"]:
                    for acao in force_decision["acoes"]:
                        try:
                            await self._execute_brain_action(acao, page, flow_executor)
                            acoes_executadas.append(f"escalated:{acao}")
                        except Exception:
                            pass
                await asyncio.sleep(1)

        # Esgotou iteracoes ou timeout
        logger.warning(f"[BRAIN-LOOP] Loop terminou: {iterations} iteracoes, "
                        f"{time.time() - loop_start:.0f}s")
        self.save_memory()

        return {
            "success": False,
            "iterations": iterations,
            "acoes_executadas": acoes_executadas,
            "reason": "max_iterations" if iterations >= max_iterations else "timeout",
            "last_situation": last_situation,
        }

    async def _execute_brain_action(self, action: str, page,
                                     flow_executor) -> bool:
        """Executa uma acao individual decidida pelo Brain.

        Mapeia nomes de acoes para comandos reais do Playwright/FlowExecutor.
        Este e o PONTE entre o cerebro e o mundo real.
        """
        action = action.lower().strip()
        logger.info(f"[BRAIN-ACT] Executando: {action}")

        try:
            # ---- POPUPS ----
            if action in ("close_popup", "close_all_popups", "click_fechar"):
                closed = await flow_executor._close_bmg_known_popups()
                await asyncio.sleep(0.3)
                closed += await flow_executor._close_all_popups()
                return closed > 0

            if action == "click_ok":
                return await self._click_button_by_texts(page, ["OK", "Ok", "ok"])

            if action == "click_confirmar":
                return await self._click_button_by_texts(
                    page, ["Confirmar", "confirmar", "CONFIRMAR"]
                )

            if action == "click_continuar":
                return await self._click_button_by_texts(
                    page, ["Continuar", "continuar", "CONTINUAR"]
                )

            if action == "click_pular":
                return await self._click_button_by_texts(
                    page, ["Pular", "pular", "PULAR", "Skip"]
                )

            # ---- BOTOES DE ACAO ----
            if action == "click_simular":
                return await flow_executor._scroll_and_find_button("Simular")

            if action == "click_desistir":
                return await flow_executor._smart_desistir()

            if action == "click_selecionar" or action == "click_selecionar_maior_renda":
                return await flow_executor._handle_beneficios_popup()

            # ---- CAMPOS ----
            if action == "fill_banco_destino_318":
                return await flow_executor._always_ensure_banco_destino_318()

            if action == "fill_uf_sao_paulo":
                return await flow_executor._fill_uf_beneficio_sao_paulo()

            # ---- NAVEGACAO ----
            if action == "scroll_down":
                await page.evaluate("window.scrollBy(0, 400)")
                return True

            if action == "press_tab":
                await page.keyboard.press("Tab")
                return True

            if action == "press_escape":
                await page.keyboard.press("Escape")
                return True

            if action.startswith("wait_seconds_"):
                secs = int(action.replace("wait_seconds_", ""))
                await asyncio.sleep(min(secs, 10))
                return True

            if action == "wait":
                await asyncio.sleep(2)
                return True

            if action == "navigate_prospeccao":
                await page.goto(
                    "https://dnabmg.help.com.br/#/proposta/prospeccao",
                    wait_until="domcontentloaded", timeout=15000,
                )
                await asyncio.sleep(2)
                return True

            if action == "reload_page":
                await page.reload(timeout=15000)
                await asyncio.sleep(3)
                return True

            if action == "relogin":
                return await flow_executor.execute_login()

            if action == "desistir_e_proximo":
                return await flow_executor._smart_desistir()

            if action == "extract_products":
                products = await flow_executor._extract_products_dom()
                return len(products) > 0

            if action == "emergency_escape":
                return await flow_executor._emergency_escape("brain_action")

            if action == "nothing":
                return True

            # Acao desconhecida
            logger.warning(f"[BRAIN-ACT] Acao desconhecida: '{action}'")
            return False

        except Exception as e:
            logger.error(f"[BRAIN-ACT] Erro em '{action}': {e}")
            return False

    async def _click_button_by_texts(self, page,
                                      texts: List[str]) -> bool:
        """Tenta clicar em um botao por multiplos textos possíveis."""
        for text in texts:
            try:
                btn = await page.query_selector(f"button:has-text('{text}')")
                if btn and await btn.is_visible():
                    await btn.click()
                    logger.info(f"[BRAIN-ACT] Clicou botao: '{text}'")
                    return True
            except Exception:
                continue

        # Fallback: tentar com JS
        for text in texts:
            try:
                clicked = await page.evaluate("""
                    (btnText) => {
                        const btns = document.querySelectorAll('button, a.btn, input[type="button"]');
                        for (const b of btns) {
                            if ((b.textContent || b.value || '').trim().toLowerCase().includes(btnText.toLowerCase())) {
                                b.click();
                                return true;
                            }
                        }
                        return false;
                    }
                """, text)
                if clicked:
                    logger.info(f"[BRAIN-ACT] Clicou botao via JS: '{text}'")
                    return True
            except Exception:
                continue

        return False

    # =========================================================================
    # SESSAO — Inicio e Fim
    # =========================================================================

    def start_session(self):
        """Marca inicio da sessao e reseta contadores."""
        self.session_start = time.time()
        self.decisions_made = 0
        self.decisions_dom = 0
        self.decisions_memory = 0
        self.decisions_gpt = 0
        self.total_cost = 0.0
        self.session_log = []
        logger.info(f"[BRAIN] Nova sessao iniciada | "
                     f"Memoria: {len(self.memory.get('situacoes', {}))} situacoes, "
                     f"{len(self.memory.get('regras_aprendidas', []))} regras aprendidas")

    def end_session(self):
        """Finaliza sessao, salva memoria e registra estatisticas."""
        elapsed = time.time() - self.session_start if self.session_start else 0

        session_record = {
            "timestamp": datetime.now().isoformat(),
            "duration_minutes": elapsed / 60,
            "decisions": self.decisions_made,
            "decisions_dom": self.decisions_dom,
            "decisions_memory": self.decisions_memory,
            "decisions_gpt": self.decisions_gpt,
            "cost_usd": self.total_cost,
        }

        sessions = self.memory.setdefault("sessoes", [])
        sessions.append(session_record)
        # Manter maximo 50 sessoes
        if len(sessions) > 50:
            self.memory["sessoes"] = sessions[-50:]

        self.save_memory()
        stats = self.get_stats()
        logger.info(f"[BRAIN] Sessao finalizada | {stats}")

    # =========================================================================
    # ESTATISTICAS
    # =========================================================================

    def get_stats(self) -> str:
        """Retorna estatisticas formatadas da sessao."""
        elapsed = time.time() - self.session_start if self.session_start else 0
        total_hist = self.memory.get("total_decisions", 0)

        return (
            f"[BRAIN STATS] Sessao: {self.decisions_made} decisoes em {elapsed/60:.1f}min "
            f"(DOM:{self.decisions_dom} MEM:{self.decisions_memory} GPT:{self.decisions_gpt}) "
            f"| Custo: ${self.total_cost:.3f} "
            f"| Historico: {total_hist} decisoes totais "
            f"| Situacoes memorizadas: {len(self.memory.get('situacoes', {}))} "
            f"| Regras aprendidas: {len(self.memory.get('regras_aprendidas', []))}"
        )
