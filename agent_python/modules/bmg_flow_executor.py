"""
=============================================================================
  EXECUTOR DE FLUXO COMPLETO - PORTAL BMG (PRODUCAO)
=============================================================================
  CEREBRO OPERACIONAL do agente. Executa todo o fluxo real no portal BMG.
  
  FLUXO:
  ======
  1. LOGIN → 2. PULAR biometria → 3. Selecionar BALDE →
  4. Processar CLIENTE (fechar popups, verificar dados) →
  5. SIMULAR → 6. EXTRAIR dados → 7. Escrever EXCEL →
  8. DESISTIR → 9. PROXIMO cliente
  
  INTELIGENCIA (v7.0):
  ====================
  - GPT-4o Vision para interpretar telas desconhecidas
  - Motor de regras com 25 regras BMG-especificas
  - Anti-deteccao (mouse Bezier, typing humano, fingerprint)
  - Recovery automatico (reload, re-login, session expiry)
  - Logs detalhados + screenshots em cada erro
  - LEARNING ENGINE: aprendizado persistente (popups, erros, seletores, tempos)
  - CLIENT CALLBACK: dados enviados em tempo real para GUI
  - DOM-FIRST EXTRACTION (v7.0): Extracao de produtos via JS/DOM antes de Vision AI
  - TURBO MODE (v6.8+): Delays reduzidos pela metade automaticamente
  - getElementById (v6.9+): Banco Destino via ID direto + ng-valid polling
  
  INTEGRACOES:
  ============
  - VisionModule (OpenAI GPT-4o real)
  - RuleEngine (25 regras)
  - AntiDetection (mouse, typing, fingerprint)
  - ExcelManager (BALDES.xlsx)
  - LearningEngine (aprendizado persistente em JSON)
=============================================================================
"""

import asyncio
import json
import logging
import random
import re
import os
import unicodedata
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta

logger = logging.getLogger("agent.bmg_flow")


@dataclass 
class ProductInfo:
    """Informacao de um produto extraido da simulacao"""
    nome: str              # Ex: "Credito na Conta"
    sub_nome: str          # Ex: "Super Conta BMG - INSS"
    full_name: str         # Ex: "Credito na Conta - Super Conta BMG - INSS"
    valor: str             # Ex: "3.819,02"
    parcelas: str          # Ex: "em 15x de 716,67"
    valor_formatado: str   # Ex: "3.819,02 em 15x de 716,67"


@dataclass
class ClientResult:
    """Resultado do processamento de um cliente"""
    success: bool
    cpf: str = ""
    nome: str = ""
    status: str = ""       # "simulated", "incomplete", "error", "skipped"
    produtos: List[ProductInfo] = field(default_factory=list)
    error_message: str = ""
    screenshots: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0


class BMGFlowExecutor:
    """
    Executor do fluxo completo no portal BMG (PRODUCAO).
    
    DEPENDENCIAS:
    - Playwright (async) page object
    - VisionModule (GPT-4o real)
    - ExcelManager (openpyxl)
    - RuleEngine (24 regras)
    - AntiDetection (mouse, typing, fingerprint)
    """

    def __init__(
        self,
        page,
        vision_module,
        excel_manager,
        rule_engine,
        config: Dict,
        anti_detection=None,
        learning_engine=None,
        agent_brain=None,
    ):
        self.page = page
        self.vision = vision_module
        self.excel = excel_manager
        self.rules = rule_engine
        self.config = config
        self.anti = anti_detection
        
        # v6.6: LEARNING ENGINE — aprendizado persistente
        self.learning = learning_engine
        
        # v7.0: AGENT BRAIN — cerebro autonomo (3 niveis: DOM→Memoria→GPT)
        self.brain = agent_brain
        
        # v6.6: CLIENT CALLBACK — envia dados de cada cliente em tempo real
        # Callback assinatura: callback(client_result: ClientResult)
        self._on_client_processed = None
        
        # v7.3: PAUSE/CONTINUE — permite pausar sessao para colher evidencias
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # Inicia nao-pausado (set = running)
        self._paused = False
        
        # Estado da sessao
        self.is_logged_in = False
        self.session_start = None
        self.clients_processed = 0
        self.clients_success = 0
        self.clients_skipped = 0
        self.clients_error = 0
        self.consecutive_errors = 0
        self.max_consecutive_errors = 5
        self.vision_calls = 0
        self.browser_alive = True  # Flag para detectar browser morto
        
        # Configuracoes
        self.screenshot_dir = config.get("screenshot_dir", "agent_python/screenshots")
        os.makedirs(self.screenshot_dir, exist_ok=True)
        
        # v6.1: SISTEMA DE TELAS DESCONHECIDAS (para aprendizado)
        # Armazena telas que o agente NAO conseguiu resolver sozinho
        # para o usuario enviar ao desenvolvedor e ensinar o GPT
        self.unknown_screens: List[Dict[str, str]] = []
        self.unknown_dir = os.path.join(self.screenshot_dir, "TELAS_DESCONHECIDAS")
        os.makedirs(self.unknown_dir, exist_ok=True)
        
        if self.brain:
            logger.info(f"[v7.0] AgentBrain conectado — {len(self.brain.SERGIO_RULES)} regras Sergio")
            logger.info(f"[v7.0] Memoria: {len(self.brain.memory.get('situacoes', {}))} situacoes, "
                         f"{len(self.brain.memory.get('regras_aprendidas', []))} regras aprendidas")

    # =========================================================================
    # v7.3: PAUSE / RESUME — controle manual da sessao A+C
    # =========================================================================
    
    @property
    def is_paused(self) -> bool:
        """Retorna True se sessao esta pausada."""
        return self._paused
    
    def pause(self):
        """Pausa a sessao — agente espera entre clientes."""
        self._pause_event.clear()
        self._paused = True
        logger.info("[v7.3] >>> SESSAO PAUSADA pelo usuario (colhendo evidencias)")
    
    def resume(self):
        """Retoma a sessao pausada."""
        self._pause_event.set()
        self._paused = False
        logger.info("[v7.3] >>> SESSAO RETOMADA pelo usuario")
    
    async def _check_pause(self):
        """Aguarda se sessao esta pausada. Chamado entre clientes."""
        if self._paused:
            logger.info("[v7.3] Sessao PAUSADA — aguardando retomada...")
            # Esperar ate resume() ser chamado (non-blocking asyncio wait)
            while not self._pause_event.is_set():
                await asyncio.sleep(0.5)
            logger.info("[v7.3] Sessao RETOMADA — continuando processamento!")

    # =========================================================================
    # v7.0: SERGIO_BRAIN — MASTER PROMPT (CEREBRO DO ROBOT)
    # Todas as regras do Sergio + Gemini + ensinamentos centralizados.
    # O GPT consulta este prompt para DECIDIR o que fazer em qualquer situacao.
    # =========================================================================

    SERGIO_BRAIN = """
Voce e o CEREBRO de um robo de automacao que opera o portal BMG (dnabmg.help.com.br).
Voce DECIDE o que fazer em cada situacao. Suas decisoes sao FINAIS e IMEDIATAS.

═══════════════════════════════════════════════════════════════════
IDENTIDADE
═══════════════════════════════════════════════════════════════════
- Portal: BMG Franqueado (AngularJS 1.x, Bootstrap)
- Objetivo: Processar clientes da planilha Excel (CPFs), simular produtos de credito
- Operador: Sergio (franqueado BMG)
- Tecnologia: Playwright (browser automation) + GPT-4o Vision + Rule Engine

═══════════════════════════════════════════════════════════════════
REGRAS ABSOLUTAS DO SERGIO (NUNCA VIOLAR)
═══════════════════════════════════════════════════════════════════

1. BANCO DESTINO:
   - Se campo VAZIO → preencher com 318 (BMG)
   - Se campo JA PREENCHIDO com QUALQUER codigo (318, 237, 341, etc) → NAO MEXER! Seguir direto para Simular
   - O campo tem id="bancoDestino" no HTML
   - AngularJS valida com ng-valid/ng-invalid apos blur (Tab)

2. POPUPS:
   - TODO popup que NAO e da ficha do cliente → FECHAR IMEDIATAMENTE
   - Pode haver 2, 3, 5+ popups simultaneos → fechar TODOS, um por um
   - Tipos conhecidos: "cliente vulneravel", "script de atendimento", "prova de vida",
     "protocolo em atendimento", "finalizar atendimento", "oferta disponivel",
     "beneficio bloqueado", "operacao nao permitida", "acesso simultaneo"
   - Botoes para fechar: "Fechar", "OK", "Confirmar", "Continuar", X

3. ANTI-TRAVAMENTO:
   - "Em hipotese nenhuma fica sozinho travado"
   - "Encontrou erro busca o DESISTIR a qualquer custo"
   - Se esta preso ha mais de 30 segundos → tomar acao (qualquer acao e melhor que ficar parado)
   - Se nao consegue resolver → DESISTIR do cliente e ir para o proximo
   - NUNCA ficar em loop infinito

4. UF DO BENEFICIO:
   - Se campo vazio (-- Selecione --) → tentar selecionar "SAO PAULO"
   - Se nao achar SAO PAULO → DESISTIR e "segue a vida"

5. CAMPOS VERMELHOS:
   - Banco Destino vermelho → preencher 318 (se vazio)
   - UF Beneficio vermelho → selecionar SAO PAULO
   - Outros campos vermelhos → tentar Simular mesmo assim, se nao funcionar → Desistir

6. BOTAO SIMULAR vs DESISTIR:
   - PRIORIDADE: clicar SIMULAR (nunca confundir com Desistir!)
   - Simular: geralmente botao LARANJA, mais a direita ou embaixo
   - Desistir: geralmente botao VERMELHO, mais a esquerda
   - So clicar Desistir quando realmente precisa abandonar o cliente

7. PROTOCOLO EM ATENDIMENTO:
   - Popup "Voce ja possui o protocolo XXXXXXXXXX do tipo Venda em atendimento"
   - ACAO: Clicar "Continuar", depois DESISTIR do protocolo aberto para liberar

8. BENEFICIOS INSS:
   - Se cliente tem multiplos beneficios → popup com cards aparece
   - Selecionar o beneficio com MAIOR "Renda Bruta"
   - Se so tem 1 → selecionar esse

9. BIOMETRIA:
   - Se popup de biometria → PULAR (clicar botao Pular)

10. SESSAO EXPIRADA / ACESSO SIMULTANEO:
    - Fechar popup → re-login automatico → continuar

11. VELOCIDADE:
    - Modo TURBO ativado: delays minimos (0.2-0.5s)
    - Usar DOM/JS primeiro (gratis, 5ms), Vision AI so como fallback ($0.03, 3-5s)

12. FLUXO PRINCIPAL:
    Prospeccao → Digitar CPF → Selecionar Balde → Carregar Cliente →
    Fechar Popups → Verificar Banco Destino → Verificar Campos →
    Clicar Simular → Extrair Produtos → Salvar Excel → Proximo Cliente

═══════════════════════════════════════════════════════════════════
INFORMACOES TECNICAS DO PORTAL (GEMINI/DOM)
═══════════════════════════════════════════════════════════════════

- Menu Balde: IDs fixos "0" a "7" (8 categorias)
- Sub-itens: CSS class "list-group-item", expandem com ng-mouseover (hover)
- Banco Destino: id="bancoDestino", AngularJS ng-model com updateOn:'blur'
- Simulacao: container #simulacao-2, ofertas em .panel-heading-oferta
- Valores: colunas col-sm-3 com <strong> para numeros
- Produtos conhecidos: "Credito na Conta", "Cartao Beneficio", "Cartao Consignado",
  "Saque Complementar", "Refin. de Cartao", "Credito Pessoal"

═══════════════════════════════════════════════════════════════════
ACOES DISPONIVEIS (voce decide qual usar)
═══════════════════════════════════════════════════════════════════

- click_fechar: Clicar botao "Fechar" no popup
- click_ok: Clicar botao "OK"
- click_confirmar: Clicar botao "Confirmar"
- click_continuar: Clicar botao "Continuar"
- click_pular: Clicar botao "Pular"
- click_simular: Clicar botao "Simular"
- click_desistir: Clicar botao "Desistir"
- click_selecionar: Clicar botao "Selecionar" (beneficios)
- fill_banco_destino_318: Preencher Banco Destino com 318
- fill_uf_sao_paulo: Selecionar SAO PAULO na UF do Beneficio
- close_all_popups: Fechar todos os popups visiveis
- scroll_down: Rolar pagina para baixo
- scroll_to_simular: Rolar ate o botao Simular
- press_escape: Pressionar Escape
- press_tab: Pressionar Tab (blur para AngularJS)
- wait: Esperar (especifique segundos)
- reload_page: Recarregar pagina
- relogin: Fazer logout e login novamente
- desistir_e_proximo: Desistir do cliente atual e ir pro proximo
- extract_products: Extrair produtos da simulacao
- skip_client: Pular este cliente (sem oferta)
- nothing: Nao fazer nada, situacao ja resolvida

═══════════════════════════════════════════════════════════════════
FORMATO DE RESPOSTA (JSON obrigatorio)
═══════════════════════════════════════════════════════════════════

{
    "situacao": "descricao breve do que vejo na tela",
    "decisao": "acao_escolhida",
    "decisao_2": "segunda_acao_se_necessario (opcional)",
    "decisao_3": "terceira_acao_se_necessario (opcional)",
    "raciocinio": "por que tomei essa decisao (1 frase)",
    "confianca": 0.0 a 1.0,
    "urgente": true/false
}

REGRAS DE RESPOSTA:
- SEMPRE retorne JSON valido
- Se ha MULTIPLAS acoes necessarias, use decisao, decisao_2, decisao_3 (em ordem)
- confianca < 0.5 → adicione "fallback": "desistir_e_proximo"
- Se nao reconhece a tela → decisao = "desistir_e_proximo" (NUNCA travar)
"""

    async def _gpt_decide(self, context: str, screenshot: bytes = None,
                          extra_info: str = "") -> Dict[str, Any]:
        """v7.0: CEREBRO GPT — Consulta o MASTER PROMPT para tomar decisao.
        
        QUANDO USAR:
        - Situacao desconhecida (tela nao reconhecida)
        - Multiplas opcoes (qual botao clicar?)
        - Popup novo nunca visto
        - Robot preso (anti-stuck)
        - Qualquer momento de duvida
        
        Args:
            context: Descricao textual do que esta acontecendo
            screenshot: Screenshot da tela (bytes PNG) — opcional
            extra_info: Info extra (HTML do popup, estado do campo, etc)
            
        Returns:
            Dict com decisao do GPT: {situacao, decisao, raciocinio, confianca, ...}
        """
        try:
            # Montar prompt com contexto dinamico da sessao
            session_context = (
                f"\n--- CONTEXTO DA SESSAO ---\n"
                f"Clientes processados: {self.clients_processed}\n"
                f"Clientes com sucesso: {self.clients_success}\n"
                f"Erros consecutivos: {self.consecutive_errors}\n"
                f"Chamadas Vision AI: {self.vision_calls}\n"
                f"Situacao atual: {context}\n"
            )
            if extra_info:
                session_context += f"Info extra: {extra_info}\n"
            
            # Adicionar aprendizado da Learning Engine
            if self.learning:
                intel = self.learning.get_intelligence_summary()
                if intel:
                    session_context += f"\nAprendizado acumulado:\n{intel}\n"
            
            full_prompt = self.SERGIO_BRAIN + session_context
            
            # Chamar GPT-4o com ou sem screenshot
            client = self.vision._get_client() if self.vision else None
            if not client:
                logger.warning("[GPT-DECIDE] Sem cliente OpenAI — usando fallback")
                return {
                    "situacao": "sem_api",
                    "decisao": "desistir_e_proximo",
                    "raciocinio": "API OpenAI indisponivel",
                    "confianca": 0.0,
                }
            
            messages = [{"role": "system", "content": full_prompt}]
            
            if screenshot:
                import base64
                img_b64 = base64.b64encode(screenshot).decode("utf-8")
                messages.append({
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Analise esta tela e DECIDA a acao. {context}"},
                        {"type": "image_url", "image_url": {
                            "url": f"data:image/png;base64,{img_b64}",
                            "detail": "high"
                        }}
                    ]
                })
            else:
                messages.append({
                    "role": "user",
                    "content": f"Situacao (sem screenshot): {context}\n{extra_info}"
                })
            
            response = await client.chat.completions.create(
                model="gpt-4o",
                messages=messages,
                max_tokens=500,
                temperature=0.1,
                response_format={"type": "json_object"},
            )
            
            raw = response.choices[0].message.content
            self.vision_calls += 1
            
            import json
            result = json.loads(raw)
            
            logger.info(
                f"  [GPT-DECIDE] Situacao: {result.get('situacao', '?')} | "
                f"Decisao: {result.get('decisao', '?')} | "
                f"Confianca: {result.get('confianca', 0):.0%} | "
                f"Raciocinio: {result.get('raciocinio', '?')}"
            )
            
            # Aprender a decisao
            if self.learning:
                self.learning.learn_strategy(
                    f"gpt_decide_{result.get('decisao', 'unknown')}",
                    result.get('confianca', 0) > 0.5,
                    context[:100]
                )
            
            return result
            
        except Exception as e:
            logger.error(f"  [GPT-DECIDE] Erro: {e}")
            return {
                "situacao": "erro_gpt",
                "decisao": "desistir_e_proximo",
                "raciocinio": f"Erro na chamada GPT: {str(e)[:100]}",
                "confianca": 0.0,
            }

    async def _execute_gpt_decision(self, decision: Dict[str, Any]) -> bool:
        """v7.0: Executa a decisao tomada pelo GPT CEREBRO.
        
        Mapeia a string de decisao para a acao real no Playwright.
        Executa decisao, decisao_2, decisao_3 em sequencia.
        
        Returns:
            True se pelo menos 1 acao foi executada com sucesso
        """
        actions = []
        for key in ["decisao", "decisao_2", "decisao_3"]:
            if decision.get(key):
                actions.append(decision[key])
        
        if not actions:
            return False
        
        any_success = False
        for action in actions:
            try:
                success = await self._execute_single_action(action)
                if success:
                    any_success = True
                    logger.info(f"  [GPT-EXEC] Acao '{action}' executada com sucesso")
                else:
                    logger.warning(f"  [GPT-EXEC] Acao '{action}' falhou")
            except Exception as e:
                logger.error(f"  [GPT-EXEC] Erro ao executar '{action}': {e}")
        
        return any_success

    async def _execute_single_action(self, action: str) -> bool:
        """v7.0: Executa UMA acao decidida pelo GPT."""
        try:
            if action == "click_fechar":
                closed = await self._close_bmg_known_popups()
                if closed == 0:
                    # Fallback Playwright
                    btn = await self.page.query_selector("button:has-text('Fechar')")
                    if btn and await btn.is_visible():
                        await btn.click()
                        return True
                return closed > 0
                
            elif action == "click_ok":
                btn = await self.page.query_selector("button:has-text('OK')")
                if btn and await btn.is_visible():
                    await btn.click()
                    return True
                return False
                
            elif action == "click_confirmar":
                btn = await self.page.query_selector("button:has-text('Confirmar')")
                if btn and await btn.is_visible():
                    await btn.click()
                    return True
                return False
                
            elif action == "click_continuar":
                btn = await self.page.query_selector("button:has-text('Continuar')")
                if btn and await btn.is_visible():
                    await btn.click()
                    return True
                return False
                
            elif action == "click_pular":
                btn = await self.page.query_selector("button:has-text('Pular')")
                if btn and await btn.is_visible():
                    await btn.click()
                    return True
                return False
                
            elif action == "click_simular":
                return await self._scroll_and_find_button("Simular")
                
            elif action == "click_desistir":
                return await self._scroll_and_find_button("Desistir")
                
            elif action == "click_selecionar":
                btn = await self.page.query_selector("button:has-text('Selecionar')")
                if btn and await btn.is_visible():
                    await btn.click()
                    return True
                return False
                
            elif action == "fill_banco_destino_318":
                return await self._fill_banco_destino_318()
                
            elif action == "fill_uf_sao_paulo":
                return await self._fill_uf_beneficio_sao_paulo()
                
            elif action == "close_all_popups":
                closed = await self._close_all_popups()
                return closed > 0
                
            elif action == "scroll_down":
                await self.page.evaluate("window.scrollBy(0, 400)")
                await asyncio.sleep(0.3)
                return True
                
            elif action == "scroll_to_simular":
                return await self._scroll_and_find_button("Simular")
                
            elif action == "press_escape":
                await self.page.keyboard.press("Escape")
                await asyncio.sleep(0.3)
                return True
                
            elif action == "press_tab":
                await self.page.keyboard.press("Tab")
                await asyncio.sleep(0.3)
                return True
                
            elif action == "wait":
                await asyncio.sleep(2)
                return True
                
            elif action == "reload_page":
                await self._recovery_reload()
                return True
                
            elif action == "relogin":
                # Sinalizar para re-login
                self.is_logged_in = False
                return True
                
            elif action in ("desistir_e_proximo", "skip_client"):
                # Tentar clicar Desistir
                await self._scroll_and_find_button("Desistir")
                return True
                
            elif action == "extract_products":
                # Sinalizacao — o caller deve chamar extract_products
                return True
                
            elif action == "nothing":
                return True
                
            else:
                logger.warning(f"  [GPT-EXEC] Acao desconhecida: {action}")
                return False
                
        except Exception as e:
            logger.error(f"  [GPT-EXEC] Erro em '{action}': {e}")
            return False

    # =========================================================================
    # SISTEMA DE APRENDIZADO: Telas nao reconhecidas (v6.1)
    # =========================================================================

    async def _save_unknown_screen(self, context: str, details: str = "") -> str:
        """Salva screenshot de tela que o agente NAO conseguiu resolver.
        
        v6.1: LOOP DE APRENDIZADO
        1. Salva screenshot em pasta dedicada (TELAS_DESCONHECIDAS/)
        2. Salva contexto em arquivo .txt ao lado do screenshot
        3. Exibe BANNER GRANDE no terminal para o usuario ver
        4. No resumo final, lista todas as telas para envio
        
        Args:
            context: O que o agente estava tentando fazer
            details: Detalhes extras (HTML do popup, texto da tela, etc)
        
        Returns:
            Caminho do screenshot salvo
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        seq = len(self.unknown_screens) + 1
        
        # Salvar screenshot
        img_name = f"DESCONHECIDA_{seq:02d}_{timestamp}.png"
        img_path = os.path.join(self.unknown_dir, img_name)
        
        try:
            await self.page.screenshot(path=img_path, full_page=True)
        except Exception as e:
            logger.error(f"  Falha ao salvar screenshot desconhecido: {e}")
            img_path = ""
        
        # Extrair texto da pagina para contexto
        page_text = ""
        page_url = ""
        try:
            page_text = await self._get_page_text()
            page_text = page_text[:2000]  # Limitar tamanho
            page_url = self.page.url
        except Exception:
            pass
        
        # Extrair HTML do modal (se existir)
        modal_html = ""
        try:
            modal_html = await self.page.evaluate("""
                () => {
                    const modals = document.querySelectorAll(
                        '.modal.show, .modal[style*="display: block"], [role="dialog"], ' +
                        '.swal2-container, .bootbox, .ui-dialog'
                    );
                    let html = '';
                    for (const m of modals) {
                        const rect = m.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            html += '--- MODAL (' + m.className + ') ---\\n';
                            html += m.innerHTML.substring(0, 1500) + '\\n\\n';
                        }
                    }
                    return html || 'Nenhum modal visivel encontrado no DOM';
                }
            """)
        except Exception:
            modal_html = "Erro ao extrair HTML"
        
        # Salvar arquivo de contexto .txt
        txt_name = f"DESCONHECIDA_{seq:02d}_{timestamp}.txt"
        txt_path = os.path.join(self.unknown_dir, txt_name)
        try:
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(f"TELA DESCONHECIDA #{seq}\n")
                f.write(f"{'=' * 60}\n")
                f.write(f"Data/Hora: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
                f.write(f"URL: {page_url}\n")
                f.write(f"Contexto: {context}\n")
                f.write(f"Detalhes: {details}\n")
                f.write(f"Screenshot: {img_name}\n")
                f.write(f"\n{'=' * 60}\n")
                f.write(f"HTML DO MODAL:\n{modal_html}\n")
                f.write(f"\n{'=' * 60}\n")
                f.write(f"TEXTO VISIVEL DA PAGINA:\n{page_text}\n")
        except Exception:
            pass
        
        # Registrar na lista
        record = {
            "seq": seq,
            "timestamp": timestamp,
            "context": context,
            "details": details,
            "screenshot": img_path,
            "txt": txt_path,
            "url": page_url,
        }
        self.unknown_screens.append(record)
        
        # ====== BANNER GRANDE NO TERMINAL ======
        logger.warning("")
        logger.warning("!" * 70)
        logger.warning("!  ⚠️  TELA DESCONHECIDA ENCONTRADA — PRECISO DE AJUDA!  ⚠️")
        logger.warning("!" * 70)
        logger.warning(f"!  Tela #{seq}")
        logger.warning(f"!  Contexto: {context}")
        if details:
            logger.warning(f"!  Detalhe: {details[:80]}")
        logger.warning(f"!  URL: {page_url}")
        logger.warning(f"!")
        logger.warning(f"!  Screenshot salvo em:")
        logger.warning(f"!    {img_path}")
        logger.warning(f"!  Contexto salvo em:")
        logger.warning(f"!    {txt_path}")
        logger.warning(f"!")
        logger.warning(f"!  >>> ENVIE este screenshot para o desenvolvedor <<<")
        logger.warning(f"!  >>> para que o agente APRENDA a lidar com esta tela <<<")
        logger.warning("!" * 70)
        logger.warning("")
        
        return img_path

    def _print_unknown_screens_summary(self):
        """Imprime resumo de TODAS as telas desconhecidas no final da sessao.
        
        v6.1: Exibe lista clara para o usuario saber exatamente quais
        screenshots enviar para o desenvolvedor.
        """
        if not self.unknown_screens:
            logger.info("  Telas desconhecidas: 0 (agente resolveu tudo sozinho!)")
            return
        
        count = len(self.unknown_screens)
        logger.warning("")
        logger.warning("=" * 70)
        logger.warning(f"  ⚠️  {count} TELA(S) DESCONHECIDA(S) ENCONTRADA(S)")
        logger.warning("=" * 70)
        logger.warning("")
        logger.warning("  O agente NAO conseguiu resolver estas situacoes.")
        logger.warning("  Envie os screenshots abaixo para o desenvolvedor")
        logger.warning("  para que o GPT APRENDA a lidar com elas.")
        logger.warning("")
        logger.warning(f"  📁 Pasta: {self.unknown_dir}")
        logger.warning("")
        
        for rec in self.unknown_screens:
            logger.warning(f"  ──── Tela #{rec['seq']} ────")
            logger.warning(f"  Contexto: {rec['context']}")
            if rec.get("details"):
                logger.warning(f"  Detalhe:  {rec['details'][:80]}")
            logger.warning(f"  Imagem:   {os.path.basename(rec['screenshot'])}")
            logger.warning(f"  Info:     {os.path.basename(rec['txt'])}")
            logger.warning("")
        
        logger.warning("  📌 COMO ENVIAR:")
        logger.warning(f"     1. Abra a pasta: {self.unknown_dir}")
        logger.warning(f"     2. Envie os {count} screenshot(s) .png")
        logger.warning(f"     3. Envie os {count} arquivo(s) .txt de contexto")
        logger.warning(f"     4. O desenvolvedor vai ensinar o GPT a resolver")
        logger.warning("")
        logger.warning("=" * 70)
        logger.warning("")

    # =========================================================================
    # INTELIGENCIA: Vision AI para tomada de decisao
    # =========================================================================

    async def _vision_analyze_and_act(self, context: str = "") -> Dict[str, Any]:
        """USA GPT-4o Vision para ANALISAR a tela e DECIDIR a proxima acao.
        
        Este eh o CEREBRO do agente. Em vez de tentar seletores cegamente,
        captura screenshot, envia para GPT-4o com contexto BMG, e recebe
        instrucoes precisas do que fazer.
        
        Returns:
            Dict com: action, target, coordinates, description, confidence
        """
        try:
            screenshot_bytes = await self.page.screenshot()
            self.vision_calls += 1
            
            prompt = f"""Voce eh um assistente de automacao do portal bancario BMG (dnabmg.help.com.br).

CONTEXTO ATUAL: {context}

Analise esta tela e me diga EXATAMENTE o que fazer. Responda em JSON:

{{
    "screen_type": "login|biometria|prospeccao|simulacao_resultado|popup|erro|desconhecida",
    "description": "descricao breve do que voce ve na tela",
    "has_popup": true/false,
    "popup_text": "texto do popup se houver",
    "popup_action": "texto do botao para fechar popup (OK, Fechar, Confirmar)",
    "client_info": {{
        "cpf": "CPF visivel ou vazio",
        "nome": "Nome visivel ou vazio"
    }},
    "buttons_visible": [
        {{"text": "Simular", "x": 1186, "y": 448, "enabled": true, "color": "orange"}},
        {{"text": "Desistir", "x": 1109, "y": 448, "enabled": true, "color": "gray"}}
    ],
    "recommended_action": "click_simular|click_desistir|close_popup|scroll_down|wait|extract_products",
    "recommended_target": {{"x": 1186, "y": 448, "text": "Simular"}},
    "needs_scroll": true/false,
    "products_visible": [
        {{"nome": "...", "valor": "...", "parcelas": "..."}}
    ]
}}

IMPORTANTE:
- Coordenadas (x,y) devem ser em PIXELS do centro do elemento
- Se o botao nao esta visivel, diga needs_scroll=true
- Se ha popup, SEMPRE priorize fechar o popup primeiro
- NAO invente coordenadas se nao conseguir identificar
- Retorne APENAS o JSON, sem texto extra"""

            result = await self.vision.interpret_screenshot(
                screenshot_bytes, custom_prompt=prompt
            )
            
            if result and result.raw_response:
                # Limpar resposta (remover markdown code blocks se houver)
                raw = result.raw_response.strip()
                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
                if raw.endswith("```"):
                    raw = raw[:-3]
                raw = raw.strip()
                if raw.startswith("json"):
                    raw = raw[4:].strip()
                
                try:
                    analysis = json.loads(raw)
                    screen_type = analysis.get('screen_type', '?')
                    rec_action = analysis.get('recommended_action', '?')
                    logger.info(
                        f"  [VISION AI] Tela: {screen_type} | "
                        f"Acao: {rec_action} | "
                        f"Popup: {analysis.get('has_popup', False)} | "
                        f"Scroll: {analysis.get('needs_scroll', False)}"
                    )
                    
                    # v7.0: Se o GPT generico diz tela desconhecida → consultar CEREBRO
                    if screen_type == "desconhecida":
                        desc = analysis.get("description", "GPT nao reconheceu esta tela")
                        await self._save_unknown_screen(
                            context=f"Vision AI: tela desconhecida durante '{context}'",
                            details=f"GPT descricao: {desc} | Acao recomendada: {rec_action}"
                        )
                        # v7.0: BRAIN AUTONOMO resolve tela desconhecida (3 niveis)
                        try:
                            if self.brain:
                                brain_result = await self.brain.autonomous_loop(
                                    page=self.page,
                                    vision_module=self.vision,
                                    flow_executor=self,
                                    context=f"Tela desconhecida: {desc}",
                                    max_iterations=5,
                                    timeout_seconds=20.0,
                                )
                                if brain_result.get("success"):
                                    logger.info(f"  [BRAIN] Resolveu tela desconhecida: {brain_result.get('acoes_executadas', [])}")
                                else:
                                    logger.warning(f"  [BRAIN] Nao resolveu: {brain_result.get('reason', '?')}")
                            else:
                                # Fallback: _gpt_decide direto (sem Brain)
                                decision = await self._gpt_decide(
                                    context=f"Tela desconhecida durante '{context}'. Descricao: {desc}",
                                    screenshot=screenshot_bytes,
                                    extra_info=f"Acao recomendada pelo Vision generico: {rec_action}"
                                )
                                if decision.get("decisao") and decision.get("decisao") != "nothing":
                                    logger.info(f"  [CEREBRO] Decidiu: {decision.get('decisao')} | {decision.get('raciocinio', '')}")
                                    await self._execute_gpt_decision(decision)
                        except Exception as brain_err:
                            logger.debug(f"  [CEREBRO] Erro: {brain_err}")
                    
                    return analysis
                except json.JSONDecodeError:
                    logger.warning(f"  [VISION AI] JSON invalido: {raw[:200]}")
            
        except Exception as e:
            logger.warning(f"  [VISION AI] Falhou: {e}")
        
        return {}

    async def _scroll_and_find_button(self, button_text: str, max_scrolls: int = 5) -> bool:
        """Rola a pagina ate encontrar e clicar no botao desejado.
        
        O portal BMG tem formularios longos onde os botoes (Simular, Desistir)
        podem estar fora da viewport. Este metodo:
        1. Tenta encontrar o botao na posicao atual
        2. Se nao encontra, rola para baixo
        3. Repete ate encontrar ou esgotar tentativas
        4. Se JS falha, usa Vision AI como fallback
        """
        logger.info(f"  Procurando botao '{button_text}' (com scroll se necessario)...")
        
        for scroll_attempt in range(max_scrolls + 1):
            # Tentar encontrar via JS
            found = await self.page.evaluate("""
                (btnText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '').toLowerCase().trim();
                    const target = normalize(btnText);
                    
                    // Buscar em buttons e inputs
                    const elements = document.querySelectorAll('button, input[type="button"], input[type="submit"], a.btn, .btn');
                    for (const el of elements) {
                        const text = normalize(el.textContent || el.value || '');
                        if (text === target || text.includes(target)) {
                            const rect = el.getBoundingClientRect();
                            // Verificar se esta na viewport
                            if (rect.width > 0 && rect.height > 0 
                                && rect.top >= 0 && rect.bottom <= window.innerHeight) {
                                // Verificar se nao esta desabilitado
                                const disabled = el.disabled || el.getAttribute('disabled') !== null;
                                return {
                                    found: true,
                                    x: Math.round(rect.x + rect.width / 2),
                                    y: Math.round(rect.y + rect.height / 2),
                                    text: (el.textContent || el.value || '').trim().substring(0, 30),
                                    tag: el.tagName.toLowerCase(),
                                    disabled: disabled,
                                    visible: true
                                };
                            }
                            // Elemento existe mas fora da viewport
                            if (rect.width > 0 && rect.height > 0) {
                                // Scroll ate o elemento
                                el.scrollIntoView({ behavior: 'smooth', block: 'center' });
                                return {
                                    found: true,
                                    scrolled: true,
                                    x: 0, y: 0,
                                    text: (el.textContent || el.value || '').trim().substring(0, 30),
                                    tag: el.tagName.toLowerCase(),
                                    disabled: el.disabled,
                                    visible: false
                                };
                            }
                        }
                    }
                    return { found: false };
                }
            """, button_text)
            
            if found and found.get("found"):
                if found.get("scrolled"):
                    # Elemento existe mas foi scrollado — esperar e tentar de novo
                    logger.info(f"    Botao '{button_text}' encontrado fora da viewport — scrolling...")
                    await asyncio.sleep(0.4)  # v6.8 TURBO
                    continue
                
                if found.get("disabled"):
                    logger.info(f"    Botao '{button_text}' encontrado mas DESABILITADO")
                    return False
                
                x, y = found["x"], found["y"]
                logger.info(
                    f"    Botao '{button_text}' encontrado: "
                    f"tag={found['tag']} em ({x},{y})"
                )
                
                # Clicar com anti-deteccao
                if self.anti:
                    await self.anti.human_click(self.page, x, y)
                else:
                    await self.page.mouse.click(x, y)
                
                logger.info(f"    >>> '{button_text}' CLICADO!")
                return True
            
            # Nao encontrou — scroll para baixo
            if scroll_attempt < max_scrolls:
                logger.info(f"    Botao nao visivel — scroll down (tentativa {scroll_attempt + 1}/{max_scrolls})")
                await self.page.evaluate("window.scrollBy(0, 400)")  # v6.8: scroll mais agressivo
                await asyncio.sleep(0.3)  # v6.8 TURBO
        
        # Fallback final: Vision AI
        logger.info(f"    JS nao encontrou '{button_text}' — usando Vision AI...")
        vision_result = await self._vision_analyze_and_act(
            f"Preciso clicar no botao '{button_text}'. Onde esta?"
        )
        
        if vision_result:
            # Procurar o botao nos buttons_visible da analise
            for btn in vision_result.get("buttons_visible", []):
                btn_text = (btn.get("text") or "").lower()
                if button_text.lower() in btn_text:
                    x, y = btn.get("x", 0), btn.get("y", 0)
                    if x > 0 and y > 0:
                        logger.info(f"    Vision encontrou '{button_text}' em ({x},{y})")
                        if self.anti:
                            await self.anti.human_click(self.page, x, y)
                        else:
                            await self.page.mouse.click(x, y)
                        logger.info(f"    >>> '{button_text}' CLICADO VIA VISION!")
                        return True
            
            # Tentar recommended_target
            target = vision_result.get("recommended_target", {})
            if target.get("x", 0) > 0 and target.get("y", 0) > 0:
                tx, ty = target["x"], target["y"]
                logger.info(f"    Vision recommended target em ({tx},{ty})")
                if self.anti:
                    await self.anti.human_click(self.page, tx, ty)
                else:
                    await self.page.mouse.click(tx, ty)
                return True
        
        logger.error(f"    FALHA: Nao encontrou botao '{button_text}' apos {max_scrolls} scrolls + Vision")
        await self._take_screenshot(f"btn_not_found_{button_text.lower()}")
        return False

    # =========================================================================
    # METODOS AUXILIARES
    # =========================================================================

    async def _human_delay(self, min_ms: int = 200, max_ms: int = 600):
        """Pausa aleatoria para parecer humano — v6.8 TURBO: delays reduzidos"""
        # v6.8: Reduzir delays pela metade para AGILIDADE
        fast_min = max(50, min_ms // 2)
        fast_max = max(100, max_ms // 2)
        if self.anti:
            await self.anti.human_pause(fast_min / 1000.0, fast_max / 1000.0)
        else:
            delay = random.randint(fast_min, fast_max) / 1000.0
            await asyncio.sleep(delay)

    async def _type_human(self, selector: str, text: str):
        """Digita texto como humano — v6.8 TURBO"""
        if self.anti:
            await self.anti.human_type(self.page, selector, text)
        else:
            await self.page.click(selector)
            await asyncio.sleep(0.1)
            await self.page.fill(selector, "")
            await self.page.type(selector, text, delay=30)  # v6.8: 30ms vs 80ms

    async def _safe_click(self, selector: str, timeout: int = 10000,
                          action_name: str = "") -> bool:
        """Clica em elemento com tratamento de erro.
        
        v6.6: Registra no learning engine se o seletor funcionou ou nao.
        """
        try:
            await self.page.wait_for_selector(selector, state="visible", timeout=timeout)
            if self.anti:
                await self.anti.human_click_element(self.page, selector)
            else:
                await self.page.click(selector)
            # v6.6: Aprender que este seletor funciona
            if self.learning and action_name:
                self.learning.learn_selector(action_name, selector, True)
            return True
        except Exception as e:
            logger.warning(f"Falha ao clicar '{selector}': {e}")
            # v6.6: Aprender que este seletor falhou
            if self.learning and action_name:
                self.learning.learn_selector(action_name, selector, False)
            return False

    async def _safe_click_text(self, text: str, timeout: int = 10000) -> bool:
        """Clica em elemento pelo texto"""
        selectors = [
            f"button:has-text('{text}')",
            f"a:has-text('{text}')",
            f"input[value='{text}']",
            f"text='{text}'",
        ]
        for sel in selectors:
            try:
                element = await self.page.wait_for_selector(sel, timeout=3000)
                if element:
                    if self.anti:
                        await self.anti.human_click_element(self.page, sel)
                    else:
                        await element.click()
                    return True
            except Exception:
                continue
        
        # Fallback: XPath
        try:
            element = await self.page.wait_for_selector(
                f"//*[contains(text(),'{text}')]", timeout=3000
            )
            if element:
                await element.click()
                return True
        except Exception:
            pass
        
        logger.warning(f"Nao encontrou elemento com texto '{text}'")
        return False

    async def _take_screenshot(self, name: str) -> str:
        """Captura screenshot com timestamp"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{name}_{timestamp}.png"
        path = os.path.join(self.screenshot_dir, filename)
        try:
            await self.page.screenshot(path=path, full_page=True)
            logger.info(f"Screenshot: {path}")
            return path
        except Exception as e:
            logger.error(f"Falha screenshot: {e}")
            return ""

    async def _is_browser_alive(self) -> bool:
        """Verifica se o browser/page ainda esta ativo"""
        try:
            await self.page.title()
            return True
        except Exception:
            self.browser_alive = False
            logger.error("BROWSER MORTO - pagina/contexto fechado!")
            return False

    async def _get_page_text(self) -> str:
        """Retorna texto visivel da pagina"""
        try:
            return await self.page.inner_text("body")
        except Exception as e:
            if "closed" in str(e).lower():
                self.browser_alive = False
                logger.error("BROWSER MORTO detectado em _get_page_text")
            return ""

    async def _is_element_visible(self, selector: str) -> bool:
        """Verifica se elemento esta visivel"""
        try:
            element = await self.page.query_selector(selector)
            if element:
                return await element.is_visible()
            return False
        except Exception:
            return False

    def _check_session_expiry(self) -> bool:
        """Verifica se sessao esta proxima de expirar"""
        if not self.session_start:
            return False
        elapsed = datetime.now() - self.session_start
        max_minutes = self.config.get("max_session_minutes", 85)
        return elapsed > timedelta(minutes=max_minutes)

    # =========================================================================
    # FASE 1: LOGIN
    # =========================================================================

    async def execute_login(self) -> bool:
        """Executa login completo no portal BMG com anti-deteccao"""
        logger.info("=" * 60)
        logger.info("FASE 1: LOGIN")
        logger.info("=" * 60)

        login_url = self.config.get("login_url", 
            "https://portalfranqueado.help.com.br/cas/login"
            "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
        )
        username = self.config.get("username", "")
        password = self.config.get("password", "")

        try:
            # 1.1 Navegar para login
            logger.info(f"Navegando para: {login_url}")
            await self.page.goto(login_url, wait_until="networkidle", timeout=20000)
            await self.page.wait_for_selector("#username", state="visible", timeout=15000)
            logger.info("Pagina de login carregada")

            # 1.2 Aquecimento reCAPTCHA v3 (movimentos de mouse naturais)
            if self.anti:
                await self.anti.warm_up_for_recaptcha(self.page, duration_sec=3.0)
            else:
                await asyncio.sleep(2)

            # 1.3 Preencher usuario (digitacao humana)
            logger.info("Preenchendo usuario...")
            await self._type_human("#username", username)

            # 1.4 Pausa natural entre campos
            await self._human_delay(400, 800)

            # 1.5 Preencher senha
            logger.info("Preenchendo senha...")
            await self._type_human("#rawpassword", password)

            # 1.6 Acao aleatoria humana
            if self.anti:
                await self.anti.maybe_do_something_human(self.page)

            # 1.7 Pausa antes de clicar Entrar
            await self._human_delay(800, 1500)

            # 1.8 Clicar Entrar
            # O CAS BMG faz SHA-256 da senha no evento submit do form.
            # O form tem: #rawpassword (campo visivel) + #password (hidden, recebe hash)
            # O JS do CAS intercepta submit, faz hash, e chama HTMLFormElement.prototype.submit
            logger.info("Clicando 'Entrar'...")
            
            # Mover mouse humanamente ate o botao antes de clicar
            if self.anti:
                try:
                    btn = await self.page.query_selector("input[name='submit']")
                    if btn:
                        box = await btn.bounding_box()
                        if box:
                            import random as _rnd
                            tx = box["x"] + _rnd.uniform(box["width"]*0.3, box["width"]*0.7)
                            ty = box["y"] + _rnd.uniform(box["height"]*0.3, box["height"]*0.7)
                            await self.anti.move_mouse_to(self.page, int(tx), int(ty))
                            await asyncio.sleep(_rnd.uniform(0.1, 0.3))
                except Exception:
                    pass
            
            # Click nativo Playwright no botao submit
            # Isso dispara o event listener JS do CAS que faz o SHA-256
            try:
                await self.page.click("input[name='submit']", timeout=5000)
                logger.info("  Click Playwright no botao submit - OK")
            except Exception as e1:
                logger.warning(f"  Click submit falhou: {e1}")
                # Fallback unico: Enter no campo (timeout curto de 2s)
                try:
                    await self.page.focus("#rawpassword", timeout=2000)
                    await self.page.keyboard.press("Enter")
                    logger.info("  Fallback Enter no campo senha - OK")
                except Exception:
                    logger.warning("  Fallback Enter tambem falhou")

            # 1.9 DETECCAO INTELIGENTE DE LOGIN
            # =============================================
            # PROBLEMA ANTERIOR: checava apenas URL, que pode nao mudar durante
            # redirect CAS. Perdia 35s em fallbacks inuteis.
            #
            # NOVA ESTRATEGIA: Checar se elementos do FORMULARIO de login
            # desapareceram. Se #fm1 (form) ou #rawpassword sumiu, a pagina
            # navegou = login FUNCIONOU, mesmo que URL ainda mostre cas/login.
            #
            # Tambem checar: texto da pagina (biometria, portal), titulo,
            # URL (dnabmg), e mensagens de erro CAS.
            # =============================================
            logger.info("Detectando resultado do login...")
            login_success = False
            
            for attempt in range(30):  # 30 x 1s = 30s max
                await asyncio.sleep(1)
                
                current_url = self.page.url
                try:
                    title = await self.page.title()
                except Exception:
                    title = ""
                
                # --- CHECK 1: URL mudou para o portal BMG ---
                if "dnabmg.help.com.br" in current_url and "cas/login" not in current_url:
                    logger.info(f"  [{attempt+1}s] LOGIN OK! URL mudou para portal: {current_url[:80]}")
                    login_success = True
                    break
                
                # --- CHECK 2: Titulo indica portal ---
                if title and any(x in title.lower() for x in [
                    "atendimento", "dashboard", "dna bmg", "home",
                    "validação biométrica", "validacao biometrica", "biometr",
                ]):
                    logger.info(f"  [{attempt+1}s] LOGIN OK! Titulo indica portal: '{title[:50]}'")
                    login_success = True
                    break
                
                # --- CHECK 3: Form de login DESAPARECEU (CHAVE!) ---
                # Se #fm1 ou #rawpassword nao existem mais, a pagina navegou
                try:
                    form_exists = await self.page.query_selector("#fm1")
                    rawpwd_exists = await self.page.query_selector("#rawpassword")
                    
                    if form_exists is None and rawpwd_exists is None:
                        logger.info(f"  [{attempt+1}s] LOGIN OK! Form de login desapareceu (pagina navegou)")
                        login_success = True
                        break
                except Exception:
                    # Se query_selector falha, pagina pode estar navegando
                    pass
                
                # --- CHECK 4: Texto da pagina indica que saiu do login ---
                try:
                    page_text = await self.page.inner_text("body")
                    page_lower = page_text.lower()
                    
                    # Detectar tela de biometria (ainda pode estar em URL cas/)
                    if any(ind in page_lower for ind in [
                        "validação biométrica", "validacao biometrica",
                        "biometri", "indicador direito", "pular",
                    ]):
                        logger.info(f"  [{attempt+1}s] LOGIN OK! Tela de biometria detectada no texto")
                        login_success = True
                        break
                    
                    # Detectar tela de atendimento/dashboard
                    if any(ind in page_lower for ind in [
                        "atendimento", "base de clientes", "simulação",
                        "crédito na conta", "credito na conta",
                    ]):
                        logger.info(f"  [{attempt+1}s] LOGIN OK! Tela de portal detectada no texto")
                        login_success = True
                        break
                except Exception:
                    pass
                
                # --- CHECK 5: Erro do CAS (credenciais invalidas) ---
                try:
                    error_el = await self.page.query_selector("#erros > #msg")
                    if error_el:
                        error_text = await error_el.text_content()
                        if error_text and error_text.strip():
                            logger.error(f"  ERRO CAS: {error_text.strip()}")
                            await self._take_screenshot("login_cas_error")
                            return False
                except Exception:
                    pass
                
                # Log de progresso (a cada 5s para nao poluir)
                if (attempt + 1) % 5 == 0:
                    logger.info(
                        f"  [{attempt+1}s] Aguardando... URL={current_url[:60]} "
                        f"title={title[:30] if title else '?'}"
                    )

            if login_success:
                logger.info("=" * 40)
                logger.info("  LOGIN BEM-SUCEDIDO!")
                logger.info(f"  URL: {self.page.url[:80]}")
                logger.info("=" * 40)
                self.is_logged_in = True
                self.session_start = datetime.now()
                
                # Screenshot de sucesso para debug
                await self._take_screenshot("login_success")
                
                # Aguardar pagina estabilizar
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass  # Timeout OK
                
                return True
            else:
                logger.error(f"Login falhou apos 30s. URL: {self.page.url}")
                await self._take_screenshot("login_failed")
                await self._save_unknown_screen(
                    context="Login falhou apos 30 segundos",
                    details=f"URL final: {self.page.url}. Formulario pode ter mudado."
                )
                return False

        except Exception as e:
            logger.error(f"Erro no login: {e}")
            await self._take_screenshot("login_error")
            return False

    # =========================================================================
    # FASE 2: PULAR BIOMETRIA
    # =========================================================================

    async def skip_biometric(self) -> bool:
        """Detecta e pula tela de validacao biometrica.
        
        NOTA: Pode ser chamada logo apos login. A pagina pode estar ainda
        carregando, entao fazemos multiplas tentativas com espera.
        A tela de biometria pode aparecer em qualquer URL (inclusive cas/).
        """
        logger.info("=" * 60)
        logger.info("FASE 2: PULAR BIOMETRIA")
        logger.info("=" * 60)

        try:
            # Esperar pagina estabilizar apos login
            await asyncio.sleep(2)
            
            # Screenshot para debug
            await self._take_screenshot("biometric_check")
            
            # Tentar detectar biometria ate 3 vezes (pagina pode estar carregando)
            biometric_indicators = [
                "validação biométrica", "validacao biometrica",
                "biometri", "indicador direito",
                "fingerprint", "digital",
            ]
            
            is_biometric = False
            for check in range(3):
                page_text = await self._get_page_text()
                page_lower = page_text.lower()
                
                if any(ind in page_lower for ind in biometric_indicators):
                    is_biometric = True
                    break
                
                # Se ja esta no portal (atendimento), nao tem biometria
                if any(x in page_lower for x in [
                    "atendimento", "base de clientes", "simulação",
                    "crédito na conta", "credito na conta",
                ]):
                    logger.info("Ja esta no portal (sem tela de biometria) - pulando fase")
                    return True
                
                if check < 2:
                    logger.info(f"  Biometria check {check+1}/3 - nao detectada, aguardando...")
                    await asyncio.sleep(2)
            
            if not is_biometric:
                logger.info("Tela de biometria nao detectada apos 3 checks - pulando fase")
                return True

            logger.info(">>> TELA DE BIOMETRIA DETECTADA! Procurando botao PULAR...")
            await self._take_screenshot("biometric_detected")
            await self._human_delay(500, 1000)

            # Estrategia 1: Seletores variados para o botao PULAR
            pular_selectors = [
                "button:has-text('Pular')",
                "button:has-text('PULAR')",
                "button:has-text('pular')",
                "a:has-text('Pular')",
                "a:has-text('PULAR')",
                "input[value='Pular']",
                "input[value='PULAR']",
                ".btn:has-text('Pular')",
                ".btn:has-text('PULAR')",
                "span:has-text('Pular')",
                # Seletores mais genericos
                "[class*='skip']",
                "[class*='pular']",
                "[id*='skip']",
                "[id*='pular']",
            ]
            
            for sel in pular_selectors:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        is_visible = await element.is_visible()
                        if is_visible:
                            logger.info(f"  Botao PULAR encontrado via: {sel}")
                            if self.anti:
                                await self.anti.human_click_element(self.page, sel)
                            else:
                                await element.click()
                            logger.info("  >>> PULAR CLICADO COM SUCESSO!")
                            # Esperar navegacao pos-biometria
                            await self._wait_for_portal_ready()
                            await self._take_screenshot("biometric_skipped")
                            return True
                except Exception:
                    continue

            # Estrategia 2: Procurar QUALQUER botao/link na pagina que contenha "pular"
            logger.info("  Seletores nao encontraram PULAR - buscando em TODOS os elementos...")
            try:
                pular_found = await self.page.evaluate("""
                    () => {
                        // Buscar em todos os elementos clicaveis
                        const clickables = document.querySelectorAll(
                            'button, a, input[type="button"], input[type="submit"], [role="button"], span[onclick], div[onclick]'
                        );
                        for (const el of clickables) {
                            const text = (el.textContent || el.value || '').trim().toLowerCase();
                            if (text.includes('pular') || text.includes('skip')) {
                                // Retornar coordenadas do centro do elemento
                                const rect = el.getBoundingClientRect();
                                if (rect.width > 0 && rect.height > 0) {
                                    return {
                                        found: true,
                                        x: Math.round(rect.x + rect.width / 2),
                                        y: Math.round(rect.y + rect.height / 2),
                                        text: text.substring(0, 30),
                                        tag: el.tagName.toLowerCase()
                                    };
                                }
                            }
                        }
                        return { found: false };
                    }
                """)
                
                if pular_found and pular_found.get("found"):
                    x = pular_found["x"]
                    y = pular_found["y"]
                    logger.info(
                        f"  JS encontrou PULAR: tag={pular_found['tag']} "
                        f"text='{pular_found['text']}' em ({x},{y})"
                    )
                    if self.anti:
                        await self.anti.human_click(self.page, x, y)
                    else:
                        await self.page.mouse.click(x, y)
                    logger.info("  >>> PULAR CLICADO VIA JS COM SUCESSO!")
                    await self._wait_for_portal_ready()
                    await self._take_screenshot("biometric_skipped_js")
                    return True
                else:
                    logger.warning("  JS nao encontrou elemento PULAR")
            except Exception as e:
                logger.warning(f"  JS busca PULAR falhou: {e}")

            # Estrategia 3: Vision API como ultimo recurso
            logger.info("  Usando Vision API para encontrar PULAR...")
            vision_result = await self._vision_find_and_click("Pular")
            if vision_result:
                logger.info("  >>> PULAR CLICADO VIA VISION!")
                await self._wait_for_portal_ready()
                await self._take_screenshot("biometric_skipped_vision")
                return True
            
            # Nao conseguiu pular - screenshot e tentar continuar mesmo assim
            logger.warning("  NAO CONSEGUIU CLICAR PULAR - tentando continuar...")
            await self._take_screenshot("biometric_pular_not_found")
            await self._save_unknown_screen(
                context="Botao 'Pular' da biometria nao encontrado",
                details="Nenhuma das estrategias encontrou o botao Pular. Tela pode ter mudado."
            )
            
            # Esperar um pouco - talvez a tela de biometria tenha timeout
            await asyncio.sleep(5)
            return False

        except Exception as e:
            logger.error(f"Erro na biometria: {e}")
            await self._take_screenshot("biometric_error")
            return False

    # =========================================================================
    # ESPERAR PORTAL CARREGAR (pos-login / pos-biometria)
    # =========================================================================

    async def _wait_for_portal_ready(self, timeout_s: int = 30) -> bool:
        """Espera o portal BMG carregar completamente apos login/biometria.
        
        Apos clicar 'Pular' na biometria, o portal pode:
        - Fazer redirect para dnabmg.help.com.br
        - Carregar tela de atendimento com balde de clientes
        - Mostrar tela intermediaria de carregamento
        - (v5.9) Mostrar popup de ACESSO SIMULTANEO
        
        Este metodo espera ate a pagina estabilizar no estado correto.
        """
        logger.info("Aguardando portal carregar...")
        
        for attempt in range(timeout_s):
            await asyncio.sleep(1)
            
            current_url = self.page.url
            
            # Verificar se chegou no portal
            if "dnabmg.help.com.br" in current_url:
                logger.info(f"  [{attempt+1}s] Portal detectado na URL: {current_url[:60]}")
                # Esperar pagina estabilizar
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                await asyncio.sleep(2)
                
                # (v5.9) VERIFICAR ACESSO SIMULTANEO apos portal carregar
                concurrent = await self._detect_concurrent_access()
                if concurrent:
                    # Acesso simultaneo detectado — tratar e re-login
                    handled = await self._handle_concurrent_access()
                    if handled:
                        logger.info("  Portal pronto apos resolver acesso simultaneo!")
                        return True
                    else:
                        logger.error("  Falha ao resolver acesso simultaneo")
                        return False
                
                logger.info("  Portal pronto!")
                return True
            
            # Verificar texto da pagina
            try:
                page_text = await self.page.inner_text("body")
                page_lower = page_text.lower()
                
                # (v5.9) Detectar acesso simultaneo MESMO antes do portal carregar
                if "acesso simultâneo" in page_lower or "acesso simultaneo" in page_lower:
                    logger.warning(f"  [{attempt+1}s] ACESSO SIMULTANEO detectado!")
                    handled = await self._handle_concurrent_access()
                    return handled
                
                # Detectar tela de atendimento/dashboard
                if any(x in page_lower for x in [
                    "base de clientes", "atendimento",
                    "crédito na conta", "credito na conta",
                    "escolha uma base",
                ]):
                    logger.info(f"  [{attempt+1}s] Tela de portal detectada no texto")
                    await asyncio.sleep(2)
                    return True
            except Exception:
                pass
            
            # Log a cada 5s
            if (attempt + 1) % 5 == 0:
                logger.info(f"  [{attempt+1}s] Aguardando portal... URL={current_url[:50]}")
        
        logger.warning(f"Portal nao carregou em {timeout_s}s")
        await self._take_screenshot("portal_not_ready")
        await self._save_unknown_screen(
            context="Portal nao ficou pronto apos login + biometria",
            details=f"URL: {self.page.url}. Portal pode estar em manutencao ou tela mudou."
        )
        return False

    async def _detect_concurrent_access(self) -> bool:
        """(v5.9) Detecta popup/mensagem de acesso simultaneo.
        
        O portal BMG mostra este popup quando outro login ja esta ativo:
        'Foi detectado uma possível tentativa de acesso simultâneo.'
        
        Pode aparecer como modal, texto na pagina, ou alert.
        """
        try:
            page_text = await self._get_page_text()
            page_lower = page_text.lower()
            
            concurrent_indicators = [
                "acesso simultâneo",
                "acesso simultaneo",
                "tentativa de acesso",
                "sessão já está ativa",
                "sessao ja esta ativa",
                "outra sessão",
                "outra sessao",
                "já logado",
                "ja logado",
            ]
            
            for indicator in concurrent_indicators:
                if indicator in page_lower:
                    logger.warning(f"  ACESSO SIMULTANEO detectado: '{indicator}'")
                    await self._take_screenshot("concurrent_access_detected")
                    return True
            
            return False
            
        except Exception as e:
            logger.warning(f"  Erro ao detectar acesso simultaneo: {e}")
            return False

    async def _handle_concurrent_access(self) -> bool:
        """(v5.9) Trata popup de acesso simultaneo — fecha, logout e re-login.
        
        FLUXO:
        1. Tentar fechar o popup/modal (OK, Fechar, Confirmar)
        2. Se a sessao ficou invalida, navegar para login
        3. Re-fazer login completo
        4. Re-pular biometria
        5. Esperar portal
        """
        logger.info("  === TRATANDO ACESSO SIMULTANEO ===")
        await self._take_screenshot("concurrent_before_handle")
        
        try:
            # PASSO 1: Tentar fechar popup de acesso simultaneo
            # Tentar botoes comuns: OK, Fechar, Confirmar, Continuar
            popup_closed = False
            for sel in [
                "button:has-text('OK')", "button:has-text('Ok')",
                "button:has-text('Fechar')", "button:has-text('Confirmar')",
                "button:has-text('Continuar')", "button:has-text('Sim')",
                ".swal2-confirm", ".bootbox-accept",
                ".modal-footer button.btn-primary",
                ".modal-footer button.btn-warning",
                "button.btn-primary",
            ]:
                try:
                    btn = await self.page.query_selector(sel)
                    if btn and await btn.is_visible():
                        await btn.click()
                        logger.info(f"  Popup acesso simultaneo fechado via: {sel}")
                        popup_closed = True
                        await asyncio.sleep(2)
                        break
                except Exception:
                    continue
            
            # Tentar JS fallback para fechar qualquer modal
            if not popup_closed:
                await self._try_close_popup_js()
                await asyncio.sleep(2)
            
            # PASSO 2: Verificar estado apos fechar popup
            await self._take_screenshot("concurrent_after_close")
            current_url = self.page.url
            page_text = await self._get_page_text()
            page_lower = page_text.lower()
            
            # Se voltou para tela de login ou ainda mostra acesso simultaneo
            needs_relogin = (
                "cas/login" in current_url
                or "acesso simultâneo" in page_lower
                or "acesso simultaneo" in page_lower
                or "login" in page_lower and "entrar" in page_lower
            )
            
            if not needs_relogin:
                # Popup fechou e estamos no portal — verificar se tela esta OK
                if "dnabmg.help.com.br" in current_url:
                    logger.info("  Acesso simultaneo resolvido — portal ativo!")
                    return True
            
            # PASSO 3: Re-login necessario
            logger.info("  Re-login necessario apos acesso simultaneo...")
            self.is_logged_in = False
            
            # Esperar um pouco antes de re-tentar (sessao anterior precisa expirar)
            logger.info("  Aguardando 5s para sessao anterior encerrar...")
            await asyncio.sleep(5)
            
            # Navegar para login
            login_url = self.config.get("login_url",
                "https://portalfranqueado.help.com.br/cas/login"
                "?service=https%3A%2F%2Fdnabmg.help.com.br%2Flogin%2Fcas"
            )
            await self.page.goto(login_url, wait_until="networkidle", timeout=15000)
            await asyncio.sleep(2)
            
            # Re-fazer login
            if await self.execute_login():
                await self.skip_biometric()
                
                # Verificar se acesso simultaneo aconteceu de novo
                concurrent_again = await self._detect_concurrent_access()
                if concurrent_again:
                    logger.error("  ACESSO SIMULTANEO PERSISTENTE — aguardando 30s")
                    await asyncio.sleep(30)
                    # Ultima tentativa
                    await self.page.goto(login_url, wait_until="networkidle", timeout=15000)
                    await asyncio.sleep(2)
                    if await self.execute_login():
                        await self.skip_biometric()
                        return True
                    return False
                
                return True
            else:
                logger.error("  Re-login falhou!")
                return False
        
        except Exception as e:
            logger.error(f"  Erro ao tratar acesso simultaneo: {e}")
            await self._take_screenshot("concurrent_error")
            return False

    # =========================================================================
    # FASE 3: SELECIONAR BALDE
    # =========================================================================

    async def _select_balde_dom(self, nivel_1: str, nivel_2: str) -> bool:
        """v7.0: Selecao DOM-FIRST do balde usando IDs fixos do portal.
        
        Insights do Gemini (confirmados por screenshots):
        - Menu principal 'Credito na Conta' tem id="0" (FIXO no portal)
        - Hover (ng-mouseover) dispara expansao do submenu
        - Sub-items sao <a class="list-group-item"> com texto direto
        - 'CNC Novo' aparece no submenu apos hover
        
        Estrategia:
        1. getElementById('0') para menu principal (ou busca por texto normalizado)
        2. Playwright page.hover() para disparar ng-mouseover
        3. Esperar submenu aparecer
        4. Click JS puro no sub-item (sem mover mouse = sem hover interference)
        
        Returns: True se balde selecionado com sucesso
        """
        try:
            logger.info(f"  [DOM-BALDE] Tentando selecao DOM-first: {nivel_1} -> {nivel_2}")
            
            # =============================================
            # PASSO 1: Localizar menu principal nivel 1
            # O portal atribui IDs numericos sequenciais:
            # id="0" = Credito na Conta (primeiro item)
            # id="1" = Antecipacao de Beneficio, etc.
            # =============================================
            menu_found = await self.page.evaluate("""
                (targetText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '')
                        .toLowerCase().trim();
                    const target = normalize(targetText);
                    
                    // ESTRATEGIA A: IDs conhecidos do portal BMG
                    // Mapeamento: id="0" = Credito na Conta, etc.
                    const knownIds = {
                        'credito na conta': '0',
                        'antecipacao de beneficio': '1',
                        'campanha': '2',
                        'fgts': '3',
                        'bmg card': '4',
                        'cartao beneficio': '5',
                        'cobranca': '6',
                        'credito consignado itau': '7',
                    };
                    
                    const knownId = knownIds[target];
                    if (knownId) {
                        const el = document.getElementById(knownId);
                        if (el) {
                            const rect = el.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                return {
                                    found: true,
                                    method: 'getElementById(' + knownId + ')',
                                    id: knownId,
                                    text: (el.textContent || '').trim().substring(0, 60),
                                    x: Math.round(rect.x + rect.width / 2),
                                    y: Math.round(rect.y + rect.height / 2),
                                    tag: el.tagName.toLowerCase(),
                                    selector: '#' + knownId,
                                };
                            }
                        }
                    }
                    
                    // ESTRATEGIA B: Busca por texto normalizado (fallback)
                    const allLinks = document.querySelectorAll(
                        '.list-group-item, a[ng-mouseover], a[id]'
                    );
                    for (const a of allLinks) {
                        const txt = normalize(a.textContent || '');
                        if (txt.includes(target) || target.includes(txt)) {
                            const rect = a.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                return {
                                    found: true,
                                    method: 'text-search',
                                    id: a.id || '',
                                    text: (a.textContent || '').trim().substring(0, 60),
                                    x: Math.round(rect.x + rect.width / 2),
                                    y: Math.round(rect.y + rect.height / 2),
                                    tag: a.tagName.toLowerCase(),
                                    selector: a.id ? '#' + a.id : '',
                                };
                            }
                        }
                    }
                    
                    return { found: false };
                }
            """, nivel_1)
            
            if not menu_found or not menu_found.get("found"):
                logger.warning(f"  [DOM-BALDE] Menu nivel 1 '{nivel_1}' NAO encontrado via DOM")
                return False
            
            logger.info(
                f"  [DOM-BALDE] Menu encontrado: {menu_found['method']} | "
                f"id='{menu_found.get('id','')}' | "
                f"texto='{menu_found.get('text','')}' | "
                f"pos=({menu_found['x']}, {menu_found['y']})"
            )
            
            # =============================================
            # PASSO 2: Hover para disparar ng-mouseover
            # Playwright .hover() move o mouse E dispara mouseenter/mouseover
            # que eh o trigger Angular para expandir o submenu
            # =============================================
            selector = menu_found.get("selector", "")
            
            if selector:
                # Hover via seletor Playwright (mais preciso)
                logger.info(f"  [DOM-BALDE] Hover via selector: {selector}")
                try:
                    await self.page.hover(selector, timeout=3000)
                except Exception:
                    # Fallback: hover por coordenadas
                    logger.info(f"  [DOM-BALDE] Hover fallback por coordenadas ({menu_found['x']}, {menu_found['y']})")
                    await self.page.mouse.move(menu_found['x'], menu_found['y'])
            else:
                # Hover por coordenadas
                logger.info(f"  [DOM-BALDE] Hover por coordenadas ({menu_found['x']}, {menu_found['y']})")
                await self.page.mouse.move(menu_found['x'], menu_found['y'])
            
            # Esperar submenu expandir (ng-mouseover -> Angular digest -> DOM update)
            await asyncio.sleep(1.5)
            
            # =============================================
            # PASSO 3: Localizar e clicar no sub-item
            # CRITICO: Usar JS click() SEM mover mouse!
            # Mover mouse para outro <a> faz hover -> fecha/muda submenu
            # =============================================
            sub_clicked = await self.page.evaluate("""
                (targetText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '')
                        .toLowerCase().trim();
                    const target = normalize(targetText);
                    
                    // Buscar TODOS os <a> list-group-item visiveis
                    // Sub-items do menu expandido tem classe list-group-item
                    const candidates = document.querySelectorAll(
                        'a.list-group-item, .list-group a, .submenu a, .sub-menu a, ' +
                        '[class*="sub"] a, [class*="submenu"] a'
                    );
                    
                    for (const a of candidates) {
                        const txt = normalize(a.textContent || '');
                        if (txt === target || txt.includes(target) || target.includes(txt)) {
                            const rect = a.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                // Click JS puro — ZERO mouse movement
                                a.click();
                                return {
                                    clicked: true,
                                    text: (a.textContent || '').trim(),
                                    x: Math.round(rect.x + rect.width / 2),
                                    y: Math.round(rect.y + rect.height / 2),
                                    method: 'list-group-item-click'
                                };
                            }
                        }
                    }
                    
                    // FALLBACK: buscar em TODOS os <a> visiveis (nao so list-group-item)
                    const allLinks = document.querySelectorAll('a');
                    for (const a of allLinks) {
                        const txt = normalize(a.textContent || '');
                        if (txt === target || txt.includes(target)) {
                            const rect = a.getBoundingClientRect();
                            // Filtrar: deve estar na area do submenu (x > 200, y > 150)
                            if (rect.width > 0 && rect.height > 0 && rect.x > 200 && rect.y > 150) {
                                a.click();
                                return {
                                    clicked: true,
                                    text: (a.textContent || '').trim(),
                                    x: Math.round(rect.x + rect.width / 2),
                                    y: Math.round(rect.y + rect.height / 2),
                                    method: 'fallback-all-links'
                                };
                            }
                        }
                    }
                    
                    return { clicked: false };
                }
            """, nivel_2)
            
            if sub_clicked and sub_clicked.get("clicked"):
                logger.info(
                    f"  [DOM-BALDE] Sub-balde CLICADO: '{sub_clicked.get('text','')}' | "
                    f"metodo={sub_clicked.get('method','')} | "
                    f"pos=({sub_clicked.get('x',0)}, {sub_clicked.get('y',0)})"
                )
                return True
            
            # PASSO 3b: Se JS click nao achou, tentar Playwright locator
            logger.info(f"  [DOM-BALDE] JS nao encontrou '{nivel_2}', tentando Playwright locator...")
            try:
                # Playwright: buscar por texto exato no link
                locator = self.page.locator(f"a.list-group-item:has-text('{nivel_2}')")
                if await locator.count() > 0:
                    await locator.first.click(timeout=3000, force=True)
                    logger.info(f"  [DOM-BALDE] Sub-balde clicado via Playwright locator!")
                    return True
            except Exception as e:
                logger.debug(f"  [DOM-BALDE] Playwright locator falhou: {e}")
            
            # PASSO 3c: Tentar com XPath exato do Gemini
            try:
                xpath_sel = f"//a[contains(@class, 'list-group-item') and contains(text(), '{nivel_2}')]"
                locator_xpath = self.page.locator(xpath_sel)
                if await locator_xpath.count() > 0:
                    await locator_xpath.first.click(timeout=3000, force=True)
                    logger.info(f"  [DOM-BALDE] Sub-balde clicado via XPath Gemini!")
                    return True
            except Exception as e:
                logger.debug(f"  [DOM-BALDE] XPath Gemini falhou: {e}")
            
            logger.warning(f"  [DOM-BALDE] Todas estrategias DOM falharam para '{nivel_2}'")
            return False
            
        except Exception as e:
            logger.warning(f"  [DOM-BALDE] Erro geral: {e}")
            return False

    async def _js_click_balde_expand(self, target_text: str) -> dict:
        """(v6.3) Clica no balde nivel 1 via JS PURO para expandir sub-baldes.
        
        PROBLEMA (v6.2): _click_element_by_text_js usa human_click (mouse Bezier)
        que causa hover interference. O <a> 'Credito na Conta' precisa de um click
        que dispare o Angular/JS event handler para expand do accordion.
        
        SOLUCAO: Testar multiplos tipos de click JS puro (sem mover mouse):
        1. el.click() direto
        2. dispatchEvent(new MouseEvent('click'))
        3. dispatchEvent(new PointerEvent('click'))  
        4. Trigger Angular: angular.element(el).triggerHandler('click')
        5. jQuery: $(el).trigger('click')
        
        Alem disso, ANTES e DEPOIS do click, faz inventario de <a> visiveis
        para saber se algum novo apareceu (sub-baldes expandiram).
        
        Returns:
            Dict com: clicked (bool), strategy, before_count, after_count,
                      new_links (lista de <a> que apareceram apos click)
        """
        try:
            result = await self.page.evaluate("""
                async (targetText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '')
                        .toLowerCase().trim();
                    const target = normalize(targetText);
                    
                    // INVENTARIO ANTES: todos os <a> visiveis
                    function getVisibleLinks() {
                        const links = [];
                        for (const a of document.querySelectorAll('a')) {
                            const rect = a.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0 && rect.y > 100 && rect.y < window.innerHeight) {
                                links.push({
                                    text: (a.textContent || '').trim().substring(0, 60),
                                    tag: a.tagName.toLowerCase(),
                                    x: Math.round(rect.x + rect.width / 2),
                                    y: Math.round(rect.y + rect.height / 2),
                                    w: Math.round(rect.width),
                                    h: Math.round(rect.height),
                                    href: (a.href || '').substring(0, 80),
                                    classes: (a.className || '').substring(0, 60),
                                    parentClasses: (a.parentElement?.className || '').substring(0, 60),
                                });
                            }
                        }
                        return links;
                    }
                    
                    const before = getVisibleLinks();
                    const beforeTexts = new Set(before.map(l => l.text));
                    
                    // ENCONTRAR o elemento alvo
                    let targetEl = null;
                    let bestScore = 999999;
                    let bestInfo = {};
                    
                    for (const a of document.querySelectorAll('a, span, td, li')) {
                        const rawText = (a.textContent || '').trim();
                        const normText = normalize(rawText);
                        if (!normText.includes(target)) continue;
                        
                        const rect = a.getBoundingClientRect();
                        if (rect.width <= 0 || rect.height <= 0) continue;
                        if (rect.y <= 100 || rect.y >= window.innerHeight) continue;
                        
                        let score = rawText.length;
                        if (normText === target) score -= 10000;
                        if (a.tagName.toLowerCase() === 'a') score -= 500;
                        
                        if (score < bestScore) {
                            bestScore = score;
                            targetEl = a;
                            bestInfo = {
                                text: rawText.substring(0, 60),
                                tag: a.tagName.toLowerCase(),
                                x: Math.round(rect.x + rect.width / 2),
                                y: Math.round(rect.y + rect.height / 2),
                                classes: (a.className || '').substring(0, 60),
                                parentTag: a.parentElement?.tagName?.toLowerCase() || '',
                                parentClasses: (a.parentElement?.className || '').substring(0, 80),
                                score: score,
                            };
                        }
                    }
                    
                    if (!targetEl) {
                        return { clicked: false, reason: 'elemento nao encontrado', before_count: before.length };
                    }
                    
                    // ESTRATEGIAS DE CLICK (testar cada uma e verificar se expandiu)
                    const strategies = [
                        {
                            name: 'el.click()',
                            fn: (el) => { el.click(); }
                        },
                        {
                            name: 'MouseEvent click',
                            fn: (el) => {
                                el.dispatchEvent(new MouseEvent('click', {
                                    bubbles: true, cancelable: true, view: window
                                }));
                            }
                        },
                        {
                            name: 'PointerEvent click',
                            fn: (el) => {
                                el.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
                                el.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
                                el.dispatchEvent(new PointerEvent('click', { bubbles: true }));
                            }
                        },
                        {
                            name: 'mousedown+mouseup+click',
                            fn: (el) => {
                                el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
                                el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true }));
                                el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                            }
                        },
                        {
                            name: 'Angular triggerHandler',
                            fn: (el) => {
                                if (window.angular) {
                                    try { angular.element(el).triggerHandler('click'); } catch(e) {}
                                }
                                el.click();
                            }
                        },
                        {
                            name: 'jQuery trigger',
                            fn: (el) => {
                                if (window.jQuery || window.$) {
                                    try { (window.jQuery || window.$)(el).trigger('click'); } catch(e) {}
                                }
                                el.click();
                            }
                        },
                    ];
                    
                    let usedStrategy = '';
                    let afterLinks = [];
                    let newLinks = [];
                    
                    for (const strat of strategies) {
                        try {
                            strat.fn(targetEl);
                        } catch(e) {
                            continue;
                        }
                        
                        // Esperar um pouco para o DOM atualizar
                        await new Promise(r => setTimeout(r, 1500));
                        
                        afterLinks = getVisibleLinks();
                        newLinks = afterLinks.filter(l => !beforeTexts.has(l.text));
                        
                        if (newLinks.length > 0) {
                            usedStrategy = strat.name;
                            break;
                        }
                    }
                    
                    // Se nenhuma estrategia expandiu, reportar
                    if (newLinks.length === 0) {
                        usedStrategy = 'todas tentadas - nenhuma expandiu';
                        afterLinks = getVisibleLinks();
                    }
                    
                    return {
                        clicked: true,
                        strategy: usedStrategy,
                        target_info: bestInfo,
                        before_count: before.length,
                        after_count: afterLinks.length,
                        new_links: newLinks.slice(0, 10),
                        expanded: newLinks.length > 0,
                        all_after: afterLinks.slice(0, 20),
                        // Diagnostico extra: HTML do container pai
                        parent_html: (targetEl.parentElement?.innerHTML || '').substring(0, 500),
                        grandparent_html: (targetEl.parentElement?.parentElement?.innerHTML || '').substring(0, 500),
                    };
                }
            """, target_text)
            
            if not result:
                logger.error(f"  [EXPAND] JS retornou null para '{target_text}'")
                return {"clicked": False}
            
            if not result.get("clicked"):
                logger.warning(f"  [EXPAND] Elemento '{target_text}' nao encontrado: {result.get('reason', '?')}")
                return result
            
            info = result.get("target_info", {})
            logger.info(
                f"  [EXPAND] Clicou em '{info.get('text', '?')}' tag={info.get('tag', '?')} "
                f"em ({info.get('x', '?')},{info.get('y', '?')}) "
                f"classes='{info.get('classes', '')}' parent='{info.get('parentClasses', '')}'"
            )
            logger.info(
                f"  [EXPAND] Estrategia: {result.get('strategy', '?')} | "
                f"Links antes: {result.get('before_count', '?')} | "
                f"Links depois: {result.get('after_count', '?')} | "
                f"Novos: {len(result.get('new_links', []))}"
            )
            
            if result.get("expanded"):
                logger.info(f"  [EXPAND] ✅ SUB-BALDES EXPANDIRAM! Novos links:")
                for nl in result.get("new_links", []):
                    logger.info(f"    NOVO: [{nl.get('tag', '?')}] ({nl.get('x', '?')},{nl.get('y', '?')}) | {nl.get('text', '?')}")
            else:
                logger.warning(f"  [EXPAND] ❌ Sub-baldes NAO expandiram com NENHUMA estrategia")
                logger.info(f"  [EXPAND] Parent HTML (para debug): {result.get('parent_html', '')[:200]}")
                logger.info(f"  [EXPAND] Grandparent HTML: {result.get('grandparent_html', '')[:200]}")
                # Listar todos os links visíveis depois para diagnostico
                for al in result.get("all_after", [])[:15]:
                    logger.info(f"    LINK: [{al.get('tag', '?')}] ({al.get('x', '?')},{al.get('y', '?')}) | {al.get('text', '?')[:50]}")
            
            return result
            
        except Exception as e:
            logger.error(f"  [EXPAND] Erro: {e}")
            return {"clicked": False, "error": str(e)}

    async def _click_element_by_text_js(
        self, search_text: str, area: str = "all", prefer_tag: str = ""
    ) -> bool:
        """Busca e clica em elemento por texto usando JS com normalizacao de acentos.
        
        Usa normalize('NFD') para comparar textos sem acentos, resolvendo o
        problema 'Credito na Conta' vs 'Crédito na Conta'.
        
        Args:
            search_text: Texto para buscar
            area: "all" = toda pagina, "table" = apenas dentro de tables/tree,
                  "below_nav" = abaixo do menu de navegacao (y > 100)
            prefer_tag: Preferir tags especificas ("td", "span", etc.)
        """
        try:
            js_result = await self.page.evaluate("""
                ([searchText, area, preferTag]) => {
                    // Funcao para normalizar acentos
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\u0300-\u036f]/g, '')
                        .toLowerCase()
                        .trim();
                    
                    const target = normalize(searchText);
                    
                    // Buscar em todos os elementos relevantes
                    const tags = 'td, th, span, a, div, li, label, p, button, input';
                    const elements = document.querySelectorAll(tags);
                    
                    // Coletar matches
                    const matches = [];
                    for (const el of elements) {
                        const rawText = (el.textContent || el.value || '').trim();
                        const normText = normalize(rawText);
                        
                        if (!normText.includes(target)) continue;
                        if (el.offsetWidth <= 0 || el.offsetHeight <= 0) continue;
                        
                        const rect = el.getBoundingClientRect();
                        if (rect.y <= 0 || rect.y >= window.innerHeight) continue;
                        if (rect.width < 5 || rect.height < 5) continue;
                        
                        // Filtro de area
                        if (area === 'below_nav' && rect.y < 100) continue;
                        if (area === 'table') {
                            // Verificar se esta dentro de uma table ou tree
                            const inTable = el.closest('table, [class*="tree"], [class*="balde"], [class*="base"], [role="tree"], [role="grid"]');
                            if (!inTable) continue;
                        }
                        
                        // Score: preferir texto exato (= target) e tag especifico
                        let score = rawText.length;  // Menor texto = melhor (mais especifico)
                        const isExactMatch = (normText === target);
                        const isPreferredTag = (preferTag && el.tagName.toLowerCase() === preferTag);
                        const inNav = !!el.closest('nav, header, .navbar, [class*="menu"]');
                        
                        if (isExactMatch) score -= 1000;  // Texto exato: prioridade maxima
                        if (isPreferredTag) score -= 500;
                        
                        // OVERRIDE CRITICO (v5.7): texto exato + tag preferida = SEMPRE vence
                        // Resolve bug sub-balde: <a>CNC Novo</a> dentro de container
                        // com classe menu/nav era penalizada e perdia para <div> pai
                        if (isExactMatch && isPreferredTag) {
                            score -= 10000;  // Bonus esmagador: ignora qualquer penalidade
                        }
                        
                        // Penalizar elementos do nav/header
                        // MAS so se NAO for exact match com preferred tag
                        if (inNav && !(isExactMatch && isPreferredTag)) {
                            score += 2000;
                        }
                        
                        matches.push({
                            x: Math.round(rect.x + rect.width / 2),
                            y: Math.round(rect.y + rect.height / 2),
                            tag: el.tagName.toLowerCase(),
                            text: rawText.substring(0, 60),
                            textLen: rawText.length,
                            score: score,
                            w: Math.round(rect.width),
                            h: Math.round(rect.height),
                            inNav: inNav,
                            exactMatch: isExactMatch,
                            preferredTag: isPreferredTag,
                        });
                    }
                    
                    if (matches.length === 0) return { found: false, matches: [] };
                    
                    // Ordenar por score (menor = melhor)
                    matches.sort((a, b) => a.score - b.score);
                    
                    return {
                        found: true,
                        total: matches.length,
                        best: matches[0],
                        all: matches.slice(0, 8),
                    };
                }
            """, [search_text, area, prefer_tag])
            
            if js_result and js_result.get("found"):
                best = js_result["best"]
                all_matches = js_result.get("all", [])
                
                # Log todos os matches para diagnostico
                logger.info(
                    f"  JS encontrou '{search_text}': {js_result['total']} matches. "
                    f"BEST: tag={best['tag']} text='{best['text']}' "
                    f"em ({best['x']},{best['y']}) score={best['score']} "
                    f"exact={best.get('exactMatch', '?')} prefTag={best.get('preferredTag', '?')} "
                    f"inNav={best.get('inNav', '?')}"
                )
                for i, m in enumerate(all_matches[1:5], 2):
                    logger.info(
                        f"    match #{i}: tag={m['tag']} text='{m['text']}' "
                        f"({m['x']},{m['y']}) score={m['score']} "
                        f"exact={m.get('exactMatch', '?')} inNav={m.get('inNav', '?')}"
                    )
                
                x, y = best["x"], best["y"]
                if self.anti:
                    await self.anti.human_click(self.page, x, y)
                else:
                    await self.page.mouse.click(x, y)
                return True
            else:
                logger.info(f"  JS nao encontrou '{search_text}' (area={area})")
                return False
                
        except Exception as e:
            logger.warning(f"  JS busca '{search_text}' falhou: {e}")
            return False

    async def _check_subbalde_visible(self, target_text: str) -> bool:
        """(v5.9) Verifica se o sub-balde esta visivel na pagina.
        
        Apos clicar no balde nivel 1, os sub-baldes devem aparecer.
        Se nao aparecem, o click pode ter falhado ou causado hover errado.
        """
        try:
            result = await self.page.evaluate("""
                (targetText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '')
                        .toLowerCase().trim();
                    const target = normalize(targetText);
                    
                    const links = document.querySelectorAll('a, td, span');
                    for (const el of links) {
                        const text = normalize((el.textContent || '').trim());
                        if (text === target || text.includes(target)) {
                            if (el.offsetWidth > 0 && el.offsetHeight > 0) {
                                const rect = el.getBoundingClientRect();
                                if (rect.y > 100 && rect.y < window.innerHeight) {
                                    // Verificar que o texto nao eh muito longo (evitar div pai)
                                    if ((el.textContent || '').trim().length < 80) {
                                        return {
                                            found: true,
                                            text: (el.textContent || '').trim().substring(0, 40),
                                            tag: el.tagName.toLowerCase(),
                                            x: Math.round(rect.x + rect.width / 2),
                                            y: Math.round(rect.y + rect.height / 2),
                                        };
                                    }
                                }
                            }
                        }
                    }
                    return { found: false };
                }
            """, target_text)
            
            if result and result.get("found"):
                logger.info(
                    f"  [CHECK] Sub-balde '{target_text}' VISIVEL: "
                    f"tag={result['tag']} text='{result['text']}' ({result['x']},{result['y']})"
                )
                return True
            else:
                logger.info(f"  [CHECK] Sub-balde '{target_text}' NAO visivel na pagina")
                return False
                
        except Exception as e:
            logger.warning(f"  [CHECK] Erro ao verificar sub-balde: {e}")
            return False

    async def _js_click_subbalde(self, target_text: str) -> bool:
        """(v5.8) Clica no sub-balde usando JavaScript PURO — sem mover mouse.
        
        CRITICO: O menu de sub-baldes do portal BMG eh sensivel a HOVER.
        Se o mouse se move fisicamente (Bezier curve) ate o elemento, ele
        passa por cima de OUTROS itens do menu, ativando hover neles e
        MUDANDO a selecao antes de chegar no alvo.
        
        SOLUCAO: JavaScript el.click() dispara o evento de click diretamente
        no elemento DOM sem nenhum movimento de mouse. Zero hover, zero
        interferencia com outros itens do menu.
        
        Busca: <a> com texto exato (normalizado sem acentos) e y > 100
        """
        try:
            result = await self.page.evaluate("""
                (targetText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '')
                        .toLowerCase().trim();
                    const target = normalize(targetText);
                    
                    // Buscar todos os <a> visiveis
                    const links = document.querySelectorAll('a');
                    const candidates = [];
                    
                    for (const a of links) {
                        const rawText = (a.textContent || '').trim();
                        const normText = normalize(rawText);
                        
                        // Deve conter o texto alvo
                        if (!normText.includes(target)) continue;
                        
                        // Deve ser visivel
                        if (a.offsetWidth <= 0 || a.offsetHeight <= 0) continue;
                        
                        const rect = a.getBoundingClientRect();
                        if (rect.y <= 100 || rect.y >= window.innerHeight) continue;
                        if (rect.width < 5 || rect.height < 5) continue;
                        
                        // Score: preferir texto mais curto (mais especifico)
                        // Exact match = prioridade maxima
                        let score = rawText.length;
                        if (normText === target) score -= 10000;
                        
                        candidates.push({
                            element: a,
                            text: rawText.substring(0, 60),
                            score: score,
                            x: Math.round(rect.x + rect.width / 2),
                            y: Math.round(rect.y + rect.height / 2),
                            w: Math.round(rect.width),
                            h: Math.round(rect.height),
                            exact: normText === target,
                        });
                    }
                    
                    if (candidates.length === 0) {
                        return { found: false, total: 0 };
                    }
                    
                    // Ordenar por score (menor = melhor)
                    candidates.sort((a, b) => a.score - b.score);
                    
                    const best = candidates[0];
                    
                    // *** CLICK JAVASCRIPT DIRETO — SEM MOVER MOUSE ***
                    best.element.click();
                    
                    return {
                        found: true,
                        total: candidates.length,
                        clicked: {
                            text: best.text,
                            x: best.x,
                            y: best.y,
                            exact: best.exact,
                            score: best.score,
                        },
                        others: candidates.slice(1, 4).map(c => ({
                            text: c.text, x: c.x, y: c.y, score: c.score
                        }))
                    };
                }
            """, target_text)
            
            if result and result.get("found"):
                clicked = result["clicked"]
                logger.info(
                    f"  [JS-CLICK] '{target_text}' clicado via JS direto! "
                    f"text='{clicked['text']}' em ({clicked['x']},{clicked['y']}) "
                    f"exact={clicked['exact']} (total: {result['total']} candidatos)"
                )
                # Log outros candidatos para diagnostico
                for i, other in enumerate(result.get("others", []), 2):
                    logger.info(
                        f"    candidato #{i}: '{other['text']}' ({other['x']},{other['y']}) score={other['score']}"
                    )
                return True
            else:
                logger.info(f"  [JS-CLICK] Nao encontrou '{target_text}' em <a> visiveis")
                return False
                
        except Exception as e:
            logger.warning(f"  [JS-CLICK] Erro: {e}")
            return False

    async def _playwright_dispatch_click_subbalde(self, target_text: str) -> bool:
        """(v5.8) Fallback: Usa Playwright dispatchEvent para clicar sem hover.
        
        Similar a _js_click_subbalde mas usa Playwright evaluate + dispatchEvent
        que gera um MouseEvent sintetico sem mover o cursor real.
        """
        try:
            result = await self.page.evaluate("""
                (targetText) => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '')
                        .toLowerCase().trim();
                    const target = normalize(targetText);
                    
                    const links = document.querySelectorAll('a, td, span');
                    let bestEl = null;
                    let bestScore = 999999;
                    let bestInfo = {};
                    
                    for (const el of links) {
                        const rawText = (el.textContent || '').trim();
                        const normText = normalize(rawText);
                        if (!normText.includes(target)) continue;
                        if (el.offsetWidth <= 0 || el.offsetHeight <= 0) continue;
                        
                        const rect = el.getBoundingClientRect();
                        if (rect.y <= 100 || rect.y >= window.innerHeight) continue;
                        
                        let score = rawText.length;
                        if (normText === target) score -= 10000;
                        if (el.tagName.toLowerCase() === 'a') score -= 500;
                        
                        if (score < bestScore) {
                            bestScore = score;
                            bestEl = el;
                            bestInfo = {
                                text: rawText.substring(0, 60),
                                tag: el.tagName.toLowerCase(),
                                x: Math.round(rect.x + rect.width / 2),
                                y: Math.round(rect.y + rect.height / 2),
                            };
                        }
                    }
                    
                    if (!bestEl) return { found: false };
                    
                    // Dispatch MouseEvent sintetico (sem mover cursor)
                    const clickEvent = new MouseEvent('click', {
                        bubbles: true, cancelable: true,
                        view: window,
                        clientX: bestInfo.x, clientY: bestInfo.y
                    });
                    bestEl.dispatchEvent(clickEvent);
                    
                    return {
                        found: true,
                        text: bestInfo.text,
                        tag: bestInfo.tag,
                        x: bestInfo.x,
                        y: bestInfo.y,
                    };
                }
            """, target_text)
            
            if result and result.get("found"):
                logger.info(
                    f"  [DISPATCH] '{target_text}' clicado via dispatchEvent! "
                    f"tag={result['tag']} text='{result['text']}' ({result['x']},{result['y']})"
                )
                return True
            else:
                logger.info(f"  [DISPATCH] Nao encontrou '{target_text}'")
                return False
                
        except Exception as e:
            logger.warning(f"  [DISPATCH] Erro: {e}")
            return False

    async def _diagnose_page_elements(self) -> None:
        """Loga todos os textos clicaveis visiveis na pagina para diagnostico."""
        try:
            elements = await self.page.evaluate("""
                () => {
                    const results = [];
                    const tags = 'td, th, span, a, button, input, li';
                    const elements = document.querySelectorAll(tags);
                    for (const el of elements) {
                        const text = (el.textContent || el.value || '').trim();
                        if (text && text.length > 1 && text.length < 80 
                            && el.offsetWidth > 0 && el.offsetHeight > 0) {
                            const rect = el.getBoundingClientRect();
                            if (rect.y > 0 && rect.y < window.innerHeight) {
                                results.push({
                                    tag: el.tagName.toLowerCase(),
                                    text: text.substring(0, 60),
                                    x: Math.round(rect.x),
                                    y: Math.round(rect.y),
                                    w: Math.round(rect.width),
                                    h: Math.round(rect.height),
                                });
                            }
                        }
                    }
                    // Ordenar por Y (de cima para baixo)
                    results.sort((a, b) => a.y - b.y);
                    return results.slice(0, 40);
                }
            """)
            
            logger.info(f"  === DIAGNOSTICO: {len(elements)} elementos visiveis ===")
            for el in elements:
                logger.info(
                    f"    [{el['tag']:6}] ({el['x']:4},{el['y']:4}) "
                    f"{el['w']:3}x{el['h']:3} | {el['text']}"
                )
        except Exception as e:
            logger.warning(f"  Diagnostico falhou: {e}")

    async def _vision_find_and_click_balde(self, target: str) -> bool:
        """Vision especializada para encontrar balde na tela do portal BMG."""
        try:
            screenshot = await self.page.screenshot()
            self.vision_calls += 1
            
            prompt = f"""Voce esta olhando a tela de ATENDIMENTO do portal BMG (dnabmg.help.com.br).
            
A tela mostra uma tabela/lista de "baldes" (categorias de produtos) no lado esquerdo.
Os baldes sao linhas clicaveis como: "Crédito na Conta", "Cartão", "Antecipação", etc.

TAREFA: Encontre o balde com texto "{target}" (pode estar com ou sem acentos).

Retorne as coordenadas (x, y) do CENTRO do texto "{target}" na tela.
As coordenadas devem ser em PIXELS relativos ao canto superior esquerdo da janela.

Retorne JSON:
{{
    "found": true/false,
    "x": 200,
    "y": 350,
    "element_text": "texto exato que voce ve"
}}

IMPORTANTE: Retorne found=false se NAO encontrar. NAO invente coordenadas."""
            
            result = await self.vision.interpret_screenshot(
                screenshot, custom_prompt=prompt
            )
            
            if result.raw_response:
                data = json.loads(result.raw_response)
                if data.get("found"):
                    x, y = data["x"], data["y"]
                    logger.info(
                        f"  Vision encontrou balde '{target}' em ({x},{y}) "
                        f"text='{data.get('element_text', '?')}'"
                    )
                    if self.anti:
                        await self.anti.human_click(self.page, x, y)
                    else:
                        await self.page.mouse.click(x, y)
                    return True
        except Exception as e:
            logger.warning(f"  Vision balde falhou: {e}")
        return False

    async def select_balde(self, nivel_1: str, nivel_2: str) -> bool:
        """Seleciona balde no menu lateral.
        
        O portal BMG exibe uma tela com tabela de 'baldes' (categorias)
        que o usuario precisa expandir e selecionar.
        
        NOTA: O portal usa acentos (ex: 'Crédito na Conta') mas o .env
        pode ter sem acentos (ex: 'Credito na Conta'). A busca JS
        normaliza acentos automaticamente.
        """
        logger.info("=" * 60)
        logger.info(f"FASE 3: SELECIONAR BALDE: {nivel_1} -> {nivel_2}")
        logger.info("=" * 60)

        try:
            # Screenshot para debug antes de comecar
            await self._take_screenshot("balde_before")
            
            # Diagnostico: log URL + texto parcial
            current_url = self.page.url
            logger.info(f"  URL atual: {current_url[:80]}")
            
            # Se ainda nao esta no portal, esperar
            if "dnabmg.help.com.br" not in current_url:
                logger.info("  Ainda nao esta no portal - aguardando redirect...")
                portal_ok = await self._wait_for_portal_ready(timeout_s=20)
                if not portal_ok:
                    logger.error("  Portal nao carregou - tentando navegar diretamente")
                    try:
                        await self.page.goto(
                            "https://dnabmg.help.com.br",
                            wait_until="networkidle",
                            timeout=15000,
                        )
                        await asyncio.sleep(3)
                    except Exception as e:
                        logger.error(f"  Navegacao direta falhou: {e}")
            
            # Esperar tela de atendimento carregar
            logger.info("Esperando tela de atendimento...")
            atendimento_ready = False
            
            for wait_attempt in range(15):
                try:
                    page_text = await self._get_page_text()
                    page_lower = page_text.lower()
                    
                    if any(x in page_lower for x in [
                        "base de clientes", "atendimento",
                        "escolha uma base", "crédito", "credito",
                    ]):
                        logger.info(f"  Tela de atendimento detectada (tentativa {wait_attempt+1})")
                        atendimento_ready = True
                        break
                except Exception:
                    pass
                await asyncio.sleep(1)
            
            if not atendimento_ready:
                logger.warning("Tela de atendimento nao detectada por texto")
                await self._take_screenshot("balde_atendimento_not_found")
            
            # DIAGNOSTICO: mapear todos os elementos visiveis
            await self._diagnose_page_elements()
            
            await self._human_delay(500, 1000)

            # 3.0.5 FECHAR POPUPS antes de interagir com baldes
            # Popups (ex: 'Atencao: prova de vida') podem aparecer a qualquer momento
            popups = await self._close_all_popups()
            if popups > 0:
                logger.info(f"  {popups} popup(s) fechado(s) antes de selecionar balde")
                await asyncio.sleep(1)

            # 3.1 NAVEGAR PARA TELA DE PROSPECCAO (BALDES)
            # v6.1 REESCRITO: O portal BMG eh SPA Angular. "Atendimento" nao eh
            # um link <a> visivel na navbar — esta dentro de dropdown de "Principal"
            # ou "Indicadores". Em vez de tentar hover+click em menus complexos,
            # navegamos DIRETAMENTE para a URL de prospeccao.
            #
            # URL conhecida: dnabmg.help.com.br/#/proposta/prospeccao
            
            logger.info("Verificando se tela de baldes ja esta visivel...")
            page_text_lower = (await self._get_page_text()).lower()
            
            baldes_visible = any(x in page_text_lower for x in [
                "escolha uma base", "base de clientes",
                "crédito na conta", "credito na conta",
                "cnc novo", "cnc refinanciamento",
                "antecipação de benefício", "antecipacao de beneficio",
            ])
            
            if not baldes_visible:
                logger.info("  Tela de baldes NAO visivel. Navegando diretamente...")
                
                # ESTRATEGIA A: Navegacao direta por URL (mais confiavel)
                prospeccao_urls = [
                    "https://dnabmg.help.com.br/#/proposta/prospeccao",
                    "https://dnabmg.help.com.br/#/atendimento",
                    "https://dnabmg.help.com.br/#/proposta/atendimento",
                ]
                
                for nav_url in prospeccao_urls:
                    logger.info(f"  Tentando navegar para: {nav_url}")
                    try:
                        await self.page.goto(nav_url, wait_until="domcontentloaded", timeout=15000)
                        await asyncio.sleep(4)
                        
                        # Verificar se baldes apareceram
                        page_text_after = (await self._get_page_text()).lower()
                        if any(x in page_text_after for x in [
                            "escolha uma base", "base de clientes",
                            "crédito na conta", "credito na conta",
                        ]):
                            logger.info(f"  >>> Tela de baldes carregada via URL: {nav_url}")
                            await self._take_screenshot("baldes_via_url")
                            baldes_visible = True
                            break
                        else:
                            logger.info(f"  URL {nav_url} nao mostrou tela de baldes")
                    except Exception as e:
                        logger.warning(f"  Navegacao para {nav_url} falhou: {e}")
                
                # ESTRATEGIA B: Se URL direta nao funcionou, tentar clicar
                # nos menus via JS — buscar link "Atendimento" dentro de dropdowns
                if not baldes_visible:
                    logger.info("  URLs diretas falharam. Tentando menus dropdown...")
                    
                    # Tentar hover em "Principal" e clicar "Atendimento"
                    # O dropdown aparece quando passamos o mouse sobre o item pai
                    dropdown_menus = ["Principal", "Indicadores", "Home"]
                    
                    for menu_name in dropdown_menus:
                        logger.info(f"  Tentando hover em '{menu_name}' para achar 'Atendimento'...")
                        try:
                            # Buscar o link do menu pai via JS
                            hover_result = await self.page.evaluate(f"""
                                () => {{
                                    const links = document.querySelectorAll('nav a, .navbar a, .nav a, header a');
                                    for (const a of links) {{
                                        const text = (a.textContent || '').trim();
                                        if (text === '{menu_name}') {{
                                            const rect = a.getBoundingClientRect();
                                            if (rect.width > 0 && rect.height > 0) {{
                                                return {{found: true, x: rect.x + rect.width/2, y: rect.y + rect.height/2}};
                                            }}
                                        }}
                                    }}
                                    return {{found: false}};
                                }}
                            """)
                            
                            if hover_result and hover_result.get("found"):
                                # Hover sobre o menu pai para abrir dropdown
                                await self.page.mouse.move(
                                    hover_result["x"], hover_result["y"]
                                )
                                await asyncio.sleep(1.5)  # Esperar dropdown abrir
                                
                                # Agora buscar "Atendimento" no dropdown que apareceu
                                atend_result = await self.page.evaluate("""
                                    () => {
                                        // Buscar links que contenham exatamente "Atendimento"
                                        const links = document.querySelectorAll('a, li a, .dropdown-menu a, ul.dropdown-menu a');
                                        for (const a of links) {
                                            const text = (a.textContent || '').trim();
                                            // Texto exato ou muito proximo
                                            if (text === 'Atendimento' || text === 'Agenda Atendimento') {
                                                const rect = a.getBoundingClientRect();
                                                if (rect.width > 0 && rect.height > 0 && rect.y > 0) {
                                                    const style = window.getComputedStyle(a);
                                                    if (style.display !== 'none' && style.visibility !== 'hidden') {
                                                        return {
                                                            found: true,
                                                            text: text,
                                                            x: rect.x + rect.width/2,
                                                            y: rect.y + rect.height/2,
                                                            href: a.href || ''
                                                        };
                                                    }
                                                }
                                            }
                                        }
                                        return {found: false};
                                    }
                                """)
                                
                                if atend_result and atend_result.get("found"):
                                    logger.info(
                                        f"  Dropdown de '{menu_name}': encontrou "
                                        f"'{atend_result['text']}' em "
                                        f"({atend_result['x']:.0f}, {atend_result['y']:.0f})"
                                    )
                                    # Click via JS puro (sem mover mouse)
                                    await self.page.evaluate("""
                                        (target) => {
                                            const links = document.querySelectorAll('a');
                                            for (const a of links) {
                                                const text = (a.textContent || '').trim();
                                                if (text === target) {
                                                    a.click();
                                                    return true;
                                                }
                                            }
                                            return false;
                                        }
                                    """, atend_result["text"])
                                    await asyncio.sleep(4)
                                    
                                    page_text_after = (await self._get_page_text()).lower()
                                    if any(x in page_text_after for x in [
                                        "escolha uma base", "base de clientes",
                                        "crédito na conta", "credito na conta",
                                    ]):
                                        logger.info(f"  >>> Tela de baldes carregada via menu '{menu_name}'!")
                                        await self._take_screenshot("baldes_via_menu")
                                        baldes_visible = True
                                        break
                                
                        except Exception as e:
                            logger.debug(f"  Hover menu '{menu_name}' falhou: {e}")
                
                # ESTRATEGIA C: Tentar clicar em qualquer elemento visivel com texto "Atendimento"
                if not baldes_visible:
                    logger.info("  Ultima tentativa: click generico em 'Atendimento'...")
                    await self._click_element_by_text_js("Atendimento", area="all", prefer_tag="a")
                    await asyncio.sleep(4)
                    await self._take_screenshot("after_atendimento_click")
                    
                    page_text_after = (await self._get_page_text()).lower()
                    baldes_visible = any(x in page_text_after for x in [
                        "escolha uma base", "base de clientes",
                        "crédito na conta", "credito na conta",
                    ])
                
                if not baldes_visible:
                    logger.warning("  AVISO: Tela de baldes pode nao ter carregado corretamente")
                    await self._take_screenshot("baldes_not_found_warning")
                    await self._save_unknown_screen(
                        context="Tela de baldes nao apareceu apos todas as tentativas",
                        details="Tentativas: URLs diretas (prospeccao/atendimento), "
                                "hover dropdown (Principal/Indicadores/Home), click generico Atendimento"
                    )
            else:
                logger.info("  Tela de baldes ja visivel!")

            # 3.2 Clicar no balde nivel 1 E EXPANDIR sub-baldes
            # v7.0 REESCRITO: DOM-FIRST com IDs fixos do portal (Gemini)
            # → Se DOM funcionar, pula TUDO (expand, sub_visible, retry, etc.)
            # → Se DOM falhar, cai no fluxo v6.3 (JS click, text_js, Vision)
            logger.info(f"Clicando no balde: '{nivel_1}'")
            
            # ============================================
            # ESTRATEGIA ZERO (v7.0): DOM-FIRST
            # Usa getElementById + hover + JS click direto
            # Resolve nivel_1 E nivel_2 em uma unica chamada
            # ============================================
            dom_balde_ok = await self._select_balde_dom(nivel_1, nivel_2)
            if dom_balde_ok:
                logger.info(f"  >>> [DOM-BALDE] Balde selecionado via DOM-first: {nivel_1} -> {nivel_2}")
                # Pular TUDO abaixo (expand, sub_visible checks, retries, vision)
                # Ir direto para 3.5 (esperar cliente carregar)
                # ---- GOTO 3.5 ----
                logger.info(f"  >>> Sub-balde '{nivel_2}' clicado! Esperando cliente carregar...")
                await asyncio.sleep(3)  # v6.8 TURBO
                await self._take_screenshot("balde_selected_dom")
                
                # (v6.5e) POPUP BENEFICIOS pode aparecer aqui
                benef_pre = await self._handle_beneficios_popup()
                if benef_pre:
                    logger.info("  [BENEFICIOS] Popup tratado na fase de carregamento do cliente!")
                    await asyncio.sleep(3)
                
                # Verificar se cliente carregou
                client_loaded = await self._verify_client_loaded()
                if client_loaded:
                    logger.info("  >>> Cliente carregado com sucesso apos DOM-balde!")
                    return True
                else:
                    logger.warning("  Cliente nao carregou apos DOM-balde, tentando reload...")
                    await self.page.reload()
                    await asyncio.sleep(3)
                    return await self._verify_client_loaded()
            
            logger.info(f"  [DOM-BALDE] DOM-first nao funcionou, usando fluxo classico v6.3...")
            await self._diagnose_page_elements()  # diagnostico ANTES
            
            balde_clicked = False
            sub_visible = False
            
            # ESTRATEGIA 1 (v6.3): JS click puro com 6 tipos de event dispatch
            expand_result = await self._js_click_balde_expand(nivel_1)
            
            if expand_result.get("clicked"):
                balde_clicked = True
                if expand_result.get("expanded"):
                    logger.info(f"  >>> Balde nivel 1 '{nivel_1}' expandido com sucesso!")
                    sub_visible = await self._check_subbalde_visible(nivel_2)
                else:
                    logger.warning(f"  Balde clicado mas sub-baldes nao expandiram (tentando alternativas)")
            
            # FALLBACK 1: _click_element_by_text_js com prefer_tag="a" (JS busca + mouse click)
            if not balde_clicked:
                logger.info(f"  Fallback 1: _click_element_by_text_js prefer_tag='a'...")
                balde_clicked = await self._click_element_by_text_js(
                    nivel_1, area="below_nav", prefer_tag="a"
                )
                if balde_clicked:
                    await asyncio.sleep(2)
                    sub_visible = await self._check_subbalde_visible(nivel_2)
            
            # FALLBACK 2: JS com prefer_tag="td" (baldes em tabela)
            if not balde_clicked:
                logger.info(f"  Fallback 2: _click_element_by_text_js prefer_tag='td'...")
                balde_clicked = await self._click_element_by_text_js(
                    nivel_1, area="below_nav", prefer_tag="td"
                )
                if balde_clicked:
                    await asyncio.sleep(2)
                    sub_visible = await self._check_subbalde_visible(nivel_2)
            
            # FALLBACK 3: Vision API
            if not balde_clicked:
                logger.warning(f"  Fallback 3: Vision API para '{nivel_1}'...")
                balde_clicked = await self._vision_find_and_click_balde(nivel_1)
                if balde_clicked:
                    await asyncio.sleep(2)
                    sub_visible = await self._check_subbalde_visible(nivel_2)

            if not balde_clicked:
                logger.error(f"Falha ao selecionar balde nivel 1: '{nivel_1}'")
                await self._take_screenshot("balde_nivel1_failed")
                await self._save_unknown_screen(
                    context=f"Falha ao selecionar balde nivel 1: '{nivel_1}'",
                    details="Estrategias tentadas: _js_click_balde_expand (6 tipos JS), "
                            "_click_element_by_text_js (a, td), Vision AI. Nenhuma funcionou."
                )
                return False
            
            logger.info(f"  >>> Balde nivel 1 '{nivel_1}' clicado!")
            await self._take_screenshot("balde_nivel1_clicked")

            # 3.3 (v6.3) Esperar sub-menu expandir E VERIFICAR
            # Se ja expandiu no _js_click_balde_expand, pular para 3.4
            if not sub_visible:
                logger.info("Esperando sub-menu abrir...")
                await asyncio.sleep(3)
                
                # Diagnostico apos expandir
                await self._diagnose_page_elements()
                await self._take_screenshot("balde_after_expand")
                
                sub_visible = await self._check_subbalde_visible(nivel_2)
            
            if not sub_visible:
                logger.warning(f"  Sub-baldes NAO expandiram! '{nivel_2}' nao visivel.")
                
                # RETRY com varias estrategias para forcar expansao
                for retry_expand in range(3):
                    logger.info(f"  Re-tentativa {retry_expand + 1}/3 para expandir '{nivel_1}'...")
                    
                    # Alternar entre estrategias: JS expand → JS click subbalde → text_js
                    if retry_expand == 0:
                        # Tentar _js_click_balde_expand novamente (pode ter sido timing)
                        await self._js_click_balde_expand(nivel_1)
                    elif retry_expand == 1:
                        # Tentar _js_click_subbalde no nivel_1 (funcao diferente)
                        await self._js_click_subbalde(nivel_1)
                    else:
                        # Tentar click generico com prefer_tag="a"
                        await self._click_element_by_text_js(
                            nivel_1, area="below_nav", prefer_tag="a"
                        )
                    
                    await asyncio.sleep(3)
                    sub_visible = await self._check_subbalde_visible(nivel_2)
                    if sub_visible:
                        logger.info(f"  Sub-baldes expandiram na tentativa {retry_expand + 1}!")
                        await self._diagnose_page_elements()
                        break
                    else:
                        logger.info(f"  Tentativa {retry_expand + 1}/3: sub-baldes ainda nao visiveis")
                
                # v6.3: Se AINDA nao expandiu, tentar scroll para baixo na sidebar
                # pois os sub-baldes podem estar ocultos por scroll
                if not sub_visible:
                    logger.info("  Tentando scroll na sidebar para revelar sub-baldes...")
                    try:
                        await self.page.evaluate("""
                            () => {
                                // Encontrar container scrollavel da sidebar
                                const sidebar = document.querySelector(
                                    '.sidebar, .panel-body, .list-group, [class*="balde"], ' +
                                    '[class*="base"], [class*="prospeccao"], [class*="menu-lateral"]'
                                );
                                if (sidebar) {
                                    sidebar.scrollTop += 300;
                                    return 'scrolled sidebar';
                                }
                                // Fallback: scroll na area principal da pagina
                                const main = document.querySelector('main, .main-content, .content, #content');
                                if (main) {
                                    main.scrollTop += 300;
                                    return 'scrolled main';
                                }
                                window.scrollBy(0, 300);
                                return 'scrolled window';
                            }
                        """)
                        await asyncio.sleep(2)
                        sub_visible = await self._check_subbalde_visible(nivel_2)
                        if sub_visible:
                            logger.info("  Sub-baldes encontrados apos scroll!")
                    except Exception as e:
                        logger.debug(f"  Scroll falhou: {e}")

            # 3.4 Clicar no sub-balde
            # =====================================================
            # CRITICO (v5.8): O menu de sub-baldes eh HOVER-BASED!
            # Mover o mouse (Bezier) ate o <a> faz hover em OUTROS
            # itens no caminho (ex: "Antecipacao de Beneficio"), o
            # que muda a selecao e causa falha.
            #
            # SOLUCAO: Usar SOMENTE JavaScript el.click() que nao
            # move o mouse fisicamente. ZERO hover, zero interferencia.
            # =====================================================
            logger.info(f"Clicando no sub-balde: '{nivel_2}'")
            await self._human_delay(300, 600)
            
            sub_clicked = False
            
            # ESTRATEGIA 0 (v5.8): JavaScript PURO — click() sem mover mouse
            # O menu de sub-baldes eh sensivel a hover. Mover o mouse fisicamente
            # causa hover em itens intermediarios e deseleciona o item correto.
            # Solucao: JavaScript el.click() dispara o evento sem mouse movement.
            logger.info(f"  [EST.0] JS click direto (sem mouse) para '{nivel_2}'...")
            sub_clicked = await self._js_click_subbalde(nivel_2)
            
            # ESTRATEGIA 1 (fallback): Playwright dispatchEvent (tambem sem mouse)
            if not sub_clicked:
                logger.info(f"  [EST.1] Playwright dispatchEvent para '{nivel_2}'...")
                sub_clicked = await self._playwright_dispatch_click_subbalde(nivel_2)
            
            # ESTRATEGIA 2 (fallback): Vision AI como ultimo recurso
            if not sub_clicked:
                logger.info(f"  [EST.2] Vision AI para '{nivel_2}'...")
                sub_clicked = await self._vision_find_and_click_balde(nivel_2)

            if not sub_clicked:
                logger.error(f"Falha ao selecionar sub-balde: '{nivel_2}'")
                await self._take_screenshot("subbalde_failed")
                await self._save_unknown_screen(
                    context=f"Falha ao selecionar sub-balde: '{nivel_2}'",
                    details="3 estrategias tentadas: JS click, Playwright dispatchEvent, "
                            "Vision AI. Menu pode ter mudado de estrutura."
                )
                return False

            # 3.5 Esperar cliente carregar e VERIFICAR que carregou
            logger.info(f"  >>> Sub-balde '{nivel_2}' clicado! Esperando cliente carregar...")
            await asyncio.sleep(3)
            await self._take_screenshot("balde_selected")
            
            # (v6.5e) POPUP BENEFICIOS pode aparecer AQUI — logo apos carregar cliente
            # Se o cliente tem multiplos beneficios INSS, o portal mostra popup ANTES
            # de exibir os dados completos. Sem tratar, _verify_client_loaded falha.
            benef_pre = await self._handle_beneficios_popup()
            if benef_pre:
                logger.info("  [BENEFICIOS] Popup tratado na fase de carregamento do cliente!")
                await asyncio.sleep(3)  # Esperar portal carregar dados apos selecionar beneficio
            
            # 3.6 (v5.8) VERIFICAR se cliente realmente carregou
            client_loaded = await self._verify_client_loaded()
            if not client_loaded:
                logger.warning(f"  ALERTA: Sub-balde clicado mas NENHUM CLIENTE carregou!")
                await self._take_screenshot("subbalde_no_client")
                
                # (v6.5e) Retry 0: Checar popup Beneficios (pode ter aparecido agora)
                benef_retry = await self._handle_beneficios_popup()
                if benef_retry:
                    logger.info("  [BENEFICIOS] Popup tratado no retry!")
                    await asyncio.sleep(3)
                    client_loaded = await self._verify_client_loaded()
                
                if not client_loaded:
                    # Retry: esperar mais (portal pode ser lento) e re-verificar
                    logger.info(f"  Esperando mais 5s para portal carregar...")
                    await asyncio.sleep(5)
                    # Checar beneficios de novo
                    await self._handle_beneficios_popup()
                    client_loaded = await self._verify_client_loaded()
                
                if not client_loaded:
                    # Retry 2: colapsar/expandir balde via JS puro e re-clicar
                    logger.info(f"  Retry: Re-expandindo balde via JS e clicando sub-balde...")
                    # Usar JS puro para colapsar nivel 1 (sem mouse)
                    await self._js_click_subbalde(nivel_1)
                    await asyncio.sleep(1.5)
                    # Expandir novamente
                    await self._js_click_subbalde(nivel_1)
                    await asyncio.sleep(2)
                    # Clicar sub-balde de novo
                    retry_clicked = await self._js_click_subbalde(nivel_2)
                    if retry_clicked:
                        await asyncio.sleep(4)
                        # Checar beneficios mais uma vez
                        await self._handle_beneficios_popup()
                        await asyncio.sleep(2)
                        client_loaded = await self._verify_client_loaded()
                
                if not client_loaded:
                    logger.error(f"  FALHA: Nao conseguiu carregar cliente apos retries")
                    await self._take_screenshot("subbalde_retry_failed")
                    return False
                    
                logger.info(f"  Retry bem-sucedido! Cliente carregado.")
            
            logger.info(f"Balde selecionado: {nivel_1} -> {nivel_2}")
            return True

        except Exception as e:
            logger.error(f"Erro ao selecionar balde: {e}")
            await self._take_screenshot("balde_error")
            return False

    async def _verify_client_loaded(self) -> bool:
        """(v5.7) Verifica se um cliente foi realmente carregado na tela.
        
        Apos clicar no sub-balde, o portal deve carregar os dados de um cliente.
        Se nenhum cliente carregou (ex: clicou no div errado), os sinais sao:
        - Campo CPF vazio
        - Botao Simular DESABILITADO  
        - Nenhum dado de cliente visivel
        - Texto ainda mostra 'Escolha uma base'
        
        Returns:
            True se cliente carregou, False se nao
        """
        try:
            # Verificacao 1: Simular esta habilitado? (indicador mais confiavel)
            simular_state = await self.page.evaluate("""
                () => {
                    const normalize = (s) => s.normalize('NFD')
                        .replace(/[\\u0300-\\u036f]/g, '').toLowerCase().trim();
                    const elements = document.querySelectorAll('button, input[type="button"], input[type="submit"]');
                    for (const el of elements) {
                        const text = normalize(el.textContent || el.value || '');
                        if (text === 'simular') {
                            return {
                                found: true,
                                disabled: el.disabled || el.getAttribute('disabled') !== null,
                                visible: el.offsetWidth > 0 && el.offsetHeight > 0
                            };
                        }
                    }
                    return { found: false };
                }
            """)
            
            if simular_state and simular_state.get("found"):
                if simular_state.get("disabled"):
                    logger.info("  [VERIFY] Simular encontrado mas DESABILITADO → cliente NAO carregou")
                    return False
                else:
                    logger.info("  [VERIFY] Simular encontrado e HABILITADO → cliente carregou!")
                    return True
            
            # Verificacao 2: Tem CPF visivel na pagina?
            cpf_found = await self.page.evaluate("""
                () => {
                    // Buscar inputs com CPF
                    const inputs = document.querySelectorAll('input[id*="cpf"], input[name*="cpf"]');
                    for (const inp of inputs) {
                        if (inp.value && inp.value.trim().length >= 11) {
                            return { found: true, cpf: inp.value.trim() };
                        }
                    }
                    // Buscar CPF no texto da pagina (formato XXX.XXX.XXX-XX)
                    const bodyText = document.body.innerText || '';
                    const cpfMatch = bodyText.match(/\\d{3}\\.\\d{3}\\.\\d{3}-\\d{2}/);
                    if (cpfMatch) {
                        return { found: true, cpf: cpfMatch[0] };
                    }
                    return { found: false };
                }
            """)
            
            if cpf_found and cpf_found.get("found"):
                logger.info(f"  [VERIFY] CPF encontrado: {cpf_found.get('cpf', '?')} → cliente carregou!")
                return True
            
            # Verificacao 3: Texto 'Escolha uma base' ainda visivel? (= nenhum cliente)
            page_text = await self._get_page_text()
            if "Escolha uma base" in page_text and "CPF" not in page_text:
                logger.info("  [VERIFY] 'Escolha uma base' visivel sem CPF → cliente NAO carregou")
                return False
            
            # Verificacao 4: Verificar se tem dados de cliente (nome, beneficio, etc)
            has_client_data = any(kw in page_text for kw in [
                "Nome:", "Benefício:", "Beneficio:", "Matrícula:", "Matricula:",
                "Convênio:", "Convenio:", "Margem:", "Valor disponível",
            ])
            if has_client_data:
                logger.info("  [VERIFY] Dados de cliente detectados → cliente carregou!")
                return True
            
            logger.info("  [VERIFY] Nenhum indicador claro de cliente carregado")
            return False
            
        except Exception as e:
            logger.warning(f"  [VERIFY] Erro ao verificar cliente: {e}")
            return False

    # =========================================================================
    # FASE 4: PROCESSAR CLIENTE
    # =========================================================================

    async def process_current_client(self) -> ClientResult:
        """Processa o cliente atual na tela com INTELIGENCIA ARTIFICIAL.
        
        FLUXO INTELIGENTE:
        1. Vision AI analisa a tela inteira
        2. Se tem popup → fecha popup
        3. Extrai CPF/Nome da analise Vision (ou DOM)
        4. Scroll ate botao Simular + click
        5. Espera resultado com timeout inteligente
        6. Vision AI extrai produtos do resultado
        7. Scroll ate Desistir + click + confirma
        8. Verifica se proximo cliente carregou (CPF diferente)
        """
        start_time = datetime.now()
        logger.info("-" * 60)
        logger.info("FASE 4: PROCESSAR CLIENTE (com Vision AI)")
        logger.info("-" * 60)

        result = ClientResult(success=False)

        try:
            # CHECK: Browser ainda vivo?
            if not await self._is_browser_alive():
                result.status = "error"
                result.error_message = "Browser fechado"
                return result

            # ============================================
            # 4.1 VISION AI: Analisar tela atual
            # ============================================
            logger.info("4.1 [VISION AI] Analisando tela do cliente...")
            analysis = await self._vision_analyze_and_act(
                "Estou na tela de prospeccao de um cliente. "
                "Preciso: 1) Fechar popups se houver, 2) Identificar CPF e nome do cliente, "
                "3) Verificar se botao Simular esta visivel e habilitado."
            )
            
            # (v6.5e) POPUP BENEFICIOS: verificar ANTES de qualquer outra acao
            # Este popup aparece quando cliente tem multiplos beneficios INSS
            # e BLOQUEIA toda a tela ate selecionar um
            benef_inicio = await self._handle_beneficios_popup()
            if benef_inicio:
                logger.info("  [BENEFICIOS] Popup tratado no inicio do processamento!")
                await asyncio.sleep(1.5)  # v6.8 TURBO: 1.5s vs 3s
                # Re-analisar tela apos fechar popup de beneficios
                analysis = await self._vision_analyze_and_act(
                    "Popup de beneficios fechado. Analisar tela do cliente novamente."
                )
            
            # (v6.6) CHECK: Popup "Protocolo em atendimento" — clicar Continuar + Desistir
            protocolo_handled = await self._handle_protocolo_em_atendimento()
            if protocolo_handled:
                logger.info("  [PROTOCOLO] Protocolo em atendimento tratado — re-analisando tela...")
                await asyncio.sleep(1)  # v6.8 TURBO
                # Verificar se voltamos para a tela de baldes ou outro estado
                # Se sim, sinalizar para re-processamento do proximo cliente
                page_text_check = await self._get_page_text()
                page_lower_check = page_text_check.lower()
                
                if any(x in page_lower_check for x in [
                    "escolha uma base", "base de clientes",
                    "crédito na conta", "credito na conta",
                ]):
                    logger.info("  [PROTOCOLO] Voltou para tela de baldes — sinalizando re-selecao")
                    result.status = "protocol_cleared"
                    result.error_message = "Protocolo em atendimento limpo — pronto para proximo cliente"
                    result.duration_seconds = (datetime.now() - start_time).total_seconds()
                    return result
                
                # Se nao voltou para baldes, re-analisar a tela atual
                analysis = await self._vision_analyze_and_act(
                    "Protocolo em atendimento tratado. Analisar tela atual."
                )

            # 4.1.1 Se Vision detectou popup, fechar
            if analysis.get("has_popup"):
                popup_btn = analysis.get("popup_action", "OK")
                logger.info(f"  [VISION AI] Popup detectado: '{analysis.get('popup_text', '?')}' → clicar '{popup_btn}'")
                await self._close_all_popups()
                await asyncio.sleep(0.5)  # v6.8 TURBO
                # Checar se era popup de beneficios
                await self._handle_beneficios_popup()
                await asyncio.sleep(0.5)  # v6.8 TURBO
                # Re-analisar apos fechar popup
                analysis = await self._vision_analyze_and_act("Popup fechado. Analisar tela novamente.")

            # ============================================
            # 4.2 EXTRAIR NOME E CPF (DOM + Vision)
            # ============================================
            logger.info("4.2 Extraindo nome e CPF...")
            # Primeiro tentar DOM (rapido e preciso)
            client_info = await self._extract_client_info_dom()
            
            # Se DOM nao encontrou, usar dados da Vision
            if not client_info.get("cpf") and analysis.get("client_info"):
                vi = analysis["client_info"]
                client_info["cpf"] = vi.get("cpf", "")
                client_info["nome"] = vi.get("nome", "")
                logger.info("  Dados extraidos via Vision AI")
            
            result.cpf = client_info.get("cpf", "")
            result.nome = client_info.get("nome", "")
            logger.info(f"  Cliente: {result.nome} | CPF: {result.cpf}")

            # ============================================
            # 4.3 FECHAR POPUPS (seletores)
            # ============================================
            logger.info("4.3 Verificando popups...")
            popups_closed = await self._close_all_popups()
            if popups_closed > 0:
                logger.info(f"  {popups_closed} popup(s) fechado(s)")
                await asyncio.sleep(0.5)  # v6.8 TURBO

            # ============================================
            # 4.3.5 (v7.0) FECHAR TODOS OS POPUPS BMG — MULTI-POPUP LOOP
            # ============================================
            # v7.0: Sergio reportou 2+ popups SIMULTANEOS (vulneravel + script atendimento)
            # REGRA: TODO popup que nao e da ficha do cliente → FECHAR
            # LOOP ate nao sobrar NENHUM popup aberto (max 8 iteracoes de seguranca)
            logger.info("4.3.5 [v7.0] Fechamento MULTI-POPUP (loop ate zerar)...")
            total_popups_closed = 0
            for popup_sweep in range(8):  # max 8 sweeps (seguranca anti-loop infinito)
                sweep_closed = 0
                
                # --- FASE 1: JS direto para popups BMG conhecidos ---
                js_closed = await self._close_bmg_known_popups()
                if js_closed > 0:
                    sweep_closed += js_closed
                    logger.info(f"  [SWEEP {popup_sweep + 1}] {js_closed} popup(s) fechado(s) via JS")
                    await asyncio.sleep(0.5)
                
                # --- FASE 2: Playwright — clicar TODOS os botoes "Fechar" visiveis ---
                # v7.0: query_selector_all (nao query_selector!) para pegar TODOS
                try:
                    fechar_selectors = [
                        "button:has-text('Fechar')",
                        ".modal.show button:has-text('Fechar')",
                        ".modal button:has-text('Fechar')",
                        "[role='dialog'] button:has-text('Fechar')",
                        "button.btn:has-text('Fechar')",
                        "button.btn-default:has-text('Fechar')",
                        "button:has-text('OK')",
                        ".modal button:has-text('OK')",
                    ]
                    for sel in fechar_selectors:
                        try:
                            buttons = await self.page.query_selector_all(sel)
                            for btn in buttons:
                                try:
                                    if await btn.is_visible():
                                        await btn.click()
                                        sweep_closed += 1
                                        logger.info(f"  [SWEEP {popup_sweep + 1}] Botao clicado via Playwright: {sel}")
                                        await asyncio.sleep(0.4)
                                except Exception:
                                    continue
                        except Exception:
                            continue
                except Exception:
                    pass
                
                # --- FASE 3: JS nuclear — fechar QUALQUER modal/dialog visivel ---
                if sweep_closed == 0:
                    try:
                        nuke_closed = await self.page.evaluate("""
                            () => {
                                let closed = 0;
                                // Clicar TODOS os botoes visiveis com texto Fechar/OK/Confirmar
                                const allButtons = document.querySelectorAll('button, a.btn, input[type="button"]');
                                for (const btn of allButtons) {
                                    const text = (btn.textContent || btn.value || '').trim().toLowerCase();
                                    if (['fechar', 'ok', 'confirmar'].includes(text) ||
                                        text === 'fechar' || text === '×' || text === 'x') {
                                        const rect = btn.getBoundingClientRect();
                                        if (rect.width > 0 && rect.height > 0 && rect.top > 0) {
                                            // Verificar se esta dentro de modal/dialog
                                            let inModal = false;
                                            let parent = btn.parentElement;
                                            for (let i = 0; i < 10 && parent; i++) {
                                                const cls = (parent.className || '').toLowerCase();
                                                const role = (parent.getAttribute('role') || '').toLowerCase();
                                                if (cls.includes('modal') || role === 'dialog' ||
                                                    cls.includes('swal') || cls.includes('bootbox')) {
                                                    inModal = true;
                                                    break;
                                                }
                                                parent = parent.parentElement;
                                            }
                                            if (inModal) {
                                                btn.click();
                                                closed++;
                                            }
                                        }
                                    }
                                }
                                // Tambem tentar fechar via Bootstrap/Angular dismiss
                                const dismissBtns = document.querySelectorAll(
                                    '[data-dismiss="modal"], [data-bs-dismiss="modal"], ' +
                                    '.modal .close, .modal button.close'
                                );
                                for (const btn of dismissBtns) {
                                    const rect = btn.getBoundingClientRect();
                                    if (rect.width > 0 && rect.height > 0) {
                                        btn.click();
                                        closed++;
                                    }
                                }
                                return closed;
                            }
                        """)
                        if nuke_closed and nuke_closed > 0:
                            sweep_closed += nuke_closed
                            logger.info(f"  [SWEEP {popup_sweep + 1}] {nuke_closed} popup(s) fechado(s) via JS nuclear")
                            await asyncio.sleep(0.5)
                    except Exception:
                        pass
                
                total_popups_closed += sweep_closed
                
                # Se nenhum popup fechado neste sweep → tudo limpo, sair
                if sweep_closed == 0:
                    break
                
                # Esperar animacao de fechamento antes do proximo sweep
                await asyncio.sleep(0.5)
            
            if total_popups_closed > 0:
                logger.info(f"  TOTAL: {total_popups_closed} popup(s) fechado(s) em {popup_sweep + 1} sweep(s)")
            else:
                logger.info("  Nenhum popup detectado")
            
            # ============================================
            # 4.3.8 (v7.0) VERIFICACAO PROATIVA: BANCO DESTINO
            # REGRA DO SERGIO (v7.0):
            #   - VAZIO → preencher com 318
            #   - JA PREENCHIDO (qualquer codigo) → NAO MEXER, seguir
            # v7.0: LOOP ate 3x para garantir preenchimento quando vazio
            # ============================================
            logger.info("4.3.8 [v7.0] VERIFICACAO PROATIVA: Banco Destino (Regra Sergio)...")
            banco_ok = False
            for banco_try in range(3):
                banco_ok = await self._always_ensure_banco_destino_318()
                if banco_ok:
                    # v7.0: Verificar se campo tem ALGUM valor (nao necessariamente 318)
                    # Regra Sergio: qualquer valor preenchido = OK, so precisa de 318 se vazio
                    val_check = await self.page.evaluate("""
                    () => {
                        // Tentar getElementById primeiro (mais confiavel)
                        const inp = document.getElementById('bancoDestino');
                        if (inp && inp.value && inp.value.trim()) {
                            return inp.value.trim();
                        }
                        // Fallback: buscar por label
                        const inputs = document.querySelectorAll('input');
                        for (const i of inputs) {
                            let p = i.parentElement;
                            for (let k = 0; k < 5 && p; k++) {
                                if (/banco.?destino/i.test(p.textContent || '')) {
                                    return i.value ? i.value.trim() : '';
                                }
                                p = p.parentElement;
                            }
                        }
                        return '';
                    }
                    """)
                    if val_check:
                        if val_check == '318':
                            logger.info(f"  Banco Destino = 318 (preenchido pelo robot, tentativa {banco_try + 1})")
                        else:
                            logger.info(f"  Banco Destino = {val_check} (ja veio preenchido — NAO MEXER, Regra Sergio)")
                        break
                    else:
                        logger.warning(f"  Banco Destino VAZIO apos ensure — tentativa {banco_try + 1}/3...")
                        banco_ok = False
                else:
                    logger.warning(f"  _always_ensure falhou — tentativa {banco_try + 1}/3...")
                await asyncio.sleep(0.5)
            
            if not banco_ok:
                logger.warning("  FALHA ao garantir Banco Destino apos 3 tentativas — tentando continuar...")
            
            # ============================================
            # 4.3.9 (v6.8) CAMPOS VERMELHOS — resolver autofix
            # v6.8 FIX: NUNCA desistir por campo vermelho se
            # Banco Destino ja foi corrigido! Tenta resolver,
            # se nao conseguir → CONTINUA para Simular mesmo assim
            # (portal pode aceitar com campo vermelho)
            # ============================================
            logger.info("4.3.9 [v6.8] Verificando campos em vermelho...")
            red_field_action = await self._handle_red_fields()
            
            if red_field_action == "banco_destino_filled":
                logger.info("  Banco Destino preenchido com 318 via red_fields — continuando!")
                await asyncio.sleep(0.5)
                if self.learning:
                    self.learning.learn_strategy("red_field_banco_destino", True, "preenchido_318")
            elif red_field_action == "skip_client":
                # v6.8 MUDANCA CRITICA: NAO desistir imediatamente!
                # Verificar se Banco Destino ja esta 318 — se sim, TENTAR Simular
                # O portal pode aceitar mesmo com outros campos vermelhos
                banco_318_exists = await self.page.evaluate("""
                () => {
                    const inputs = document.querySelectorAll('input');
                    for (const inp of inputs) {
                        if (inp.value === '318') return true;
                    }
                    return false;
                }
                """)
                if banco_318_exists:
                    logger.warning("  Campos vermelhos detectados MAS Banco Destino = 318 — TENTANDO SIMULAR mesmo assim!")
                    if self.learning:
                        self.learning.learn_strategy("red_field_skip_override", True, "banco_318_ok_tentando_simular")
                else:
                    # Banco Destino NAO eh 318 e tem outros vermelhos → desistir
                    logger.warning("  CAMPOS VERMELHOS + Banco Destino errado — DESISTINDO!")
                    result.status = "skipped"
                    result.error_message = "Campo obrigatorio em vermelho (nao resolvivel)"
                    await self._smart_desistir()
                    self.clients_error += 1
                    result.duration_seconds = (datetime.now() - start_time).total_seconds()
                    if self.learning:
                        self.learning.learn_strategy("red_field_skip", True, "campo_vermelho_sem_318")
                    return result

            # ============================================
            # 4.3.99 (v7.3) VARREDURA FINAL DE POPUPS — antes de Simular
            # ============================================
            # v7.3: Popups podem aparecer DEPOIS do preenchimento do Banco Destino
            # (ex: script atendimento, vulneravel, etc). Varrer AGRESSIVAMENTE.
            try:
                # v7.3: Varrer ate 3 vezes para garantir que TODOS os popups foram fechados
                total_sweep = 0
                for sweep_round in range(3):
                    sweep = await self._close_bmg_known_popups()
                    if sweep > 0:
                        total_sweep += sweep
                        logger.info(f"  [v7.3] Sweep round {sweep_round+1}: {sweep} popup(s) fechado(s)")
                        await asyncio.sleep(0.4)
                    else:
                        break  # Nenhum popup restante
                
                if total_sweep > 0:
                    logger.info(f"  [v7.3] Total: {total_sweep} popup(s) tardio(s) fechado(s) antes de Simular")
            except Exception:
                pass

            # ============================================
            # 4.3.999 (v7.3) GARANTIR UF DO BENEFICIO
            # ============================================
            # v7.3 FIX CRITICO: O botao Simular fica DESABILITADO (disabled)
            # quando frm.$invalid == true. Isso acontece quando UF do Beneficio
            # esta "-- Selecione --" (vazio). Precisamos preencher ANTES de clicar.
            logger.info("4.3.999 [v7.3] Verificando UF do Beneficio...")
            try:
                uf_status = await self.page.evaluate("""
                    () => {
                        // Buscar TODOS os SELECTs na pagina
                        const allSelects = document.querySelectorAll('select');
                        for (const sel of allSelects) {
                            // Verificar se eh UF do Beneficio (por label, id, name, ng-model)
                            const id = (sel.id || '').toLowerCase();
                            const name = (sel.name || '').toLowerCase();
                            const ngModel = (sel.getAttribute('ng-model') || '').toLowerCase();
                            const formControl = (sel.getAttribute('formcontrolname') || '').toLowerCase();
                            
                            const isUf = id.includes('uf') || name.includes('uf') || 
                                         ngModel.includes('uf') || formControl.includes('uf');
                            
                            // Tambem verificar via label pai
                            let labelText = '';
                            const container = sel.closest('.form-group, [class*="col-"]');
                            if (container) {
                                const labels = container.querySelectorAll('label, span.control-label');
                                for (const lbl of labels) {
                                    labelText += (lbl.textContent || '').toLowerCase();
                                }
                            }
                            const labelIsUf = labelText.includes('uf') && labelText.includes('benef');
                            
                            if (isUf || labelIsUf) {
                                const val = sel.value || '';
                                const txt = sel.options[sel.selectedIndex] 
                                    ? sel.options[sel.selectedIndex].text : '';
                                return {
                                    found: true,
                                    value: val,
                                    text: txt,
                                    isEmpty: val === '' || val === '0' || 
                                             txt.includes('Selecione') || txt.includes('selecione'),
                                    id: sel.id,
                                    ngInvalid: sel.classList.contains('ng-invalid'),
                                };
                            }
                        }
                        return { found: false };
                    }
                """)
                
                if uf_status and uf_status.get("found"):
                    if uf_status.get("isEmpty") or uf_status.get("ngInvalid"):
                        logger.warning(f"  UF do Beneficio VAZIO/INVALIDO: '{uf_status.get('text')}' — preenchendo SAO PAULO...")
                        uf_filled = await self._fill_uf_beneficio_sao_paulo()
                        if uf_filled:
                            logger.info("  >>> UF do Beneficio = SAO PAULO — PREENCHIDO!")
                            await asyncio.sleep(0.5)
                        else:
                            logger.warning("  UF do Beneficio nao preenchido — tentando Simular mesmo assim...")
                    else:
                        logger.info(f"  UF do Beneficio = '{uf_status.get('text')}' — OK (ja preenchido)")
                else:
                    logger.debug("  SELECT UF do Beneficio nao encontrado no DOM")
            except Exception as uf_err:
                logger.debug(f"  Erro verificando UF Beneficio: {uf_err}")

            # ============================================
            # 4.4 (v7.3) CLICAR SIMULAR — ID EXATO + FORCE ENABLE
            # ============================================
            # v7.3 REESCRITO: Usa #bt-sim-identificacao-simular (ID real do portal)
            # Se desabilitado (frm.$invalid), tenta habilitar via JS e forcar click
            logger.info("4.4 [v7.3] Clicando SIMULAR (ID exato + force enable)...")
            await asyncio.sleep(0.3)
            
            # ESTRATEGIA 1: Tentar clicar #bt-sim-identificacao-simular diretamente
            simular_clicked = False
            try:
                simular_btn = await self.page.query_selector("#bt-sim-identificacao-simular")
                if simular_btn:
                    is_visible = await simular_btn.is_visible()
                    is_disabled = await simular_btn.get_attribute("disabled")
                    
                    if is_visible and is_disabled is None:
                        # Botao visivel e HABILITADO — clicar direto!
                        await simular_btn.scroll_into_view_if_needed()
                        await asyncio.sleep(0.2)
                        if self.anti:
                            box = await simular_btn.bounding_box()
                            if box:
                                await self.anti.human_click(
                                    self.page,
                                    int(box["x"] + box["width"] / 2),
                                    int(box["y"] + box["height"] / 2)
                                )
                                simular_clicked = True
                                logger.info("  >>> SIMULAR CLICADO via #bt-sim-identificacao-simular (anti-detect)!")
                        if not simular_clicked:
                            await simular_btn.click()
                            simular_clicked = True
                            logger.info("  >>> SIMULAR CLICADO via #bt-sim-identificacao-simular!")
                    
                    elif is_visible and is_disabled is not None:
                        # Botao visivel mas DESABILITADO — frm.$invalid
                        logger.warning("  Simular DESABILITADO (frm.$invalid) — tentando FORCE ENABLE...")
                        
                        # v7.3: Forcar habilitacao via JS e disparar AngularJS
                        force_result = await self.page.evaluate("""
                            () => {
                                const btn = document.getElementById('bt-sim-identificacao-simular');
                                if (!btn) return { success: false, reason: 'btn_not_found' };
                                
                                // Remover disabled
                                btn.removeAttribute('disabled');
                                btn.disabled = false;
                                
                                // Tentar validar form via AngularJS
                                try {
                                    const scope = angular.element(btn).scope();
                                    if (scope && scope.frm) {
                                        scope.frm.$setValidity('required', true);
                                        scope.frm.$setSubmitted();
                                        scope.$apply();
                                    }
                                } catch(e) { /* AngularJS pode nao estar acessivel */ }
                                
                                // Click direto
                                btn.click();
                                
                                // Tambem tentar ng-click
                                try {
                                    const scope2 = angular.element(btn).scope();
                                    if (scope2 && scope2.simular) {
                                        scope2.simular();
                                        scope2.$apply();
                                    }
                                } catch(e) { /* fallback */ }
                                
                                return { success: true, reason: 'force_enabled_and_clicked' };
                            }
                        """)
                        
                        if force_result and force_result.get("success"):
                            simular_clicked = True
                            logger.info("  >>> SIMULAR FORCE-CLICADO via JS (disabled removido + ng-click)!")
                        else:
                            logger.warning(f"  Force enable falhou: {force_result}")
                    
                    elif not is_visible:
                        # Botao existe mas nao visivel — scroll
                        logger.info("  #bt-sim-identificacao-simular existe mas nao visivel — scrolling...")
                        await simular_btn.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)
                        # Re-verificar apos scroll
                        is_visible_now = await simular_btn.is_visible()
                        is_disabled_now = await simular_btn.get_attribute("disabled")
                        if is_visible_now:
                            if is_disabled_now is not None:
                                # Forcar mesmo com disabled
                                await self.page.evaluate("""
                                    () => {
                                        const btn = document.getElementById('bt-sim-identificacao-simular');
                                        if (btn) { btn.removeAttribute('disabled'); btn.click(); }
                                        try { angular.element(btn).scope().simular(); } catch(e) {}
                                    }
                                """)
                                simular_clicked = True
                                logger.info("  >>> SIMULAR FORCE-CLICADO apos scroll!")
                            else:
                                await simular_btn.click()
                                simular_clicked = True
                                logger.info("  >>> SIMULAR CLICADO apos scroll!")
            except Exception as sim_err:
                logger.debug(f"  Erro estrategia 1 (ID direto): {sim_err}")
            
            # ESTRATEGIA 2: Fallback — _scroll_and_find_button original
            if not simular_clicked:
                logger.info("  Fallback: tentando _scroll_and_find_button('Simular')...")
                simular_clicked = await self._scroll_and_find_button("Simular")
            
            # ESTRATEGIA 3: JS puro — buscar por ng-click="simular()"
            if not simular_clicked:
                logger.info("  Fallback 2: buscando ng-click='simular()'...")
                try:
                    force_click = await self.page.evaluate("""
                        () => {
                            // Buscar por ng-click
                            const btn = document.querySelector('[ng-click="simular()"]');
                            if (btn) {
                                btn.removeAttribute('disabled');
                                btn.click();
                                try { angular.element(btn).scope().simular(); } catch(e) {}
                                return true;
                            }
                            return false;
                        }
                    """)
                    if force_click:
                        simular_clicked = True
                        logger.info("  >>> SIMULAR CLICADO via ng-click='simular()'!")
                except Exception:
                    pass
            
            # v6.6: Learning — registrar resultado do Simular
            if self.learning:
                self.learning.learn_strategy("click_simular", simular_clicked, "process_client")

            if not simular_clicked:
                logger.error("  FALHA ao clicar SIMULAR (todas as estrategias falharam)")
                await self._take_screenshot("simular_failed")
                
                # (v5.7) DETECTAR se o problema eh "sem cliente carregado"
                client_on_screen = await self._verify_client_loaded()
                
                if not client_on_screen:
                    logger.warning("  SIMULAR desabilitado e SEM CLIENTE na tela!")
                    logger.warning("  Provavel falha na selecao do sub-balde — sinalizando para re-selecao")
                    result.status = "no_client_loaded"
                    result.error_message = "Nenhum cliente carregado - sub-balde pode ter falhado"
                    self.clients_error += 1
                    self.consecutive_errors += 1
                    result.duration_seconds = (datetime.now() - start_time).total_seconds()
                    return result
                
                # Se tem cliente mas Simular falhou, tentar Desistir normalmente
                result.status = "error"
                result.error_message = "Nao conseguiu clicar SIMULAR"
                await self._smart_desistir()
                self.clients_error += 1
                self.consecutive_errors += 1
                result.duration_seconds = (datetime.now() - start_time).total_seconds()
                return result
            
            logger.info("  >>> SIMULAR CLICADO!")

            # ============================================
            # 4.5 ESPERAR RESULTADO DA SIMULACAO
            # ============================================
            logger.info("4.5 Aguardando resultado da simulacao...")
            await asyncio.sleep(3)  # v6.8 TURBO: 3s vs 5s
            
            # (v6.5d) POPUP BENEFICIOS — aparece quando cliente tem multiplos beneficios INSS
            # Deve clicar "Selecionar" no beneficio com maior Renda Bruta
            beneficios_handled = await self._handle_beneficios_popup()
            if beneficios_handled:
                logger.info("  Popup Beneficios tratado — aguardando simulacao continuar...")
                await asyncio.sleep(3)  # v6.8 TURBO
            
            # Fechar popups que podem aparecer apos simular
            # (ex: "Atencao: prova de vida", "Cliente vulneravel")
            await self._close_bmg_known_popups()  # v6.4: JS direto primeiro
            post_sim_popups = await self._close_all_popups()
            if post_sim_popups > 0:
                logger.info(f"  {post_sim_popups} popup(s) fechado(s) pos-simulacao")
                await asyncio.sleep(1)  # v6.8 TURBO

            # Verificar se simulacao completou (com timeout)
            sim_complete = False
            for wait in range(6):  # 6 x 2s = 12s max (v6.8 TURBO)
                page_text = await self._get_page_text()
                if any(t in page_text for t in [
                    "Simulação completa", "Simulacao completa",
                    "Produtos Disponíveis", "Produtos Disponiveis",
                    "Produtos Indisponíveis", "Produtos Indisponiveis",
                    "Nenhum produto", "Simulação realizada",
                ]):
                    sim_complete = True
                    logger.info(f"  Simulacao completa! (apos {(wait+1)*3}s)")
                    break
                # (v6.5d) Verificar popup Beneficios durante espera
                await self._handle_beneficios_popup()
                # Fechar outros popups que aparecem durante simulacao
                await self._close_all_popups()
                await asyncio.sleep(2)  # v6.8 TURBO: 2s vs 3s
            
            if not sim_complete:
                logger.warning("  Simulacao nao completou em 12s - tentando extrair mesmo assim")

            # ============================================
            # 4.6 EXTRAIR PRODUTOS (v7.0: DOM-first + Vision fallback)
            # ============================================
            logger.info("4.6 [DOM-FIRST] Extraindo produtos da simulacao...")
            produtos = await self._extract_products()
            result.produtos = produtos
            
            if produtos:
                logger.info(f"  {len(produtos)} produto(s) encontrado(s):")
                for p in produtos:
                    logger.info(f"    ✓ {p.full_name}: {p.valor_formatado}")
                
                result.success = True
                result.status = "simulated"
                self.clients_success += 1
            else:
                logger.info("  Nenhum produto disponivel")
                result.status = "no_products"
                result.error_message = "Simulacao sem produtos disponiveis"

            # ============================================
            # 4.7 DESISTIR (scroll inteligente + confirmar)
            # ============================================
            logger.info("4.7 Clicando DESISTIR...")
            desistiu = await self._smart_desistir()
            if not desistiu:
                logger.warning("  Desistir falhou — tentando recovery")
                await self._take_screenshot("desistir_failed")

            self.clients_processed += 1
            self.consecutive_errors = 0
            result.duration_seconds = (datetime.now() - start_time).total_seconds()
            
            logger.info(
                f"  Cliente processado em {result.duration_seconds:.1f}s | "
                f"Status: {result.status} | Produtos: {len(result.produtos)}"
            )
            return result

        except Exception as e:
            logger.error(f"Erro ao processar cliente: {e}")
            result.status = "error"
            result.error_message = str(e)
            result.screenshots.append(await self._take_screenshot("client_error"))
            
            # v6.1: Salvar tela desconhecida quando der erro inesperado
            await self._save_unknown_screen(
                context=f"Erro inesperado ao processar cliente (CPF: {result.cpf})",
                details=f"Exception: {str(e)[:200]}"
            )
            
            self.clients_error += 1
            self.consecutive_errors += 1
            
            if self.consecutive_errors >= self.max_consecutive_errors:
                # v6.2: NAO propagar excecao (matava o browser!)
                # Em vez de raise, salvar tela desconhecida e retornar
                logger.critical(f"MUITOS ERROS CONSECUTIVOS ({self.consecutive_errors}) - encerrando loop!")
                await self._save_unknown_screen(
                    context=f"Muitos erros consecutivos ({self.consecutive_errors})",
                    details=f"Ultimo erro: {str(e)[:200]}. Loop sera encerrado mas browser permanece aberto."
                )
                result.duration_seconds = (datetime.now() - start_time).total_seconds()
                return result
            
            # v6.6: ANTI-TRAVAMENTO — NUNCA ficar parado, sempre buscar saida
            try:
                logger.info("  [v6.6] Tentando DESISTIR apos erro...")
                desistiu = await self._smart_desistir()
                if not desistiu:
                    logger.warning("  [v6.6] DESISTIR falhou — ativando ESCAPE DE EMERGENCIA!")
                    await self._emergency_escape(context=f"erro_processamento: {str(e)[:100]}")
            except Exception as escape_err:
                logger.error(f"  [v6.6] ESCAPE tambem falhou: {escape_err}")
                try:
                    await self._recovery_reload()
                except Exception:
                    pass
            
            result.duration_seconds = (datetime.now() - start_time).total_seconds()
            return result

    async def _extract_client_info_dom(self) -> Dict[str, str]:
        """Extrai nome e CPF do cliente via DOM (rapido, sem API call)."""
        info = {"nome": "", "cpf": ""}
        try:
            # Buscar campos de CPF
            for sel in ["input[id*='cpf']", "input[name*='cpf']"]:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        val = await element.input_value()
                        if val and len(val) >= 11:
                            info["cpf"] = val.strip()
                            break
                except Exception:
                    continue
            # Buscar campos de nome
            for sel in ["input[id*='nome']", "input[name*='nome']"]:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        val = await element.input_value()
                        if val and len(val) > 2:
                            info["nome"] = val.strip()
                            break
                except Exception:
                    continue
        except Exception as e:
            logger.warning(f"  DOM extract falhou: {e}")
        return info

    async def _smart_desistir(self) -> bool:
        """(v7.3) Desiste do cliente atual com inteligencia.
        
        1. Tentar #bt-sim-identificacao-desistir (ID exato)
        2. Fallback: Scroll ate botao Desistir + click
        3. Detecta dialog de confirmacao
        4. Clica Confirmar
        5. Espera proximo cliente carregar
        """
        try:
            if not await self._is_browser_alive():
                return False
            
            await asyncio.sleep(0.15)  # v6.8 TURBO
            
            # v7.3: PRIORIDADE — ID exato do portal BMG
            clicked = False
            try:
                desistir_btn = await self.page.query_selector("#bt-sim-identificacao-desistir")
                if desistir_btn and await desistir_btn.is_visible():
                    await desistir_btn.scroll_into_view_if_needed()
                    await asyncio.sleep(0.2)
                    await desistir_btn.click()
                    clicked = True
                    logger.info("  >>> DESISTIR via #bt-sim-identificacao-desistir!")
            except Exception:
                pass
            
            # Fallback: Scroll ate encontrar Desistir
            if not clicked:
                clicked = await self._scroll_and_find_button("Desistir")
            
            if not clicked:
                logger.error("  Nao encontrou botao DESISTIR")
                return False

            logger.info("  >>> DESISTIR CLICADO!")

            # Esperar dialog de confirmacao
            await asyncio.sleep(1)  # v6.8 TURBO
            
            # Fechar dialog "Finalizar Atendimento"
            page_text = await self._get_page_text()
            if any(t in page_text for t in [
                "Finalizar Atendimento", "deseja desistir", "Confirmar",
                "finalizar", "encerrar",
            ]):
                logger.info("  Dialog de confirmacao detectado")
                await asyncio.sleep(0.2)  # v6.8 TURBO
                
                # Clicar Confirmar
                confirmed = await self._scroll_and_find_button("Confirmar")
                if confirmed:
                    logger.info("  >>> DESISTENCIA CONFIRMADA!")
                    await asyncio.sleep(1)  # v6.8 TURBO
                    # Fechar popups pos-desistencia
                    await self._close_all_popups()
                    return True
                else:
                    logger.warning("  Confirmar nao encontrado — tentando Fechar")
                    await self._scroll_and_find_button("Fechar")
                    return False
            
            await asyncio.sleep(1)
            return True

        except Exception as e:
            if "closed" in str(e).lower():
                self.browser_alive = False
            logger.error(f"  Erro ao desistir: {e}")
            return False

    # =========================================================================
    # POPUPS - Deteccao e fechamento inteligente
    # =========================================================================

    async def _close_bmg_known_popups(self) -> int:
        """(v7.3) Fecha popups BMG conhecidos com JS DIRETO — rapido e confiavel.
        
        BYPASS do sistema generico _close_all_popups para popups que ja conhecemos.
        Usa JavaScript puro para encontrar modais visiveis e clicar no botao correto.
        
        v7.3 MUDANCAS CRITICAS:
        - PRIORIDADE MAXIMA: Clicar #btn-fechar-modal-warn DIRETO (ID exato do portal BMG)
        - Tambem tenta TODOS os botoes conhecidos por ID ANTES do matching por texto
        - Fallback por texto mantido para compatibilidade
        
        POPUPS CONHECIDOS BMG:
        1. 'Atenção: Este é um cliente vulnerável' → #btn-fechar-modal-warn → Fechar
        2. 'Atenção: Cliente não realizou a prova de vida' → OK
        3. 'Script de Atendimento' → Fechar
        4. 'Finalizar Atendimento' → Confirmar
        5. 'Acesso simultâneo detectado' → OK / Fechar / Confirmar
        6. 'Benefício bloqueado' → OK / Fechar
        7. 'Operação não permitida' → OK
        
        Returns:
            Numero de popups fechados
        """
        try:
            result = await self.page.evaluate("""
                () => {
                    let closed = 0;
                    const details = [];
                    
                    // ============================================================
                    // v7.3 FASE 0: CLIQUE DIRETO EM BOTOES CONHECIDOS POR ID
                    // PRIORIDADE MAXIMA — nao depende de matching de texto!
                    // Resolve o bug do popup "cliente vulneravel" que nao fechava
                    // ============================================================
                    const directIdButtons = [
                        'btn-fechar-modal-warn',     // Popup warnings (vulneravel, etc.)
                        'btn-fechar-modal-info',     // Popup informativos
                        'btn-fechar-modal-error',    // Popup de erro
                        'btn-fechar-modal-success',  // Popup de sucesso
                        'btn-fechar-modal',          // Popup generico
                    ];
                    
                    for (const btnId of directIdButtons) {
                        const btn = document.getElementById(btnId);
                        if (btn) {
                            const rect = btn.getBoundingClientRect();
                            // Verificar se visivel (width/height > 0)
                            if (rect.width > 0 && rect.height > 0) {
                                btn.click();
                                closed++;
                                details.push('ID-DIRETO: #' + btnId + ' CLICADO!');
                            }
                        }
                    }
                    
                    // Se ja fechou algo por ID direto, retornar imediatamente
                    if (closed > 0) {
                        return { closed, details };
                    }
                    
                    // ============================================================
                    // v7.3 FASE 0.5: Buscar QUALQUER botao com data-dismiss="modal"
                    // que esteja visivel — fecha qualquer modal Bootstrap
                    // ============================================================
                    const dismissBtns = document.querySelectorAll(
                        'button[data-dismiss="modal"], button[data-bs-dismiss="modal"]'
                    );
                    for (const btn of dismissBtns) {
                        const rect = btn.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            // Verificar se o modal pai esta visivel
                            const modal = btn.closest('.modal');
                            if (modal) {
                                const mStyle = window.getComputedStyle(modal);
                                const mRect = modal.getBoundingClientRect();
                                if (mRect.width > 0 && mRect.height > 0 && 
                                    mStyle.display !== 'none' && mStyle.visibility !== 'hidden') {
                                    btn.click();
                                    closed++;
                                    details.push('DISMISS-MODAL: clicou botao data-dismiss em modal visivel');
                                }
                            }
                        }
                    }
                    
                    if (closed > 0) {
                        return { closed, details };
                    }
                    
                    // ============================================================
                    // FASE 1: Matching por texto (sistema original melhorado)
                    // ============================================================
                    
                    // Mapear popups conhecidos → qual botao clicar
                    const knownPopups = [
                        { text: 'protocolo em atendimento', btn: ['Continuar', 'OK', 'Fechar'] },
                        { text: 'já possui o protocolo', btn: ['Continuar', 'OK', 'Fechar'] },
                        { text: 'ja possui o protocolo', btn: ['Continuar', 'OK', 'Fechar'] },
                        { text: 'do tipo venda em atendimento', btn: ['Continuar', 'OK', 'Fechar'] },
                        { text: 'cliente vulnerável', btn: 'Fechar' },
                        { text: 'cliente vulneravel', btn: 'Fechar' },
                        { text: 'atendimento diferenciado', btn: 'Fechar' },
                        { text: 'prova de vida', btn: 'OK' },
                        { text: 'script de atendimento', btn: 'Fechar' },
                        { text: 'finalizar atendimento', btn: 'Confirmar' },
                        { text: 'acesso simultâneo', btn: ['OK', 'Fechar', 'Confirmar'] },
                        { text: 'acesso simultaneo', btn: ['OK', 'Fechar', 'Confirmar'] },
                        { text: 'tentativa de acesso', btn: ['OK', 'Fechar', 'Confirmar'] },
                        { text: 'benefício bloqueado', btn: ['OK', 'Fechar'] },
                        { text: 'beneficio bloqueado', btn: ['OK', 'Fechar'] },
                        { text: 'operação não permitida', btn: ['OK', 'Fechar'] },
                        { text: 'operacao nao permitida', btn: ['OK', 'Fechar'] },
                        { text: 'nenhum cliente encontrado', btn: ['OK', 'Fechar', 'Confirmar'] },
                        { text: 'consumo de lead', btn: ['OK', 'Fechar', 'Confirmar'] },
                    ];
                    
                    // Buscar TODOS os modais visiveis
                    // v6.7: Adicionados seletores extras para portal BMG
                    const modalSelectors = [
                        '.modal.show', '.modal.in', '.modal[style*="display: block"]',
                        '.modal[style*="display:block"]', '.modal:not([style*="display: none"])',
                        '[role="dialog"]', '.swal2-container', '.bootbox.modal',
                        '.ui-dialog', '.modal-dialog', '.modal-content',
                        '[class*="modal"][class*="show"]', '[class*="modal"][class*="in"]',
                        '.fade.in', '.fade.show',
                    ];
                    
                    let modals = [];
                    for (const sel of modalSelectors) {
                        for (const m of document.querySelectorAll(sel)) {
                            const rect = m.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                modals.push(m);
                            }
                        }
                    }
                    
                    // Se nenhum modal encontrado por seletor, buscar por overlay/backdrop/div com z-index alto
                    if (modals.length === 0) {
                        // v6.7: Buscar divs com z-index alto que parecem modais
                        const allDivs = document.querySelectorAll('div, section, aside');
                        for (const div of allDivs) {
                            const style = window.getComputedStyle(div);
                            const zIndex = parseInt(style.zIndex) || 0;
                            const pos = style.position;
                            const rect = div.getBoundingClientRect();
                            // Modal tipicamente: position fixed/absolute, z-index alto, visivel
                            if (zIndex >= 1000 && (pos === 'fixed' || pos === 'absolute') &&
                                rect.width > 100 && rect.height > 100) {
                                const txt = (div.innerText || '').toLowerCase();
                                if (knownPopups.some(p => txt.includes(p.text))) {
                                    modals.push(div);
                                }
                            }
                        }
                    }
                    
                    if (modals.length === 0) {
                        // Ultimo fallback: verificar body inteiro
                        const bodyText = document.body.innerText.toLowerCase();
                        const hasPopupText = knownPopups.some(p => bodyText.includes(p.text));
                        if (!hasPopupText) {
                            return { closed: 0, details: ['Nenhum popup detectado'] };
                        }
                        // Se tem texto de popup, usar body como fallback
                        modals = [document.body];
                    }
                    
                    for (const modal of modals) {
                        const modalText = (modal.innerText || '').toLowerCase();
                        
                        for (const popup of knownPopups) {
                            if (!modalText.includes(popup.text)) continue;
                            
                            // Encontrou popup conhecido! Buscar botao correto
                            const btnTexts = Array.isArray(popup.btn) ? popup.btn : [popup.btn];
                            
                            const buttons = modal.querySelectorAll('button, input[type="button"], a.btn');
                            let clicked = false;
                            
                            for (const btnText of btnTexts) {
                                for (const btn of buttons) {
                                    const bt = (btn.textContent || btn.value || '').trim();
                                    if (bt.toLowerCase() === btnText.toLowerCase() ||
                                        bt.toLowerCase().includes(btnText.toLowerCase())) {
                                        // Verificar visibilidade
                                        const rect = btn.getBoundingClientRect();
                                        if (rect.width <= 0 || rect.height <= 0) continue;
                                        
                                        // CLICK JS DIRETO
                                        btn.click();
                                        closed++;
                                        details.push(
                                            'Popup "' + popup.text + '" → clicou "' + bt + '" (' +
                                            btn.tagName.toLowerCase() + ')'
                                        );
                                        clicked = true;
                                        break;
                                    }
                                }
                                if (clicked) break;
                            }
                            
                            // Fallback: se nao achou botao com texto, tentar botao X/close
                            if (!clicked) {
                                const closeSelectors = [
                                    'button.close', '.close', 'button[data-dismiss="modal"]',
                                    'button[data-bs-dismiss="modal"]', '[aria-label="Close"]',
                                    '[aria-label="Fechar"]',
                                ];
                                for (const sel of closeSelectors) {
                                    const closeBtn = modal.querySelector(sel);
                                    if (closeBtn) {
                                        const rect = closeBtn.getBoundingClientRect();
                                        if (rect.width > 0 && rect.height > 0) {
                                            closeBtn.click();
                                            closed++;
                                            details.push(
                                                'Popup "' + popup.text + '" → clicou X/close via ' + sel
                                            );
                                            clicked = true;
                                            break;
                                        }
                                    }
                                }
                            }
                            
                            if (clicked) break; // Um popup por modal
                        }
                    }
                    
                    return { closed, details };
                }
            """)
            
            if result and result.get("closed", 0) > 0:
                for detail in result.get("details", []):
                    logger.info(f"  [BMG-POPUP] {detail}")
                await asyncio.sleep(0.5)
                return result["closed"]
            else:
                details = result.get("details", []) if result else []
                if details and details[0] != "Nenhum popup detectado":
                    logger.debug(f"  [BMG-POPUP] {details}")
                
                # v7.3 FALLBACK PLAYWRIGHT: Se JS nao fechou nada, tentar
                # Playwright direto no #btn-fechar-modal-warn (mais robusto)
                try:
                    pw_btn = await self.page.query_selector("#btn-fechar-modal-warn")
                    if pw_btn and await pw_btn.is_visible():
                        await pw_btn.click()
                        logger.info("  [BMG-POPUP] FALLBACK Playwright: #btn-fechar-modal-warn CLICADO!")
                        await asyncio.sleep(0.5)
                        return 1
                except Exception:
                    pass
                
                return 0
                
        except Exception as e:
            logger.debug(f"  [BMG-POPUP] Erro: {e}")
            # v7.3: Mesmo em erro, tentar fallback Playwright
            try:
                pw_btn = await self.page.query_selector("#btn-fechar-modal-warn")
                if pw_btn and await pw_btn.is_visible():
                    await pw_btn.click()
                    logger.info("  [BMG-POPUP] FALLBACK (excecao): #btn-fechar-modal-warn CLICADO!")
                    await asyncio.sleep(0.5)
                    return 1
            except Exception:
                pass
            return 0

    async def _handle_beneficios_popup(self) -> bool:
        """(v6.5e) Detecta e trata o popup 'Beneficios' do portal BMG.
        
        QUANDO APARECE:
        - Apos selecionar sub-balde (cliente com multiplos beneficios INSS)
        - Apos clicar Simular
        - Durante espera da simulacao
        - Em QUALQUER momento que o portal precisa saber qual beneficio usar
        
        ESTRUTURA DO POPUP (observada no portal real):
        - Titulo/header "Beneficios"
        - Cards lado a lado com: Matricula (barra laranja), Entidade INSS,
          Tipo Beneficio, Renda Bruta, Base Calculo, Botao "Selecionar"
        
        ESTRATEGIA: Clicar 'Selecionar' no beneficio com MAIOR Renda Bruta.
        
        APRENDIZADO (v6.5e): Chamado em 7+ pontos do fluxo para NUNCA travar.
        """
        try:
            result = await self.page.evaluate("""
                () => {
                    // ================================================
                    // EST.1: Buscar botoes "Selecionar" com contexto de Renda Bruta
                    // ================================================
                    const bodyText = document.body.innerText || '';
                    const hasBenefText = /benef[ií]cios?/i.test(bodyText);
                    const hasMatText = /matr[ií]cula/i.test(bodyText);
                    const hasRendaText = /renda\\s*bruta/i.test(bodyText);
                    
                    if (!hasBenefText && !hasMatText && !hasRendaText) {
                        return { found: false, reason: 'no_context_text' };
                    }
                    
                    // Buscar TODOS os botoes/links "Selecionar" visiveis
                    const allEls = document.querySelectorAll(
                        'button, input[type="button"], input[type="submit"], ' +
                        'a.btn, a[role="button"], [role="button"], .btn'
                    );
                    
                    const candidates = [];
                    
                    for (const el of allEls) {
                        const elText = (el.textContent || el.value || '')
                            .trim().toLowerCase().replace(/\\s+/g, ' ');
                        
                        if (elText !== 'selecionar') continue;
                        
                        // Checar visibilidade
                        const rect = el.getBoundingClientRect();
                        if (rect.width <= 0 || rect.height <= 0) continue;
                        const style = window.getComputedStyle(el);
                        if (style.display === 'none' || style.visibility === 'hidden') continue;
                        
                        // Subir no DOM para encontrar card com Renda Bruta
                        let container = el.parentElement;
                        let rendaBruta = 0;
                        let matricula = '';
                        let tipoBenef = '';
                        let found = false;
                        
                        for (let d = 0; d < 15 && container; d++) {
                            const ct = container.innerText || '';
                            
                            if (ct.includes('Renda Bruta') || ct.includes('renda bruta') ||
                                ct.includes('RENDA BRUTA')) {
                                found = true;
                                
                                // Extrair Renda Bruta (formatos: "1.720,72" ou "R$ 1.720,72")
                                const rm = ct.match(
                                    /[Rr]enda\\s*[Bb]ruta[^\\d]*(\\d[\\d.]*,\\d{2})/
                                );
                                if (rm) {
                                    rendaBruta = parseFloat(
                                        rm[1].replace(/\\./g, '').replace(',', '.')
                                    ) || 0;
                                }
                                
                                // Extrair Matricula
                                const mm = ct.match(/[Mm]atr[ií]cula[^\\d]*(\\d{5,})/);
                                if (mm) matricula = mm[1];
                                
                                // Extrair tipo
                                const tm = ct.match(
                                    /[Tt]ipo\\s*de\\s*[Bb]enef[ií]cio[^:]*:\\s*([^\\n]+)/
                                );
                                if (tm) tipoBenef = tm[1].trim().substring(0, 60);
                                
                                break;
                            }
                            container = container.parentElement;
                        }
                        
                        candidates.push({
                            el: el,
                            rendaBruta: rendaBruta,
                            matricula: matricula,
                            tipoBenef: tipoBenef,
                            hasContext: found,
                        });
                    }
                    
                    if (candidates.length === 0) {
                        // ================================================
                        // EST.2: Buscar dentro de overlays/modals Angular/BMG
                        // ================================================
                        const overlays = document.querySelectorAll(
                            '.modal.show, .modal.in, .modal[style*="display: block"], ' +
                            '[role="dialog"], .cdk-overlay-pane, .mat-dialog-container, ' +
                            '.modal-dialog, [class*="modal"][class*="show"]'
                        );
                        
                        for (const ov of overlays) {
                            const ovText = (ov.innerText || '').toLowerCase();
                            if (!ovText.includes('selecionar')) continue;
                            if (!ovText.includes('matrícula') && !ovText.includes('matricula') &&
                                !ovText.includes('benefício') && !ovText.includes('beneficio') &&
                                !ovText.includes('renda')) continue;
                            
                            const btns = ov.querySelectorAll('button, a, [role="button"]');
                            for (const btn of btns) {
                                const bt = (btn.textContent || '').trim().toLowerCase();
                                if (bt !== 'selecionar') continue;
                                const rect = btn.getBoundingClientRect();
                                if (rect.width <= 0 || rect.height <= 0) continue;
                                
                                candidates.push({
                                    el: btn,
                                    rendaBruta: 0,
                                    matricula: 'overlay',
                                    tipoBenef: '',
                                    hasContext: false,
                                });
                            }
                        }
                    }
                    
                    if (candidates.length === 0) {
                        return { found: false, reason: 'no_selecionar_btns' };
                    }
                    
                    // ================================================
                    // DECISAO: Clicar no de MAIOR Renda Bruta
                    // ================================================
                    candidates.sort((a, b) => b.rendaBruta - a.rendaBruta);
                    const best = candidates[0];
                    
                    try { best.el.scrollIntoView({behavior:'smooth', block:'center'}); } catch(e) {}
                    best.el.focus();
                    best.el.click();
                    
                    // Disparar eventos extras para Angular SPA
                    try {
                        best.el.dispatchEvent(new MouseEvent('mousedown', {bubbles:true}));
                        best.el.dispatchEvent(new MouseEvent('mouseup', {bubbles:true}));
                        best.el.dispatchEvent(new MouseEvent('click', {bubbles:true}));
                    } catch(e) {}
                    
                    return {
                        found: true,
                        total: candidates.length,
                        selected_renda: best.rendaBruta,
                        selected_matricula: best.matricula,
                        selected_tipo: best.tipoBenef,
                        all_rendas: candidates.map(c => c.rendaBruta),
                        all_matriculas: candidates.map(c => c.matricula),
                    };
                }
            """)
            
            if result and result.get("found"):
                total = result.get("total", 1)
                renda = result.get("selected_renda", 0)
                matricula = result.get("selected_matricula", "?")
                tipo = result.get("selected_tipo", "")
                all_rendas = result.get("all_rendas", [])
                all_mats = result.get("all_matriculas", [])
                
                logger.info(f"  [BENEFICIOS] Popup detectado com {total} beneficio(s)")
                logger.info(f"  [BENEFICIOS] Matriculas: {all_mats}")
                logger.info(f"  [BENEFICIOS] Rendas Brutas: {all_rendas}")
                if renda > 0:
                    logger.info(f"  [BENEFICIOS] >>> SELECIONADO: Mat {matricula} | "
                               f"Renda R$ {renda:,.2f} | {tipo}")
                else:
                    logger.info(f"  [BENEFICIOS] >>> SELECIONADO: primeiro (Mat {matricula})")
                
                await asyncio.sleep(3)
                
                # Verificar se popup fechou — se nao, tentar Playwright
                try:
                    still_there = await self.page.evaluate("""
                        () => {
                            const btns = document.querySelectorAll('button, a, [role="button"]');
                            let count = 0;
                            for (const b of btns) {
                                const t = (b.textContent || '').trim().toLowerCase();
                                if (t === 'selecionar') {
                                    const r = b.getBoundingClientRect();
                                    if (r.width > 0 && r.height > 0) count++;
                                }
                            }
                            return count;
                        }
                    """)
                    if still_there and still_there > 0:
                        logger.warning(f"  [BENEFICIOS] Popup ainda aberto! Tentando Playwright...")
                        try:
                            sel_loc = self.page.locator(
                                "button:has-text('Selecionar'), a:has-text('Selecionar')"
                            ).first
                            if await sel_loc.is_visible(timeout=2000):
                                await sel_loc.click(timeout=5000)
                                logger.info("  [BENEFICIOS] Click Playwright OK!")
                                await asyncio.sleep(3)
                        except Exception:
                            pass
                except Exception:
                    pass
                
                return True
            
            return False
            
        except Exception as e:
            logger.debug(f"  [BENEFICIOS] Erro: {e}")
            return False

    async def _close_all_popups(self) -> int:
        """Fecha todos os popups usando 7 estrategias escalonadas.
        
        v6.0 — SISTEMA AGRESSIVO DE FECHAMENTO DE POPUPS
        
        ESTRATEGIAS (em ordem):
        0. Escape key (mais rapido — funciona em 90% dos modais)
        1. Seletores CSS expandidos (OK/Fechar/Confirmar/X/data-dismiss)
        2. JS: buscar QUALQUER botao visivel dentro de modal
        3. JS: buscar botao X / close / × especificamente
        4. Vision + Rules (IA para popup desconhecido)
        5. Click no .modal-backdrop (overlay escuro)
        6. Click no centro da tela + Escape final
        """
        popups_closed = 0
        max_attempts = 10
        
        for attempt in range(max_attempts):
            # Detectar popup (seletores primeiro, depois texto)
            popup_detected = await self._detect_popup()
            
            if not popup_detected:
                break
            
            logger.info(f"  Popup detectado (tentativa {attempt + 1})")
            
            # Screenshot para diagnostico
            await self._take_screenshot(f"popup_detected_{attempt + 1}")
            
            closed = False
            
            # EST.0 (v6.4): JS direto para popups BMG conhecidos
            # Mais rapido e confiavel — nao precisa de Escape/seletores
            if not closed:
                bmg_closed = await self._close_bmg_known_popups()
                if bmg_closed > 0:
                    logger.info(f"  >>> {bmg_closed} popup(s) BMG fechado(s) via JS direto!")
                    await asyncio.sleep(0.5)
                    still_open = await self._detect_popup()
                    if not still_open:
                        closed = True
            
            # EST.0.5: Escape key — funciona na maioria dos modais Bootstrap/Angular
            if not closed:
                logger.info("  EST.0.5: Escape key...")
                try:
                    await self.page.keyboard.press("Escape")
                    await asyncio.sleep(0.8)
                    # Verificar se popup sumiu
                    still_open = await self._detect_popup()
                    if not still_open:
                        logger.info("  >>> Popup fechado via Escape key!")
                        closed = True
                except Exception as e:
                    logger.debug(f"  Escape falhou: {e}")
            
            # EST.1: Seletores CSS expandidos (OK/Fechar/Confirmar/X)
            if not closed:
                logger.info("  EST.1: Seletores CSS expandidos...")
                closed = await self._try_close_popup_selectors()
            
            # EST.2: JS buscar QUALQUER botao de acao dentro de modal
            if not closed:
                logger.info("  EST.2: JS buscar botao de acao em modal...")
                closed = await self._try_close_popup_js()
            
            # EST.3: JS buscar especificamente botao X/close/×
            if not closed:
                logger.info("  EST.3: JS buscar botao X/close...")
                closed = await self._try_close_popup_x_button()
            
            # EST.4: Vision + Rules (IA)
            if not closed:
                logger.info("  EST.4: Vision + Rules (IA)...")
                closed = await self._try_close_popup_intelligent()
            
            # EST.5: Click no .modal-backdrop (overlay escuro atras do modal)
            if not closed:
                logger.info("  EST.5: Click no backdrop do modal...")
                closed = await self._try_close_popup_backdrop()
            
            # EST.6: ULTIMO RECURSO — click centro tela + Escape
            if not closed:
                logger.info("  EST.6: Ultimo recurso — click centro + Escape...")
                try:
                    viewport = await self.page.evaluate("() => ({w: window.innerWidth, h: window.innerHeight})")
                    cx = viewport.get("w", 1200) // 2
                    cy = viewport.get("h", 800) // 2
                    # Tentar clicar fora do modal (area ao redor)
                    await self.page.mouse.click(cx + 400, cy)
                    await asyncio.sleep(0.3)
                    await self.page.keyboard.press("Escape")
                    await asyncio.sleep(0.5)
                    # Tentar no canto inferior direito (longe de navbar)
                    await self.page.mouse.click(cx + 400, cy + 300)
                    await asyncio.sleep(0.3)
                    # Verificar se finalmente fechou
                    still_open = await self._detect_popup()
                    if not still_open:
                        closed = True
                except Exception as e:
                    logger.debug(f"  Ultimo recurso falhou: {e}")
            
            # v6.1: TELA DESCONHECIDA — todas as 7 estrategias falharam!
            if not closed:
                logger.error("  TODAS AS 7 ESTRATEGIAS FALHARAM para fechar este popup!")
                # v6.6: Registrar falha no learning engine
                if self.learning:
                    self.learning.learn_popup(
                        f"unknown_popup_attempt_{attempt + 1}", "all_7_strategies", 
                        False, time_ms=0
                    )
                await self._save_unknown_screen(
                    context=f"Popup nao fechado (tentativa {attempt + 1} de {max_attempts})",
                    details="7 estrategias tentadas: Escape, Seletores CSS, JS botoes, "
                            "JS X/close, Vision+Rules, Backdrop, Centro+Escape. "
                            "NENHUMA funcionou."
                )
                # Tentar seguir em frente mesmo assim (o popup pode nao bloquear)
            else:
                # v6.6: Registrar sucesso no learning engine
                if self.learning:
                    self.learning.learn_popup(
                        f"popup_attempt_{attempt + 1}", "auto_close",
                        True, time_ms=0
                    )
            
            popups_closed += 1
            await asyncio.sleep(1)  # Esperar animacao do modal fechar
        
        return popups_closed

    async def _detect_popup(self) -> bool:
        """Detecta se ha popup/modal visivel.
        
        TIPOS DE POPUP BMG:
        - 'Atencao: Cliente nao realizou a prova de vida' → botao OK
        - 'Script de Atendimento' → botao Fechar
        - 'Cliente vulneravel' → botao Fechar
        - 'Finalizar Atendimento' → botao Confirmar
        - 'Beneficios' modal → botao Fechar
        - 'Sr.(a) precisa...' → botao Fechar/OK
        """
        # 1. Verificar por seletores de modal
        popup_selectors = [
            ".modal.show", ".modal[style*='display: block']",
            ".modal-content", "[role='dialog']",
            ".swal2-container", ".swal2-popup",         # SweetAlert2 (usado por muitos portais)
            ".bootbox.modal",                           # Bootbox modals
            ".ui-dialog",                               # jQuery UI dialog
        ]
        
        for sel in popup_selectors:
            try:
                element = await self.page.query_selector(sel)
                if element and await element.is_visible():
                    logger.info(f"  Popup detectado via seletor: {sel}")
                    return True
            except Exception:
                continue
        
        # 2. Verificar textos de popup BMG (mais abrangente)
        try:
            page_text = await self._get_page_text()
            page_lower = page_text.lower()
            popup_texts = [
                "protocolo em atendimento",              # v6.6: Popup protocolo em andamento
                "já possui o protocolo", "ja possui o protocolo",  # v6.6: Variante protocolo
                "atenção", "atencao",                   # Popup generico de atencao
                "prova de vida",                         # Popup biometria/prova de vida
                "cliente vulnerável", "cliente vulneravel",
                "atendimento diferenciado",              # v6.6: Cliente vulneravel variante
                "sr.(a) precisa", "sr(a) precisa",
                "script de atendimento",
                "finalizar atendimento",
                "benefício bloqueado", "beneficio bloqueado",
                "operação não permitida", "operacao nao permitida",
                "acesso simultâneo", "acesso simultaneo",  # v5.9: Sessao duplicada
                "tentativa de acesso",                    # v5.9: Acesso simultaneo
            ]
            for text in popup_texts:
                if text in page_lower:
                    # Confirmar que ha um botao de acao visivel (OK, Fechar, Confirmar, Continuar)
                    action_btns = [
                        "button:has-text('OK')", "button:has-text('Ok')",
                        "button:has-text('Fechar')", "button:has-text('Confirmar')",
                        "button:has-text('Continuar')",
                        ".swal2-confirm", ".bootbox-accept",
                    ]
                    for btn_sel in action_btns:
                        try:
                            btn = await self.page.query_selector(btn_sel)
                            if btn and await btn.is_visible():
                                logger.info(f"  Popup detectado via texto '{text}' + botao '{btn_sel}'")
                                return True
                        except Exception:
                            continue
                    # Mesmo sem botao visivel, se texto aparece com modal = popup
                    for modal_sel in [".modal.show", ".modal-content", "[role='dialog']"]:
                        try:
                            modal = await self.page.query_selector(modal_sel)
                            if modal and await modal.is_visible():
                                logger.info(f"  Popup detectado via texto '{text}' + modal '{modal_sel}'")
                                return True
                        except Exception:
                            continue
        except Exception:
            pass
        
        return False

    async def _try_close_popup_selectors(self) -> bool:
        """Tenta fechar popup com seletores conhecidos (v6.0 EXPANDIDO).
        
        ORDEM DE PRIORIDADE:
        1. Botoes 'OK' (popup 'Atencao: prova de vida' do BMG)
        2. Botoes 'Fechar' (popups 'Script de Atendimento', 'Cliente vulneravel')
        3. Botoes 'Confirmar' (popup 'Finalizar Atendimento')
        4. Botoes de fechar genericos (X, close, ×, aria-label, data-dismiss)
        5. SweetAlert2 / Bootbox / Angular Material buttons
        6. Fallback: qualquer botao visivel dentro do modal-footer
        """
        close_selectors = [
            # === OK buttons (PRIORIDADE MAXIMA - popup 'Atencao') ===
            ".modal.show button:has-text('OK')",
            ".modal[style*='display: block'] button:has-text('OK')",
            "[role='dialog'] button:has-text('OK')",
            "button:has-text('OK')",
            "button:has-text('Ok')",
            "button:has-text('ok')",
            ".modal button:has-text('OK')",
            ".modal-footer button:has-text('OK')",
            "input[value='OK']",
            "input[value='Ok']",
            # === SweetAlert2 (muito usado em portais bancarios) ===
            ".swal2-confirm",
            ".swal2-actions button.swal2-confirm",
            ".swal2-close",
            # === Bootbox ===
            ".bootbox-accept",
            ".bootbox-close-button",
            # === Fechar buttons ===
            ".modal.show button:has-text('Fechar')",
            ".modal[style*='display: block'] button:has-text('Fechar')",
            "[role='dialog'] button:has-text('Fechar')",
            "button:has-text('Fechar')",
            ".modal button:has-text('Fechar')",
            ".modal-footer button:has-text('Fechar')",
            # === Continuar buttons (v6.6: Protocolo em atendimento) ===
            ".modal.show button:has-text('Continuar')",
            "[role='dialog'] button:has-text('Continuar')",
            "button:has-text('Continuar')",
            ".modal button:has-text('Continuar')",
            ".modal-footer button:has-text('Continuar')",
            # === Confirmar buttons ===
            ".modal.show button:has-text('Confirmar')",
            "[role='dialog'] button:has-text('Confirmar')",
            "button:has-text('Confirmar')",
            ".modal button:has-text('Confirmar')",
            ".modal-footer button:has-text('Confirmar')",
            # === Entendi / Entendido ===
            "button:has-text('Entendi')",
            "button:has-text('Entendido')",
            ".modal button:has-text('Entendi')",
            # === Cancelar ===
            "button:has-text('Cancelar')",
            ".modal button:has-text('Cancelar')",
            # === Generic close buttons (X / × / data-dismiss) ===
            "button.close[data-dismiss='modal']",
            "button[data-dismiss='modal']",
            "button[data-bs-dismiss='modal']",          # Bootstrap 5
            ".modal-header button.close",
            ".modal-header .close",
            "button.close",
            ".close",
            "[aria-label='Close']",
            "[aria-label='close']",
            "[aria-label='Fechar']",
            # === Botao com × (unicode multiplication sign) ===
            "button:has-text('×')",
            "button:has-text('✕')",
            "button:has-text('✖')",
            "button:has-text('╳')",
            # === Angular Material / PrimeNG / Custom ===
            "mat-dialog-actions button",
            ".p-dialog-header-close",
            ".ui-dialog-titlebar-close",
            ".cdk-overlay-backdrop",
            # === Fallback - qualquer botao visivel dentro do modal ===
            ".modal-footer button.btn-primary",
            ".modal-footer button.btn-success",
            ".modal-footer button.btn-warning",
            ".modal-footer button.btn-info",
            ".modal-footer button.btn-default",
            ".modal-footer button.btn-secondary",
            ".modal-footer button",                     # QUALQUER botao no footer
            ".modal-body button.btn-primary",
            ".modal-body button.btn",
            # === Ultimo: qualquer botao dentro de dialog visivel ===
            "[role='dialog'] button.btn-primary",
            "[role='dialog'] button",
        ]
        
        for sel in close_selectors:
            try:
                element = await self.page.query_selector(sel)
                if element and await element.is_visible():
                    # Usar JS click para evitar hover interference
                    await element.click()
                    logger.info(f"  >>> Popup fechado via seletor: {sel}")
                    await asyncio.sleep(0.5)
                    return True
            except Exception:
                continue
        
        return False

    async def _try_close_popup_js(self) -> bool:
        """v6.0 AGRESSIVO: Busca QUALQUER botao clicavel dentro de modal via JS.
        
        DUAS FASES:
        1. Buscar botoes com textos de fechar conhecidos (ok/fechar/confirmar/etc)
        2. Se nao achar, buscar QUALQUER botao visivel dentro de modal (prioriza menor)
        
        Usa el.click() puro (sem mouse movement) para evitar hover interference.
        """
        try:
            result = await self.page.evaluate("""
                () => {
                    // === FASE 1: Textos de fechar conhecidos (prioridade) ===
                    const closeTexts = [
                        'ok', 'fechar', 'confirmar', 'cancelar', 'close', 
                        'entendi', 'entendido', 'sim', 'aceitar', 'concordo',
                        'prosseguir', 'continuar', 'dismiss', 'got it', 'accept'
                    ];
                    
                    // Contextos de modal (mais especifico primeiro)
                    const modalSelectors = [
                        '.modal.show', '.modal.in', '.modal[style*="display: block"]',
                        '[role="dialog"]', '.swal2-container', '.swal2-popup',
                        '.bootbox', '.ui-dialog', '.cdk-overlay-pane',
                        '.modal-content', '.p-dialog'
                    ];
                    
                    const modalContexts = [];
                    for (const sel of modalSelectors) {
                        const els = document.querySelectorAll(sel);
                        for (const el of els) {
                            const rect = el.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                modalContexts.push(el);
                            }
                        }
                    }
                    
                    // Helper: verificar se elemento esta visivel
                    function isVisible(el) {
                        const rect = el.getBoundingClientRect();
                        if (rect.width <= 0 || rect.height <= 0) return false;
                        if (rect.y < 0 || rect.y >= window.innerHeight) return false;
                        if (rect.x < 0 || rect.x >= window.innerWidth) return false;
                        const style = window.getComputedStyle(el);
                        if (style.display === 'none' || style.visibility === 'hidden') return false;
                        if (parseFloat(style.opacity) < 0.1) return false;
                        return true;
                    }
                    
                    // Helper: obter texto limpo
                    function cleanText(el) {
                        return (el.textContent || el.value || el.getAttribute('aria-label') || '').trim();
                    }
                    
                    let allCandidates = [];
                    
                    // Buscar em modais primeiro, depois body
                    const searchContexts = [...modalContexts, document.body];
                    
                    for (const ctx of searchContexts) {
                        if (!ctx) continue;
                        const isModal = ctx !== document.body;
                        
                        // Buscar TODOS os elementos clicaveis
                        const clickables = ctx.querySelectorAll(
                            'button, input[type="button"], input[type="submit"], ' +
                            'a.btn, .btn, [role="button"], a[data-dismiss], ' +
                            'button[data-dismiss], button[data-bs-dismiss]'
                        );
                        
                        for (const btn of clickables) {
                            if (!isVisible(btn)) continue;
                            
                            const rawText = cleanText(btn);
                            const text = rawText.toLowerCase();
                            if (text.length > 100) continue;  // Ignorar textos muito longos
                            
                            let score = 5000;  // Score base alto
                            
                            // FASE 1: Texto de fechar conhecido = score baixo (melhor)
                            for (const ct of closeTexts) {
                                if (text === ct) { score = 10; break; }
                                if (text.includes(ct)) { score = 100; break; }
                            }
                            
                            // Bonus: dentro de modal = muito melhor
                            if (isModal) score -= 3000;
                            
                            // Bonus: dentro de modal-footer = ideal
                            if (btn.closest('.modal-footer, .swal2-actions, .bootbox-body, .p-dialog-footer')) {
                                score -= 2000;
                            }
                            
                            // Bonus: classe btn-primary/btn-success = provavelmente o botao certo
                            const cls = btn.className || '';
                            if (cls.includes('btn-primary') || cls.includes('btn-success')) score -= 500;
                            if (cls.includes('btn-warning') || cls.includes('btn-info')) score -= 300;
                            if (cls.includes('swal2-confirm') || cls.includes('bootbox-accept')) score -= 1000;
                            
                            allCandidates.push({
                                element: btn,
                                score: score,
                                text: rawText.substring(0, 40),
                                tag: btn.tagName.toLowerCase(),
                                inModal: isModal,
                                rect: btn.getBoundingClientRect()
                            });
                        }
                        
                        // Se encontrou candidatos dentro de modal, nao precisa buscar no body
                        if (isModal && allCandidates.length > 0) break;
                    }
                    
                    if (allCandidates.length === 0) {
                        return { found: false, candidates: 0 };
                    }
                    
                    // Ordenar por score (menor = melhor)
                    allCandidates.sort((a, b) => a.score - b.score);
                    
                    // Pegar o melhor candidato
                    const best = allCandidates[0];
                    
                    // CLICK PURO via JS (sem mouse movement!)
                    best.element.click();
                    
                    return {
                        found: true,
                        clicked: true,
                        text: best.text,
                        tag: best.tag,
                        score: best.score,
                        inModal: best.inModal,
                        x: Math.round(best.rect.x + best.rect.width / 2),
                        y: Math.round(best.rect.y + best.rect.height / 2),
                        totalCandidates: allCandidates.length,
                        top3: allCandidates.slice(0, 3).map(c => ({
                            text: c.text, score: c.score, tag: c.tag, inModal: c.inModal
                        }))
                    };
                }
            """)
            
            if result and result.get("found"):
                logger.info(
                    f"  >>> JS popup: clicou '{result['text']}' "
                    f"tag={result['tag']} score={result.get('score')} "
                    f"inModal={result.get('inModal')} "
                    f"({result.get('totalCandidates', 0)} candidatos)"
                )
                if result.get("top3"):
                    for i, c in enumerate(result["top3"]):
                        logger.debug(
                            f"      Top {i+1}: '{c['text']}' score={c['score']} "
                            f"tag={c['tag']} inModal={c['inModal']}"
                        )
                return True
            else:
                logger.info(f"  JS popup: nenhum botao encontrado ({result.get('candidates', 0)} candidatos)")
                return False
                
        except Exception as e:
            logger.warning(f"  JS popup busca falhou: {e}")
            return False

    async def _try_close_popup_x_button(self) -> bool:
        """v6.0: Busca especificamente botoes X/close/× via JS.
        
        Muitos modais tem um botao X no canto superior direito
        que pode nao ter texto 'Fechar' mas sim apenas '×' ou ser
        um <button class="close">.
        """
        try:
            result = await self.page.evaluate("""
                () => {
                    // Caracteres que representam "fechar" (X)
                    const closeChars = ['×', '✕', '✖', '╳', 'x', 'X', '✗', '🗙'];
                    
                    // Seletores de botao close
                    const closeSelectors = [
                        '.modal.show button.close',
                        '.modal.show .close',
                        '.modal[style*="display: block"] button.close',
                        '.modal[style*="display: block"] .close',
                        '[role="dialog"] button.close',
                        '[role="dialog"] .close',
                        'button[data-dismiss="modal"]',
                        'button[data-bs-dismiss="modal"]',
                        '[aria-label="Close"]',
                        '[aria-label="close"]',
                        '[aria-label="Fechar"]',
                        '.swal2-close',
                        '.bootbox-close-button',
                        '.ui-dialog-titlebar-close',
                        '.p-dialog-header-close',
                    ];
                    
                    // ESTRATEGIA A: Seletores diretos
                    for (const sel of closeSelectors) {
                        const els = document.querySelectorAll(sel);
                        for (const el of els) {
                            const rect = el.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                const style = window.getComputedStyle(el);
                                if (style.display !== 'none' && style.visibility !== 'hidden') {
                                    el.click();
                                    return { found: true, method: 'selector', selector: sel };
                                }
                            }
                        }
                    }
                    
                    // ESTRATEGIA B: Buscar botoes cujo texto e apenas um caractere de fechar
                    const allButtons = document.querySelectorAll('button, span[role="button"], a.close, .close');
                    for (const btn of allButtons) {
                        const text = (btn.textContent || '').trim();
                        if (text.length <= 2 && closeChars.some(c => text.includes(c))) {
                            const rect = btn.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                // Verificar se esta dentro de um modal ou dialog
                                const inModal = !!btn.closest('.modal, [role="dialog"], .swal2-container, .bootbox, .ui-dialog, .p-dialog');
                                if (inModal) {
                                    btn.click();
                                    return { found: true, method: 'close_char', text: text };
                                }
                            }
                        }
                    }
                    
                    return { found: false };
                }
            """)
            
            if result and result.get("found"):
                method = result.get("method", "?")
                detail = result.get("selector") or result.get("text", "")
                logger.info(f"  >>> Popup fechado via X button: method={method} detail='{detail}'")
                return True
            else:
                logger.info("  X button: nenhum botao X/close encontrado")
                return False
                
        except Exception as e:
            logger.warning(f"  X button busca falhou: {e}")
            return False

    async def _try_close_popup_backdrop(self) -> bool:
        """v6.0: Tenta fechar popup clicando no backdrop (.modal-backdrop).
        
        Muitos modais Bootstrap fecham quando se clica no overlay escuro.
        Tambem tenta clicar em areas fora do modal-content.
        """
        try:
            # Estrategia A: Clicar no .modal-backdrop
            backdrop_selectors = [
                ".modal-backdrop.show",
                ".modal-backdrop.in",
                ".modal-backdrop",
                ".cdk-overlay-backdrop",
                ".swal2-container",
            ]
            for sel in backdrop_selectors:
                try:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible():
                        # Clicar no centro do backdrop
                        box = await el.bounding_box()
                        if box:
                            await self.page.mouse.click(
                                box["x"] + box["width"] / 2,
                                box["y"] + 20  # Perto do topo (fora do modal)
                            )
                            await asyncio.sleep(0.5)
                            still_open = await self._detect_popup()
                            if not still_open:
                                logger.info(f"  >>> Popup fechado via backdrop: {sel}")
                                return True
                except Exception:
                    continue
            
            # Estrategia B: Clicar no .modal diretamente (area fora do .modal-dialog)
            modal_selectors = [
                ".modal.show", 
                ".modal[style*='display: block']",
            ]
            for sel in modal_selectors:
                try:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible():
                        box = await el.bounding_box()
                        if box:
                            # Clicar no canto superior esquerdo do modal (fora do dialog)
                            await self.page.mouse.click(
                                box["x"] + 15,
                                box["y"] + 15
                            )
                            await asyncio.sleep(0.5)
                            still_open = await self._detect_popup()
                            if not still_open:
                                logger.info(f"  >>> Popup fechado via click no modal: {sel}")
                                return True
                except Exception:
                    continue
            
            return False
            
        except Exception as e:
            logger.warning(f"  Backdrop click falhou: {e}")
            return False

    async def _try_close_popup_intelligent(self) -> bool:
        """v6.0: Usa Vision + Rules para fechar popup desconhecido.
        
        CORRIGIDO: Usa self.rules (instancia passada no construtor) 
        em vez de relative import que falhava com 
        'attempted relative import beyond top-level package'.
        
        Importa RuleAction via sys.modules para evitar import relativo.
        """
        try:
            screenshot_bytes = await self.page.screenshot()
            self.vision_calls += 1
            
            # Pedir para Vision analisar o popup
            interpretation = await self.vision.interpret_screenshot(
                screenshot_bytes,
                context="popup no portal BMG",
            )
            
            # Avaliar com motor de regras (self.rules ja tem a instancia)
            evaluation = self.rules.evaluate_vision_result(interpretation)
            
            logger.info(
                f"  Vision+Rules: {evaluation.reason} "
                f"-> {evaluation.action.name}"
            )
            
            # Obter RuleAction do mesmo modulo do rules engine
            # Usa o tipo do action diretamente (sem import relativo)
            action_name = evaluation.action.name
            
            if action_name in ("CLICK_FECHAR", "DISMISS_POPUP"):
                # Tentar seletores primeiro, depois JS
                closed = await self._try_close_popup_selectors()
                if not closed:
                    closed = await self._try_close_popup_js()
                return closed
            elif action_name == "CLICK_CONFIRMAR":
                return await self._safe_click_text("Confirmar")
            elif action_name == "CLICK_OUTSIDE":
                # v6.0: usar backdrop em vez de (10,10)
                closed = await self._try_close_popup_backdrop()
                if not closed:
                    # Fallback: Escape
                    await self.page.keyboard.press("Escape")
                    await asyncio.sleep(0.5)
                return True
            elif action_name == "CLICK_PULAR":
                return await self._safe_click_text("Pular")
            elif action_name in ("SEND_TO_REVIEW", "TAKE_SCREENSHOT"):
                await self._take_screenshot("unknown_popup")
                logger.warning("  Popup nao reconhecido - screenshot salvo")
                # Tentar fechar mesmo assim com todas as estrategias
                closed = await self._try_close_popup_selectors()
                if not closed:
                    closed = await self._try_close_popup_js()
                if not closed:
                    closed = await self._try_close_popup_x_button()
                return closed
            elif action_name == "STOP_AND_LOG":
                await self._take_screenshot("critical_popup")
                logger.critical("  Popup CRITICO detectado!")
                return False
            
            return False
            
        except Exception as e:
            logger.warning(f"  Vision+Rules falhou: {e}")
            return False

    # =========================================================================
    # EXTRACAO DE DADOS
    # =========================================================================

    async def _extract_client_info(self) -> Dict[str, str]:
        """Extrai nome e CPF do cliente"""
        info = {"nome": "", "cpf": ""}
        
        try:
            # Tentar seletores DOM
            cpf_selectors = [
                "input[id*='cpf']", "input[name*='cpf']",
            ]
            for sel in cpf_selectors:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        val = await element.input_value()
                        if val and len(val) >= 11:
                            info["cpf"] = val.strip()
                            break
                except Exception:
                    continue

            nome_selectors = [
                "input[id*='nome']", "input[name*='nome']",
            ]
            for sel in nome_selectors:
                try:
                    element = await self.page.query_selector(sel)
                    if element:
                        val = await element.input_value()
                        if val and len(val) > 2:
                            info["nome"] = val.strip()
                            break
                except Exception:
                    continue

            # Fallback: Vision API
            if not info["cpf"] or not info["nome"]:
                logger.info("  Usando Vision API para extrair nome/CPF...")
                screenshot = await self.page.screenshot()
                self.vision_calls += 1
                vision_info = await self.vision.extract_client_info(screenshot)
                if not info["nome"] and vision_info.get("nome"):
                    info["nome"] = vision_info["nome"]
                if not info["cpf"] and vision_info.get("cpf"):
                    info["cpf"] = vision_info["cpf"]

        except Exception as e:
            logger.error(f"Erro ao extrair info do cliente: {e}")
        
        return info

    # =========================================================================
    # (v6.6) CAMPOS VERMELHOS — Deteccao e tratamento automatico
    # =========================================================================
    
    async def _handle_protocolo_em_atendimento(self) -> bool:
        """(v6.6) Detecta e trata popup 'Protocolo em atendimento'.
        
        QUANDO APARECE:
        - Na tela de prospeccao (dnabmg.help.com.br/#/proposta/prospeccao)
        - Quando ja existe um protocolo de Venda aberto para este operador
        - Texto: 'Voce ja possui o protocolo XXXXXXXXXX do tipo Venda em atendimento.'
        - Botao vermelho 'Continuar'
        
        ESTRATEGIA:
        1. Detectar popup pelo texto
        2. Clicar 'Continuar' para fechar o popup
        3. Aguardar tela carregar (vai para tela de identificacao do cliente)
        4. DESISTIR do protocolo aberto para liberar e prosseguir
        5. Fechar popup de confirmacao de desistencia
        
        REGRA ABSOLUTA: NUNCA ficar parado. Sempre buscar saida.
        """
        try:
            # Verificar se popup "Protocolo em atendimento" esta visivel
            protocolo_detected = await self.page.evaluate("""
                () => {
                    const bodyText = (document.body.innerText || '').toLowerCase();
                    const hasProtocolo = bodyText.includes('protocolo em atendimento') ||
                                         bodyText.includes('já possui o protocolo') ||
                                         bodyText.includes('ja possui o protocolo') ||
                                         bodyText.includes('do tipo venda em atendimento');
                    
                    if (!hasProtocolo) return { found: false };
                    
                    // Buscar botao "Continuar"
                    const buttons = document.querySelectorAll('button, a.btn, input[type="button"]');
                    for (const btn of buttons) {
                        const text = (btn.textContent || btn.value || '').trim().toLowerCase();
                        if (text === 'continuar' || text.includes('continuar')) {
                            const rect = btn.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                return { found: true, hasContinuar: true };
                            }
                        }
                    }
                    return { found: true, hasContinuar: false };
                }
            """)
            
            if not protocolo_detected or not protocolo_detected.get("found"):
                return False
            
            logger.info("  [v6.6] >>> POPUP 'Protocolo em atendimento' DETECTADO!")
            
            # PASSO 1: Clicar "Continuar"
            clicked = False
            if protocolo_detected.get("hasContinuar"):
                # Tentar clicar via Playwright
                for sel in [
                    "button:has-text('Continuar')",
                    ".modal button:has-text('Continuar')",
                    ".modal-footer button:has-text('Continuar')",
                    "button.btn-warning:has-text('Continuar')",
                    "button.btn-danger:has-text('Continuar')",
                    "button.btn-primary:has-text('Continuar')",
                ]:
                    try:
                        btn = await self.page.query_selector(sel)
                        if btn and await btn.is_visible():
                            await btn.click()
                            clicked = True
                            logger.info(f"  >>> 'Continuar' clicado via: {sel}")
                            break
                    except Exception:
                        continue
                
                # Fallback: JS click
                if not clicked:
                    clicked = await self.page.evaluate("""
                        () => {
                            const buttons = document.querySelectorAll('button, a.btn');
                            for (const btn of buttons) {
                                const text = (btn.textContent || '').trim().toLowerCase();
                                if (text === 'continuar' || text.includes('continuar')) {
                                    const rect = btn.getBoundingClientRect();
                                    if (rect.width > 0 && rect.height > 0) {
                                        btn.click();
                                        return true;
                                    }
                                }
                            }
                            return false;
                        }
                    """)
                    if clicked:
                        logger.info("  >>> 'Continuar' clicado via JS")
            
            if not clicked:
                logger.warning("  Botao 'Continuar' nao encontrado — tentando fechar de outra forma")
                await self._close_all_popups()
                await asyncio.sleep(1)
            
            # Aguardar popup fechar e tela carregar
            await asyncio.sleep(3)
            
            # PASSO 2: Agora estamos na tela do protocolo aberto
            # Precisamos DESISTIR para liberar e voltar ao fluxo normal
            logger.info("  >>> Protocolo aberto detectado — executando DESISTIR para liberar...")
            
            # Fechar quaisquer popups que apareçam (cliente vulneravel, etc)
            await self._close_bmg_known_popups()
            await asyncio.sleep(1)
            await self._close_all_popups()
            await asyncio.sleep(1)
            
            # DESISTIR do protocolo aberto
            desistiu = await self._smart_desistir()
            
            if desistiu:
                logger.info("  >>> Protocolo aberto DESISTIDO com sucesso!")
                await asyncio.sleep(2)
                # Fechar quaisquer popups pos-desistencia
                await self._close_bmg_known_popups()
                await self._close_all_popups()
            else:
                logger.warning("  >>> Desistir falhou — tentando alternativas...")
                # Tentar click_desistir direto
                desistiu2 = await self._click_desistir()
                if desistiu2:
                    logger.info("  >>> Desistir via _click_desistir OK!")
                    await asyncio.sleep(2)
                else:
                    # Ultima tentativa: navegar para prospeccao diretamente
                    logger.warning("  >>> Desistir falhou 2x — navegando para prospeccao diretamente")
                    try:
                        await self.page.goto(
                            "https://dnabmg.help.com.br/#/proposta/prospeccao",
                            wait_until="domcontentloaded", timeout=15000
                        )
                        await asyncio.sleep(3)
                    except Exception as nav_e:
                        logger.error(f"  Navegacao para prospeccao falhou: {nav_e}")
            
            # v6.6: Learning
            if self.learning:
                self.learning.learn_popup(
                    "protocolo_em_atendimento",
                    "click_continuar_then_desistir",
                    desistiu,
                    "Continuar",
                    0
                )
                self.learning.learn_strategy("protocolo_em_atendimento", desistiu, "v6.6")
            
            return True
            
        except Exception as e:
            logger.error(f"  Erro ao tratar Protocolo em atendimento: {e}")
            # NUNCA travar — tentar navegar para prospeccao como ultimo recurso
            try:
                await self.page.goto(
                    "https://dnabmg.help.com.br/#/proposta/prospeccao",
                    wait_until="domcontentloaded", timeout=10000
                )
            except Exception:
                pass
            return False

    async def _emergency_escape(self, context: str = "") -> bool:
        """(v6.6) ANTI-TRAVAMENTO: Escape de emergencia quando o agente fica preso.
        
        FILOSOFIA: O agente NUNCA fica parado. Se esta preso, tenta TUDO para sair:
        1. Fechar todos os popups (JS direto + seletores)
        2. Clicar Continuar/Fechar/OK em qualquer coisa visivel
        3. DESISTIR do cliente atual
        4. Se Desistir falha, navegar para prospeccao diretamente
        5. Se tudo falha, recarregar a pagina
        
        REGRA ABSOLUTA: Buscar saida a qualquer custo, nem que seja 
        desistir e tentar novo cliente.
        """
        logger.warning(f"  [v6.6] === ESCAPE DE EMERGENCIA === (contexto: {context})")
        
        try:
            # PASSO 1: Fechar todos os popups agressivamente
            await self._close_bmg_known_popups()
            await asyncio.sleep(0.5)
            await self._close_all_popups()
            await asyncio.sleep(0.5)
            
            # PASSO 2: Tentar clicar em qualquer botao de acao visivel
            escape_buttons = [
                "Continuar", "Fechar", "OK", "Ok", "Confirmar",
                "Pular", "Cancelar", "Sim", "Entendi",
            ]
            for btn_text in escape_buttons:
                try:
                    btn = await self.page.query_selector(f"button:has-text('{btn_text}')")
                    if btn and await btn.is_visible():
                        await btn.click()
                        logger.info(f"  [ESCAPE] Clicou '{btn_text}'")
                        await asyncio.sleep(1)
                        break
                except Exception:
                    continue
            
            # PASSO 2.5 (v7.0): CEREBRO AUTONOMO decide antes de desistir
            # v7.0: Usar AgentBrain (3 niveis) se disponivel, senao _gpt_decide
            try:
                if self.brain:
                    # v7.0 BRAIN: Loop autonomo tenta resolver (max 5 iteracoes, 30s)
                    brain_result = await self.brain.autonomous_loop(
                        page=self.page,
                        vision_module=self.vision,
                        flow_executor=self,
                        context=f"ESCAPE EMERGENCIA: {context}",
                        max_iterations=5,
                        timeout_seconds=30.0,
                    )
                    if brain_result.get("success"):
                        logger.info(f"  [ESCAPE-BRAIN] Brain resolveu em {brain_result.get('iterations', '?')} iteracoes!")
                        logger.info(f"  [ESCAPE-BRAIN] Acoes: {brain_result.get('acoes_executadas', [])}")
                        return True
                    else:
                        logger.warning(f"  [ESCAPE-BRAIN] Brain nao resolveu: {brain_result.get('reason', '?')}")
                else:
                    # Fallback: _gpt_decide direto (sem Brain)
                    screenshot_bytes = await self.page.screenshot(type="png")
                    decision = await self._gpt_decide(
                        context=f"ESCAPE DE EMERGENCIA: {context}. Popups ja fechados. Que fazer?",
                        screenshot=screenshot_bytes,
                        extra_info="O robot esta preso e precisa tomar uma decisao URGENTE."
                    )
                    if decision.get("confianca", 0) > 0.5 and decision.get("decisao") not in ("desistir_e_proximo", "skip_client"):
                        logger.info(f"  [ESCAPE-CEREBRO] GPT tem solucao: {decision.get('decisao')} ({decision.get('raciocinio', '')})")
                        success = await self._execute_gpt_decision(decision)
                        if success:
                            logger.info("  [ESCAPE-CEREBRO] Solucao do GPT FUNCIONOU!")
                            return True
                        else:
                            logger.warning("  [ESCAPE-CEREBRO] Solucao do GPT falhou — prosseguindo com Desistir")
                    else:
                        logger.info(f"  [ESCAPE-CEREBRO] GPT concorda: desistir (confianca {decision.get('confianca', 0):.0%})")
            except Exception as brain_e:
                logger.debug(f"  [ESCAPE-CEREBRO] Erro: {brain_e}")

            # PASSO 3: Tentar DESISTIR
            await asyncio.sleep(1)
            desistiu = await self._smart_desistir()
            if desistiu:
                logger.info("  [ESCAPE] DESISTIR executado com sucesso!")
                return True
            
            # PASSO 4: DESISTIR falhou — navegar para prospeccao diretamente
            logger.warning("  [ESCAPE] DESISTIR falhou — navegando para prospeccao...")
            try:
                await self.page.goto(
                    "https://dnabmg.help.com.br/#/proposta/prospeccao",
                    wait_until="domcontentloaded", timeout=15000
                )
                await asyncio.sleep(3)
                # Fechar popups na nova pagina
                await self._close_bmg_known_popups()
                await self._close_all_popups()
                logger.info("  [ESCAPE] Navegou para prospeccao com sucesso!")
                return True
            except Exception as e:
                logger.error(f"  [ESCAPE] Navegacao direta falhou: {e}")
            
            # PASSO 5: Ultimo recurso — recarregar
            logger.warning("  [ESCAPE] ULTIMO RECURSO — recarregando pagina...")
            try:
                await self.page.reload(wait_until="domcontentloaded", timeout=15000)
                await asyncio.sleep(5)
                await self._close_bmg_known_popups()
                await self._close_all_popups()
                return True
            except Exception as e:
                logger.error(f"  [ESCAPE] Reload falhou: {e}")
            
            return False
            
        except Exception as e:
            logger.error(f"  [ESCAPE] Erro critico: {e}")
            return False

    async def _always_ensure_banco_destino_318(self) -> bool:
        """v7.0: Verifica Banco Destino e age conforme REGRA DO SERGIO:
        
        REGRA (confirmada por Sergio, 3 pontos):
        1. Banco Destino VAZIO → preencher com 318
        2. Banco Destino JA PREENCHIDO (qualquer codigo) → SIMULAR direto, NAO mexer!
        3. Se travar no campo vazio → 4 estrategias escalonadas para preencher 318
        
        ANTES (v6.9): Sobrescrevia QUALQUER valor com 318 — ERRADO!
        AGORA (v7.0): So preenche 318 se VAZIO. Se ja tem valor → segue em frente.
        
        Usa id='bancoDestino' DIRETO (confirmado por Gemini + screenshot Sergio).
        """
        try:
            logger.info("    [v7.0] Verificando Banco Destino...")
            
            # LEITURA DIRETA pelo ID fixo — ultra rapido
            banco_check = await self.page.evaluate("""
            () => {
                // ID DIRETO (confirmado pelo Gemini/analise da pagina)
                const inp = document.getElementById('bancoDestino');
                if (inp) {
                    const rect = inp.getBoundingClientRect();
                    const classes = inp.className || '';
                    return { 
                        found: true, value: (inp.value || '').trim(), 
                        id: 'bancoDestino', method: 'getElementById',
                        ngValid: classes.includes('ng-valid'),
                        ngInvalid: classes.includes('ng-invalid'),
                        ngPristine: classes.includes('ng-pristine'),
                        visible: rect.width > 0 && rect.height > 0,
                        classes: classes.substring(0, 100)
                    };
                }
                
                // Fallback: querySelector
                const sels = [
                    '#bancoDestino', 'input[id="bancoDestino"]',
                    'input[id*="bancoDestino"]', 'input[name*="bancoDestino"]'
                ];
                for (const sel of sels) {
                    const el = document.querySelector(sel);
                    if (el) {
                        const classes = el.className || '';
                        return { 
                            found: true, value: (el.value || '').trim(),
                            id: el.id || '', method: 'querySelector:' + sel,
                            ngValid: classes.includes('ng-valid'),
                            ngInvalid: classes.includes('ng-invalid'),
                            ngPristine: classes.includes('ng-pristine'),
                            visible: true,
                            classes: classes.substring(0, 100)
                        };
                    }
                }
                
                return { found: false, value: '', method: 'nenhum' };
            }
            """)
            
            if not banco_check or not banco_check.get("found"):
                logger.info(f"    Campo #bancoDestino nao encontrado — pode estar em outra tela")
                return True  # Nao eh erro — campo pode nao existir nesta tela
            
            current_value = (banco_check.get("value") or "").strip()
            is_valid = banco_check.get("ngValid", False)
            is_invalid = banco_check.get("ngInvalid", False)
            is_pristine = banco_check.get("ngPristine", False)
            
            logger.info(
                f"    Banco Destino = '{current_value}' | "
                f"valid={is_valid} invalid={is_invalid} pristine={is_pristine} | "
                f"via {banco_check.get('method')}"
            )
            
            # =====================================================
            # CASO 1: JA PREENCHIDO COM QUALQUER VALOR + NG-VALID
            # REGRA SERGIO: "quando vem preenchido com qualquer codigo,
            #                ja deve clicar em simular"
            # → NAO MEXER! Seguir direto para Simular.
            # =====================================================
            if current_value and is_valid and not is_invalid:
                if current_value == "318":
                    logger.info("    Banco Destino = 318 + ng-valid — PERFEITO!")
                else:
                    logger.info(f"    Banco Destino = '{current_value}' (nao eh 318 mas JA PREENCHIDO + ng-valid) — SEGUIR para Simular!")
                return True
            
            # =====================================================
            # CASO 2: PREENCHIDO MAS SEM NG-VALID
            # Valor existe mas Angular ainda nao validou
            # → Tentar Tab/blur para forcar validacao, mas NAO sobrescrever
            # =====================================================
            if current_value and (not is_valid or is_invalid):
                logger.info(f"    Banco Destino = '{current_value}' (preenchido mas ng-invalid) — forcar blur/validacao...")
                
                # Tab para disparar blur → Angular le value → buscarBancoCodigo
                try:
                    # Focar no campo e dar Tab
                    await self.page.evaluate("""
                    () => {
                        const inp = document.getElementById('bancoDestino');
                        if (!inp) return;
                        inp.focus();
                        inp.dispatchEvent(new Event('focus', { bubbles: true }));
                        inp.dispatchEvent(new Event('input', { bubbles: true }));
                        inp.dispatchEvent(new Event('change', { bubbles: true }));
                        inp.dispatchEvent(new Event('blur', { bubbles: true }));
                        // Angular triggerHandler
                        try {
                            if (window.angular) {
                                const ngEl = angular.element(inp);
                                const ngModel = ngEl.controller('ngModel');
                                if (ngModel) {
                                    ngModel.$setViewValue(inp.value);
                                    ngModel.$commitViewValue();
                                    ngModel.$setDirty();
                                    ngModel.$validate();
                                }
                                const scope = ngEl.scope();
                                if (scope && typeof scope.buscarBancoCodigo === 'function') {
                                    scope.$apply(function() {
                                        scope.buscarBancoCodigo('D', true);
                                    });
                                }
                            }
                        } catch(e) {}
                    }
                    """)
                    await self.page.keyboard.press("Tab")
                    await asyncio.sleep(2)
                except Exception:
                    pass
                
                # Re-check
                recheck = await self.page.evaluate("""
                () => {
                    const inp = document.getElementById('bancoDestino');
                    if (!inp) return null;
                    return { 
                        value: inp.value, 
                        valid: (inp.className || '').includes('ng-valid'),
                        invalid: (inp.className || '').includes('ng-invalid')
                    };
                }
                """)
                if recheck and recheck.get("value"):
                    if recheck.get("valid"):
                        logger.info(f"    Banco Destino = '{recheck['value']}' agora ng-valid — SEGUIR!")
                    else:
                        logger.info(f"    Banco Destino = '{recheck['value']}' (valor presente) — SEGUIR mesmo sem ng-valid!")
                    return True
            
            # =====================================================
            # CASO 3: VAZIO (ng-pristine ng-invalid ng-invalid-required)
            # REGRA SERGIO: "Banco destino nao preenchido → preencher com 318"
            # → PREENCHER COM 318!
            # =====================================================
            if not current_value:
                logger.info("    Banco Destino VAZIO — preenchendo com 318...")
                
                filled = await self._fill_banco_destino_318()
                
                if filled:
                    logger.info("    BANCO DESTINO = 318 PREENCHIDO!")
                    if self.learning:
                        self.learning.learn_strategy("banco_destino_fill_318", True, "campo_vazio_preenchido")
                    return True
                else:
                    logger.error("    FALHA ao preencher Banco Destino com 318!")
                    if self.learning:
                        self.learning.learn_error("banco_destino_fill_318_falha", "campo_vazio", "4_estrategias_falharam", False)
                    return False
            
            # =====================================================
            # CASO 4: Situacao inesperada — logar e seguir
            # =====================================================
            logger.warning(f"    Banco Destino situacao inesperada: value='{current_value}' valid={is_valid} — seguindo...")
            return True
                
        except Exception as e:
            logger.warning(f"    Erro na verificacao Banco Destino: {e}")
            # Em caso de erro, tentar preencher 318 como safety net
            try:
                return await self._fill_banco_destino_318()
            except Exception:
                return False

    async def _fill_uf_beneficio_sao_paulo(self) -> bool:
        """Preenche o campo 'UF do Beneficio' com SAO PAULO.
        
        ESTRUTURA REAL DO CAMPO NO PORTAL BMG:
        - Eh um SELECT dropdown (nao input de texto!)
        - Label "UF do Beneficio:" fica ACIMA
        - Opcao default: "-- Selecione --" (valor vazio)
        - Opcoes sao estados brasileiros: "SAO PAULO", "RIO DE JANEIRO", etc.
        - Pode usar texto sem acento: "SAO PAULO" (nao "SÃO PAULO")
        
        REGRA DO SERGIO: "ele tenta achar SAO PAULO caso nao consiga desiste e segue a vida"
        """
        try:
            logger.info("    [v6.7] Preenchendo UF do Beneficio com SAO PAULO...")
            
            # ESTRATEGIA 1: JS — buscar SELECT perto de label "UF do Beneficio"
            result = await self.page.evaluate("""
            () => {
                // Buscar label "UF do Beneficio"
                const allElements = document.querySelectorAll('label, span, strong, div, p, td, th, legend');
                let targetSelect = null;
                
                for (const el of allElements) {
                    const text = (el.textContent || '').toLowerCase().trim();
                    
                    // Detectar label "UF do Beneficio" (com ou sem acento)
                    const isUfBenef = text.includes('uf do benef') || 
                                      text.includes('uf benefi') ||
                                      text.includes('uf do benefício') ||
                                      text.includes('uf do beneficio') ||
                                      (text.includes('uf') && text.includes('benef') && text.length < 40);
                    
                    if (!isUfBenef) continue;
                    
                    // Encontrou label — buscar SELECT proximo
                    // Tentativa A: Dentro do mesmo container (form-group/col)
                    let container = el.closest('.form-group, [class*="col-"]');
                    if (container) {
                        const selects = container.querySelectorAll('select');
                        for (const sel of selects) {
                            const rect = sel.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0 && !sel.disabled) {
                                targetSelect = sel;
                                break;
                            }
                        }
                    }
                    
                    // Tentativa B: Irmao do label
                    if (!targetSelect) {
                        let next = el.nextElementSibling;
                        for (let i = 0; i < 5 && next; i++) {
                            if (next.tagName === 'SELECT' && !next.disabled) {
                                targetSelect = next;
                                break;
                            }
                            const innerSelect = next.querySelector('select:not([disabled])');
                            if (innerSelect) {
                                const rect = innerSelect.getBoundingClientRect();
                                if (rect.width > 0 && rect.height > 0) {
                                    targetSelect = innerSelect;
                                    break;
                                }
                            }
                            next = next.nextElementSibling;
                        }
                    }
                    
                    // Tentativa C: Subir 2 niveis e buscar
                    if (!targetSelect && el.parentElement) {
                        let p = el.parentElement;
                        for (let level = 0; level < 3 && p; level++) {
                            const sel = p.querySelector('select:not([disabled])');
                            if (sel) {
                                const rect = sel.getBoundingClientRect();
                                if (rect.width > 0 && rect.height > 0) {
                                    targetSelect = sel;
                                    break;
                                }
                            }
                            p = p.parentElement;
                        }
                    }
                    
                    if (targetSelect) break;
                }
                
                // FASE 2: Fallback — buscar SELECT com classes/atributos de UF
                if (!targetSelect) {
                    const selectors = [
                        'select[id*="ufBenef" i]', 'select[id*="uf_benef" i]',
                        'select[id*="ufDobenef" i]', 'select[id*="cdUf" i]',
                        'select[name*="ufBenef" i]', 'select[name*="uf_benef" i]',
                        'select[ng-model*="ufBenef" i]', 'select[ng-model*="uf" i]',
                        'select[formcontrolname*="ufBenef" i]', 'select[formcontrolname*="uf" i]'
                    ];
                    for (const sel of selectors) {
                        const elem = document.querySelector(sel);
                        if (elem && !elem.disabled) {
                            const rect = elem.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) {
                                targetSelect = elem;
                                break;
                            }
                        }
                    }
                }
                
                // FASE 3: Buscar SELECT vermelho/invalido (borda vermelha)
                if (!targetSelect) {
                    const allSelects = document.querySelectorAll('select');
                    for (const sel of allSelects) {
                        if (sel.disabled) continue;
                        const rect = sel.getBoundingClientRect();
                        if (rect.width === 0 || rect.height === 0) continue;
                        
                        const style = window.getComputedStyle(sel);
                        const bc = [style.borderColor, style.borderTopColor, style.borderBottomColor,
                                    style.borderLeftColor, style.borderRightColor].join(' ').toLowerCase();
                        const isRed = bc.includes('255, 0') || bc.includes('220, 53') || bc.includes('red') ||
                                      bc.includes('232, 76') || bc.includes('#dc3545');
                        const classes = sel.className || '';
                        const hasError = /\\b(error|invalid|has-error|is-invalid|ng-invalid)\\b/i.test(classes);
                        
                        // SELECT vermelho + tem opcoes de UF (estados)
                        if (isRed || hasError) {
                            const options = Array.from(sel.options).map(o => o.text.toLowerCase());
                            const hasUfOptions = options.some(o => 
                                o.includes('paulo') || o.includes('janeiro') || 
                                o.includes('minas') || o.includes('bahia') ||
                                o === 'sp' || o === 'rj' || o === 'mg'
                            );
                            if (hasUfOptions) {
                                targetSelect = sel;
                                break;
                            }
                        }
                    }
                }
                
                if (!targetSelect) return { found: false, reason: 'SELECT nao encontrado' };
                
                // SELECIONAR "SAO PAULO" — buscar opcao correta
                const options = targetSelect.options;
                let selectedIndex = -1;
                const searchTerms = ['são paulo', 'sao paulo', 'sp', 's.paulo', 'spaulo'];
                
                for (let i = 0; i < options.length; i++) {
                    const optText = options[i].text.toLowerCase().trim();
                    const optValue = (options[i].value || '').toLowerCase().trim();
                    
                    // Buscar match exato ou parcial
                    for (const term of searchTerms) {
                        if (optText === term || optText.includes(term) || 
                            optValue === term || optValue.includes(term)) {
                            selectedIndex = i;
                            break;
                        }
                    }
                    if (selectedIndex >= 0) break;
                }
                
                // Normalizar e tentar sem acento (NFD → strip combining marks)
                if (selectedIndex < 0) {
                    for (let i = 0; i < options.length; i++) {
                        const normalized = options[i].text.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
                        if (normalized.includes('sao paulo') || normalized === 'sp') {
                            selectedIndex = i;
                            break;
                        }
                    }
                }
                
                if (selectedIndex < 0) {
                    // Listar opcoes para debug
                    const allOpts = Array.from(options).map(o => `${o.value}="${o.text}"`).join(', ');
                    return { found: true, selected: false, reason: 'SAO PAULO nao encontrado nas opcoes', options: allOpts };
                }
                
                // Selecionar a opcao
                targetSelect.selectedIndex = selectedIndex;
                targetSelect.value = options[selectedIndex].value;
                
                // Disparar eventos Angular/Bootstrap
                targetSelect.dispatchEvent(new Event('focus', { bubbles: true }));
                targetSelect.dispatchEvent(new Event('change', { bubbles: true }));
                targetSelect.dispatchEvent(new Event('input', { bubbles: true }));
                targetSelect.dispatchEvent(new Event('blur', { bubbles: true }));
                
                // Se Angular, forcar update
                if (targetSelect.getAttribute('ng-model') || targetSelect.getAttribute('[(ngModel)]') || 
                    targetSelect.getAttribute('formControlName')) {
                    targetSelect.dispatchEvent(new Event('change', { bubbles: true }));
                    targetSelect.dispatchEvent(new Event('input', { bubbles: true }));
                }
                
                return { 
                    found: true, 
                    selected: true, 
                    value: options[selectedIndex].value,
                    text: options[selectedIndex].text,
                    id: targetSelect.id || '',
                    name: targetSelect.name || ''
                };
            }
            """)
            
            if not result or not result.get("found"):
                logger.warning(f"    SELECT UF do Beneficio nao encontrado: {result}")
                return False
            
            if result.get("selected"):
                logger.info(f"    UF do Beneficio = '{result.get('text')}' (valor={result.get('value')}) — SELECIONADO!")
                
                # Clicar fora para Angular validar
                await asyncio.sleep(0.5)
                try:
                    await self.page.keyboard.press("Tab")
                    await asyncio.sleep(0.5)
                except Exception:
                    pass
                try:
                    await self.page.click("body", position={"x": 400, "y": 100})
                except Exception:
                    pass
                await asyncio.sleep(1)
                
                if self.learning:
                    self.learning.learn_strategy("uf_beneficio_fill", True, "sao_paulo")
                return True
            else:
                logger.warning(f"    NAO conseguiu selecionar SAO PAULO: {result.get('reason')}")
                if result.get("options"):
                    logger.info(f"    Opcoes disponiveis: {result.get('options')[:500]}")
                if self.learning:
                    self.learning.learn_error(
                        "uf_beneficio_fill_fail",
                        f"reason={result.get('reason')}",
                        "sao_paulo_nao_encontrado",
                        False
                    )
                return False
                
        except Exception as e:
            logger.error(f"    Erro ao preencher UF do Beneficio: {e}")
            return False

    async def _handle_red_fields(self) -> str:
        """Detecta campos com borda vermelha e tenta resolver automaticamente.
        
        LOGICA v6.7 (REESCRITA COMPLETA):
        ===================================
        ANTES (v6.6 — BUGADA):
        - So detectava INPUTs com borda vermelha
        - Se Banco Destino tinha valor errado (237), NAO detectava (nao era vermelho)
        - Ignorava SELECTs (UF do Beneficio)
        - Tudo que nao era Banco Destino → desistir imediatamente
        
        AGORA (v6.7 — CORRIGIDA):
        - Detecta INPUTs E SELECTs com borda vermelha
        - Classifica campos vermelhos em 3 categorias:
          1. BANCO DESTINO → preenche com 318 (SEMPRE)
          2. UF DO BENEFICIO → tenta "SAO PAULO", se nao achar → desistir
          3. OUTROS → desistir (campo nao resolvivel)
        - NOTA: Banco Destino com valor errado (mas NAO vermelho) eh tratado
          em _always_ensure_banco_destino_318() que roda ANTES deste metodo
        """
        try:
            # JS: Detectar TODOS os campos com borda vermelha na pagina
            # INCLUI: inputs E selects (novo em v6.7)
            red_fields_js = """
            () => {
                const results = [];
                const fields = document.querySelectorAll('input[type="text"], input[type="number"], input:not([type]), select');
                
                for (const field of fields) {
                    const rect = field.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) continue;
                    
                    const style = window.getComputedStyle(field);
                    const borderColor = style.borderColor || '';
                    const borderTopColor = style.borderTopColor || '';
                    const borderBottomColor = style.borderBottomColor || '';
                    const outlineColor = style.outlineColor || '';
                    
                    const allColors = [borderColor, borderTopColor, borderBottomColor, outlineColor].join(' ').toLowerCase();
                    
                    const isRed = /rgb\\(\\s*2[0-5]\\d\\s*,\\s*[0-6]?\\d\\s*,\\s*[0-6]?\\d\\s*\\)/.test(allColors) ||
                                  /rgb\\(\\s*2[0-5]\\d\\s*,\\s*[0-9]{1,2}\\s*,\\s*[0-9]{1,2}\\s*\\)/.test(allColors) ||
                                  allColors.includes('red') ||
                                  allColors.includes('rgb(255, 0, 0)') ||
                                  allColors.includes('rgb(220, 53, 69)') ||
                                  allColors.includes('rgb(255, 69, 0)') ||
                                  allColors.includes('rgb(232, 76, 61)') ||
                                  allColors.includes('#ff0000') ||
                                  allColors.includes('#dc3545') ||
                                  allColors.includes('#e84c3d');
                    
                    const classes = field.className || '';
                    const hasErrorClass = /\\b(error|invalid|has-error|is-invalid|ng-invalid|required-error|campo-obrigatorio)\\b/i.test(classes);
                    
                    const parent = field.parentElement;
                    const parentClasses = parent ? (parent.className || '') : '';
                    const parentHasError = /\\b(has-error|is-invalid|error|required)\\b/i.test(parentClasses);
                    
                    const inlineStyle = field.getAttribute('style') || '';
                    const hasRedInline = /border.*?(red|#f|rgb\\(2[0-5])/i.test(inlineStyle);
                    
                    if (isRed || hasErrorClass || parentHasError || hasRedInline) {
                        let fieldName = '';
                        
                        const id = field.id;
                        if (id) {
                            const label = document.querySelector('label[for="' + id + '"]');
                            if (label) fieldName = label.textContent.trim();
                        }
                        
                        if (!fieldName) {
                            const prevSibling = field.previousElementSibling;
                            if (prevSibling && prevSibling.tagName === 'LABEL') {
                                fieldName = prevSibling.textContent.trim();
                            }
                        }
                        if (!fieldName) {
                            let p = field.parentElement;
                            for (let i = 0; i < 4 && p; i++) {
                                const labels = p.querySelectorAll('label, span.control-label, .form-label, strong');
                                for (const lbl of labels) {
                                    const t = lbl.textContent.trim();
                                    if (t.length > 2 && t.length < 50) {
                                        fieldName = t;
                                        break;
                                    }
                                }
                                if (fieldName) break;
                                p = p.parentElement;
                            }
                        }
                        
                        if (!fieldName) fieldName = field.placeholder || field.name || field.id || 'unknown';
                        
                        // Normalizar nome para classificacao
                        const fnLower = fieldName.toLowerCase();
                        const fnNorm = fnLower.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '');
                        const idLower = (field.id || '').toLowerCase();
                        const nameLower = (field.name || '').toLowerCase();
                        
                        const isBancoDestino = /banco.?destino/i.test(fnLower) || 
                                              /banco.?destino/i.test(idLower) ||
                                              /banco.?destino/i.test(nameLower) ||
                                              /bancodestino/i.test(idLower) ||
                                              /cdBancoDestino/i.test(idLower) ||
                                              /bancoDest/i.test(nameLower);
                        
                        // NOVO v6.7: Detectar UF do Beneficio (SELECT dropdown)
                        const isUfBeneficio = (field.tagName === 'SELECT') && (
                            fnNorm.includes('uf') && (fnNorm.includes('benef') || fnNorm.includes('beneficio')) ||
                            idLower.includes('uf') && (idLower.includes('benef') || idLower.includes('beneficio')) ||
                            nameLower.includes('uf') && (nameLower.includes('benef') || nameLower.includes('beneficio')) ||
                            fnNorm.includes('uf do benef') ||
                            // Fallback: SELECT vermelho com opcoes de estados
                            (function() {
                                if (field.tagName !== 'SELECT') return false;
                                const opts = Array.from(field.options).map(o => o.text.toLowerCase());
                                return opts.some(o => o.includes('paulo') || o.includes('janeiro') || o.includes('minas'));
                            })()
                        );
                        
                        results.push({
                            fieldName: fieldName.replace(/[:\\*]/g, '').trim(),
                            value: field.value || '',
                            tagName: field.tagName,
                            id: field.id || '',
                            name: field.name || '',
                            borderColor: borderColor,
                            classes: classes,
                            isBancoDestino: isBancoDestino,
                            isUfBeneficio: isUfBeneficio,
                            isSelect: field.tagName === 'SELECT'
                        });
                    }
                }
                return results;
            }
            """
            
            red_fields = await self.page.evaluate(red_fields_js)
            
            if not red_fields:
                logger.info("  Nenhum campo vermelho detectado — OK")
                return "ok"
            
            logger.info(f"  {len(red_fields)} campo(s) vermelho(s) detectado(s):")
            for rf in red_fields:
                tipo = "BANCO_DESTINO" if rf.get("isBancoDestino") else ("UF_BENEFICIO" if rf.get("isUfBeneficio") else "OUTRO")
                logger.info(f"    - '{rf['fieldName']}' [{tipo}] (tag={rf['tagName']}, id={rf['id']}, valor='{rf['value']}')")
            
            # ============================================
            # CLASSIFICAR campos vermelhos em 3 categorias
            # ============================================
            banco_destino_fields = [f for f in red_fields if f.get("isBancoDestino")]
            uf_beneficio_fields = [f for f in red_fields if f.get("isUfBeneficio")]
            other_red_fields = [f for f in red_fields if not f.get("isBancoDestino") and not f.get("isUfBeneficio")]
            
            fields_fixed = 0
            fields_failed = []
            
            # ============================================
            # PASSO 1: Banco Destino → 318 (SEMPRE)
            # ============================================
            if banco_destino_fields:
                logger.info("  >>> [PASSO 1] Banco Destino em vermelho — preenchendo com 318...")
                filled = await self._fill_banco_destino_318()
                if filled:
                    logger.info("  >>> Banco Destino = 318 — CORRIGIDO!")
                    fields_fixed += 1
                else:
                    logger.error("  >>> FALHA ao preencher Banco Destino!")
                    fields_failed.append("Banco Destino")
            
            # ============================================
            # PASSO 2: UF do Beneficio → SAO PAULO
            # ============================================
            if uf_beneficio_fields:
                logger.info("  >>> [PASSO 2] UF do Beneficio em vermelho — tentando SAO PAULO...")
                uf_filled = await self._fill_uf_beneficio_sao_paulo()
                if uf_filled:
                    logger.info("  >>> UF do Beneficio = SAO PAULO — CORRIGIDO!")
                    fields_fixed += 1
                else:
                    logger.warning("  >>> NAO conseguiu preencher UF do Beneficio — marcando como falha")
                    fields_failed.append("UF do Beneficio")
            
            # ============================================
            # PASSO 3: Aguardar e re-verificar
            # ============================================
            if fields_fixed > 0:
                logger.info(f"  {fields_fixed} campo(s) corrigido(s) — aguardando validacao...")
                await asyncio.sleep(1)  # v6.8 TURBO
                
                # Re-verificar campos vermelhos
                red_fields_after = await self.page.evaluate(red_fields_js)
                remaining = red_fields_after or []
                
                # Filtrar: remover os que acabamos de corrigir
                still_red = []
                for rf in remaining:
                    if rf.get("isBancoDestino"):
                        # Banco Destino ainda vermelho? Pode ser que Angular nao validou ainda
                        logger.info(f"    Re-check: Banco Destino ainda vermelho (valor='{rf['value']}')")
                        if rf.get("value") == "318":
                            logger.info("    Valor eh 318 — aguardando Angular validar (borda pode sumir em breve)")
                            continue  # Nao contar como falha
                        still_red.append(rf)
                    elif rf.get("isUfBeneficio"):
                        # UF ainda vermelho?
                        if rf.get("value") and rf.get("value") != "" and "selecione" not in rf.get("value", "").lower():
                            logger.info(f"    Re-check: UF preenchido com '{rf['value']}' — aguardando validacao")
                            continue
                        still_red.append(rf)
                    else:
                        still_red.append(rf)
                
                if not still_red and not fields_failed:
                    logger.info("  >>> TODOS os campos vermelhos resolvidos!")
                    if self.learning:
                        self.learning.learn_strategy("red_fields_all_fixed", True, f"fixed_{fields_fixed}")
                    return "banco_destino_filled"
                
                if still_red:
                    field_names = [f['fieldName'] for f in still_red]
                    logger.warning(f"  Campos vermelhos restantes: {field_names}")
                    other_red_fields = still_red  # Substituir lista para tratamento abaixo
            
            # ============================================
            # PASSO 4: Campos nao resolviveis → DESISTIR
            # ============================================
            unfixable = other_red_fields + [{"fieldName": f} for f in fields_failed]
            
            if unfixable:
                field_names = [f.get('fieldName', f) for f in unfixable]
                logger.warning(f"  CAMPOS VERMELHOS NAO RESOLVIVEIS: {field_names}")
                logger.warning("  >>> DECISAO: DESISTIR do cliente (campos obrigatorios faltando)")
                
                if self.learning:
                    for f in unfixable:
                        fname = f.get('fieldName', str(f))
                        self.learning.learn_error(
                            "red_field_unresolvable",
                            f"campo={fname}",
                            "skip_client",
                            True
                        )
                return "skip_client"
            
            # Se chegou aqui: tudo foi resolvido
            return "banco_destino_filled" if fields_fixed > 0 else "ok"
            
        except Exception as e:
            logger.warning(f"  Erro ao verificar campos vermelhos: {e}")
            return "ok"

    async def _fill_banco_destino_318(self) -> bool:
        """Preenche o campo 'Banco Destino' com 318 e ESPERA ng-valid.
        
        v7.0 REESCRITO: 4 estrategias escalonadas para vencer AngularJS.
        
        DIAGNOSTICO DO HTML (screenshot Sergio):
          class="form-control ng-pristine ng-invalid ng-invalid-required ng-touched"
          ng-model="beneficio.bancoDestino.id"
          ng-change="buscarBancoCodigo('D', true)"
          ng-model-options="{ updateOn: 'blur' }"
        
        PROBLEMA RAIZ (v6.9): O JS anterior fazia inp.value = '318' + dispatchEvent('input')
        mas AngularJS 1.x NAO reage a eventos nativos DOM — ele precisa do $scope.$apply().
        O ng-pristine na screenshot PROVA que Angular nunca reconheceu a alteracao.
        
        SOLUCAO v7.0 — 4 estrategias escalonadas:
          EST.1: Angular $scope injection (forcar ngModel via angular.element)
          EST.2: Playwright .fill() + .type() (simula digitacao real)
          EST.3: Playwright .click() + keyboard.type() (mais humano)
          EST.4: Triple click + selectAll + type (nuclear)
        
        Apos CADA estrategia: Tab (blur) + polling ng-valid (20x250ms = 5s)
        
        REGRA ABSOLUTA: BANCO DESTINO EH SEMPRE 318, SEMPRE!
        """
        try:
            logger.info("    [v7.0] Preenchendo #bancoDestino com 318...")
            
            strategies_tried = []
            
            for strategy_num in range(1, 5):
                
                # ============================================================
                # ESTRATEGIA 1: Angular $scope injection
                # Forca o AngularJS a reconhecer o valor via angular.element()
                # Isso muda ng-pristine → ng-dirty e dispara ng-change
                # ============================================================
                if strategy_num == 1:
                    logger.info("    [EST.1] Angular $scope injection...")
                    strategies_tried.append("angular_scope")
                    
                    fill_result = await self.page.evaluate("""
                    () => {
                        const inp = document.getElementById('bancoDestino');
                        if (!inp) return { found: false, reason: 'getElementById falhou' };
                        
                        // Passo 1: Limpar e setar valor no DOM
                        inp.focus();
                        inp.value = '318';
                        
                        // Passo 2: ANGULAR INJECTION — o segredo!
                        // angular.element(inp).val('318').triggerHandler('input')
                        // Isso forca o $scope a atualizar o ng-model
                        let angularUsed = false;
                        try {
                            if (window.angular) {
                                const ngEl = angular.element(inp);
                                const scope = ngEl.scope();
                                const ngModel = ngEl.controller('ngModel');
                                
                                if (ngModel) {
                                    // Forcar viewValue + modelValue via ngModel controller
                                    ngModel.$setViewValue('318');
                                    ngModel.$commitViewValue();
                                    ngModel.$setDirty();
                                    ngModel.$setTouched();
                                    ngModel.$validate();
                                    angularUsed = true;
                                } else if (scope) {
                                    // Fallback: setar direto no scope
                                    // ng-model="beneficio.bancoDestino.id"
                                    try {
                                        scope.$apply(function() {
                                            scope.beneficio = scope.beneficio || {};
                                            scope.beneficio.bancoDestino = scope.beneficio.bancoDestino || {};
                                            scope.beneficio.bancoDestino.id = '318';
                                        });
                                        angularUsed = true;
                                    } catch(e) {
                                        // $apply pode dar erro se ja em $digest
                                        try {
                                            scope.beneficio.bancoDestino.id = '318';
                                            scope.$digest();
                                            angularUsed = true;
                                        } catch(e2) {}
                                    }
                                }
                                
                                // Disparar ng-change manualmente: buscarBancoCodigo('D', true)
                                if (scope && typeof scope.buscarBancoCodigo === 'function') {
                                    try {
                                        scope.$apply(function() {
                                            scope.buscarBancoCodigo('D', true);
                                        });
                                    } catch(e) {
                                        try { scope.buscarBancoCodigo('D', true); } catch(e2) {}
                                    }
                                }
                            }
                        } catch(e) { /* angular nao disponivel */ }
                        
                        // Passo 3: Disparar eventos nativos tambem (belt and suspenders)
                        inp.dispatchEvent(new Event('input', { bubbles: true }));
                        inp.dispatchEvent(new Event('change', { bubbles: true }));
                        inp.dispatchEvent(new Event('blur', { bubbles: true }));
                        
                        return {
                            found: true,
                            method: angularUsed ? 'angular_scope_injection' : 'dom_events_only',
                            value: inp.value,
                            classes: inp.className.substring(0, 100),
                            angularUsed: angularUsed
                        };
                    }
                    """)
                    
                    if fill_result and fill_result.get("found"):
                        logger.info(
                            f"    EST.1: method={fill_result.get('method')} | "
                            f"value='{fill_result.get('value')}' | "
                            f"angular={fill_result.get('angularUsed')}"
                        )
                
                # ============================================================
                # ESTRATEGIA 2: Playwright .fill() — simula digitacao nativa
                # Playwright internamente faz: focus + selectAll + input events
                # Isso pode ser suficiente para AngularJS pegar o valor no blur
                # ============================================================
                elif strategy_num == 2:
                    logger.info("    [EST.2] Playwright fill() + type()...")
                    strategies_tried.append("playwright_fill")
                    
                    try:
                        element = await self.page.query_selector("#bancoDestino")
                        if element and await element.is_visible():
                            # .fill() faz clear + set value + dispatch input/change
                            await element.fill("")
                            await asyncio.sleep(0.1)
                            # .type() simula teclas reais uma por uma
                            await element.type("318", delay=50)
                            logger.info("    EST.2: Playwright fill+type OK")
                        else:
                            logger.info("    EST.2: #bancoDestino nao visivel")
                    except Exception as e:
                        logger.info(f"    EST.2: falhou: {e}")
                
                # ============================================================
                # ESTRATEGIA 3: Click fisico + keyboard real
                # Mais "humano" — click no campo, selectAll, delete, type
                # ============================================================
                elif strategy_num == 3:
                    logger.info("    [EST.3] Click fisico + keyboard.type()...")
                    strategies_tried.append("click_keyboard")
                    
                    try:
                        element = await self.page.query_selector("#bancoDestino")
                        if element and await element.is_visible():
                            # Click fisico no campo
                            await element.click()
                            await asyncio.sleep(0.2)
                            # Ctrl+A para selecionar tudo
                            await self.page.keyboard.press("Control+a")
                            await asyncio.sleep(0.05)
                            # Delete para limpar
                            await self.page.keyboard.press("Delete")
                            await asyncio.sleep(0.05)
                            # Digitar 318 via keyboard real
                            await self.page.keyboard.type("318", delay=60)
                            logger.info("    EST.3: Click + keyboard OK")
                        else:
                            logger.info("    EST.3: #bancoDestino nao visivel")
                    except Exception as e:
                        logger.info(f"    EST.3: falhou: {e}")
                
                # ============================================================
                # ESTRATEGIA 4: Nuclear — triple-click + preencher + todos eventos
                # ============================================================
                elif strategy_num == 4:
                    logger.info("    [EST.4] Triple-click nuclear + todos eventos...")
                    strategies_tried.append("nuclear_triple_click")
                    
                    try:
                        element = await self.page.query_selector("#bancoDestino")
                        if element and await element.is_visible():
                            # Triple click seleciona todo texto
                            await element.click(click_count=3)
                            await asyncio.sleep(0.2)
                            # Type sobrescreve seleção
                            await self.page.keyboard.type("318", delay=80)
                            await asyncio.sleep(0.1)
                            
                            # Forcar TODOS os eventos possiveis
                            await self.page.evaluate("""
                            () => {
                                const inp = document.getElementById('bancoDestino');
                                if (!inp) return;
                                // Belt and suspenders: todos eventos
                                ['input', 'change', 'keyup', 'blur'].forEach(evt => {
                                    inp.dispatchEvent(new Event(evt, { bubbles: true }));
                                });
                                // Angular triggerHandler
                                try {
                                    if (window.angular) {
                                        angular.element(inp).triggerHandler('input');
                                        angular.element(inp).triggerHandler('change');
                                        angular.element(inp).triggerHandler('blur');
                                    }
                                } catch(e) {}
                            }
                            """)
                            logger.info("    EST.4: Nuclear triple-click OK")
                        else:
                            logger.info("    EST.4: #bancoDestino nao visivel")
                    except Exception as e:
                        logger.info(f"    EST.4: falhou: {e}")
                
                # ============================================================
                # APOS CADA ESTRATEGIA: Tab (blur) + polling ng-valid
                # updateOn: 'blur' → Angular le inp.value SOMENTE no blur
                # Apos blur → ng-change dispara buscarBancoCodigo('D', true)
                # Apos API retornar → ng-invalid vira ng-valid
                # ============================================================
                logger.info(f"    Tab (blur) apos EST.{strategy_num}...")
                
                try:
                    # Tab para tirar foco (dispara blur → Angular le value)
                    await self.page.keyboard.press("Tab")
                except Exception:
                    pass
                
                await asyncio.sleep(0.5)  # Dar tempo pro blur propagar
                
                # Polling ng-valid (20x250ms = 5s max)
                ng_valid = False
                for wait_i in range(20):
                    await asyncio.sleep(0.25)
                    check = await self.page.evaluate("""
                    () => {
                        const inp = document.getElementById('bancoDestino');
                        if (!inp) return { exists: false };
                        const classes = inp.className || '';
                        
                        // Verificar campo Nome ao lado (API retornou nome do banco)
                        let nomeBanco = '';
                        let p = inp.parentElement;
                        for (let i = 0; i < 6 && p; i++) {
                            const inputs = p.querySelectorAll('input');
                            for (const other of inputs) {
                                if (other !== inp && other.value && other.value.length > 2 
                                    && other.id !== 'bancoOrigem' && other.id !== inp.id) {
                                    nomeBanco = other.value;
                                    break;
                                }
                            }
                            if (nomeBanco) break;
                            p = p.parentElement;
                        }
                        
                        return {
                            exists: true,
                            value: inp.value,
                            ngValid: classes.includes('ng-valid'),
                            ngInvalid: classes.includes('ng-invalid'),
                            ngDirty: classes.includes('ng-dirty'),
                            ngPristine: classes.includes('ng-pristine'),
                            nomeBanco: nomeBanco,
                            classes: classes.substring(0, 100)
                        };
                    }
                    """)
                    
                    if not check or not check.get("exists"):
                        continue
                    
                    # SUCESSO: ng-valid confirmado
                    if check.get("ngValid") and not check.get("ngInvalid"):
                        ng_valid = True
                        nome = check.get("nomeBanco", "")
                        logger.info(
                            f"    EST.{strategy_num} SUCESSO! ng-valid em {(wait_i + 1) * 250}ms | "
                            f"value='{check.get('value')}' | banco='{nome}' | "
                            f"dirty={check.get('ngDirty')}"
                        )
                        break
                    
                    # SUCESSO parcial: Nome do banco preenchido (API retornou)
                    if check.get("nomeBanco") and check.get("value") == "318":
                        ng_valid = True
                        logger.info(
                            f"    EST.{strategy_num} SUCESSO (via nomeBanco)! "
                            f"'{check['nomeBanco']}' em {(wait_i + 1) * 250}ms"
                        )
                        break
                    
                    # DEBUG: log progresso a cada 1s
                    if (wait_i + 1) % 4 == 0:
                        logger.info(
                            f"    ... polling {(wait_i + 1) * 250}ms: "
                            f"value='{check.get('value', '')}' "
                            f"pristine={check.get('ngPristine')} "
                            f"invalid={check.get('ngInvalid')} "
                            f"classes='{check.get('classes', '')[:60]}'"
                        )
                
                # Se ng-valid confirmado, parar de tentar estrategias
                if ng_valid:
                    break
                
                # Se valor esta no campo mas ng-valid nao veio, tentar blur JS extra
                value_check = await self.page.evaluate("""
                    () => { 
                        const inp = document.getElementById('bancoDestino'); 
                        return inp ? inp.value : ''; 
                    }
                """)
                if value_check == "318":
                    logger.info(f"    EST.{strategy_num}: valor 318 presente mas ng-valid nao veio — tentando blur JS...")
                    await self.page.evaluate("""
                    () => {
                        const inp = document.getElementById('bancoDestino');
                        if (!inp) return;
                        inp.blur();
                        inp.dispatchEvent(new Event('blur', { bubbles: true }));
                        // Forcar Angular digest
                        try {
                            if (window.angular) {
                                const scope = angular.element(inp).scope();
                                if (scope) {
                                    scope.$apply(function() {
                                        scope.buscarBancoCodigo && scope.buscarBancoCodigo('D', true);
                                    });
                                }
                            }
                        } catch(e) {}
                    }
                    """)
                    await asyncio.sleep(2)
                    
                    # Re-check
                    recheck = await self.page.evaluate("""
                    () => {
                        const inp = document.getElementById('bancoDestino');
                        if (!inp) return null;
                        return { 
                            value: inp.value, 
                            valid: (inp.className || '').includes('ng-valid'),
                            invalid: (inp.className || '').includes('ng-invalid')
                        };
                    }
                    """)
                    if recheck and recheck.get("valid") and not recheck.get("invalid"):
                        ng_valid = True
                        logger.info(f"    EST.{strategy_num}: ng-valid CONFIRMADO apos blur JS extra!")
                        break
                
                logger.warning(f"    EST.{strategy_num} NAO conseguiu ng-valid — tentando proxima...")
            
            # ============================================================
            # RESULTADO FINAL
            # ============================================================
            if ng_valid:
                logger.info(f"    Banco Destino = 318 OK! (estrategias: {', '.join(strategies_tried)})")
                return True
            
            # Mesmo sem ng-valid, verificar se valor esta la
            final_value = await self.page.evaluate("""
                () => { const inp = document.getElementById('bancoDestino'); return inp ? inp.value : ''; }
            """)
            if final_value == "318":
                logger.warning(
                    f"    Banco Destino = 318 NO CAMPO mas sem ng-valid. "
                    f"Estrategias tentadas: {', '.join(strategies_tried)}. "
                    f"Prosseguindo mesmo assim..."
                )
                return True
            
            logger.error(
                f"    FALHA: Banco Destino NAO preenchido! "
                f"value='{final_value}' | estrategias: {', '.join(strategies_tried)}"
            )
            return False
            
        except Exception as e:
            logger.error(f"    Erro ao preencher Banco Destino: {e}")
            return False

    async def _check_simular_enabled(self) -> bool:
        """(v7.3) Verifica se SIMULAR esta habilitado — usa ID exato primeiro."""
        # v7.3: PRIORIDADE — ID exato do portal BMG
        try:
            btn = await self.page.query_selector("#bt-sim-identificacao-simular")
            if btn:
                disabled = await btn.get_attribute("disabled")
                if disabled is not None:
                    return False
                is_visible = await btn.is_visible()
                is_enabled = await btn.is_enabled()
                return is_visible and is_enabled
        except Exception:
            pass
        
        # Fallback: seletores genericos
        simular_selectors = [
            "button:has-text('Simular')",
            "button.btn:has-text('Simular')",
            ".btn-warning:has-text('Simular')",
            "input[value='Simular']",
        ]
        
        for sel in simular_selectors:
            try:
                element = await self.page.query_selector(sel)
                if element:
                    disabled = await element.get_attribute("disabled")
                    if disabled is not None:
                        return False
                    is_visible = await element.is_visible()
                    is_enabled = await element.is_enabled()
                    return is_visible and is_enabled
            except Exception:
                continue
        
        # Fallback: Vision API
        logger.info("  Usando Vision API para verificar SIMULAR...")
        screenshot = await self.page.screenshot()
        self.vision_calls += 1
        return await self.vision.check_simular_button(screenshot)

    # =========================================================================
    # EXTRACAO DE PRODUTOS — v7.0 DOM-FIRST (Gemini XPaths)
    # =========================================================================

    async def _extract_products_dom(self) -> List[ProductInfo]:
        """v7.0: Extrai produtos via DOM/JS — ZERO custo, ~5ms, precisao cirurgica.
        
        Usa seletores confirmados pelo Gemini:
        - #simulacao-2 container principal
        - .panel-heading-oferta para blocos de produtos
        - col-sm-3 para colunas de valores
        - <strong> para nomes de produtos e valores
        
        Retorna lista de ProductInfo ou [] se DOM falhar.
        """
        try:
            logger.info("  [DOM] Extraindo produtos via JavaScript...")
            
            # JavaScript que varre TODA a estrutura de ofertas do portal BMG
            # Baseado na analise do Gemini dos XPaths exatos
            js_extract = """
            () => {
                const products = [];
                
                // ====================================================
                // ESTRATEGIA 1: Blocos .panel-heading-oferta (principal)
                // Cada produto tem um bloco com icone + nome + valor
                // ====================================================
                const panels = document.querySelectorAll('.panel-heading-oferta, [class*="panel-heading-oferta"]');
                
                if (panels.length > 0) {
                    panels.forEach(panel => {
                        try {
                            // Subir ate o container pai do produto (row ou panel)
                            const row = panel.closest('.row, .panel, [class*="oferta"]') || panel.parentElement;
                            if (!row) return;
                            
                            // NOME: <strong> dentro do bloco de titulo
                            // Ex: "Credito na Conta", "Antecipacao em Conta", "Cartao BMG"
                            const strongs = row.querySelectorAll('strong');
                            let nome = '';
                            let valor = '';
                            
                            for (const s of strongs) {
                                const txt = s.textContent.trim();
                                // Nome do produto: texto sem numeros no inicio
                                if (!nome && txt.length > 3 && !/^\\d/.test(txt) && !/^R\\$/.test(txt) && !/^em /.test(txt.toLowerCase())) {
                                    nome = txt;
                                }
                                // Valor: padrao brasileiro "1.234,56" ou "Somente debito"
                                if (!valor && /\\d{1,3}(?:\\.\\d{3})*,\\d{2}/.test(txt)) {
                                    valor = txt.match(/\\d{1,3}(?:\\.\\d{3})*,\\d{2}/)[0];
                                }
                            }
                            
                            // SUB-NOME: <p> ou <small> logo apos o nome
                            let subNome = '';
                            const pTags = row.querySelectorAll('p, small, .text-muted, [class*="subtitle"]');
                            for (const p of pTags) {
                                const pText = p.textContent.trim();
                                if (pText.length > 2 && pText.length < 80 && pText !== nome && !/\\d{1,3}\\.\\d{3},\\d{2}/.test(pText)) {
                                    subNome = pText;
                                    break;
                                }
                            }
                            
                            // VALOR + PARCELAS: colunas col-sm-3 ou similar
                            let parcelas = '';
                            const cols = row.querySelectorAll('.col-sm-3, .col-md-3, .col-sm-2, [class*="col-"]');
                            for (const col of cols) {
                                const colText = col.textContent.trim();
                                // Procurar valor se ainda nao achou
                                if (!valor) {
                                    const valMatch = colText.match(/(\\d{1,3}(?:\\.\\d{3})*,\\d{2})/);
                                    if (valMatch) valor = valMatch[1];
                                }
                                // Procurar parcelas: "em Nx de Y"
                                const parcMatch = colText.match(/em\\s+\\d+x\\s+de\\s+\\d{1,3}(?:\\.\\d{3})*,\\d{2}/i);
                                if (parcMatch) parcelas = parcMatch[0];
                                // "Somente debito" para Cartao BMG
                                if (!valor && /somente\\s+d[eé]bito/i.test(colText)) {
                                    valor = 'Somente debito';
                                }
                            }
                            
                            // Se nao achou parcelas nas colunas, buscar no texto geral
                            if (!parcelas) {
                                const rowText = row.textContent;
                                const parcFallback = rowText.match(/em\\s+\\d+x\\s+de\\s+\\d{1,3}(?:\\.\\d{3})*,\\d{2}/i);
                                if (parcFallback) parcelas = parcFallback[0];
                            }
                            
                            if (nome) {
                                products.push({
                                    nome: nome,
                                    sub_nome: subNome,
                                    valor: valor || '',
                                    parcelas: parcelas || '',
                                    method: 'panel-heading-oferta'
                                });
                            }
                        } catch(e) { /* skip broken panel */ }
                    });
                }
                
                // ====================================================
                // ESTRATEGIA 2: Container #simulacao-2 (fallback)
                // Se panels nao encontrou, buscar dentro do container de simulacao
                // ====================================================
                if (products.length === 0) {
                    const container = document.querySelector('#simulacao-2, #simulacao, [id*="simulacao"]');
                    if (container) {
                        // Buscar todos os <strong> que sao nomes de produtos conhecidos
                        const knownProducts = [
                            'credito na conta', 'antecipacao em conta', 'antecipação em conta',
                            'cartao bmg', 'cartão bmg', 'cnc', 'super conta',
                            'saque complementar', 'credito consignado', 'crédito na conta',
                            'crédito consignado', 'empréstimo consignado', 'emprestimo consignado'
                        ];
                        
                        const allStrongs = container.querySelectorAll('strong');
                        for (const strong of allStrongs) {
                            const txt = strong.textContent.trim();
                            const txtLower = txt.toLowerCase();
                            
                            const isProduct = knownProducts.some(kp => txtLower.includes(kp));
                            if (!isProduct) continue;
                            
                            // Subir 3 niveis para pegar o bloco completo
                            let block = strong;
                            for (let i = 0; i < 4; i++) {
                                if (block.parentElement) block = block.parentElement;
                            }
                            
                            const blockText = block.textContent;
                            
                            // Extrair valor
                            let valor = '';
                            const valMatch = blockText.match(/(\\d{1,3}(?:\\.\\d{3})*,\\d{2})/);
                            if (valMatch) valor = valMatch[1];
                            if (!valor && /somente\\s+d[eé]bito/i.test(blockText)) valor = 'Somente debito';
                            
                            // Extrair parcelas
                            let parcelas = '';
                            const parcMatch = blockText.match(/em\\s+\\d+x\\s+de\\s+\\d{1,3}(?:\\.\\d{3})*,\\d{2}/i);
                            if (parcMatch) parcelas = parcMatch[0];
                            
                            // Sub-nome
                            let subNome = '';
                            const nextP = strong.parentElement ? strong.parentElement.querySelector('p, small') : null;
                            if (nextP) subNome = nextP.textContent.trim();
                            
                            products.push({
                                nome: txt,
                                sub_nome: subNome,
                                valor: valor,
                                parcelas: parcelas,
                                method: 'simulacao-container'
                            });
                        }
                    }
                }
                
                // ====================================================
                // ESTRATEGIA 3: Busca global por nomes de produto (ultimo recurso DOM)
                // ====================================================
                if (products.length === 0) {
                    const bodyText = document.body.innerText;
                    const productPatterns = [
                        { regex: /Cr[eé]dito\\s+na\\s+Conta/gi, name: 'Credito na Conta' },
                        { regex: /Antecipa[çc][aã]o\\s+em\\s+Conta/gi, name: 'Antecipacao em Conta' },
                        { regex: /Cart[aã]o\\s+BMG/gi, name: 'Cartao BMG' },
                        { regex: /Saque\\s+Complementar/gi, name: 'Saque Complementar' },
                    ];
                    
                    for (const pp of productPatterns) {
                        if (pp.regex.test(bodyText)) {
                            // Achar o elemento DOM que contem esse texto
                            const walker = document.createTreeWalker(
                                document.body, NodeFilter.SHOW_TEXT,
                                { acceptNode: n => pp.regex.test(n.textContent) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT }
                            );
                            const textNode = walker.nextNode();
                            if (!textNode) continue;
                            
                            // Reset regex lastIndex
                            pp.regex.lastIndex = 0;
                            
                            let block = textNode.parentElement;
                            for (let i = 0; i < 5; i++) {
                                if (block && block.parentElement) block = block.parentElement;
                            }
                            
                            if (!block) continue;
                            const blockText = block.textContent;
                            
                            let valor = '';
                            const vm = blockText.match(/(\\d{1,3}(?:\\.\\d{3})*,\\d{2})/);
                            if (vm) valor = vm[1];
                            if (!valor && /somente\\s+d[eé]bito/i.test(blockText)) valor = 'Somente debito';
                            
                            let parcelas = '';
                            const pm = blockText.match(/em\\s+\\d+x\\s+de\\s+\\d{1,3}(?:\\.\\d{3})*,\\d{2}/i);
                            if (pm) parcelas = pm[0];
                            
                            products.push({
                                nome: pp.name,
                                sub_nome: '',
                                valor: valor,
                                parcelas: parcelas,
                                method: 'global-regex-dom'
                            });
                        }
                    }
                }
                
                // ====================================================
                // EXTRA: Capturar dados globais (Credito Selecionado, Total)
                // ====================================================
                let creditoSelecionado = '';
                let creditoTotal = '';
                
                const allText = document.body.innerText;
                const selMatch = allText.match(/Cr[eé]dito\\s+Selecionado[:\\s]*(\\d{1,3}(?:\\.\\d{3})*,\\d{2})/i);
                if (selMatch) creditoSelecionado = selMatch[1];
                
                const totMatch = allText.match(/Cr[eé]dito\\s+Total\\s+Dispon[ií]vel[:\\s]*(\\d{1,3}(?:\\.\\d{3})*,\\d{2})/i);
                if (totMatch) creditoTotal = totMatch[1];
                
                return {
                    products: products,
                    credito_selecionado: creditoSelecionado,
                    credito_total: creditoTotal,
                    method_used: products.length > 0 ? products[0].method : 'none',
                    total_found: products.length
                };
            }
            """
            
            result = await self.page.evaluate(js_extract)
            
            if not result or not result.get("products"):
                logger.info("  [DOM] Nenhum produto encontrado via DOM")
                return []
            
            products = []
            dom_products = result["products"]
            credit_sel = result.get("credito_selecionado", "")
            credit_tot = result.get("credito_total", "")
            method = result.get("method_used", "unknown")
            
            logger.info(f"  [DOM] {len(dom_products)} produto(s) via {method}")
            if credit_sel:
                logger.info(f"  [DOM] Credito Selecionado: {credit_sel}")
            if credit_tot:
                logger.info(f"  [DOM] Credito Total Disponivel: {credit_tot}")
            
            for p in dom_products:
                nome = p.get("nome", "").strip()
                sub = p.get("sub_nome", "").strip()
                full = f"{nome} - {sub}" if sub else nome
                valor = p.get("valor", "").strip()
                parcelas = p.get("parcelas", "").strip()
                valor_fmt = f"{valor} {parcelas}".strip() if valor else ""
                
                products.append(ProductInfo(
                    nome=nome, sub_nome=sub, full_name=full,
                    valor=valor, parcelas=parcelas,
                    valor_formatado=valor_fmt,
                ))
                logger.info(f"    [DOM] {full}: {valor_fmt or 'Sem valor'}")
            
            return products
            
        except Exception as e:
            logger.warning(f"  [DOM] Falha na extracao DOM: {e}")
            return []

    async def _extract_products(self) -> List[ProductInfo]:
        """v7.0: Extrai produtos — DOM PRIMEIRO (gratis/5ms), Vision AI fallback.
        
        Hierarquia:
        1. DOM/JS (page.evaluate) — 0 custo, ~5ms, seletores Gemini
        2. Vision AI (GPT-4o) — $0.01-0.03, ~3-5s, screenshot
        3. Regex (page text) — 0 custo, ~10ms, fallback basico
        """
        products = []
        
        try:
            # ==========================================
            # ESTRATEGIA 1: DOM (v7.0 — PRINCIPAL)
            # Zero custo, ~5ms, precisao cirurgica
            # ==========================================
            products = await self._extract_products_dom()
            
            if products:
                logger.info(f"  [DOM] Extracao DOM sucesso: {len(products)} produto(s)")
                return products
            
            # ==========================================
            # ESTRATEGIA 2: Vision AI (fallback caro)
            # ~$0.01-0.03/call, ~3-5s
            # ==========================================
            logger.info("  [VISION FALLBACK] DOM falhou, usando Vision API...")
            screenshot_bytes = await self.page.screenshot()
            self.vision_calls += 1
            
            vision_result = await self.vision.interpret_screenshot(
                screenshot_bytes,
                custom_prompt="""Analise esta tela de "Simulacao completa" do portal BMG.

Extraia TODOS os produtos DISPONIVEIS (com check verde ou que mostram valores).
Para cada produto, extraia:
1. nome: Nome do produto (ex: "Credito na Conta")
2. sub_nome: Sub-tipo (ex: "Super Conta BMG - INSS")
3. valor: Valor total (ex: "3.819,02")
4. parcelas: Parcelas (ex: "em 15x de 442,04")

NAO inclua produtos da secao "Produtos Indisponiveis".
NAO invente valores.

Retorne JSON:
{
    "produtos": [
        {"nome": "...", "sub_nome": "...", "valor": "...", "parcelas": "..."}
    ]
}""",
            )
            
            if vision_result and vision_result.raw_response:
                try:
                    data = json.loads(vision_result.raw_response)
                    for p in data.get("produtos", []):
                        nome = p.get("nome", "")
                        sub = p.get("sub_nome", "")
                        full = f"{nome} - {sub}" if sub else nome
                        valor = p.get("valor", "")
                        parcelas = p.get("parcelas", "")
                        valor_fmt = f"{valor} {parcelas}".strip()
                        
                        products.append(ProductInfo(
                            nome=nome, sub_nome=sub, full_name=full,
                            valor=valor, parcelas=parcelas,
                            valor_formatado=valor_fmt,
                        ))
                except json.JSONDecodeError:
                    logger.warning("  [VISION] Falha ao parsear JSON da Vision API")
            
            if products:
                logger.info(f"  [VISION] Extracao Vision sucesso: {len(products)} produto(s)")
                return products
            
            # ==========================================
            # ESTRATEGIA 3: Regex (ultimo recurso)
            # Zero custo, ~10ms, menos preciso
            # ==========================================
            logger.info("  [REGEX FALLBACK] Vision tambem falhou, usando regex...")
            products = await self._extract_products_from_text()

        except Exception as e:
            logger.error(f"Erro ao extrair produtos: {e}")
        
        return products

    async def _extract_products_from_text(self) -> List[ProductInfo]:
        """Extrai produtos do texto da pagina via regex"""
        products = []
        page_text = await self._get_page_text()
        
        pattern = r'(\d{1,3}(?:\.\d{3})*,\d{2})\s*em\s*(\d+x\s*de\s*\d{1,3}(?:\.\d{3})*,\d{2})'
        matches = re.finditer(pattern, page_text)
        
        known_products = [
            "Crédito na Conta", "Credito na Conta",
            "Super Conta BMG", "Cartão BMG",
            "Antecipação em Conta", "CNC",
        ]
        
        for match in matches:
            valor = match.group(1)
            parcelas = f"em {match.group(2)}"
            
            start = max(0, match.start() - 200)
            context = page_text[start:match.start()]
            
            product_name = "Produto Desconhecido"
            for kp in known_products:
                if kp.lower() in context.lower():
                    product_name = kp
                    break
            
            products.append(ProductInfo(
                nome=product_name, sub_nome="",
                full_name=product_name, valor=valor,
                parcelas=parcelas,
                valor_formatado=f"{valor} {parcelas}",
            ))
        
        return products

    # =========================================================================
    # DESISTIR
    # =========================================================================

    async def _click_desistir(self) -> bool:
        """Clica DESISTIR e confirma dialog.
        
        NOTA: No portal BMG, Desistir eh um <button>, nao <input>.
        Logs v5.4 confirmaram que input[value='Desistir'] falha com timeout.
        """
        try:
            # Verificar browser vivo
            if not await self._is_browser_alive():
                return False
            
            await self._human_delay(300, 600)
            
            clicked = False
            # Prioridade: <button> primeiro (confirmado pelo portal)
            for sel in [
                "button:has-text('Desistir')",
                "button.btn:has-text('Desistir')",
                ".btn-default:has-text('Desistir')",
                "input[value='Desistir']",
            ]:
                if await self._safe_click(sel, timeout=3000):
                    clicked = True
                    logger.info(f"  Desistir clicado via: {sel}")
                    break
            
            # Fallback: JS
            if not clicked:
                logger.info("  Tentando JS para clicar Desistir...")
                clicked = await self._click_element_by_text_js(
                    "Desistir", area="below_nav", prefer_tag="button"
                )
            
            # Fallback: safe_click_text
            if not clicked:
                clicked = await self._safe_click_text("Desistir")
            
            if not clicked:
                logger.error("Nao encontrou botao DESISTIR")
                await self._take_screenshot("desistir_not_found")
                if self.learning:
                    self.learning.learn_error("desistir_not_found", "click_desistir", "none", False)
                return False

            logger.info("  >>> DESISTIR CLICADO!")
            if self.learning:
                self.learning.learn_strategy("click_desistir", True, "success")

            # Esperar dialog de confirmacao
            await asyncio.sleep(2)
            
            # Fechar popups de confirmacao (Finalizar Atendimento)
            page_text = await self._get_page_text()
            if any(t in page_text for t in ["Finalizar Atendimento", "deseja desistir", "Confirmar"]):
                logger.info("  Dialog 'Finalizar Atendimento' detectado")
                await self._human_delay(300, 500)
                
                # Tentar Confirmar com multiplas estrategias
                confirmed = False
                for sel in [
                    "button:has-text('Confirmar')",
                    ".modal button:has-text('Confirmar')",
                    ".modal-footer button:has-text('Confirmar')",
                    ".btn-primary:has-text('Confirmar')",
                ]:
                    if await self._safe_click(sel, timeout=3000):
                        confirmed = True
                        logger.info(f"  Confirmar clicado via: {sel}")
                        break
                
                if not confirmed:
                    confirmed = await self._safe_click_text("Confirmar")
                
                if confirmed:
                    logger.info("  >>> DESISTENCIA CONFIRMADA!")
                    await asyncio.sleep(2)
                    return True
                else:
                    logger.warning("  Nao encontrou Confirmar - tentando Fechar")
                    await self._safe_click_text("Fechar")
                    return False
            
            await asyncio.sleep(1)
            return True

        except Exception as e:
            if "closed" in str(e).lower():
                self.browser_alive = False
            logger.error(f"Erro ao desistir: {e}")
            return False

    # =========================================================================
    # VISION API HELPERS
    # =========================================================================

    async def _vision_find_and_click(self, target_text: str) -> bool:
        """Usa Vision API para encontrar e clicar em elemento"""
        try:
            screenshot = await self.page.screenshot()
            self.vision_calls += 1
            
            element_data = await self.vision.find_element(screenshot, target_text)
            
            if element_data and element_data.get("found"):
                x = element_data.get("x", 0)
                y = element_data.get("y", 0)
                
                if self.anti:
                    await self.anti.human_click(self.page, x, y)
                else:
                    await self.page.mouse.click(x, y)
                
                logger.info(f"  Vision clicou em ({x}, {y}) para '{target_text}'")
                return True
        except Exception as e:
            logger.warning(f"  Vision find_and_click falhou: {e}")
        
        return False

    # =========================================================================
    # RECOVERY
    # =========================================================================

    async def _recovery_reload(self):
        """Recarrega pagina e verifica estado"""
        logger.warning("RECOVERY: Recarregando pagina...")
        try:
            await self.page.reload(wait_until="networkidle", timeout=20000)
            await asyncio.sleep(3)
            
            current_url = self.page.url
            if "cas/login" in current_url:
                logger.warning("RECOVERY: Sessao expirou - refazendo login")
                self.is_logged_in = False
                if await self.execute_login():
                    await self.skip_biometric()
                else:
                    logger.critical("RECOVERY: Re-login falhou!")
            else:
                logger.info("RECOVERY: Pagina recarregada, sessao ativa")
        except Exception as e:
            logger.error(f"RECOVERY falhou: {e}")

    async def _recovery_full(self, nivel_1: str, nivel_2: str) -> bool:
        """Recovery completo: reload + re-login + re-selecionar balde"""
        logger.warning("RECOVERY COMPLETO iniciado...")
        try:
            await self._recovery_reload()
            if self.is_logged_in:
                return await self.select_balde(nivel_1, nivel_2)
            else:
                if await self.execute_login():
                    await self.skip_biometric()
                    return await self.select_balde(nivel_1, nivel_2)
            return False
        except Exception as e:
            logger.critical(f"RECOVERY COMPLETO falhou: {e}")
            return False

    # =========================================================================
    # EXECUCAO DA SESSAO COMPLETA
    # =========================================================================

    def set_client_callback(self, callback):
        """Registra callback que sera chamado IMEDIATAMENTE apos cada cliente.
        
        v6.6: Isso permite que a GUI receba dados em TEMPO REAL,
        sem esperar a sessao inteira terminar.
        
        Args:
            callback: funcao(ClientResult) — chamada apos cada cliente processado
        """
        self._on_client_processed = callback
        logger.info("[CALLBACK] Client callback registrado — dados em tempo real ativado!")

    def _notify_client_processed(self, result: "ClientResult"):
        """Notifica callback que um cliente foi processado.
        
        v6.6: Envia dados IMEDIATAMENTE para GUI + registra no learning engine.
        """
        # 1. Callback para GUI (tempo real)
        if self._on_client_processed:
            try:
                self._on_client_processed(result)
            except Exception as e:
                logger.warning(f"[CALLBACK] Erro no callback: {e}")
        
        # 2. Learning engine (aprendizado)
        if self.learning:
            try:
                self.learning.learn_client_result(
                    cpf=result.cpf or "-",
                    status=result.status or "unknown",
                    num_products=len(result.produtos) if result.produtos else 0,
                    duration_seconds=result.duration_seconds,
                    had_popup=False,
                )
            except Exception as e:
                logger.warning(f"[LEARNING] Erro ao registrar cliente: {e}")

    async def execute_full_session(
        self,
        nivel_1: str = "Crédito na Conta",
        nivel_2: str = "CNC Novo",
        max_clients: int = 100,
    ) -> Dict[str, Any]:
        """Executa sessao completa de ativacao de leads.
        
        v6.6 MUDANCAS:
        - Envia dados de CADA cliente via callback em TEMPO REAL
        - Retorna 'client_results' na chave correta
        - Integra LearningEngine para aprendizado persistente
        - Recovery inteligente baseado em experiencias anteriores
        """
        logger.info("=" * 80)
        logger.info("INICIANDO SESSAO DE ATIVACAO DE LEADS (v7.0 — AgentBrain)")
        logger.info(f"Balde: {nivel_1} -> {nivel_2}")
        logger.info(f"Max clientes: {max_clients}")
        
        # v6.6: Mostrar inteligencia acumulada
        if self.learning:
            self.learning.start_session()
            logger.info(self.learning.get_intelligence_summary())
        
        # v7.0: Iniciar sessao do AgentBrain
        if self.brain:
            self.brain.start_session()
            logger.info(f"[v7.0] AgentBrain: sessao iniciada")
            logger.info(f"[v7.0] Memoria: {len(self.brain.memory.get('situacoes', {}))} situacoes aprendidas")
            logger.info(f"[v7.0] Regras aprendidas: {len(self.brain.memory.get('regras_aprendidas', []))}")
        
        logger.info("=" * 80)

        session_start = datetime.now()
        results: List[ClientResult] = []

        try:
            # FASE 1: Login
            if not self.is_logged_in:
                login_start = datetime.now()
                login_ok = await self.execute_login()
                login_time = (datetime.now() - login_start).total_seconds()
                
                if self.learning:
                    self.learning.learn_timing("login", login_time)
                    self.learning.learn_strategy("login_cas", login_ok, "execute_full_session")
                
                if not login_ok:
                    if self.learning:
                        self.learning.learn_error("login_failed", "execute_full_session", "none", False)
                    return {"error": "Falha no login", "results": [], "client_results": []}

            # FASE 2: Pular biometria
            await self.skip_biometric()

            # FASE 2.5 (v5.9): Detectar ACESSO SIMULTANEO
            concurrent = await self._detect_concurrent_access()
            if concurrent:
                logger.warning("ACESSO SIMULTANEO detectado pos-biometria!")
                handled = await self._handle_concurrent_access()
                if self.learning:
                    self.learning.learn_error("concurrent_access", "pos_biometria", 
                                              "handle_concurrent", handled)
                if not handled:
                    return {"error": "Acesso simultaneo nao resolvido", "results": [], "client_results": []}

            # FASE 2.6: Fechar popups pos-login/biometria
            logger.info("Verificando popups pos-login...")
            popups_pre = await self._close_all_popups()
            if popups_pre > 0:
                logger.info(f"  {popups_pre} popup(s) fechado(s) pos-login")
                if self.learning:
                    self.learning.learn_popup("pos_login_popup", "close_all", True)

            # FASE 3: Selecionar balde
            balde_start = datetime.now()
            balde_ok = await self.select_balde(nivel_1, nivel_2)
            if self.learning:
                self.learning.learn_timing("select_balde", (datetime.now() - balde_start).total_seconds())
                self.learning.learn_strategy("select_balde", balde_ok, f"{nivel_1}/{nivel_2}")
            
            if not balde_ok:
                if self.learning:
                    self.learning.learn_error("balde_failed", "execute_full_session", "none", False)
                return {"error": "Falha ao selecionar balde", "results": [], "client_results": []}

            # FASE 4-8: Loop de processamento
            for client_num in range(1, max_clients + 1):
                # v7.3: VERIFICAR PAUSE antes de cada cliente
                await self._check_pause()
                
                # VERIFICAR BROWSER VIVO antes de tudo
                if not self.browser_alive or not await self._is_browser_alive():
                    logger.critical("BROWSER MORTO - encerrando sessao!")
                    if self.learning:
                        self.learning.learn_error("browser_died", "client_loop", "none", False)
                    break

                logger.info(f"\n{'#' * 60}")
                logger.info(f"  CLIENTE {client_num}/{max_clients}")
                logger.info(f"{'#' * 60}")

                # Verificar sessao
                if self._check_session_expiry():
                    logger.warning("Sessao proxima de expirar - refazendo login")
                    self.is_logged_in = False
                    recovery_ok = await self._recovery_full(nivel_1, nivel_2)
                    if self.learning:
                        self.learning.learn_error("session_expiry", "client_loop", 
                                                  "recovery_full", recovery_ok)
                    if not recovery_ok:
                        logger.critical("Recovery de sessao falhou!")
                        break

                # Fechar popups antes de cada cliente
                # v6.4: JS direto primeiro (mais rapido para popups BMG conhecidos)
                await self._close_bmg_known_popups()
                pre_popups = await self._close_all_popups()
                if pre_popups > 0:
                    logger.info(f"  {pre_popups} popup(s) fechado(s) antes do cliente {client_num}")
                    await asyncio.sleep(1)
                
                # (v6.5e) POPUP BENEFICIOS: pode aparecer apos carregar qualquer cliente
                # Tratar ANTES de process_current_client para nao atrapalhar
                benef_pre_client = await self._handle_beneficios_popup()
                if benef_pre_client:
                    logger.info(f"  [BENEFICIOS] Popup tratado antes de processar cliente {client_num}")
                    if self.learning:
                        self.learning.learn_popup("beneficios_pre_client", "handle_beneficios", True)
                    await asyncio.sleep(3)

                # v7.0: BRAIN PRE-SCAN — Loop autonomo limpa tela ANTES de processar
                if self.brain:
                    try:
                        logger.info(f"  [BRAIN] Pre-scan autonomo para cliente {client_num}...")
                        pre_scan = await self.brain.autonomous_loop(
                            page=self.page,
                            vision_module=self.vision,
                            flow_executor=self,
                            context=f"Pre-scan cliente {client_num}: limpar popups/verificar tela",
                            max_iterations=8,
                            timeout_seconds=30.0,
                        )
                        if pre_scan.get("acoes_executadas"):
                            logger.info(f"  [BRAIN] Pre-scan: {len(pre_scan['acoes_executadas'])} acoes em "
                                         f"{pre_scan['iterations']} iteracoes — {pre_scan['reason']}")
                    except Exception as brain_pre_err:
                        logger.debug(f"  [BRAIN] Pre-scan erro (ignorando): {brain_pre_err}")

                # Processar cliente
                client_start = datetime.now()
                result = await self.process_current_client()
                
                # (v7.2) DETECTAR BALDE VAZIO: popup "Nenhum cliente encontrado"
                # Quando aparece, fecha popup e tenta re-selecionar balde
                try:
                    balde_vazio = await self.page.evaluate("""
                        () => {
                            const modals = document.querySelectorAll(
                                '.modal.show, .modal.in, .modal[style*="display: block"], '
                                + '[role="dialog"], .swal2-container, .bootbox.modal');
                            for (const m of modals) {
                                const txt = (m.innerText || '').toLowerCase();
                                if (txt.includes('nenhum cliente encontrado') ||
                                    txt.includes('consumo de lead')) {
                                    return true;
                                }
                            }
                            return false;
                        }
                    """)
                except Exception:
                    balde_vazio = False
                
                if balde_vazio:
                    logger.warning("  >>> BALDE VAZIO detectado: 'Nenhum cliente encontrado'!")
                    await self._close_bmg_known_popups()
                    await asyncio.sleep(1)
                    logger.info("  >>> Tentando re-selecionar balde apos balde vazio...")
                    await self._take_screenshot("balde_vazio_detected")
                    reselect_ok = await self.select_balde(nivel_1, nivel_2)
                    if self.learning:
                        self.learning.learn_error("balde_vazio", "client_loop",
                                                  "reselect_balde", reselect_ok)
                    if not reselect_ok:
                        logger.error("  Balde vazio e re-selecao falhou — encerrando!")
                        break
                    continue  # Volta pro loop sem contar como cliente processado

                # (v5.7) DETECTAR: sem cliente carregado = re-selecionar balde
                if result.status == "no_client_loaded":
                    logger.warning("  >>> SEM CLIENTE CARREGADO — re-selecionando balde...")
                    await self._take_screenshot("no_client_reselectbalde")
                    reselect_ok = await self.select_balde(nivel_1, nivel_2)
                    if self.learning:
                        self.learning.learn_error("no_client_loaded", "client_loop",
                                                  "reselect_balde", reselect_ok)
                    if not reselect_ok:
                        logger.error("  Re-selecao de balde falhou — encerrando!")
                        break
                    continue  # Volta pro loop sem contar como cliente processado
                
                results.append(result)
                
                # ============================================================
                # v6.6: ENVIAR DADOS DO CLIENTE EM TEMPO REAL (callback)
                # ============================================================
                self._notify_client_processed(result)
                
                # v6.6: Log detalhado do ClientResult para deteccao na GUI
                logger.info(
                    f"  >>> ClientResult(cpf='{result.cpf}', nome='{result.nome}', "
                    f"status='{result.status}', produtos={len(result.produtos)})"
                )

                # v7.0: BRAIN LEARNING — registrar resultado do cliente para aprendizado
                if self.brain:
                    try:
                        page_text = await self._get_page_text()
                        self.brain.learn_situation_result(
                            page_text=page_text[:500],
                            visible_buttons=[],
                            popup_text="",
                            acoes=["process_client"],
                            success=result.success,
                            situacao_desc=f"Cliente {result.cpf}: {result.status} ({len(result.produtos)} produtos)",
                        )
                    except Exception:
                        pass

                # Escrever no Excel
                if result.success and result.produtos:
                    from modules.excel_manager import ClientData
                    
                    produtos_dict = {}
                    for p in result.produtos:
                        produtos_dict[p.full_name] = p.valor_formatado
                    
                    client_data = ClientData(
                        nome=result.nome,
                        cpf=result.cpf,
                        produtos=produtos_dict,
                    )
                    
                    write_result = self.excel.write_client_data(client_data)
                    if write_result.success:
                        logger.info(f"  Excel: {write_result.message}")
                        if self.learning:
                            self.learning.learn_strategy("excel_write", True, "success")
                    else:
                        logger.error(f"  Excel ERRO: {write_result.message}")
                        if self.learning:
                            self.learning.learn_strategy("excel_write", False, write_result.message)

                # Pausa entre clientes (v6.6: tempo adaptativo)
                if self.learning:
                    optimal_pause = self.learning.get_optimal_wait_time("pause_between_clients", 2.0)
                    await self._human_delay(int(optimal_pause * 500), int(optimal_pause * 1500))
                else:
                    await self._human_delay(1000, 3000)

                # Acao humana aleatoria
                if self.anti:
                    await self.anti.maybe_do_something_human(self.page)

                # Log de progresso
                logger.info(
                    f"  Progresso: {self.clients_processed} processados, "
                    f"{self.clients_success} sucesso, "
                    f"{self.clients_skipped} pulados, "
                    f"{self.clients_error} erros, "
                    f"{self.vision_calls} chamadas Vision"
                )

                # Re-selecionar balde se necessario
                page_text = await self._get_page_text()
                if "Escolha uma base" in page_text or (
                    "Atendimento" in page_text and "Simulação" not in page_text
                ):
                    logger.info("  Re-selecionando balde...")
                    reselect_ok = await self.select_balde(nivel_1, nivel_2)
                    if self.learning:
                        self.learning.learn_error("balde_lost", "post_client",
                                                  "reselect_balde", reselect_ok)
                    if not reselect_ok:
                        logger.error("  Falha ao re-selecionar balde")
                        break

        except Exception as e:
            logger.critical(f"Erro fatal na sessao: {e}")
            if self.learning:
                self.learning.learn_error("fatal_session", "execute_full_session", 
                                          "none", False)
            # v6.2: Salvar tela desconhecida mas NAO propagar excecao
            # O browser deve permanecer aberto para inspecao
            try:
                await self._save_unknown_screen(
                    context="Erro fatal na sessao",
                    details=f"Exception: {str(e)[:300]}"
                )
            except Exception:
                pass  # Se ate o save falhar, seguir para resumo

        # Resumo
        duration = (datetime.now() - session_start).total_seconds()
        summary = {
            "duration_seconds": duration,
            "duration_formatted": str(timedelta(seconds=int(duration))),
            "total_processed": self.clients_processed,
            "success": self.clients_success,
            "skipped": self.clients_skipped,
            "errors": self.clients_error,
            "vision_calls": self.vision_calls,
            "balde": f"{nivel_1} -> {nivel_2}",
            "results": results,
            # v6.6: CHAVE CORRETA que run_agent_thread espera!
            "client_results": results,
        }

        logger.info("\n" + "=" * 80)
        logger.info("SESSAO FINALIZADA (v6.6)")
        logger.info(f"  Duracao: {summary['duration_formatted']}")
        logger.info(f"  Processados: {summary['total_processed']}")
        logger.info(f"  Sucesso: {summary['success']}")
        logger.info(f"  Pulados: {summary['skipped']}")
        logger.info(f"  Erros: {summary['errors']}")
        logger.info(f"  Vision calls: {summary['vision_calls']}")
        logger.info(f"  Telas desconhecidas: {len(self.unknown_screens)}")
        
        # v6.6: Inteligencia acumulada
        if self.learning:
            self.learning.end_session(summary)
            logger.info(self.learning.get_intelligence_summary())
        
        # v7.0: Finalizar sessao do AgentBrain + salvar memoria
        if self.brain:
            self.brain.end_session()
            logger.info(self.brain.get_stats())
        
        logger.info("=" * 80)

        # v6.1: RESUMO DE TELAS DESCONHECIDAS (para aprendizado)
        self._print_unknown_screens_summary()

        return summary
