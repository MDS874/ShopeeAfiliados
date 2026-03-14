"""
Módulo: modulos/gerador/prompt.py
Responsabilidade: Construção de prompts e chamada ao Gemini para geração de mensagens.
Temperatura: 0.7 (criativo — mensagem humanizada)
Modelo: gemini-pro
Implementação completa: Fase 4

Prompt de geração (seção 8.2 do documento técnico):
  SYSTEM: Você é o assistente de conteúdo da {persona}. Tom: {tom_de_voz}.
  Regras: máx 5 emojis, sempre inclua o link no final, máx 300 chars.
  USER: Produto: {titulo}, Preço: R${preco_atual} (era R${preco_original}),
        Desconto: {desconto}%, Destaque: {destaque_principal}, Link: {link_afiliado}
"""
import asyncio
import logging
from typing import TYPE_CHECKING, Optional

from app.nucleo.registrador import obter_logger
from app.modulos.gerador.validador import validar_mensagem

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.gerador.prompt")

SYSTEM_PROMPT_GERACAO = (
    "Você é o assistente de conteúdo da persona descrita abaixo. "
    "Escreva mensagens para grupos de WhatsApp no tom definido. "
    "Regras: máximo 5 emojis, sempre inclua o link no final, "
    "nunca mencione concorrentes, máximo 300 caracteres.\n\n"
    "Persona: {nome}\n"
    "Tom de voz: {tom_de_voz}\n"
    "Descrição: {descricao_perfil}"
)


class GeradorMensagem:
    """
    Gera mensagens de oferta personalizadas por persona usando Google Gemini.
    Aplica pós-processamento e tenta reprocessar se a validação falhar (máx 2 tentativas).
    """

    def __init__(self) -> None:
        self._modelo = None

    def _inicializar_modelo(self):
        """Inicializa o cliente Gemini com temperature=0.7."""
        import google.generativeai as genai
        from app.nucleo.config import obter_configuracoes
        cfg = obter_configuracoes()
        genai.configure(api_key=cfg.gemini_api_key)
        return genai.GenerativeModel(
            model_name="gemini-pro",
            generation_config={"temperature": 0.7, "max_output_tokens": 200},
        )

    def _construir_prompt_usuario(
        self,
        oferta: "Oferta",
        persona: "Persona",
        destaque_principal: str,
        link_afiliado: str,
    ) -> str:
        """
        Constrói o prompt de geração com dados da oferta e persona.
        Conforme template da seção 8.2 do documento técnico.
        """
        return (
            f"Crie uma mensagem de oferta:\n"
            f"Produto: {oferta.titulo}\n"
            f"Preço: R$ {oferta.preco_atual:.2f}"
            + (f" (era R$ {oferta.preco_original:.2f})" if oferta.preco_original else "")
            + "\n"
            + (f"Desconto: {oferta.percentual_desconto:.0f}%\n" if oferta.percentual_desconto else "")
            + f"Destaque: {destaque_principal}\n"
            f"Link: {link_afiliado}"
        )

    async def gerar(
        self,
        oferta: "Oferta",
        persona: "Persona",
        destaque_principal: str,
        link_afiliado: str,
    ) -> Optional[str]:
        """
        Gera mensagem de oferta para WhatsApp.
        Tenta até 2 vezes se a validação falhar.
        Returns:
            Mensagem formatada pronta para envio. None se falhar após 2 tentativas.
        """
        if self._modelo is None:
            self._modelo = self._inicializar_modelo()

        system_prompt = SYSTEM_PROMPT_GERACAO.format(
            nome=persona.nome,
            tom_de_voz=persona.tom_de_voz,
            descricao_perfil=persona.descricao_perfil or "",
        )
        user_prompt = self._construir_prompt_usuario(
            oferta, persona, destaque_principal, link_afiliado
        )

        ultima_mensagem: Optional[str] = None

        for tentativa in range(2):
            try:
                resposta = await asyncio.to_thread(
                    self._modelo.generate_content,
                    [system_prompt, user_prompt],
                )
                mensagem = resposta.text.strip()
            except Exception as exc:
                logger.warning(
                    "Gemini gerador falhou na tentativa %d",
                    tentativa + 1,
                    extra={"erro": str(exc)},
                )
                return None

            resultado_val = validar_mensagem(mensagem, link_afiliado)
            if resultado_val.valida:
                logger.debug(
                    "Mensagem gerada com sucesso na tentativa %d",
                    tentativa + 1,
                )
                return mensagem

            # Falhou — preparar prompt de correção para próxima tentativa
            ultima_mensagem = mensagem
            logger.debug(
                "Validação falhou na tentativa %d: %s",
                tentativa + 1,
                resultado_val.erros,
            )
            if tentativa == 0 and resultado_val.instrucao_correcao:
                user_prompt = (
                    f"{resultado_val.instrucao_correcao}\n\n"
                    f"Mensagem anterior (incorreta):\n{ultima_mensagem}\n\n"
                    f"Reescreva corrigindo os problemas acima."
                )

        logger.warning(
            "Mensagem inválida após 2 tentativas",
            extra={"persona_id": str(persona.id), "oferta_titulo": oferta.titulo[:50]},
        )
        return None
