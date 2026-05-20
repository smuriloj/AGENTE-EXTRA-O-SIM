"""
=============================================================================
  MODULO DE VISAO - Interpretacao Inteligente de Telas
=============================================================================
  Usa GPT-4 Vision (ou similar) para:
  - Interpretar screenshots de pop-ups
  - Ler mensagens do sistema
  - Identificar campos e botoes
  - Extrair valores numericos da tela
  - Detectar estados inesperados
=============================================================================
"""

import base64
import json
import logging
import os
from typing import Optional, Dict, Any
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("agent.vision")


@dataclass
class ScreenInterpretation:
    """Resultado da interpretacao de uma tela"""
    raw_text: str = ""
    popup_detected: bool = False
    popup_type: str = ""  # "confirmation", "error", "warning", "unknown"
    popup_message: str = ""
    values_found: list = None
    fields_visible: list = None
    buttons_visible: list = None
    error_detected: bool = False
    error_message: str = ""
    confidence: float = 0.0
    suggested_action: str = ""
    needs_human_review: bool = False

    def __post_init__(self):
        if self.values_found is None:
            self.values_found = []
        if self.fields_visible is None:
            self.fields_visible = []
        if self.buttons_visible is None:
            self.buttons_visible = []


class VisionModule:
    """
    Modulo de visao computacional do agente.
    
    COMO FUNCIONA:
    1. Recebe screenshot (bytes ou path)
    2. Envia para GPT-4 Vision com prompt estruturado
    3. Recebe JSON com interpretacao
    4. Retorna ScreenInterpretation tipada
    
    IMPORTANTE: O prompt e a chave para o agente entender a tela.
    Ele deve ser especifico para o contexto do sistema que voce usa.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model = "gpt-4o"  # ou "gpt-4-vision-preview"
        self.screenshot_dir = Path("agent_python/screenshots")
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)

    async def interpret_screenshot(
        self,
        screenshot_bytes: bytes,
        context: str = "sistema de ativacao de leads",
    ) -> ScreenInterpretation:
        """
        Interpreta um screenshot usando GPT-4 Vision.
        
        Args:
            screenshot_bytes: Imagem em bytes (PNG/JPEG)
            context: Contexto para ajudar a IA a interpretar
            
        Returns:
            ScreenInterpretation com todos os dados extraidos
        """
        prompt = self._build_interpretation_prompt(context)
        
        # Codificar imagem em base64
        image_b64 = base64.b64encode(screenshot_bytes).decode("utf-8")

        # Em producao, fazer chamada real para a API:
        # -------------------------------------------------
        # import openai
        # client = openai.AsyncOpenAI(api_key=self.api_key)
        # response = await client.chat.completions.create(
        #     model=self.model,
        #     messages=[
        #         {
        #             "role": "user",
        #             "content": [
        #                 {"type": "text", "text": prompt},
        #                 {
        #                     "type": "image_url",
        #                     "image_url": {
        #                         "url": f"data:image/png;base64,{image_b64}"
        #                     },
        #                 },
        #             ],
        #         }
        #     ],
        #     max_tokens=1000,
        #     response_format={"type": "json_object"},
        # )
        # result_json = json.loads(response.choices[0].message.content)
        # -------------------------------------------------

        # Placeholder para desenvolvimento:
        logger.info("Screenshot enviado para analise da IA")
        result_json = {
            "popup_detected": False,
            "popup_type": "",
            "popup_message": "",
            "values_found": [],
            "error_detected": False,
            "suggested_action": "continue",
            "confidence": 0.95,
        }

        return self._parse_response(result_json)

    def _build_interpretation_prompt(self, context: str) -> str:
        """
        Prompt estruturado para a IA interpretar a tela.
        ESTE E O PROMPT MAIS IMPORTANTE DO AGENTE.
        Personalize-o para seu sistema especifico.
        """
        return f"""Voce e um agente de automacao analisando uma tela de um {context}.

Analise esta screenshot e retorne um JSON com EXATAMENTE estas chaves:

{{
  "popup_detected": true/false,
  "popup_type": "confirmation|error|warning|info|session_expired|unknown",
  "popup_message": "texto completo do popup se houver",
  "values_found": [
    {{"label": "nome do campo", "value": "valor", "type": "currency|text|number"}}
  ],
  "fields_visible": [
    {{"name": "nome do campo", "filled": true/false, "required": true/false}}
  ],
  "buttons_visible": [
    {{"text": "texto do botao", "type": "primary|secondary|cancel|close"}}
  ],
  "error_detected": true/false,
  "error_message": "mensagem de erro se houver",
  "suggested_action": "continue|dismiss_popup|retry|fill_field|stop|human_review",
  "confidence": 0.0 a 1.0,
  "needs_human_review": true/false,
  "notes": "observacoes adicionais sobre a tela"
}}

REGRAS DE ANALISE:
1. Se houver popup de confirmacao ("Deseja continuar?", "Confirmar?"), marque popup_type como "confirmation"
2. Se houver popup de erro do sistema, marque como "error"
3. Se a sessao expirou, marque como "session_expired"
4. Se houver valores monetarios (R$, valor, margem), extraia-os em values_found
5. Se algum campo obrigatorio estiver vazio, liste-o em fields_visible com filled=false
6. Se voce NAO RECONHECE o popup, marque como "unknown" e needs_human_review=true
7. NUNCA invente dados que nao estao na tela
8. confidence deve ser menor que 0.7 se a tela estiver confusa ou parcialmente carregada
"""

    def _parse_response(self, result: Dict[str, Any]) -> ScreenInterpretation:
        """Converte resposta da IA em objeto tipado"""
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
        )

    async def extract_value_from_screen(
        self, screenshot_bytes: bytes
    ) -> Optional[float]:
        """
        Extrai especificamente um valor monetario da tela.
        Util para a etapa de leitura de resultado da simulacao.
        """
        prompt = """Analise esta tela e encontre o VALOR MONETARIO PRINCIPAL disponivel para o cliente.
        
Retorne APENAS um JSON: {"value": 12345.67} ou {"value": null} se nao encontrar.

Procure por: "valor disponivel", "margem", "limite", "valor para contratacao", etc.
Ignore taxas, parcelas, ou outros valores secundarios.
Retorne o valor como numero (sem R$, sem pontos de milhar)."""

        # Em producao, chamar API conforme o metodo interpret_screenshot
        logger.info("Extraindo valor monetario da tela...")
        return None

    async def save_screenshot(
        self, screenshot_bytes: bytes, lead_id: str, state: str
    ) -> str:
        """Salva screenshot para registro/auditoria"""
        from datetime import datetime

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{lead_id}_{state}_{timestamp}.png"
        filepath = self.screenshot_dir / filename

        with open(filepath, "wb") as f:
            f.write(screenshot_bytes)

        logger.info(f"Screenshot salvo: {filepath}")
        return str(filepath)
