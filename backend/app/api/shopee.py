"""
Módulo: api/shopee.py
Responsabilidade: Endpoints REST para gerenciamento de produtos Shopee,
campanhas de envio e monitoramento de grupos.
"""
import uuid
from datetime import datetime, time, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_serializer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.esquemas.comum import RespostaBase, RespostaPaginada
from app.modelos.produto_shopee import (
    GrupoCampanha,
    GrupoMonitorado,
    GrupoWhatsAppCampanha,
    HistoricoEnvio,
    MensagemMonitorada,
    OrigemProduto,
    ProdutoShopee,
    SendQueue,
    StatusFilaEnvio,
    StatusGrupo,
    StatusProduto,
    AnaliseProdutoPersona,
)
from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.nucleo.registrador import obter_logger

roteador = APIRouter()
logger = obter_logger("afiliadoia.api.shopee")


# ── Schemas de request/response ───────────────────────────────────────────────

class ProdutoShopeeResposta(BaseModel):
    id: uuid.UUID
    shopee_product_id: str
    nome: str
    url_imagem: Optional[str] = None
    preco_original: Optional[float] = None
    preco_com_desconto: float
    percentual_desconto: Optional[float] = None
    percentual_comissao: float
    valor_comissao: Optional[float] = None
    link_afiliado: Optional[str] = None
    categoria: Optional[str] = None
    tags: list[str] = []
    status: StatusProduto
    origem: OrigemProduto = OrigemProduto.API
    avaliacao: Optional[float] = None
    quantidade_vendida: Optional[int] = None
    expira_em: Optional[datetime] = None

    @field_serializer('expira_em')
    def serialize_expira_em(self, dt: Optional[datetime], _info) -> Optional[str]:
        return dt.isoformat() if dt else None

    model_config = {"from_attributes": True}


class AnaliseProdutoPersonaResposta(BaseModel):
    """Schema de resposta para análise de produto por persona de IA"""
    id: uuid.UUID
    produto_id: uuid.UUID
    persona_id: uuid.UUID
    persona_nome: str  # Nome da persona para exibição
    relevante: bool
    pontuacao_relevancia: float
    justificativa: Optional[str] = None
    texto_gerado: Optional[str] = None
    criado_em: datetime

    @field_serializer('criado_em')
    def serialize_criado_em(self, dt: datetime, _info) -> str:
        return dt.isoformat()

    model_config = {"from_attributes": True}


class ProdutoComAnalisesResposta(ProdutoShopeeResposta):
    """Produto Shopee com lista de análises de IA"""
    analises: list[AnaliseProdutoPersonaResposta] = []
    total_analises: int = 0
    analises_relevantes: int = 0


class CriarCampanhaRequisicao(BaseModel):
    persona_id: uuid.UUID
    nome: str = Field(..., min_length=1, max_length=200)
    max_membros_por_grupo: int = Field(250, ge=5, le=1000)
    horario_inicio_envio: Optional[time] = None
    horario_fim_envio: Optional[time] = None
    max_envios_por_dia: int = Field(5, ge=1, le=50)


class AtualizarCampanhaRequisicao(BaseModel):
    nome: Optional[str] = Field(None, min_length=1, max_length=200)
    max_membros_por_grupo: Optional[int] = Field(None, ge=5, le=1000)
    horario_inicio_envio: Optional[time] = None
    horario_fim_envio: Optional[time] = None
    max_envios_por_dia: Optional[int] = Field(None, ge=1, le=50)
    ativo: Optional[bool] = None


class CampanhaResposta(BaseModel):
    id: uuid.UUID
    persona_id: uuid.UUID
    nome: str
    max_membros_por_grupo: int
    horario_inicio_envio: Optional[time] = None
    horario_fim_envio: Optional[time] = None
    max_envios_por_dia: int
    ativo: bool
    total_grupos: int = 0
    # ── Métricas calculadas ──
    total_membros: int = 0
    total_enviados: int = 0
    total_pendentes: int = 0
    total_falhas: int = 0
    enviados_hoje: int = 0

    model_config = {"from_attributes": True}


class GrupoWhatsAppCampanhaResposta(BaseModel):
    id: uuid.UUID
    campanha_id: uuid.UUID
    numero: int
    nome_exibicao: Optional[str] = None
    id_grupo_whatsapp: Optional[str] = None
    status: StatusGrupo
    total_membros: int

    model_config = {"from_attributes": True}


class AdicionarGrupoRequisicao(BaseModel):
    id_grupo_whatsapp: str = Field(..., min_length=5, max_length=200)
    nome_exibicao: Optional[str] = Field(None, max_length=300)


class GrupoWhatsAppDisponivel(BaseModel):
    """Grupo WhatsApp disponível para adicionar em campanhas"""
    id: uuid.UUID
    persona_id: uuid.UUID
    id_grupo_whatsapp: str
    nome: str
    membros_estimados: Optional[int] = None
    ativo: bool

    model_config = {"from_attributes": True}

    model_config = {"from_attributes": True}


class GrupoMonitoradoResposta(BaseModel):
    id: int
    group_jid: str
    nome_grupo: Optional[str] = None
    ativo: bool
    capturar_todas_mensagens: bool

    model_config = {"from_attributes": True}


class AtividadeResposta(BaseModel):
    total_mensagens: int
    mensagens_com_shopee: int
    produtos_clonados: int


class EnviarManualRequisicao(BaseModel):
    """Body para envio manual de produto — escolha explícita de campanha, sem análise IA."""
    campanha_id: uuid.UUID = Field(..., description="ID da campanha para a qual enviar o produto")


# ── Endpoints Produtos ────────────────────────────────────────────────────────

@roteador.get(
    "/produtos",
    response_model=RespostaBase[RespostaPaginada[ProdutoShopeeResposta]],
    summary="Listar produtos Shopee",
)
async def listar_produtos(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    status_filtro: Optional[StatusProduto] = Query(None, alias="status"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
):
    """Lista produtos Shopee capturados, opcionalmente filtrados por status."""
    stmt = select(ProdutoShopee)
    if status_filtro:
        stmt = stmt.where(ProdutoShopee.status == status_filtro)

    total = await sessao.scalar(select(func.count()).select_from(stmt.subquery()))

    stmt = stmt.order_by(ProdutoShopee.buscado_em.desc())
    stmt = stmt.offset((pagina - 1) * por_pagina).limit(por_pagina)
    resultado = await sessao.execute(stmt)
    produtos = resultado.scalars().all()

    itens = [ProdutoShopeeResposta.model_validate(p) for p in produtos]
    return RespostaBase.sucesso(
        RespostaPaginada.criar(itens=itens, total=total or 0, pagina=pagina, por_pagina=por_pagina)
    )


@roteador.get(
    "/stats",
    response_model=RespostaBase[dict],
    summary="Contadores globais de produtos Shopee por status",
)
async def stats_produtos(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna contagens de produtos por status (não paginados)."""
    from sqlalchemy import case as sa_case
    resultado = await sessao.execute(
        select(
            func.count().label("total"),
            func.count(sa_case((ProdutoShopee.status == StatusProduto.APROVADO, 1))).label("aprovados"),
            func.count(sa_case((ProdutoShopee.status == StatusProduto.PENDENTE, 1))).label("pendentes"),
            func.count(sa_case((ProdutoShopee.status == StatusProduto.ENVIADO, 1))).label("enviados"),
            func.count(sa_case((ProdutoShopee.status == StatusProduto.REJEITADO, 1))).label("rejeitados"),
        )
    )
    row = resultado.one()
    return RespostaBase.sucesso({
        "total": row.total,
        "aprovados": row.aprovados,
        "pendentes": row.pendentes,
        "enviados": row.enviados,
        "rejeitados": row.rejeitados,
    })


@roteador.get(
    "/categorias",
    response_model=RespostaBase[list[str]],
    summary="Categorias distintas de produtos Shopee",
)
async def listar_categorias(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna todas as categorias distintas presentes em produtos_shopee."""
    res = await sessao.execute(
        select(ProdutoShopee.categoria)
        .where(ProdutoShopee.categoria.isnot(None))
        .distinct()
        .order_by(ProdutoShopee.categoria)
    )
    return RespostaBase.sucesso([row[0] for row in res.all()])


@roteador.post(
    "/produtos/buscar-agora",
    response_model=RespostaBase[dict],
    summary="Disparar busca imediata de ofertas Shopee",
)
async def buscar_ofertas_agora(
    usuario=Depends(obter_usuario_atual),
):
    """Enfileira a task de busca de ofertas Shopee imediatamente."""
    from app.worker import tarefa_buscar_ofertas_shopee
    resultado = tarefa_buscar_ofertas_shopee.delay()
    return RespostaBase.sucesso({"task_id": resultado.id, "mensagem": "Busca enfileirada"})


@roteador.post(
    "/produtos/analisar-todos",
    response_model=RespostaBase[dict],
    summary="Analisar todos os produtos pendentes",
)
async def analisar_todos_produtos(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Dispara análise de todos os produtos pendentes com todas as personas ativas."""
    from app.worker import tarefa_analisar_produto_shopee

    # Buscar todos os produtos pendentes
    stmt = select(ProdutoShopee).where(ProdutoShopee.status == StatusProduto.PENDENTE)
    resultado = await sessao.execute(stmt)
    produtos = resultado.scalars().all()

    if not produtos:
        return RespostaBase.sucesso({"mensagem": "Nenhum produto pendente para analisar", "total": 0})

    # Disparar tarefa de análise para cada produto
    tasks_disparadas = 0
    for produto in produtos:
        try:
            tarefa_analisar_produto_shopee.delay(str(produto.id))
            tasks_disparadas += 1
        except Exception as exc:
            logger.warning(f"Falha ao disparar análise de produto {produto.id}: {exc}")

    return RespostaBase.sucesso({
        "mensagem": f"Análise iniciada para {tasks_disparadas} produtos",
        "total": tasks_disparadas
    })


@roteador.post(
    "/produtos/{produto_id}/reanalisar",
    response_model=RespostaBase[dict],
    summary="Reanalisar um produto individualmente",
)
async def reanalisar_produto(
    produto_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Remove análises anteriores e despacha nova análise de IA para o produto."""
    from sqlalchemy import delete as _delete
    from app.worker import tarefa_analisar_produto_shopee

    produto = await sessao.get(ProdutoShopee, produto_id)
    if not produto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto não encontrado")

    await sessao.execute(
        _delete(AnaliseProdutoPersona).where(AnaliseProdutoPersona.produto_id == produto_id)
    )
    await sessao.commit()

    tarefa_analisar_produto_shopee.delay(str(produto_id))

    return RespostaBase.sucesso({"mensagem": "Reanálise iniciada", "produto_id": str(produto_id)})


@roteador.get(
    "/produtos/{produto_id}/analises",
    response_model=RespostaBase[list[AnaliseProdutoPersonaResposta]],
    summary="Listar análises de IA de um produto",
)
async def listar_analises_produto(
    produto_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna todas as análises de IA realizadas para um produto específico,
    apenas das personas do usuário autenticado.
    """
    from app.modelos.persona import Persona

    # Verificar se produto existe
    res_produto = await sessao.execute(
        select(ProdutoShopee).where(ProdutoShopee.id == produto_id)
    )
    produto = res_produto.scalar_one_or_none()
    if not produto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto não encontrado")

    # Buscar análises do produto (apenas personas do usuário)
    stmt = (
        select(AnaliseProdutoPersona, Persona.nome)
        .join(Persona, Persona.id == AnaliseProdutoPersona.persona_id)
        .where(
            AnaliseProdutoPersona.produto_id == produto_id,
            Persona.usuario_id == usuario.id,
        )
        .order_by(AnaliseProdutoPersona.criado_em.desc())
    )
    resultado = await sessao.execute(stmt)
    rows = resultado.all()

    analises = []
    for analise, persona_nome in rows:
        resposta = AnaliseProdutoPersonaResposta(
            id=analise.id,
            produto_id=analise.produto_id,
            persona_id=analise.persona_id,
            persona_nome=persona_nome,
            relevante=analise.relevante,
            pontuacao_relevancia=analise.pontuacao_relevancia,
            justificativa=analise.justificativa,
            texto_gerado=analise.texto_gerado,
            criado_em=analise.criado_em,
        )
        analises.append(resposta)

    return RespostaBase.sucesso(analises)


@roteador.get(
    "/produtos-com-analises",
    response_model=RespostaBase[RespostaPaginada[ProdutoComAnalisesResposta]],
    summary="Listar produtos Shopee com análises de IA",
)
async def listar_produtos_com_analises(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    status_filtro: Optional[StatusProduto] = Query(None, alias="status"),
    origem_filtro: Optional[OrigemProduto] = Query(None, alias="origem"),
    apenas_com_analises: bool = Query(False, description="Retornar apenas produtos que possuem análises"),
    apenas_relevantes: bool = Query(False, description="Retornar apenas produtos com análises relevantes"),
    persona_id: Optional[uuid.UUID] = Query(None, description="Filtrar por persona específica"),
    busca: Optional[str] = Query(None, description="Busca por nome do produto"),
    categorias: Optional[str] = Query(None, description="Categorias separadas por vírgula"),
    comissao_min_pct: Optional[float] = Query(None, ge=0, description="Comissão mínima em %"),
    comissao_min_brl: Optional[float] = Query(None, ge=0, description="Comissão mínima em R$"),
    data_de: Optional[str] = Query(None, description="Coletado a partir de (YYYY-MM-DD)"),
    data_ate: Optional[str] = Query(None, description="Coletado até (YYYY-MM-DD)"),
    ordenar_por: Optional[str] = Query(None, description="Campo de ordenação: buscado_em|comissao|preco|avaliacao"),
    ordem: Optional[str] = Query(None, description="asc ou desc"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
):
    """
    Lista produtos Shopee com suas análises de IA.
    Permite filtrar por status, persona, e relevância das análises.
    """
    from app.modelos.persona import Persona
    from sqlalchemy.orm import selectinload

    # Query base de produtos
    stmt = select(ProdutoShopee).options(
        selectinload(ProdutoShopee.analises)
    )
    
    if status_filtro:
        stmt = stmt.where(ProdutoShopee.status == status_filtro)

    # Se filtrar apenas produtos com análises
    if apenas_com_analises or apenas_relevantes or persona_id:
        # Subquery para produtos com análises
        subq = select(AnaliseProdutoPersona.produto_id).join(
            Persona, Persona.id == AnaliseProdutoPersona.persona_id
        ).where(Persona.usuario_id == usuario.id)
        
        if apenas_relevantes:
            subq = subq.where(AnaliseProdutoPersona.relevante == True)  # noqa: E712
        
        if persona_id:
            # Verificar se persona pertence ao usuário
            res_persona = await sessao.execute(
                select(Persona).where(
                    Persona.id == persona_id,
                    Persona.usuario_id == usuario.id,
                )
            )
            if not res_persona.scalar_one_or_none():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona não encontrada")
            subq = subq.where(AnaliseProdutoPersona.persona_id == persona_id)
        
        stmt = stmt.where(ProdutoShopee.id.in_(subq))

    # Filtros adicionais por campos do produto
    if busca:
        stmt = stmt.where(ProdutoShopee.nome.ilike(f'%{busca}%'))
    if categorias:
        cat_list = [c.strip() for c in categorias.split(',') if c.strip()]
        if cat_list:
            stmt = stmt.where(ProdutoShopee.categoria.in_(cat_list))
    if comissao_min_pct is not None:
        stmt = stmt.where(ProdutoShopee.percentual_comissao >= comissao_min_pct)
    if comissao_min_brl is not None:
        comissao_brl_expr = func.coalesce(
            ProdutoShopee.valor_comissao,
            ProdutoShopee.preco_com_desconto * ProdutoShopee.percentual_comissao / 100.0,
        )
        stmt = stmt.where(comissao_brl_expr >= comissao_min_brl)
    if origem_filtro:
        stmt = stmt.where(ProdutoShopee.origem == origem_filtro)

    if data_de:
        try:
            from datetime import date
            dt = date.fromisoformat(data_de)
            stmt = stmt.where(func.date(ProdutoShopee.buscado_em) >= dt)
        except ValueError:
            pass
    if data_ate:
        try:
            from datetime import date
            dt = date.fromisoformat(data_ate)
            stmt = stmt.where(func.date(ProdutoShopee.buscado_em) <= dt)
        except ValueError:
            pass

    # Total
    total = await sessao.scalar(select(func.count()).select_from(stmt.subquery()))

    # Ordenação
    _colunas_ordenacao = {
        "buscado_em": ProdutoShopee.buscado_em,
        "comissao": ProdutoShopee.percentual_comissao,
        "preco": ProdutoShopee.preco_com_desconto,
        "avaliacao": ProdutoShopee.avaliacao,
    }
    col_ord = _colunas_ordenacao.get(ordenar_por or "", ProdutoShopee.buscado_em)
    if (ordem or "desc").lower() == "asc":
        stmt = stmt.order_by(col_ord.asc())
    else:
        stmt = stmt.order_by(col_ord.desc())
    stmt = stmt.offset((pagina - 1) * por_pagina).limit(por_pagina)
    resultado = await sessao.execute(stmt)
    produtos = resultado.scalars().all()

    # Buscar personas do usuário para filtrar análises
    res_personas = await sessao.execute(
        select(Persona.id, Persona.nome).where(Persona.usuario_id == usuario.id)
    )
    personas_map = {p_id: p_nome for p_id, p_nome in res_personas.all()}

    # Montar resposta com análises
    itens = []
    for produto in produtos:
        # Filtrar apenas análises das personas do usuário
        analises_filtradas = [
            a for a in produto.analises
            if a.persona_id in personas_map
        ]
        
        # Construir lista de análises
        analises = [
            AnaliseProdutoPersonaResposta(
                id=a.id,
                produto_id=a.produto_id,
                persona_id=a.persona_id,
                persona_nome=personas_map[a.persona_id],
                relevante=a.relevante,
                pontuacao_relevancia=a.pontuacao_relevancia,
                justificativa=a.justificativa,
                texto_gerado=a.texto_gerado,
                criado_em=a.criado_em,
            )
            for a in analises_filtradas
        ]
        
        # Contar análises relevantes
        analises_relevantes = sum(1 for a in analises if a.relevante)
        
        produto_resp = ProdutoComAnalisesResposta(
            **ProdutoShopeeResposta.model_validate(produto).model_dump(),
            analises=analises,
            total_analises=len(analises),
            analises_relevantes=analises_relevantes,
        )
        itens.append(produto_resp)

    return RespostaBase.sucesso(
        RespostaPaginada.criar(itens=itens, total=total or 0, pagina=pagina, por_pagina=por_pagina)
    )


@roteador.post(
    "/produtos/{produto_id}/enviar-grupo",
    response_model=RespostaBase[dict],
    summary="Enviar produto aprovado para grupos WhatsApp",
)
async def enviar_produto_para_grupo(
    produto_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    forcar_reenvio: bool = Query(False, description="Permitir reenvio mesmo se já enviado antes"),
):
    """Dispara envio de um produto aprovado para os grupos WhatsApp das campanhas ativas."""
    from app.modelos.produto_shopee import AnaliseProdutoPersona
    from app.modelos.persona import Persona
    from app.worker import tarefa_enviar_oferta_shopee_grupos, tarefa_analisar_produto_shopee

    # Verificar se produto existe
    res_produto = await sessao.execute(
        select(ProdutoShopee).where(ProdutoShopee.id == produto_id)
    )
    produto = res_produto.scalar_one_or_none()
    if not produto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto não encontrado")

    # Bloquear envio de oferta expirada (> 48h desde a coleta)
    from datetime import timedelta
    if produto.status == StatusProduto.EXPIRADO or (
        produto.buscado_em and
        datetime.now(timezone.utc) > produto.buscado_em + timedelta(hours=48)
    ):
        # Garantir que o status esteja atualizado
        if produto.status != StatusProduto.EXPIRADO:
            produto.status = StatusProduto.EXPIRADO
            await sessao.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Esta oferta expirou (coleta > 48h). Use 'Coletar novamente' para atualizar os dados antes de enviar.",
        )

    # Se forçar reenvio, limpar histórico deste produto
    if forcar_reenvio:
        from sqlalchemy import delete as sql_delete
        from app.modelos.produto_shopee import HistoricoEnvio
        
        # Deletar TODO histórico deste produto para permitir reenvio
        stmt_del = sql_delete(HistoricoEnvio).where(HistoricoEnvio.produto_id == produto_id)
        result = await sessao.execute(stmt_del)
        await sessao.commit()
        
        linhas_deletadas = result.rowcount
        logger.info(
            f"FORÇAR REENVIO: {linhas_deletadas} registros deletados do histórico para produto {produto_id}",
            extra={"produto_id": str(produto_id), "registros_deletados": linhas_deletadas}
        )

    # Buscar análises relevantes do produto para as personas do usuário
    stmt = (
        select(AnaliseProdutoPersona)
        .join(Persona, Persona.id == AnaliseProdutoPersona.persona_id)
        .where(
            AnaliseProdutoPersona.produto_id == produto_id,
            AnaliseProdutoPersona.relevante == True,  # noqa: E712
            Persona.usuario_id == usuario.id,
            Persona.ativa == True,  # noqa: E712
        )
    )
    res_analises = await sessao.execute(stmt)
    analises = res_analises.scalars().all()

    if not analises:
        # Se não há análises, disparar análise automática primeiro
        logger.info(f"Produto {produto_id} sem análise. Disparando análise automática para usuário {usuario.id}")
        tarefa_analisar_produto_shopee.delay(str(produto_id))
        return RespostaBase.sucesso({
            "mensagem": "Produto sem análise IA. Análise iniciada automaticamente. Tente enviar novamente em alguns segundos.",
            "total": 0,
            "analise_disparada": True
        })

    # Enfileirar produto para envio em vez de disparar imediatamente
    from app.modelos.produto_shopee import SendQueue, StatusFilaEnvio, OrigemMatch
    from datetime import datetime, timezone
    
    agora = datetime.now(timezone.utc)
    items_enfileirados = 0
    
    for analise in analises:
        # Buscar campanhas ativas desta persona
        res_campanhas = await sessao.execute(
            select(GrupoCampanha).where(
                GrupoCampanha.usuario_id == usuario.id,
                GrupoCampanha.persona_id == analise.persona_id,
                GrupoCampanha.ativo == True,  # noqa: E712
            )
        )
        campanhas = res_campanhas.scalars().all()
        
        for campanha in campanhas:
            # Verificar se já existe item na fila (evitar duplicatas)
            res_fila = await sessao.execute(
                select(SendQueue).where(
                    SendQueue.campaign_id == campanha.id,
                    SendQueue.product_id == produto_id,
                    SendQueue.status.in_([
                        StatusFilaEnvio.PENDING,
                        StatusFilaEnvio.GENERATING,
                        StatusFilaEnvio.READY,
                        StatusFilaEnvio.SENDING,
                    ]),
                )
            )
            
            item_existente = res_fila.scalar_one_or_none()
            
            if item_existente is None:
                item_fila = SendQueue(
                    campaign_id=campanha.id,
                    user_id=usuario.id,
                    product_id=produto_id,
                    persona_id=analise.persona_id,
                    origin=OrigemMatch.MANUAL,
                    status=StatusFilaEnvio.PENDING,
                    scheduled_after=agora,  # Enviar o quanto antes (manual tem prioridade)
                )
                sessao.add(item_fila)
                items_enfileirados += 1
                logger.info(
                    f"Produto {produto_id} enfileirado manualmente para campanha {campanha.id}",
                    extra={"forcar_reenvio": forcar_reenvio}
                )
            else:
                logger.info(
                    f"Produto {produto_id} já está na fila para campanha {campanha.id}",
                    extra={"status_fila": item_existente.status}
                )
    
    await sessao.commit()

    return RespostaBase.sucesso({
        "mensagem": f"Produto enfileirado para {items_enfileirados} campanha(s)" + (" (reenvio forçado)" if forcar_reenvio else ""),
        "total": items_enfileirados,
        "analise_disparada": False
    })


@roteador.post(
    "/produtos/{produto_id}/enviar-manual",
    response_model=RespostaBase[dict],
    summary="Enviar produto manualmente para campanha específica (sem análise IA)",
)
async def enviar_produto_manual(
    produto_id: uuid.UUID,
    body: EnviarManualRequisicao,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Enfileira um produto para envio imediato na campanha escolhida pelo usuário,
    sem qualquer análise de IA. A decisão do usuário é soberana.

    Cria também um registro em `analises_envio_manual` para o job diário
    de análise retroativa poder identificar por que o produto não foi enviado
    automaticamente e gerar sugestões de melhoria da persona.
    """
    from app.modelos.produto_shopee import SendQueue, StatusFilaEnvio, OrigemMatch, AnaliseEnvioManual
    from datetime import timezone

    # ── 1. Validar produto ────────────────────────────────────────────────
    res_produto = await sessao.execute(
        select(ProdutoShopee).where(ProdutoShopee.id == produto_id)
    )
    produto = res_produto.scalar_one_or_none()
    if not produto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto não encontrado")

    # ── 2. Validar campanha (deve pertencer ao usuário e estar ativa) ─────
    res_campanha = await sessao.execute(
        select(GrupoCampanha).where(
            GrupoCampanha.id == body.campanha_id,
            GrupoCampanha.usuario_id == usuario.id,
            GrupoCampanha.ativo == True,  # noqa: E712
        )
    )
    campanha = res_campanha.scalar_one_or_none()
    if not campanha:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campanha não encontrada ou inativa",
        )

    # ── 3. Verificar se há grupos WhatsApp cadastrados ────────────────────
    res_grupos = await sessao.execute(
        select(GrupoWhatsAppCampanha).where(
            GrupoWhatsAppCampanha.campanha_id == campanha.id,
        )
    )
    grupos = res_grupos.scalars().all()
    if not grupos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Esta campanha não possui grupos WhatsApp cadastrados",
        )

    # ── 4. Evitar duplicata na fila ───────────────────────────────────────
    res_fila = await sessao.execute(
        select(SendQueue).where(
            SendQueue.campaign_id == campanha.id,
            SendQueue.product_id == produto_id,
            SendQueue.status.in_([
                StatusFilaEnvio.PENDING,
                StatusFilaEnvio.GENERATING,
                StatusFilaEnvio.READY,
                StatusFilaEnvio.SENDING,
            ]),
        )
    )
    item_existente = res_fila.scalar_one_or_none()
    if item_existente:
        return RespostaBase.sucesso({
            "mensagem": "Produto já está na fila de envio para esta campanha",
            "item_id": item_existente.id,
            "ja_enfileirado": True,
        })

    # ── 5. Inserir na fila com alta prioridade (10) ───────────────────────
    agora = datetime.now(timezone.utc)
    item_fila = SendQueue(
        campaign_id=campanha.id,
        user_id=usuario.id,
        product_id=produto_id,
        persona_id=campanha.persona_id,
        origin=OrigemMatch.MANUAL,
        status=StatusFilaEnvio.PENDING,
        scheduled_after=agora,
        prioridade_envio=10,  # Prioridade máxima — decisão do usuário
    )
    sessao.add(item_fila)
    await sessao.flush()  # Gera item_fila.id antes de criar a análise

    # ── 6. Criar registro base para análise diária retroativa ─────────────
    analise = AnaliseEnvioManual(
        send_queue_id=item_fila.id,
        produto_id=produto_id,
        persona_id=campanha.persona_id,
        usuario_id=usuario.id,
        comissao_produto=produto.percentual_comissao,
        relatorio_gerado=False,
    )
    sessao.add(analise)

    await sessao.commit()

    logger.info(
        f"Envio manual: produto {produto_id} enfileirado para campanha {campanha.id} "
        f"por usuário {usuario.id} (item_fila={item_fila.id})",
        extra={
            "produto_id": str(produto_id),
            "campanha_id": str(campanha.id),
            "item_id": item_fila.id,
        },
    )

    return RespostaBase.sucesso({
        "mensagem": f"Produto adicionado à fila de envio para '{campanha.nome}'",
        "item_id": item_fila.id,
        "ja_enfileirado": False,
    })


class AtualizarStatusRequisicao(BaseModel):
    status: StatusProduto


@roteador.patch(
    "/produtos/{produto_id}/status",
    response_model=RespostaBase[ProdutoShopeeResposta],
    summary="Atualizar status de um produto",
)
async def atualizar_status_produto(
    produto_id: uuid.UUID,
    body: AtualizarStatusRequisicao,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Atualiza o status de um produto Shopee (aprovar/rejeitar)."""
    resultado = await sessao.execute(
        select(ProdutoShopee).where(ProdutoShopee.id == produto_id)
    )
    produto = resultado.scalar_one_or_none()

    if not produto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto não encontrado")

    produto.status = body.status
    await sessao.commit()
    await sessao.refresh(produto)

    return RespostaBase.sucesso(ProdutoShopeeResposta.model_validate(produto))


@roteador.post(
    "/produtos/{produto_id}/coletar-novamente",
    response_model=RespostaBase[ProdutoShopeeResposta],
    summary="Re-coletar produto expirado com dados atualizados da Shopee",
)
async def coletar_novamente(
    produto_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Busca dados atualizados do produto na API Shopee e redefine buscado_em + status PENDENTE.
    Disponível apenas para produtos com status expirado ou com coleta > 48h.
    """
    from datetime import timedelta
    from app.modulos.scraper.shopee import buscar_produto_por_item_id

    res = await sessao.execute(select(ProdutoShopee).where(ProdutoShopee.id == produto_id))
    produto = res.scalar_one_or_none()
    if not produto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto não encontrado")

    agora = datetime.now(timezone.utc)
    limite = agora - timedelta(hours=48)
    if produto.status != StatusProduto.EXPIRADO and (not produto.buscado_em or produto.buscado_em > limite):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Produto ainda válido — coleta com menos de 48h.",
        )

    # Tentar re-buscar na Shopee
    node = None
    try:
        node = await buscar_produto_por_item_id(produto.shopee_product_id, "")
    except Exception as exc_api:
        logger.warning("coletar_novamente: API Shopee falhou para %s: %s", produto.shopee_product_id, exc_api)

    if node:
        produto.nome = node.get("nome", produto.nome)
        produto.preco_com_desconto = node.get("preco_com_desconto", produto.preco_com_desconto)
        produto.preco_original = node.get("preco_original", produto.preco_original)
        produto.percentual_desconto = node.get("percentual_desconto", produto.percentual_desconto)
        produto.percentual_comissao = node.get("percentual_comissao", produto.percentual_comissao)
        produto.valor_comissao = node.get("valor_comissao", produto.valor_comissao)
        produto.link_afiliado = node.get("link_afiliado") or produto.link_afiliado
        produto.avaliacao = node.get("avaliacao", produto.avaliacao)
        produto.quantidade_vendida = node.get("quantidade_vendida", produto.quantidade_vendida)
        produto.expira_em = node.get("expira_em", produto.expira_em)
        produto.url_imagem = node.get("url_imagem") or produto.url_imagem

    produto.buscado_em = agora
    produto.status = StatusProduto.PENDENTE

    await sessao.commit()
    await sessao.refresh(produto)

    # Disparar nova análise de IA
    try:
        from app.workers.ai.tasks import tarefa_analisar_produto_shopee
        tarefa_analisar_produto_shopee.delay(str(produto_id))
    except Exception as exc_task:
        logger.warning("coletar_novamente: falha ao enfileirar análise: %s", exc_task)

    return RespostaBase.sucesso(ProdutoShopeeResposta.model_validate(produto))


# ── Endpoints Campanhas ──────────────────────────────────────────────────────

@roteador.get(
    "/campanhas",
    response_model=RespostaBase[list[CampanhaResposta]],
    summary="Listar campanhas do usuário",
)
async def listar_campanhas(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Lista todas as campanhas de envio do usuário com métricas de envio."""
    resultado = await sessao.execute(
        select(GrupoCampanha)
        .options(selectinload(GrupoCampanha.grupos))
        .where(GrupoCampanha.usuario_id == usuario.id)
        .order_by(GrupoCampanha.criado_em.desc())
    )
    campanhas = resultado.scalars().all()

    if not campanhas:
        return RespostaBase.sucesso([])

    campanha_ids = [c.id for c in campanhas]
    hoje_inicio = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    # ── Contagens de SendQueue por campanha e status ──
    res_counts = await sessao.execute(
        select(
            SendQueue.campaign_id,
            SendQueue.status,
            func.count(SendQueue.id).label("total"),
        )
        .where(
            SendQueue.campaign_id.in_(campanha_ids),
            SendQueue.user_id == usuario.id,
        )
        .group_by(SendQueue.campaign_id, SendQueue.status)
    )
    # {campaign_id: {status: count}}
    counts_map: dict = {}
    for row in res_counts.all():
        cid = row[0]
        st = row[1]
        tot = row[2]
        counts_map.setdefault(cid, {})[st] = tot

    # ── Enviados hoje por campanha ──
    res_hoje = await sessao.execute(
        select(
            SendQueue.campaign_id,
            func.count(SendQueue.id).label("total"),
        )
        .where(
            SendQueue.campaign_id.in_(campanha_ids),
            SendQueue.user_id == usuario.id,
            SendQueue.status == StatusFilaEnvio.SENT,
            SendQueue.sent_at >= hoje_inicio,
        )
        .group_by(SendQueue.campaign_id)
    )
    hoje_map: dict = {row[0]: row[1] for row in res_hoje.all()}

    # ── Total de membros por campanha ──
    res_membros = await sessao.execute(
        select(
            GrupoWhatsAppCampanha.campanha_id,
            func.coalesce(func.sum(GrupoWhatsAppCampanha.total_membros), 0).label("membros"),
        )
        .where(GrupoWhatsAppCampanha.campanha_id.in_(campanha_ids))
        .group_by(GrupoWhatsAppCampanha.campanha_id)
    )
    membros_map: dict = {row[0]: int(row[1]) for row in res_membros.all()}

    _PENDING_STATUSES = {
        StatusFilaEnvio.PENDING, StatusFilaEnvio.GENERATING,
        StatusFilaEnvio.READY, StatusFilaEnvio.SENDING,
    }

    itens = []
    for c in campanhas:
        resposta = CampanhaResposta.model_validate(c)
        resposta.total_grupos = len(c.grupos)
        cmap = counts_map.get(c.id, {})
        resposta.total_enviados = cmap.get(StatusFilaEnvio.SENT, 0)
        resposta.total_falhas = cmap.get(StatusFilaEnvio.FAILED, 0)
        resposta.total_pendentes = sum(cmap.get(s, 0) for s in _PENDING_STATUSES)
        resposta.enviados_hoje = hoje_map.get(c.id, 0)
        resposta.total_membros = membros_map.get(c.id, 0)
        itens.append(resposta)

    return RespostaBase.sucesso(itens)


# ── Métricas globais do usuário para a tela de campanhas ─────────────────────

def _info_nivel_warming(dias_ativo: int) -> tuple[str, int, int, int]:
    """
    Retorna (nivel_nome, nivel_numero 1-5, proximo_nivel_em_dias, proximo_nivel_limite).
    proximo_nivel_em_dias=0 e proximo_nivel_limite=0 quando já está no nível máximo.
    """
    if dias_ativo <= 7:
        return "Semana 1 — Número novo", 1, max(0, 8 - dias_ativo), 50
    elif dias_ativo <= 14:
        return "Semana 2 — Aquecimento inicial", 2, max(0, 15 - dias_ativo), 100
    elif dias_ativo <= 21:
        return "Semana 3 — Operação normal", 3, max(0, 22 - dias_ativo), 200
    elif dias_ativo <= 30:
        return "Semana 4 — Número estabelecido", 4, max(0, 31 - dias_ativo), 500
    else:
        return "Mês 2+ — Número aquecido", 5, 0, 0


class MetricasCampanhasResposta(BaseModel):
    """Limites e totais globais do usuário relevantes para campanhas."""
    limite_plano: int           # max_publicacoes_dia do plano (-1 = ilimitado)
    limite_warming: int         # limite anti-ban baseado na idade do número
    dias_ativo_whatsapp: int    # dias desde criação da instância WhatsApp
    enviados_hoje_total: int    # total de SendQueue SENT hoje (todos usuário)
    total_enviados_geral: int   # total histórico de SendQueue SENT
    # Nível de cadenciamento
    nivel_warming_nome: str     # ex: "Semana 2 — Aquecimento inicial"
    nivel_warming_numero: int   # 1 a 5
    proximo_nivel_em_dias: int  # 0 se já no máximo
    proximo_nivel_limite: int   # limite do próximo nível (0 se já no máximo)


@roteador.get(
    "/campanhas/metricas",
    response_model=RespostaBase[MetricasCampanhasResposta],
    summary="Métricas globais de campanhas do usuário",
)
async def metricas_campanhas(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna limites e totais globais para exibição na tela de campanhas."""
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp
    from app.workers.whatsapp.tasks import _calcular_limite_diario_warming

    hoje_inicio = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    # Instância WhatsApp para calcular warming
    instancia = await sessao.scalar(
        select(InstanciaWhatsapp).where(InstanciaWhatsapp.usuario_id == usuario.id)
    )
    if instancia:
        dias_ativo = max(1, (datetime.now(timezone.utc) - instancia.criado_em).days)
        # Override manual do admin tem precedência sobre o cálculo automático
        dias_warming = (
            instancia.warming_override_dias
            if instancia.warming_override_dias is not None
            else dias_ativo
        )
    else:
        dias_ativo = 0
        dias_warming = 0

    limite_warming = _calcular_limite_diario_warming(dias_warming) if dias_warming > 0 else 20

    # Enviados hoje (todos as campanhas do usuário)
    enviados_hoje_total = await sessao.scalar(
        select(func.count(SendQueue.id)).where(
            SendQueue.user_id == usuario.id,
            SendQueue.status == StatusFilaEnvio.SENT,
            SendQueue.sent_at >= hoje_inicio,
        )
    ) or 0

    # Total histórico enviado
    total_enviados_geral = await sessao.scalar(
        select(func.count(SendQueue.id)).where(
            SendQueue.user_id == usuario.id,
            SendQueue.status == StatusFilaEnvio.SENT,
        )
    ) or 0

    limite_plano = usuario.plano.max_publicacoes_dia if usuario.plano else -1

    nivel_nome, nivel_num, prox_dias, prox_limite = _info_nivel_warming(dias_warming)

    return RespostaBase.sucesso(MetricasCampanhasResposta(
        limite_plano=limite_plano,
        limite_warming=limite_warming,
        dias_ativo_whatsapp=dias_ativo,
        enviados_hoje_total=enviados_hoje_total,
        total_enviados_geral=total_enviados_geral,
        nivel_warming_nome=nivel_nome,
        nivel_warming_numero=nivel_num,
        proximo_nivel_em_dias=prox_dias,
        proximo_nivel_limite=prox_limite,
    ))


@roteador.post(
    "/campanhas",
    response_model=RespostaBase[CampanhaResposta],
    status_code=status.HTTP_201_CREATED,
    summary="Criar nova campanha",
)
async def criar_campanha(
    dados: CriarCampanhaRequisicao,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Cria uma nova campanha de envio de ofertas Shopee."""
    from app.modelos.persona import Persona

    # Verificar persona pertence ao usuário
    res_persona = await sessao.execute(
        select(Persona).where(
            Persona.id == dados.persona_id,
            Persona.usuario_id == usuario.id,
            Persona.ativa == True,  # noqa: E712
        )
    )
    if not res_persona.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Persona não encontrada ou inativa",
        )

    campanha = GrupoCampanha(
        usuario_id=usuario.id,
        persona_id=dados.persona_id,
        nome=dados.nome,
        max_membros_por_grupo=dados.max_membros_por_grupo,
        horario_inicio_envio=dados.horario_inicio_envio,
        horario_fim_envio=dados.horario_fim_envio,
        max_envios_por_dia=dados.max_envios_por_dia,
    )
    sessao.add(campanha)
    await sessao.commit()
    await sessao.refresh(campanha)

    resposta = CampanhaResposta.model_validate(campanha)
    resposta.total_grupos = 0
    return RespostaBase.sucesso(resposta)


@roteador.put(
    "/campanhas/{campanha_id}",
    response_model=RespostaBase[CampanhaResposta],
    summary="Atualizar campanha",
)
async def atualizar_campanha(
    campanha_id: uuid.UUID,
    dados: AtualizarCampanhaRequisicao,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Atualiza configurações de uma campanha existente."""
    res = await sessao.execute(
        select(GrupoCampanha)
        .options(selectinload(GrupoCampanha.grupos))
        .where(
            GrupoCampanha.id == campanha_id,
            GrupoCampanha.usuario_id == usuario.id,
        )
    )
    campanha = res.scalar_one_or_none()
    if not campanha:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campanha não encontrada",
        )

    for campo, valor in dados.model_dump(exclude_none=True).items():
        setattr(campanha, campo, valor)

    await sessao.commit()
    await sessao.refresh(campanha)

    resposta = CampanhaResposta.model_validate(campanha)
    resposta.total_grupos = len(campanha.grupos)
    return RespostaBase.sucesso(resposta)


@roteador.get(
    "/campanhas/{campanha_id}/grupos",
    response_model=RespostaBase[list[GrupoWhatsAppCampanhaResposta]],
    summary="Listar grupos de uma campanha",
)
async def listar_grupos_campanha(
    campanha_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Lista todos os grupos WhatsApp vinculados a uma campanha."""
    res = await sessao.execute(
        select(GrupoCampanha).where(
            GrupoCampanha.id == campanha_id,
            GrupoCampanha.usuario_id == usuario.id,
        )
    )
    campanha = res.scalar_one_or_none()
    if not campanha:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campanha não encontrada",
        )

    res_grupos = await sessao.execute(
        select(GrupoWhatsAppCampanha)
        .where(GrupoWhatsAppCampanha.campanha_id == campanha_id)
        .order_by(GrupoWhatsAppCampanha.numero)
    )
    grupos = res_grupos.scalars().all()
    return RespostaBase.sucesso([GrupoWhatsAppCampanhaResposta.model_validate(g) for g in grupos])


@roteador.post(
    "/campanhas/{campanha_id}/grupos",
    response_model=RespostaBase[GrupoWhatsAppCampanhaResposta],
    status_code=status.HTTP_201_CREATED,
    summary="Adicionar grupo WhatsApp à campanha",
)
async def adicionar_grupo_campanha(
    campanha_id: uuid.UUID,
    dados: AdicionarGrupoRequisicao,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Adiciona um grupo WhatsApp a uma campanha."""
    # Verificar campanha existe e pertence ao usuário
    res = await sessao.execute(
        select(GrupoCampanha)
        .options(selectinload(GrupoCampanha.grupos))
        .where(
            GrupoCampanha.id == campanha_id,
            GrupoCampanha.usuario_id == usuario.id,
        )
    )
    campanha = res.scalar_one_or_none()
    if not campanha:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campanha não encontrada",
        )

    # Verificar se grupo já está vinculado
    res_existe = await sessao.execute(
        select(GrupoWhatsAppCampanha).where(
            GrupoWhatsAppCampanha.id_grupo_whatsapp == dados.id_grupo_whatsapp,
        )
    )
    if res_existe.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Grupo já vinculado a uma campanha",
        )

    # Calcular próximo número
    proximo_numero = len(campanha.grupos) + 1

    grupo = GrupoWhatsAppCampanha(
        campanha_id=campanha_id,
        numero=proximo_numero,
        nome_exibicao=dados.nome_exibicao or f"Grupo #{proximo_numero}",
        id_grupo_whatsapp=dados.id_grupo_whatsapp,
        status=StatusGrupo.ABERTO,
        total_membros=0,
    )
    sessao.add(grupo)
    await sessao.commit()
    await sessao.refresh(grupo)

    return RespostaBase.sucesso(GrupoWhatsAppCampanhaResposta.model_validate(grupo))


@roteador.delete(
    "/campanhas/{campanha_id}/grupos/{grupo_id}",
    response_model=RespostaBase[dict],
    summary="Remover grupo da campanha",
)
async def remover_grupo_campanha(
    campanha_id: uuid.UUID,
    grupo_id: uuid.UUID,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Remove um grupo WhatsApp de uma campanha."""
    # Verificar campanha pertence ao usuário
    res_campanha = await sessao.execute(
        select(GrupoCampanha).where(
            GrupoCampanha.id == campanha_id,
            GrupoCampanha.usuario_id == usuario.id,
        )
    )
    if not res_campanha.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campanha não encontrada",
        )

    # Buscar e deletar grupo
    res_grupo = await sessao.execute(
        select(GrupoWhatsAppCampanha).where(
            GrupoWhatsAppCampanha.id == grupo_id,
            GrupoWhatsAppCampanha.campanha_id == campanha_id,
        )
    )
    grupo = res_grupo.scalar_one_or_none()
    if not grupo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo não encontrado nesta campanha",
        )

    await sessao.delete(grupo)
    await sessao.commit()
    return RespostaBase.sucesso({"mensagem": "Grupo removido da campanha"})


@roteador.get(
    "/whatsapp/grupos",
    response_model=RespostaBase[list[GrupoWhatsAppDisponivel]],
    summary="Listar grupos WhatsApp disponíveis",
)
async def listar_grupos_whatsapp(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Lista todos os grupos WhatsApp cadastrados do usuário."""
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    # Buscar grupos WhatsApp de todas as personas do usuário
    res = await sessao.execute(
        select(GrupoWhatsapp)
        .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
        .where(
            Persona.usuario_id == usuario.id,
            GrupoWhatsapp.ativo == True,  # noqa: E712
        )
        .order_by(GrupoWhatsapp.nome)
    )
    grupos = res.scalars().all()
    return RespostaBase.sucesso([GrupoWhatsAppDisponivel.model_validate(g) for g in grupos])


# ── Endpoints Monitoramento ──────────────────────────────────────────────────

@roteador.get(
    "/monitoramento/grupos",
    response_model=RespostaBase[list[GrupoMonitoradoResposta]],
    summary="Listar grupos monitorados",
)
async def listar_grupos_monitorados(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Lista todos os grupos WhatsApp sendo monitorados para captura de links Shopee."""
    resultado = await sessao.execute(
        select(GrupoMonitorado)
        .where(GrupoMonitorado.usuario_id == usuario.id)
        .order_by(GrupoMonitorado.criado_em.desc())
    )
    grupos = resultado.scalars().all()
    itens = [GrupoMonitoradoResposta.model_validate(g) for g in grupos]
    return RespostaBase.sucesso(itens)


@roteador.post(
    "/monitoramento/grupos/{group_jid}/toggle",
    response_model=RespostaBase[GrupoMonitoradoResposta],
    summary="Ativar/desativar monitoramento de grupo",
)
async def toggle_monitoramento_grupo(
    group_jid: str,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Alterna o status de monitoramento de um grupo (ativo ↔ inativo)."""
    res = await sessao.execute(
        select(GrupoMonitorado).where(
            GrupoMonitorado.group_jid == group_jid,
            GrupoMonitorado.usuario_id == usuario.id,
        )
    )
    grupo = res.scalar_one_or_none()

    if grupo:
        grupo.ativo = not grupo.ativo
    else:
        from datetime import datetime, timezone
        grupo = GrupoMonitorado(
            usuario_id=usuario.id,
            instancia_evolution_id=f"evolution_{usuario.id}",
            group_jid=group_jid,
            ativo=True,
            capturar_todas_mensagens=False,
            criado_em=datetime.now(timezone.utc),
        )
        sessao.add(grupo)

    await sessao.commit()
    await sessao.refresh(grupo)
    return RespostaBase.sucesso(GrupoMonitoradoResposta.model_validate(grupo))


@roteador.get(
    "/monitoramento/atividade",
    response_model=RespostaBase[AtividadeResposta],
    summary="Resumo de atividade de monitoramento",
)
async def resumo_atividade(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """Retorna contadores de mensagens monitoradas e produtos clonados do usuário."""
    from app.modelos.produto_shopee import ProdutoClonado

    total_msgs = await sessao.scalar(
        select(func.count(MensagemMonitorada.id)).where(
            MensagemMonitorada.usuario_id == usuario.id
        )
    )
    msgs_shopee = await sessao.scalar(
        select(func.count(MensagemMonitorada.id)).where(
            MensagemMonitorada.usuario_id == usuario.id,
            MensagemMonitorada.tem_link_shopee == True,  # noqa: E712
        )
    )
    produtos_clonados = await sessao.scalar(
        select(func.count(ProdutoClonado.id)).where(
            ProdutoClonado.usuario_id == usuario.id
        )
    )

    return RespostaBase.sucesso(
        AtividadeResposta(
            total_mensagens=total_msgs or 0,
            mensagens_com_shopee=msgs_shopee or 0,
            produtos_clonados=produtos_clonados or 0,
        )
    )


# ── Produtos Capturados (via grupos monitorados) ──────────────────────────────

class ProdutoCapturadoResposta(BaseModel):
    """Schema de produto clonado/capturado via monitoramento de grupos."""
    id: int
    url_original: str
    url_afiliado: Optional[str] = None
    item_id: Optional[int] = None
    nome_produto: Optional[str] = None
    status_conversao: str
    erro_conversao: Optional[str] = None
    enviado_para_grupos: bool
    criado_em: datetime
    # Dados do ProdutoShopee vinculado (preenchidos quando status_conversao=sucesso)
    produto_shopee_id: Optional[str] = None
    produto_nome: Optional[str] = None
    produto_imagem: Optional[str] = None
    produto_preco: Optional[float] = None
    produto_preco_original: Optional[float] = None
    produto_percentual_desconto: Optional[float] = None
    produto_comissao: Optional[float] = None
    produto_valor_comissao: Optional[float] = None
    produto_link_afiliado: Optional[str] = None
    produto_status: Optional[str] = None
    produto_categoria: Optional[str] = None
    produto_tags: list[str] = []
    produto_avaliacao: Optional[float] = None
    produto_quantidade_vendida: Optional[int] = None
    produto_expira_em: Optional[datetime] = None

    @field_serializer('criado_em')
    def serialize_criado_em(self, dt: datetime, _info) -> str:
        return dt.isoformat()

    @field_serializer('produto_expira_em')
    def serialize_produto_expira_em(self, dt: Optional[datetime], _info) -> Optional[str]:
        return dt.isoformat() if dt else None

    model_config = {"from_attributes": True}


@roteador.get(
    "/produtos-capturados",
    response_model=RespostaBase[RespostaPaginada[ProdutoCapturadoResposta]],
    summary="Listar produtos Shopee capturados de grupos monitorados",
)
async def listar_produtos_capturados(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
    status_filtro: Optional[str] = Query(None, alias="status"),
    categorias: Optional[str] = Query(None, description="Categorias separadas por vírgula"),
    comissao_min_pct: Optional[float] = Query(None, ge=0),
    comissao_min_brl: Optional[float] = Query(None, ge=0),
    horas: Optional[int] = Query(72, ge=1, le=720, description="Apenas capturas das últimas N horas"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
):
    """
    Lista produtos Shopee detectados automaticamente nos grupos monitorados.
    Inclui dados do ProdutoShopee vinculado quando a conversão foi bem-sucedida.
    """
    from app.modelos.produto_shopee import ProdutoClonado, StatusConversao

    # Subquery com todos os filtros SQL para contar e paginar corretamente
    subq = (
        select(ProdutoClonado.id)
        .outerjoin(ProdutoClonado.produto_shopee)
        .where(ProdutoClonado.usuario_id == usuario.id)
    )
    if status_filtro:
        try:
            subq = subq.where(
                ProdutoClonado.status_conversao == StatusConversao(status_filtro)
            )
        except ValueError:
            pass

    categorias_list: list[str] = []
    if categorias:
        categorias_list = [c.strip() for c in categorias.split(',') if c.strip()]
    if categorias_list:
        subq = subq.where(ProdutoShopee.categoria.in_(categorias_list))
    if comissao_min_pct is not None:
        subq = subq.where(ProdutoShopee.percentual_comissao >= comissao_min_pct)
    if comissao_min_brl is not None:
        comissao_brl_expr = func.coalesce(
            ProdutoShopee.valor_comissao,
            ProdutoShopee.preco_com_desconto * ProdutoShopee.percentual_comissao / 100.0,
        )
        subq = subq.where(comissao_brl_expr >= comissao_min_brl)
    if horas is not None:
        from datetime import timedelta
        corte = datetime.now(timezone.utc) - timedelta(hours=horas)
        from app.modelos.produto_shopee import ProdutoClonado as _PC
        subq = subq.where(_PC.criado_em >= corte)

    total = await sessao.scalar(select(func.count()).select_from(subq.subquery()))

    stmt = (
        select(ProdutoClonado)
        .where(ProdutoClonado.id.in_(subq))
        .options(selectinload(ProdutoClonado.produto_shopee))
        .order_by(ProdutoClonado.criado_em.desc())
        .offset((pagina - 1) * por_pagina)
        .limit(por_pagina)
    )
    res = await sessao.execute(stmt)
    clonados = res.scalars().all()

    itens: list[ProdutoCapturadoResposta] = []
    for c in clonados:
        ps = c.produto_shopee
        itens.append(ProdutoCapturadoResposta(
            id=c.id,
            url_original=c.url_original,
            url_afiliado=c.url_afiliado,
            item_id=c.item_id,
            nome_produto=c.nome_produto,
            status_conversao=c.status_conversao.value,
            erro_conversao=c.erro_conversao,
            enviado_para_grupos=c.enviado_para_grupos,
            criado_em=c.criado_em,
            produto_shopee_id=str(ps.id) if ps else None,
            produto_nome=ps.nome if ps else None,
            produto_imagem=ps.url_imagem if ps else None,
            produto_preco=float(ps.preco_com_desconto) if ps else None,
            produto_preco_original=float(ps.preco_original) if ps and ps.preco_original else None,
            produto_percentual_desconto=float(ps.percentual_desconto or 0) if ps else None,
            produto_comissao=float(ps.percentual_comissao) if ps else None,
            produto_valor_comissao=float(ps.valor_comissao) if ps and ps.valor_comissao else None,
            produto_link_afiliado=ps.link_afiliado if ps else None,
            produto_status=ps.status.value if ps else None,
            produto_categoria=ps.categoria if ps else None,
            produto_tags=ps.tags if ps else [],
            produto_avaliacao=float(ps.avaliacao) if ps and ps.avaliacao else None,
            produto_quantidade_vendida=int(ps.quantidade_vendida) if ps and ps.quantidade_vendida else None,
            produto_expira_em=ps.expira_em if ps else None,
        ))

    return RespostaBase.sucesso(
        RespostaPaginada.criar(
            itens=itens, total=total or 0, pagina=pagina, por_pagina=por_pagina
        )
    )


@roteador.post(
    "/produtos-capturados/{clonado_id}/enviar",
    response_model=RespostaBase[dict],
    summary="Enviar produto capturado para grupos WhatsApp",
)
async def enviar_produto_capturado(
    clonado_id: int,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Enfileira o ProdutoShopee vinculado a um produto capturado para envio.
    Só funciona quando o produto já foi convertido (status_conversao=sucesso).
    """
    from app.modelos.produto_shopee import ProdutoClonado, StatusConversao

    res = await sessao.execute(
        select(ProdutoClonado)
        .options(selectinload(ProdutoClonado.produto_shopee))
        .where(
            ProdutoClonado.id == clonado_id,
            ProdutoClonado.usuario_id == usuario.id,
        )
    )
    clonado = res.scalar_one_or_none()
    if not clonado:
        raise HTTPException(status_code=404, detail="Produto capturado não encontrado")

    if clonado.status_conversao != StatusConversao.SUCESSO or not clonado.produto_shopee_id:
        raise HTTPException(
            status_code=400,
            detail="Produto ainda não foi convertido. Aguarde o processamento automático.",
        )

    # Delega para o endpoint existente de envio
    return await enviar_produto_para_grupo(
        produto_id=clonado.produto_shopee_id,
        sessao=sessao,
        usuario=usuario,
    )
