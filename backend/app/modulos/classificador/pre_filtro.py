"""
Módulo: modulos/classificador/pre_filtro.py
Responsabilidade: Filtragem de ofertas por relevância de categoria ANTES da chamada ao Gemini.
Objetivo: Reduzir custo de API eliminando combinações oferta+persona claramente irrelevantes.
Implementação completa: Fase 4

Lógica:
  Para cada oferta nova:
    Para cada persona ativa do usuário:
      1. Verificar intersecção entre oferta.categorias e persona.categorias_interesse
      2. Se intersecção vazia → descartar par (sem chamar Gemini)
      3. Se intersecção existe → enfileirar para classificação IA
"""
import logging
from typing import TYPE_CHECKING

from app.nucleo.registrador import obter_logger

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.classificador.pre_filtro")


def filtrar_personas_relevantes(
    oferta: "Oferta",
    personas: list["Persona"],
) -> list["Persona"]:
    """
    Filtra personas que têm ao menos uma categoria em comum com a oferta.
    Esta função é usada ANTES de chamar o Gemini para reduzir custos de API.

    Args:
        oferta: Oferta capturada pelo scraper
        personas: Lista de personas ativas do usuário

    Returns:
        Subset de personas com ao menos uma categoria relevante para a oferta.
        Personas com zero categorias em comum são descartadas silenciosamente.

    Implementação: Fase 4
    """
    personas_relevantes = []
    categorias_oferta = {c.lower() for c in oferta.categorias}

    for persona in personas:
        if not persona.ativa:
            continue

        categorias_persona = {c.lower() for c in persona.categorias_interesse}
        intersecao = categorias_oferta & categorias_persona

        if intersecao:
            logger.debug(
                "Persona relevante encontrada",
                extra={
                    "persona_id": str(persona.id),
                    "oferta_id": str(oferta.id),
                    "intersecao": list(intersecao),
                },
            )
            personas_relevantes.append(persona)
        else:
            logger.debug(
                "Persona descartada pelo pré-filtro",
                extra={
                    "persona_id": str(persona.id),
                    "oferta_id": str(oferta.id),
                },
            )

    return personas_relevantes
