"""
Gerenciador de Grupos WhatsApp Escaláveis
Implementa lógica de criação automática e monitoramento de grupos.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modelos.produto_shopee import (
    GroupSet,
    GrupoWhatsAppCampanha,
    GroupMemberCheck,
    StatusGrupo,
)
from app.modelos.instancia_whatsapp import InstanciaWhatsapp
from app.modulos.publicador.evolution import ClienteEvolutionAPI
from app.nucleo.registrador import obter_logger

logger = obter_logger("afiliadoia.modulos.grupos.manager")


async def calcular_capacidade_grupo(
    grupo: GrupoWhatsAppCampanha,
    max_members: int,
) -> dict:
    """
    Calcula estatísticas de capacidade de um grupo.
    
    Args:
        grupo: Grupo WhatsApp da campanha
        max_members: Máximo de membros permitidos
    
    Returns:
        dict com: total_membros, max_members, percentual_uso, disponivel, need_new_group
    """
    percentual_uso = (grupo.total_membros / max_members * 100) if max_members > 0 else 0
    disponivel = max_members - grupo.total_membros
    need_new_group = percentual_uso >= 90
    
    return {
        "total_membros": grupo.total_membros,
        "max_members": max_members,
        "percentual_uso": round(percentual_uso, 2),
        "disponivel": disponivel,
        "need_new_group": need_new_group,
    }


async def criar_grupo_whatsapp_automatico(
    group_set: GroupSet,
    usuario_id: uuid.UUID,
    numero_grupo: int,
    sessao: AsyncSession,
) -> Optional[GrupoWhatsAppCampanha]:
    """
    Cria um novo grupo WhatsApp físico via Evolution API.
    
    Args:
        group_set: Conjunto de grupos
        usuario_id: ID do usuário proprietário
        numero_grupo: Número sequencial do grupo
        sessao: Sessão de banco de dados
    
    Returns:
        GrupoWhatsAppCampanha criado ou None em caso de erro
    """
    try:
        # Buscar instância Evolution do usuário
        stmt = select(InstanciaWhatsapp).where(
            InstanciaWhatsapp.usuario_id == usuario_id,
            InstanciaWhatsapp.ativa == True,  # noqa: E712
        )
        resultado = await sessao.execute(stmt)
        instancia = resultado.scalar_one_or_none()
        
        if not instancia:
            logger.error(f"Instância Evolution não encontrada para usuário {usuario_id}")
            return None
        
        # Construir nome do grupo com número
        nome_grupo = f"{group_set.name} #{numero_grupo}"
        
        # Cliente Evolution API
        cliente = ClienteEvolutionAPI(
            base_url=f"http://{instancia.nome_container}:{instancia.porta}",
            token=instancia.api_key,
            instancia=instancia.nome_container,
        )
        
        # Criar grupo via API
        logger.info(f"Criando grupo WhatsApp: {nome_grupo}")
        
        # Participantes iniciais (vazio - apenas o bot)
        participantes = []
        
        resposta = await cliente.criar_grupo(
            subject=nome_grupo,
            participants=participantes,
        )
        
        if not resposta or "id" not in resposta:
            logger.error(f"Falha ao criar grupo: {resposta}")
            return None
        
        group_jid = resposta["id"]
        
        # Atualizar descrição se houver
        if group_set.description:
            try:
                await cliente.atualizar_descricao_grupo(
                    group_jid=group_jid,
                    description=group_set.description,
                )
            except Exception as e:
                logger.warning(f"Não foi possível atualizar descrição do grupo: {e}")
        
        # Se houver foto, atualizar
        if group_set.photo_url:
            try:
                await cliente.atualizar_foto_grupo(
                    group_jid=group_jid,
                    foto_url=group_set.photo_url,
                )
            except Exception as e:
                logger.warning(f"Não foi possível atualizar foto do grupo: {e}")
        
        # Criar registro no banco
        novo_grupo = GrupoWhatsAppCampanha(
            campanha_id=None,  # Será associado à campanha depois
            numero=numero_grupo,
            nome_exibicao=nome_grupo,
            id_grupo_whatsapp=group_jid,
            status=StatusGrupo.ABERTO,
            total_membros=0,
            is_current=True,
            last_checked_at=datetime.now(timezone.utc),
        )
        
        sessao.add(novo_grupo)
        await sessao.flush()
        
        logger.info(f"Grupo criado com sucesso: {group_jid}")
        
        return novo_grupo
        
    except Exception as e:
        logger.error(f"Erro ao criar grupo automático: {e}")
        return None


async def verificar_e_criar_novo_grupo(
    group_set: GroupSet,
    grupo_atual: GrupoWhatsAppCampanha,
    sessao: AsyncSession,
) -> Optional[GrupoWhatsAppCampanha]:
    """
    Verifica se o grupo atual atingiu capacidade e cria novo se necessário.
    
    Args:
        group_set: Conjunto de grupos
        grupo_atual: Grupo WhatsApp atual
        sessao: Sessão de banco de dados
    
    Returns:
        Novo grupo criado ou None se não foi necessário
    """
    capacidade = await calcular_capacidade_grupo(
        grupo_atual,
        group_set.max_members_per_group,
    )
    
    if not capacidade["need_new_group"]:
        logger.info(f"Grupo {grupo_atual.id} ainda tem capacidade ({capacidade['percentual_uso']}%)")
        return None
    
    logger.info(
        f"Grupo {grupo_atual.id} atingiu {capacidade['percentual_uso']}% - criando novo grupo"
    )
    
    # Marcar grupo atual como não-atual
    grupo_atual.is_current = False
    grupo_atual.status = StatusGrupo.CHEIO
    
    # Buscar próximo número de grupo
    stmt = (
        select(GrupoWhatsAppCampanha)
        .where(GrupoWhatsAppCampanha.campanha_id == grupo_atual.campanha_id)
        .order_by(GrupoWhatsAppCampanha.numero.desc())
    )
    resultado = await sessao.execute(stmt)
    ultimo_grupo = resultado.scalars().first()
    
    proximo_numero = (ultimo_grupo.numero + 1) if ultimo_grupo else 1
    
    # Criar novo grupo
    novo_grupo = await criar_grupo_whatsapp_automatico(
        group_set=group_set,
        usuario_id=group_set.usuario_id,
        numero_grupo=proximo_numero,
        sessao=sessao,
    )
    
    if novo_grupo:
        # Associar à mesma campanha
        novo_grupo.campanha_id = grupo_atual.campanha_id
        await sessao.flush()
        
        logger.info(f"Novo grupo criado: {novo_grupo.id} (#{proximo_numero})")
    
    return novo_grupo


async def salvar_verificacao_membros(
    grupo_id: uuid.UUID,
    member_count: int,
    sessao: AsyncSession,
) -> None:
    """
    Salva checkpoint de verificação de membros.
    
    Args:
        grupo_id: ID do grupo verificado
        member_count: Número de membros contados
        sessao: Sessão de banco de dados
    """
    check = GroupMemberCheck(
        whatsapp_group_id=grupo_id,
        member_count=member_count,
        checked_at=datetime.now(timezone.utc),
    )
    
    sessao.add(check)
    await sessao.flush()
    
    logger.debug(f"Checkpoint de membros salvo: grupo {grupo_id} = {member_count} membros")
