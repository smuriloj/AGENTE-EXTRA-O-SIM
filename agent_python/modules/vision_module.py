"""
=============================================================================
  MODULO DE VISAO - GPT-4o Vision (PRODUCAO)
=============================================================================
  Interpretacao inteligente de telas do portal BMG usando OpenAI GPT-4o.
  
  CAPACIDADES:
  - Interpretar screenshots com prompts customizados por tela
  - Extrair dados estruturados (nome, CPF, produtos, valores)
  - Detectar e classificar popups
  - Localizar botoes por coordenadas
  - Verificar estado de elementos (habilitado/desabilitado)
  
  PROMPTS ESPECIALIZADOS:
  - Tela de login
  - Tela de biometria
  - Tela de atendimento/baldes
  - Tela de dados do cliente
  - Tela de simulacao (resultado)
  - Popups genericos
  - Dialog de desistir
  
  ANTI-ALUCINACAO:
  - Prompts exigem "APENAS o que esta na tela"
  - Confidence scoring
  - needs_human_review para baixa confianca
=============================================================================
"""

import base64
import json
import logging
import os
import re
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime

logger = logging.getLogger("agent.vision")


@dataclass
class ScreenInterpretation:
    """Resultado da interpretacao de uma tela"""
    raw_text: str = ""
    raw_response: str = ""          # Resposta bruta da API (JSON string)
    popup_detected: bool = False
    popup_type: str = ""            # "confirmation", "error", "warning", "script", "vulnerable", "unknown"
    popup_message: str = ""
    values_found: list = None
    fields_visible: list = None
    buttons_visible: list = None
    error_detected: bool = False
    error_message: str = ""
    confidence: float = 0.0
    suggested_action: str = ""
    needs_human_review: bool = False
    extra_data: Dict[str, Any] = None  # Dados extras (produtos, coordenadas, etc)

    def __post_init__(self):
        if self.values_found is None:
            self.values_found = []
        if self.fields_visible is None:
            self.fields_visible = []
        if self.buttons_visible is None:
            self.buttons_visible = []
        if self.extra_data is None:
            self.extra_data = {}


# =============================================================================
# PROMPTS ESPECIALIZADOS POR TELA DO PORTAL BMG
# =============================================================================

BMG_PROMPTS = {
    "generic": """Voce e um agente de automacao analisando uma tela do portal BMG (portalfranqueado.help.com.br / dnabmg.help.com.br).

Analise esta screenshot e retorne um JSON com EXATAMENTE estas chaves:

{
  "popup_detected": true/false,
  "popup_type": "confirmation|error|warning|info|script|vulnerable|session_expired|unknown",
  "popup_message": "texto completo do popup se houver",
  "values_found": [
    {"label": "nome do campo", "value": "valor", "type": "currency|text|number"}
  ],
  "fields_visible": [
    {"name": "nome do campo", "filled": true/false, "required": true/false}
  ],
  "buttons_visible": [
    {"text": "texto do botao", "type": "primary|secondary|cancel|close", "enabled": true/false}
  ],
  "error_detected": true/false,
  "error_message": "mensagem de erro se houver",
  "suggested_action": "continue|dismiss_popup|click_fechar|click_confirmar|click_pular|click_simular|click_desistir|retry|stop|human_review",
  "confidence": 0.0 a 1.0,
  "needs_human_review": true/false,
  "screen_type": "login|biometric|atendimento|client_data|simulation_result|popup|dialog|unknown",
  "notes": "observacoes adicionais"
}

REGRAS:
1. NUNCA invente dados que nao estao na tela
2. Se popup tem botao "Fechar" → suggested_action = "click_fechar"
3. Se popup tem botao "Confirmar" → suggested_action = "click_confirmar"
4. Se tela de biometria → suggested_action = "click_pular"
5. Se sessao expirou → popup_type = "session_expired"
6. Se popup com "cliente vulneravel" → popup_type = "vulnerable"
7. Se popup com "script de atendimento" → popup_type = "script"
8. confidence < 0.7 se a tela estiver confusa
9. needs_human_review = true se NAO RECONHECE o popup
10. Se popup "Beneficios"/"Benefícios" com cards INSS e botoes "Selecionar" →
    popup_type = "beneficios", suggested_action = "click_selecionar",
    ESCOLHER o beneficio com MAIOR "Renda Bruta". Este popup aparece quando
    o cliente tem multiplos beneficios e BLOQUEIA toda a tela ate selecionar um.
11. Se tela "Identificacao do Cliente" com campo "Banco Destino" em VERMELHO (borda vermelha/laranja) →
    screen_type = "client_data", notes = "campo_vermelho_banco_destino".
    REGRA SERGIO ATUALIZADA:
    - Se campo VAZIO → suggested_action = "fill_banco_destino_318" (preencher com 318)
    - Se campo JA PREENCHIDO com qualquer valor (237, 341, etc) → suggested_action = "click_simular" (NAO MEXER!)
    Se QUALQUER OUTRO campo esta com borda vermelha → notes = "campo_vermelho_outro",
    suggested_action = "click_desistir" (desistir do cliente).
12. Se popup "Protocolo em atendimento" com texto "Voce ja possui o protocolo XXXXXXXXXX do tipo Venda em atendimento"
    e botao vermelho "Continuar" →
    popup_detected = true, popup_type = "protocol",
    popup_message = "Protocolo em atendimento - protocolo aberto",
    suggested_action = "click_continuar", notes = "protocolo_em_atendimento_clicar_continuar_depois_desistir".
    ACAO: Clicar "Continuar", depois DESISTIR do protocolo aberto para liberar.
    O agente NUNCA deve ficar parado nessa tela.
13. Se popup "Atencao" com texto "Este e um cliente vulneravel. Ofereca um atendimento diferenciado."
    e botao "Fechar" ENQUANTO tela de Identificacao do Cliente esta visivel ao fundo
    com campo "Banco Destino" em VERMELHO →
    popup_detected = true, popup_type = "vulnerable",
    popup_message = "Cliente vulneravel + Banco Destino vermelho",
    suggested_action = "click_fechar", notes = "vulneravel_fechar_depois_fill_banco_destino_318".
    ACAO: 1) Clicar "Fechar" no popup. 2) Preencher Banco Destino com 318.
    3) Se nao conseguir, DESISTIR. NUNCA ficar parado.
14. Se tela "Identificacao do Cliente" com campo "UF do Beneficio" em VERMELHO (borda vermelha)
    e SELECT mostrando "-- Selecione --" (vazio) →
    screen_type = "client_data", notes = "campo_vermelho_uf_beneficio",
    suggested_action = "fill_uf_beneficio_sao_paulo".
    ACAO: Tentar selecionar "SAO PAULO" no dropdown SELECT. Se nao encontrar a opcao,
    DESISTIR do cliente e seguir para o proximo.
    REGRA: "ele tenta achar SAO PAULO caso nao consiga desiste e segue a vida."
15. Se tela "Identificacao do Cliente" com campo "Banco Destino" mostrando QUALQUER valor preenchido
    (ex: 237 = Bradesco, 341 = Itau, 318 = BMG, qualquer codigo) →
    screen_type = "client_data", notes = "banco_destino_ja_preenchido",
    suggested_action = "click_simular".
    REGRA SERGIO ATUALIZADA: "quando o Banco destino vem preenchido com qualquer codigo,
    ele ja deve clicar em simular". NAO MEXER no valor! NAO sobrescrever!
    O campo pode ter sido pre-preenchido pelo portal — RESPEITAR.
    SO preencher com 318 se o campo estiver VAZIO.""",

    "extract_products": """Analise esta tela de "Simulacao completa" do portal BMG.

Extraia TODOS os produtos DISPONIVEIS (marcados com check verde ou que mostram valores).
Para cada produto, extraia:
1. nome: Nome do produto (ex: "Credito na Conta")
2. sub_nome: Sub-tipo (ex: "Super Conta BMG - INSS")
3. valor: Valor total (ex: "3.819,02")
4. parcelas: Parcelas (ex: "em 15x de 716,67")

TAMBEM extraia:
5. cliente_nome: Nome completo do cliente
6. cliente_cpf: CPF do cliente

NAO inclua produtos da secao "Produtos Indisponiveis".
NAO invente valores - apenas o que esta visivel na tela.

Retorne JSON:
{
    "cliente_nome": "NOME DO CLIENTE",
    "cliente_cpf": "000.000.000-00",
    "produtos": [
        {
            "nome": "Credito na Conta",
            "sub_nome": "Super Conta BMG - INSS",
            "valor": "3.819,02",
            "parcelas": "em 15x de 716,67"
        }
    ],
    "total_produtos_disponiveis": 1,
    "total_produtos_indisponiveis": 0
}""",

    "extract_client_info": """Extraia o NOME e CPF do cliente desta tela do portal BMG.

Procure nos campos de formulario:
- Nome: pode estar em campo "Nome:", "Nome completo:", "Cliente:"
- CPF: pode estar em campo "CPF:", "CPF/CNPJ:", ou no cabecalho

Retorne JSON:
{
    "nome": "NOME COMPLETO DO CLIENTE",
    "cpf": "000.000.000-00"
}

Se nao encontrar, retorne strings vazias. NAO invente dados.""",

    "check_simular": """Observe a tela e procure o botao "SIMULAR" ou "Simular".

Verifique se o botao esta:
- HABILITADO: cor laranja brilhante, clicavel → dados do cliente completos
- DESABILITADO: cinza, opaco, nao clicavel → dados incompletos

Retorne JSON:
{
    "simular_found": true/false,
    "simular_enabled": true/false,
    "simular_color": "orange|gray|other",
    "reason": "descricao do que observou"
}""",

    "find_element": """Procure na tela o elemento com texto "{target_text}".

Pode ser um botao, link, label, ou qualquer elemento clicavel.
Retorne as coordenadas (x, y) do CENTRO do elemento, em pixels.

Retorne JSON:
{
    "found": true/false,
    "x": 500,
    "y": 300,
    "element_type": "button|link|label|text",
    "element_text": "texto exato do elemento"
}

Se nao encontrar, retorne found=false. NAO invente coordenadas.""",

    "detect_popup": """Analise se ha algum POPUP, MODAL ou DIALOG visivel nesta tela.

No portal BMG, popups comuns incluem:
- "Protocolo em atendimento" (popup com protocolo aberto - botao "Continuar" vermelho. ACAO: clicar Continuar, depois Desistir)
- "Script de Atendimento" (popup grande com texto de script)
- "Cliente vulneravel" / "Atencao" (alerta sobre cliente sensivel - pode ter Banco Destino vermelho ao fundo)
- "Oferta disponivel" (notificacao de oferta)
- "Finalizar Atendimento" (dialog de confirmacao)
- "Beneficios" / "Benefícios" (IMPORTANTE: popup com cards de beneficios INSS do cliente.
  Cada card mostra: Matricula, Entidade, Tipo de Beneficio, Renda Bruta, Base de Calculo,
  e um botao "Selecionar". ACAO CORRETA: clicar "Selecionar" no beneficio com MAIOR Renda Bruta.
  Este popup aparece quando o cliente tem mais de 1 beneficio INSS ativo.)
- "UF do Beneficio" em vermelho (SELECT dropdown vazio "-- Selecione --". ACAO: selecionar "SAO PAULO", se nao achar desistir)
- "Banco Destino" com valor errado (ex: 237 Bradesco ao inves de 318 BMG. ACAO: SEMPRE sobrescrever com 318)
- Erros de sistema
- Sessao expirada

Retorne JSON:
{
    "popup_detected": true/false,
    "popup_count": 0,
    "popups": [
        {
            "type": "script|vulnerable|offer|confirmation|error|warning|info|beneficios|protocol|unknown",
            "title": "titulo do popup",
            "message": "mensagem principal",
            "buttons": ["Fechar", "Confirmar", "Selecionar"],
            "close_action": "click_fechar|click_outside|click_x|click_selecionar"
        }
    ],
    "suggested_action": "click_fechar|click_confirmar|click_selecionar|click_outside|wait|human_review"
}""",
}


class VisionModule:
    """
    Modulo de visao do agente usando GPT-4o da OpenAI.
    
    COMO FUNCIONA:
    1. Recebe screenshot (bytes)
    2. Envia para GPT-4o com prompt especializado
    3. Recebe JSON estruturado
    4. Retorna ScreenInterpretation tipada
    
    MODOS DE OPERACAO:
    - Com API key: chamadas reais ao GPT-4o
    - Sem API key: modo degradado (logs warning, retorna defaults)
    """

    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o", screenshot_dir: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model = model
        # screenshot_dir: usar parametro, ou fallback para screenshots/ no diretorio atual
        if screenshot_dir:
            self.screenshot_dir = Path(screenshot_dir)
        else:
            self.screenshot_dir = Path("screenshots")
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self._client = None
        self._call_count = 0
        self._total_tokens = 0
        self._errors = 0
        
        # Verificar API key
        if not self.api_key:
            logger.warning(
                "OPENAI_API_KEY nao configurada! "
                "VisionModule operara em modo degradado (sem IA)."
            )
        else:
            logger.info(f"VisionModule inicializado com modelo {self.model}")

    def _get_client(self):
        """Lazy init do cliente OpenAI async"""
        if self._client is None and self.api_key:
            try:
                import openai
                self._client = openai.AsyncOpenAI(api_key=self.api_key)
                logger.info("Cliente OpenAI AsyncOpenAI inicializado")
            except ImportError:
                logger.error(
                    "openai nao instalado! Execute: pip install openai"
                )
                self._client = None
            except Exception as e:
                logger.error(f"Erro ao inicializar OpenAI: {e}")
                self._client = None
        return self._client

    # =========================================================================
    # METODO PRINCIPAL: interpret_screenshot
    # =========================================================================

    async def interpret_screenshot(
        self,
        screenshot_bytes: bytes,
        context: str = "portal BMG",
        custom_prompt: Optional[str] = None,
        max_tokens: int = 2000,
        temperature: float = 0.1,
    ) -> ScreenInterpretation:
        """
        Interpreta um screenshot usando GPT-4o Vision.
        
        Args:
            screenshot_bytes: Imagem em bytes (PNG/JPEG)
            context: Contexto textual para ajudar a IA
            custom_prompt: Prompt customizado (se None, usa generico)
            max_tokens: Max tokens na resposta
            temperature: Temperature (0.1 = mais deterministic)
            
        Returns:
            ScreenInterpretation com todos os dados extraidos
        """
        # Escolher prompt
        if custom_prompt:
            prompt = custom_prompt
        else:
            prompt = BMG_PROMPTS.get("generic", "")
            if context:
                prompt = f"Contexto adicional: {context}\n\n{prompt}"

        # Codificar imagem em base64
        image_b64 = base64.b64encode(screenshot_bytes).decode("utf-8")

        # Tentar chamada real a API
        client = self._get_client()
        if client:
            return await self._call_vision_api(
                client, prompt, image_b64, max_tokens, temperature
            )
        else:
            # Modo degradado (sem API key)
            logger.warning("VisionModule em modo degradado - retornando defaults")
            return ScreenInterpretation(
                raw_text="[MODO DEGRADADO - sem API key]",
                raw_response="{}",
                confidence=0.0,
                needs_human_review=True,
                suggested_action="human_review",
            )

    async def _call_vision_api(
        self,
        client,
        prompt: str,
        image_b64: str,
        max_tokens: int,
        temperature: float,
    ) -> ScreenInterpretation:
        """Executa chamada real ao GPT-4o Vision"""
        self._call_count += 1
        call_id = self._call_count
        
        logger.info(f"[Vision #{call_id}] Enviando screenshot para {self.model}...")
        
        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Voce e um agente de automacao especializado no portal BMG "
                            "(portalfranqueado.help.com.br / dnabmg.help.com.br). "
                            "Analise screenshots com precisao. "
                            "SEMPRE retorne JSON valido. "
                            "NUNCA invente dados que nao estao visiveis na tela."
                        ),
                    },
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{image_b64}",
                                    "detail": "high",
                                },
                            },
                        ],
                    },
                ],
                max_tokens=max_tokens,
                temperature=temperature,
                response_format={"type": "json_object"},
            )

            # Extrair resposta
            raw_content = response.choices[0].message.content
            self._total_tokens += response.usage.total_tokens if response.usage else 0
            
            logger.info(
                f"[Vision #{call_id}] Resposta recebida "
                f"({response.usage.total_tokens if response.usage else '?'} tokens)"
            )

            # Parsear JSON
            try:
                result_json = json.loads(raw_content)
            except json.JSONDecodeError:
                # Tentar extrair JSON de texto misto
                json_match = re.search(r'\{.*\}', raw_content, re.DOTALL)
                if json_match:
                    result_json = json.loads(json_match.group())
                else:
                    logger.warning(f"[Vision #{call_id}] Resposta nao e JSON valido")
                    return ScreenInterpretation(
                        raw_text=raw_content,
                        raw_response=raw_content,
                        confidence=0.3,
                        needs_human_review=True,
                        suggested_action="human_review",
                        error_detected=True,
                        error_message="Resposta da IA nao e JSON valido",
                    )

            # Construir ScreenInterpretation
            interpretation = self._parse_response(result_json)
            interpretation.raw_response = raw_content
            interpretation.raw_text = raw_content
            
            logger.info(
                f"[Vision #{call_id}] "
                f"popup={interpretation.popup_detected}, "
                f"type={interpretation.popup_type}, "
                f"action={interpretation.suggested_action}, "
                f"confidence={interpretation.confidence}"
            )
            
            return interpretation

        except Exception as e:
            self._errors += 1
            error_msg = str(e)
            logger.error(f"[Vision #{call_id}] Erro na API: {error_msg}")
            
            # Classificar erro
            if "rate_limit" in error_msg.lower():
                logger.warning("Rate limit atingido - aguardando...")
                import asyncio
                await asyncio.sleep(5)
            elif "invalid_api_key" in error_msg.lower():
                logger.critical("API key invalida!")
            elif "insufficient_quota" in error_msg.lower():
                logger.critical("Quota da API esgotada!")
            
            return ScreenInterpretation(
                raw_text=f"ERRO API: {error_msg}",
                raw_response="",
                confidence=0.0,
                error_detected=True,
                error_message=error_msg,
                needs_human_review=True,
                suggested_action="human_review",
            )

    # =========================================================================
    # METODOS ESPECIALIZADOS
    # =========================================================================

    async def extract_products(self, screenshot_bytes: bytes) -> ScreenInterpretation:
        """
        Extrai produtos da tela de simulacao.
        Usa prompt especializado para simulacao BMG.
        """
        return await self.interpret_screenshot(
            screenshot_bytes,
            custom_prompt=BMG_PROMPTS["extract_products"],
            max_tokens=3000,
        )

    async def extract_client_info(self, screenshot_bytes: bytes) -> Dict[str, str]:
        """
        Extrai nome e CPF do cliente da tela.
        Retorna dict com "nome" e "cpf".
        """
        result = await self.interpret_screenshot(
            screenshot_bytes,
            custom_prompt=BMG_PROMPTS["extract_client_info"],
        )
        
        if result.raw_response:
            try:
                data = json.loads(result.raw_response)
                return {
                    "nome": data.get("nome", ""),
                    "cpf": data.get("cpf", ""),
                }
            except json.JSONDecodeError:
                pass
        
        return {"nome": "", "cpf": ""}

    async def check_simular_button(self, screenshot_bytes: bytes) -> bool:
        """
        Verifica se o botao SIMULAR esta habilitado.
        Retorna True se habilitado, False se desabilitado.
        """
        result = await self.interpret_screenshot(
            screenshot_bytes,
            custom_prompt=BMG_PROMPTS["check_simular"],
        )
        
        if result.raw_response:
            try:
                data = json.loads(result.raw_response)
                return data.get("simular_enabled", False)
            except json.JSONDecodeError:
                pass
        
        return False

    async def find_element(
        self, screenshot_bytes: bytes, target_text: str
    ) -> Optional[Dict[str, Any]]:
        """
        Encontra elemento na tela pelo texto.
        Retorna dict com "found", "x", "y" ou None se nao encontrou.
        """
        prompt = BMG_PROMPTS["find_element"].replace("{target_text}", target_text)
        result = await self.interpret_screenshot(
            screenshot_bytes,
            custom_prompt=prompt,
        )
        
        if result.raw_response:
            try:
                data = json.loads(result.raw_response)
                if data.get("found"):
                    return data
            except json.JSONDecodeError:
                pass
        
        return None

    async def detect_popups(self, screenshot_bytes: bytes) -> ScreenInterpretation:
        """
        Detecta popups na tela usando prompt especializado.
        Retorna ScreenInterpretation com detalhes dos popups.
        """
        return await self.interpret_screenshot(
            screenshot_bytes,
            custom_prompt=BMG_PROMPTS["detect_popup"],
        )

    async def extract_value_from_screen(
        self, screenshot_bytes: bytes
    ) -> Optional[float]:
        """
        Extrai valor monetario principal da tela.
        Retorna float ou None.
        """
        prompt = """Analise esta tela e encontre o VALOR MONETARIO PRINCIPAL disponivel.

Procure por: "valor disponivel", "margem", "limite", "valor para contratacao".
Ignore taxas, parcelas, valores secundarios.

Retorne JSON: {"value": 12345.67} ou {"value": null}
Retorne o valor como numero (sem R$, sem pontos de milhar, virgula vira ponto)."""

        result = await self.interpret_screenshot(
            screenshot_bytes,
            custom_prompt=prompt,
            max_tokens=200,
        )
        
        if result.raw_response:
            try:
                data = json.loads(result.raw_response)
                val = data.get("value")
                if val is not None:
                    return float(val)
            except (json.JSONDecodeError, ValueError, TypeError):
                pass
        
        return None

    # =========================================================================
    # UTILITARIOS
    # =========================================================================

    async def save_screenshot(
        self, screenshot_bytes: bytes, lead_id: str, state: str
    ) -> str:
        """Salva screenshot para registro/auditoria"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{lead_id}_{state}_{timestamp}.png"
        filepath = self.screenshot_dir / filename

        with open(filepath, "wb") as f:
            f.write(screenshot_bytes)

        logger.info(f"Screenshot salvo: {filepath}")
        return str(filepath)

    def _parse_response(self, result: Dict[str, Any]) -> ScreenInterpretation:
        """Converte resposta JSON da IA em objeto tipado"""
        return ScreenInterpretation(
            popup_detected=result.get("popup_detected", False),
            popup_type=result.get("popup_type", ""),
            popup_message=result.get("popup_message", ""),
            values_found=result.get("values_found", []),
            fields_visible=result.get("fields_visible", []),
            buttons_visible=result.get("buttons_visible", []),
            error_detected=result.get("error_detected", False),
            error_message=result.get("error_message", ""),
            confidence=result.get("confidence", 0.0),
            suggested_action=result.get("suggested_action", ""),
            needs_human_review=result.get("needs_human_review", False),
            extra_data={
                k: v for k, v in result.items()
                if k not in {
                    "popup_detected", "popup_type", "popup_message",
                    "values_found", "fields_visible", "buttons_visible",
                    "error_detected", "error_message", "confidence",
                    "suggested_action", "needs_human_review",
                }
            },
        )

    def get_stats(self) -> Dict[str, Any]:
        """Retorna estatisticas de uso do modulo"""
        return {
            "api_calls": self._call_count,
            "total_tokens": self._total_tokens,
            "errors": self._errors,
            "model": self.model,
            "has_api_key": bool(self.api_key),
            "estimated_cost_usd": round(self._total_tokens * 0.00001, 4),
        }
