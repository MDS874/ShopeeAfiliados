"""
Módulo: modulos/gerador/validador.py
Responsabilidade: Validação pós-geração de mensagens do Gemini.
Regras (seção 8.3 do documento técnico):
  1. Presença do link de afiliado na mensagem
  2. Contagem de emojis ≤ limite configurado (padrão: 5)
  3. Tamanho máximo da mensagem (padrão: 300 caracteres)
  Se qualquer regra falhar → reprocessar com instrução adicional (máx 2 tentativas)
"""
import re
import logging
from dataclasses import dataclass

from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.gerador.validador")

# Regex para detectar emojis (cobre todos os blocos Unicode de emoji)
PATTERN_EMOJI = re.compile(
    "[\U0001F600-\U0001F64F"  # Emoticons
    "\U0001F300-\U0001F5FF"  # Símbolos e pictogramas
    "\U0001F680-\U0001F6FF"  # Transporte e mapas
    "\U0001F1E0-\U0001F1FF"  # Bandeiras
    "\U00002702-\U000027B0"
    "\U000024C2-\U0001F251"
    "]+",
    flags=re.UNICODE,
)


@dataclass
class ResultadoValidacao:
    """Resultado da validação de uma mensagem gerada."""
    valida: bool
    erros: list[str]
    instrucao_correcao: str | None = None


def validar_mensagem(
    mensagem: str,
    link_afiliado: str,
    max_emojis: int = 5,
    max_caracteres: int = 300,
) -> ResultadoValidacao:
    """
    Valida a mensagem gerada pelo Gemini conforme regras da seção 8.3.

    Args:
        mensagem: Texto gerado pelo Gemini
        link_afiliado: Link que deve estar presente na mensagem
        max_emojis: Limite máximo de emojis (configurável no admin)
        max_caracteres: Tamanho máximo da mensagem

    Returns:
        ResultadoValidacao com erros e instrução de correção para reprocessamento
    """
    erros = []
    instrucoes_correcao = []

    # Regra 1: Presença do link de afiliado
    if link_afiliado not in mensagem:
        erros.append("Link de afiliado ausente na mensagem")
        instrucoes_correcao.append(f"Inclua OBRIGATORIAMENTE o link: {link_afiliado}")

    # Regra 2: Contagem de emojis
    emojis = PATTERN_EMOJI.findall(mensagem)
    total_emojis = len(emojis)
    if total_emojis > max_emojis:
        erros.append(f"Muitos emojis: {total_emojis}/{max_emojis}")
        instrucoes_correcao.append(f"Use no máximo {max_emojis} emojis")

    # Regra 3: Tamanho da mensagem
    if len(mensagem) > max_caracteres:
        erros.append(f"Mensagem muito longa: {len(mensagem)}/{max_caracteres} chars")
        instrucoes_correcao.append(f"Reduza para no máximo {max_caracteres} caracteres")

    if erros:
        return ResultadoValidacao(
            valida=False,
            erros=erros,
            instrucao_correcao="CORRIJA: " + "; ".join(instrucoes_correcao),
        )

    return ResultadoValidacao(valida=True, erros=[])
