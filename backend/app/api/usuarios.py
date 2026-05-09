"""
Módulo: api/usuarios.py
Responsabilidade: Endpoints de gestão de usuários, planos e limites.
"""
import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.nucleo.seguranca import hashear_senha, verificar_senha
from app.esquemas.comum import RespostaBase
from app.esquemas.usuario import LimitePlanoResposta, PlanoResumido, UsuarioAtualizar, UsuarioResposta

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.usuarios")


@roteador.get(
    "/planos",
    response_model=RespostaBase[list[PlanoResumido]],
    summary="Listar planos disponíveis",
)
async def listar_planos(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
):
    """Retorna todos os planos ativos, ordenados por preço."""
    from app.modelos.plano import Plano

    resultado = await sessao.execute(
        select(Plano).where(Plano.ativo == True).order_by(Plano.preco_mensal)
    )
    planos = resultado.scalars().all()
    dados = [PlanoResumido.model_validate(p) for p in planos]
    return RespostaBase.sucesso(dados)


@roteador.get(
    "/me",
    response_model=RespostaBase[UsuarioResposta],
    summary="Obter dados do usuário autenticado",
)
async def obter_meu_perfil(
    usuario=Depends(obter_usuario_atual),
):
    """Retorna dados do usuário autenticado, incluindo plano e status do trial."""
    resposta = UsuarioResposta.model_validate(usuario, from_attributes=True)
    return RespostaBase.sucesso(resposta)


@roteador.patch(
    "/me",
    response_model=RespostaBase[UsuarioResposta],
    summary="Atualizar dados pessoais",
)
async def atualizar_meu_perfil(
    dados: UsuarioAtualizar,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Atualiza nome ou troca senha do usuário autenticado."""
    # Atualizar nome
    if dados.nome is not None:
        usuario.nome = dados.nome

    # Trocar senha
    if dados.senha_nova is not None:
        if not dados.senha_atual:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Informe a senha atual para alterar a senha.",
            )
        if not verificar_senha(dados.senha_atual, usuario.senha_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Senha atual incorreta.",
            )
        usuario.senha_hash = hashear_senha(dados.senha_nova)

    await sessao.commit()
    await sessao.refresh(usuario)

    resposta = UsuarioResposta.model_validate(usuario, from_attributes=True)
    return RespostaBase.sucesso(resposta)


@roteador.get(
    "/me/limites",
    response_model=RespostaBase[LimitePlanoResposta],
    summary="Verificar limites do plano atual",
)
async def verificar_limites(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna uso atual vs. limites do plano.
    Usado pelo frontend para banners de upsell e bloqueio de ações.
    """
    from app.modelos.persona import Persona
    from app.modelos.publicacao import Publicacao
    from app.modelos.grupo_whatsapp import GrupoWhatsapp

    plano = usuario.plano
    if not plano:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Plano não encontrado para este usuário.",
        )

    # Contar personas ativas
    personas_count = await sessao.scalar(
        select(func.count(Persona.id)).where(
            Persona.usuario_id == usuario.id,
            Persona.ativa == True,
        )
    )

    # Contar publicações de hoje (UTC)
    hoje_inicio = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    pubs_hoje = await sessao.scalar(
        select(func.count(Publicacao.id))
        .join(GrupoWhatsapp, Publicacao.grupo_id == GrupoWhatsapp.id)
        .join(Persona, GrupoWhatsapp.persona_id == Persona.id)
        .where(
            Persona.usuario_id == usuario.id,
            Publicacao.criado_em >= hoje_inicio,
        )
    )

    resposta = LimitePlanoResposta(
        plano_nome=plano.nome,
        personas_usadas=personas_count or 0,
        personas_max=plano.max_personas,
        publicacoes_hoje=pubs_hoje or 0,
        publicacoes_max_dia=plano.max_publicacoes_dia,
        marketplaces_disponiveis=plano.marketplaces_permitidos,
        features_disponiveis=plano.features_permitidas or [],
        trial_ativo=_em_trial(usuario),
        trial_expira_em=usuario.trial_expira_em,
    )
    return RespostaBase.sucesso(resposta)


# ── Helpers privados ──────────────────────────────────────────────────────────

def _em_trial(usuario) -> bool:
    """Retorna True se o usuário está no período de trial. (Usado apenas em limites)"""
    if not usuario.trial_expira_em:
        return False
    from datetime import datetime, timezone
    return datetime.now(timezone.utc) < usuario.trial_expira_em
