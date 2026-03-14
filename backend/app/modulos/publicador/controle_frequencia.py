"""
Módulo: modulos/publicador/controle_frequencia.py
Responsabilidade: Verificações antes de cada publicação.
  1. Verificar limite diário do plano (via tabela planos.max_publicacoes_dia)
  2. Detectar duplicatas: oferta_id + grupo_id já publicados
  3. Verificar janela de horário permitida (opcional — configurável)
Implementação completa: Fase 4
"""
import logging
import uuid
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.registrador import obter_logger

if TYPE_CHECKING:
    from app.modelos.plano import Plano

logger = obter_logger("afiliadoia.modulos.publicador.controle_frequencia")


async def verificar_limite_diario(
    sessao: AsyncSession,
    usuario_id: uuid.UUID,
    plano: "Plano",
) -> tuple[bool, int]:
    """
    Verifica se o usuário ainda pode publicar hoje.
    Conta publicações com status ENVIADO cujo grupo pertence ao usuário.

    Returns:
        (pode_publicar: bool, publicacoes_hoje: int)
    """
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    hoje = date.today()

    stmt = (
        select(func.count(Publicacao.id))
        .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .where(
            Persona.usuario_id == usuario_id,
            Publicacao.status == StatusPublicacao.ENVIADO,
            func.date(Publicacao.enviado_em) == hoje,
        )
    )
    resultado = await sessao.execute(stmt)
    publicacoes_hoje: int = resultado.scalar_one()

    if plano.max_publicacoes_dia == -1:
        return True, publicacoes_hoje

    pode_publicar = publicacoes_hoje < plano.max_publicacoes_dia
    return pode_publicar, publicacoes_hoje


async def verificar_duplicata(
    sessao: AsyncSession,
    oferta_id: uuid.UUID,
    grupo_id: uuid.UUID,
) -> bool:
    """
    Verifica se a combinação oferta+grupo já foi publicada.
    Consulta tabela publicacoes por (oferta_id, grupo_id).

    Returns:
        True se já existe publicação (duplicata), False se é nova.
    """
    from app.modelos.publicacao import Publicacao

    stmt = select(Publicacao.id).where(
        Publicacao.oferta_id == oferta_id,
        Publicacao.grupo_id == grupo_id,
    ).limit(1)
    resultado = await sessao.execute(stmt)
    return resultado.scalar_one_or_none() is not None
