"""
Módulo: modulos/classificador/gemini.py
Responsabilidade: Classificação de ofertas por persona usando Google Gemini.
Temperatura: 0.2 (determinístico — saída JSON estruturada)
Modelo: gemini-pro
Implementação completa: Fase 4

Prompt de classificação (seção 8.1 do documento técnico):
  SYSTEM: Você é um especialista em marketing de afiliados. Avalie se a oferta é
  adequada para a persona. Retorne APENAS um JSON válido, sem texto adicional.
  USER: { "oferta": {...}, "persona": {...} }
  OUTPUT: { "pontuacao": 8.5, "aprovado": true, "motivo": "...", "destaque_principal": "..." }
"""
import asyncio
import json
import logging
from typing import TYPE_CHECKING, Optional

from app.nucleo.registrador import obter_logger

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.classificador.gemini")

# Template do prompt de classificação (seção 8.1 do documento técnico)
SYSTEM_PROMPT_CLASSIFICACAO = (
    "Você é um especialista em marketing de afiliados. "
    "Avalie se a oferta é adequada para a persona. "
    "Retorne APENAS um JSON válido, sem texto adicional e sem markdown."
)

SCHEMA_SAIDA_CLASSIFICACAO = {
    "pontuacao": "float (0.0 a 10.0)",
    "aprovado": "boolean",
    "motivo": "string",
    "destaque_principal": "string",
}


class ClassificadorGemini:
    """
    Classifica a relevância de uma oferta para uma persona específica.
    Usa temperature=0.2 para resultado mais determinístico e estruturado.
    """

    def __init__(self) -> None:
        self._modelo = None  # Inicializado em _inicializar_modelo()

    def _inicializar_modelo(self):
        """Inicializa o cliente Gemini. Lazy loading para evitar import na startup."""
        import google.generativeai as genai
        from app.nucleo.config import obter_configuracoes
        cfg = obter_configuracoes()
        genai.configure(api_key=cfg.gemini_api_key)
        return genai.GenerativeModel(
            model_name="gemini-pro",
            generation_config={"temperature": 0.2, "max_output_tokens": 500},
        )

    def _construir_prompt(
        self,
        oferta: "Oferta",
        persona: "Persona",
    ) -> str:
        """
        Constrói o prompt de classificação com dados reais.
        Conforme template da seção 8.1 do documento técnico.
        """
        dados = {
            "oferta": {
                "titulo": oferta.titulo,
                "categorias": oferta.categorias,
                "preco_atual": float(oferta.preco_atual),
                "preco_original": float(oferta.preco_original) if oferta.preco_original else None,
                "percentual_desconto": float(oferta.percentual_desconto) if oferta.percentual_desconto else None,
                "nota_media": float(oferta.nota_media) if oferta.nota_media else None,
                "quantidade_vendas": oferta.quantidade_vendas,
            },
            "persona": {
                "nome": persona.nome,
                "descricao_perfil": persona.descricao_perfil,
                "categorias_interesse": persona.categorias_interesse,
                "pontuacao_minima": float(persona.pontuacao_minima),
            },
        }
        return json.dumps(dados, ensure_ascii=False)

    async def classificar(
        self,
        oferta: "Oferta",
        persona: "Persona",
    ) -> Optional[dict]:
        """
        Classifica a oferta para a persona via Gemini.
        Returns:
            Dict com pontuacao, aprovado, motivo, destaque_principal.
            None se o Gemini retornar resposta inválida (após log).
        """
        if self._modelo is None:
            self._modelo = self._inicializar_modelo()

        prompt_usuario = self._construir_prompt(oferta, persona)

        try:
            resposta = await asyncio.to_thread(
                self._modelo.generate_content,
                [SYSTEM_PROMPT_CLASSIFICACAO, prompt_usuario],
            )
            texto = resposta.text.strip()
            resultado = self._parsear_resposta(texto)

            # Garantir que aprovado reflita pontuação vs limite da persona
            resultado["aprovado"] = float(resultado["pontuacao"]) >= float(persona.pontuacao_minima)

            logger.info(
                "Classificação Gemini concluída",
                extra={
                    "oferta_id": str(oferta.id),
                    "persona_id": str(persona.id),
                    "pontuacao": resultado["pontuacao"],
                    "aprovado": resultado["aprovado"],
                },
            )
            return resultado

        except ValueError as exc:
            # Resposta JSON mal-formada — descartar silenciosamente
            logger.warning(
                "Resposta inválida do Gemini — oferta descartada",
                extra={
                    "oferta_id": str(oferta.id),
                    "persona_id": str(persona.id),
                    "erro": str(exc),
                },
            )
            return None
        except Exception as exc:
            logger.error(
                "Erro inesperado na classificação Gemini",
                extra={
                    "oferta_id": str(oferta.id),
                    "persona_id": str(persona.id),
                    "erro": str(exc),
                },
            )
            return None

    def _parsear_resposta(self, resposta_texto: str) -> dict:
        """
        Parseia a resposta JSON do Gemini.
        O modelo é instruído a retornar APENAS JSON — sem markdown, sem texto extra.
        Em caso de falha: descartar e logar conforme regras do documento.
        Raises:
            ValueError: Se a resposta não for JSON válido ou não contiver campos esperados.
        """
        try:
            dados = json.loads(resposta_texto.strip())
            # Validar campos obrigatórios
            campos_obrigatorios = {"pontuacao", "aprovado", "motivo", "destaque_principal"}
            if not campos_obrigatorios.issubset(dados.keys()):
                raise ValueError(f"Campos faltando: {campos_obrigatorios - dados.keys()}")
            # Validar range da pontuação
            if not 0.0 <= float(dados["pontuacao"]) <= 10.0:
                raise ValueError(f"Pontuação fora do range: {dados['pontuacao']}")
            return dados
        except json.JSONDecodeError as exc:
            logger.error(
                "Gemini retornou resposta não-JSON",
                extra={"resposta": resposta_texto[:200]},
            )
            raise ValueError("Resposta inválida do Gemini") from exc
