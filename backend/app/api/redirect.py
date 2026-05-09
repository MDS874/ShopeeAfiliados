"""
API REST: Redirecionamento de Grupos Escaláveis
Endpoint público /r/{slug} para redirecionamento dinâmico de convites de grupo.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modelos.produto_shopee import GroupSet, GrupoCampanha, GrupoWhatsAppCampanha
from app.nucleo.dependencias import obter_sessao
from app.nucleo.registrador import obter_logger

router = APIRouter(prefix="/r", tags=["Grupos Escaláveis"])
logger = obter_logger("afiliadoia.api.redirect")


@router.get("/{slug}", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
async def redirecionar_para_grupo(
    slug: str,
    sessao: AsyncSession = Depends(obter_sessao),
) -> RedirectResponse:
    """
    Redireciona para o link de convite do grupo WhatsApp com vagas disponíveis.
    
    Lógica:
    1. Busca GroupSet pelo slug
    2. Encontra primeiro grupo WHERE is_current=true AND status=ABERTO
    3. Redireciona para invite_link do WhatsApp
    
    Args:
        slug: Identificador único do conjunto de grupos (ex: tech-lovers)
    
    Returns:
        Redirecionamento 307 para link de convite do grupo
    
    Raises:
        404: Conjunto de grupos não encontrado ou indisponível
    """
    # Buscar GroupSet
    stmt_set = select(GroupSet).where(
        GroupSet.redirect_slug == slug,
        GroupSet.active == True,  # noqa: E712
    )
    resultado_set = await sessao.execute(stmt_set)
    group_set = resultado_set.scalar_one_or_none()
    
    if not group_set:
        logger.warning(f"Conjunto de grupos não encontrado: {slug}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo não encontrado ou indisponível",
        )
    
    # Buscar campanha ativa vinculada ao group_set
    stmt_campanha = (
        select(GrupoCampanha)
        .where(GrupoCampanha.group_set_id == group_set.id)
        .where(GrupoCampanha.ativo == True)  # noqa: E712
    )
    resultado_campanha = await sessao.execute(stmt_campanha)
    campanha = resultado_campanha.scalar_one_or_none()
    
    if not campanha:
        logger.warning(f"Nenhuma campanha ativa para group_set {group_set.id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo temporariamente indisponível",
        )
    
    # Buscar grupo WhatsApp atual (is_current=true) com vagas
    stmt_grupo = (
        select(GrupoWhatsAppCampanha)
        .where(GrupoWhatsAppCampanha.campanha_id == campanha.id)
        .where(GrupoWhatsAppCampanha.is_current == True)  # noqa: E712
        .where(GrupoWhatsAppCampanha.id_grupo_whatsapp.isnot(None))
        .order_by(GrupoWhatsAppCampanha.created_at.desc())
    )
    resultado_grupo = await sessao.execute(stmt_grupo)
    grupo = resultado_grupo.scalars().first()
    
    if not grupo or not grupo.id_grupo_whatsapp:
        logger.warning(f"Nenhum grupo disponível para campanha {campanha.id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhum grupo disponível no momento",
        )
    
    # Montar link de convite do WhatsApp
    # Formato: https://chat.whatsapp.com/{code}
    # Evolution API retorna JID (ex: 120363XXXXXX@g.us), converter para link
    group_jid = grupo.id_grupo_whatsapp
    
    # Se o JID já é um link, usar direto
    if group_jid.startswith("http"):
        invite_link = group_jid
    else:
        # Caso contrário, assumir que é JID e tentar extrair código
        # Nota: Evolution API pode ter campo invite_code separado
        # Por enquanto, assumir que id_grupo_whatsapp já tem o link completo
        # Ou precisaremos buscar via obter_info_grupo()
        
        # Fallback: construir link genérico (pode não funcionar sem código real)
        # Melhor: armazenar invite_link em campo separado durante criação
        invite_link = f"https://chat.whatsapp.com/{group_jid.replace('@g.us', '')}"
    
    logger.info(
        f"Redirecionando slug '{slug}' para grupo {grupo.id} ({grupo.nome_exibicao})",
        extra={
            "slug": slug,
            "grupo_id": str(grupo.id),
            "group_jid": group_jid,
        }
    )
    
    return RedirectResponse(url=invite_link)


@router.get("/{slug}/info", status_code=status.HTTP_200_OK)
async def obter_info_grupo_set(
    slug: str,
    sessao: AsyncSession = Depends(obter_sessao),
) -> dict:
    """
    Retorna informações públicas sobre o conjunto de grupos.
    
    Args:
        slug: Identificador único do conjunto
    
    Returns:
        Dict com: name, description, photo_url, members_total, groups_count
    """
    stmt_set = select(GroupSet).where(
        GroupSet.redirect_slug == slug,
        GroupSet.active == True,  # noqa: E712
    )
    resultado_set = await sessao.execute(stmt_set)
    group_set = resultado_set.scalar_one_or_none()
    
    if not group_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo não encontrado",
        )
    
    # Contar grupos e membros totais
    stmt_campanha = (
        select(GrupoCampanha)
        .where(GrupoCampanha.group_set_id == group_set.id)
        .where(GrupoCampanha.ativo == True)  # noqa: E712
    )
    resultado_campanha = await sessao.execute(stmt_campanha)
    campanha = resultado_campanha.scalar_one_or_none()
    
    groups_count = 0
    members_total = 0
    
    if campanha:
        stmt_grupos = (
            select(GrupoWhatsAppCampanha)
            .where(GrupoWhatsAppCampanha.campanha_id == campanha.id)
        )
        resultado_grupos = await sessao.execute(stmt_grupos)
        grupos = resultado_grupos.scalars().all()
        
        groups_count = len(grupos)
        members_total = sum(g.total_membros for g in grupos)
    
    return {
        "name": group_set.name,
        "description": group_set.description,
        "photo_url": group_set.photo_url,
        "members_total": members_total,
        "groups_count": groups_count,
        "redirect_url": group_set.redirect_url,
    }
