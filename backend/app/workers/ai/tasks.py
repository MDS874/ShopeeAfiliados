"""
Tasks do Worker IA (Gemini)
Responsável por análise de produtos com IA.
"""
import asyncio
import random
import uuid as uuid_mod
from datetime import datetime, timezone
from celery.utils.log import get_task_logger

from app.workers.celery_config import celery_app

logger = get_task_logger("afiliadoia.workers.ai")


@celery_app.task(
    bind=True,
    name="app.workers.ai.tasks.tarefa_analisar_produto_shopee",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
)
def tarefa_analisar_produto_shopee(self, produto_id: str) -> dict:
    """
    Analisa um ProdutoShopee com Gemini contra cada persona de cada usuário ativo.
    
    Fluxo:
    1. Carrega produto e usuários ativos
    2. Para cada persona ativa:
       - Faz pré-filtro (comissão, categorias)
       - Se passar, classifica com Gemini
       - Cria AnaliseProdutoPersona
    3. Se aprovado, enfileira para WhatsApp worker
    
    Queue: queue_ai
    Priority: 7 (alta)
    Retry: 3x com backoff exponencial
    """
    async def _run() -> dict:
        from sqlalchemy import select
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import (
            ProdutoShopee, 
            AnaliseProdutoPersona, 
            StatusProduto,
            GrupoCampanha,
            SendQueue,
            StatusFilaEnvio,
            OrigemMatch,
        )
        from app.modelos.persona import Persona
        from app.modelos.usuario import Usuario, StatusUsuario
        from app.modelos.pre_rejected_log import PreRejectedLog
        from app.modulos.classificador.gemini import ClassificadorGemini
        from app.modulos.classificador.pre_filtro import (
            pre_filtrar_produto_persona,
            ajustar_threshold_persona,
            classificar_resultado,
            _PRIORIDADE_ENVIO,
            agrupar_personas_por_similaridade,
        )
        from app.modulos.classificador.fallback_semantico import fallback_semantico

        uid_produto = uuid_mod.UUID(produto_id)

        async with FabricaSessaoAsync() as sessao:
            # Carregar produto
            res_prod = await sessao.execute(
                select(ProdutoShopee).where(ProdutoShopee.id == uid_produto)
            )
            produto = res_prod.scalar_one_or_none()

            if not produto:
                logger.warning(f"Produto {produto_id} não encontrado")
                return {"status": "produto_nao_encontrado"}

            # Carregar usuários ativos
            res_users = await sessao.execute(
                select(Usuario).where(Usuario.status == StatusUsuario.ATIVO)
            )
            usuarios = res_users.scalars().all()

            if not usuarios:
                logger.info("Nenhum usuário ativo para análise")
                return {"status": "sem_usuarios", "produto_id": produto_id}

            classificador = ClassificadorGemini()
            analises_criadas = 0

            class _ProdutoProxy:
                id = produto.id
                titulo = produto.nome
                preco_original = float(produto.preco_original) if produto.preco_original else None
                percentual_desconto = float(produto.percentual_desconto or 0)
                nota_media = float(produto.avaliacao) if produto.avaliacao else None
                quantidade_vendas = int(produto.quantidade_vendida or 0)
                descricao = (
                    f"Desconto: {float(produto.percentual_desconto or 0):.0f}%"
                    f" | Comissão: {float(produto.percentual_comissao):.1f}%"
                )
                preco_atual = float(produto.preco_com_desconto or 0)
                categorias = produto.tags or []
                marketplace = "shopee"

            proxy = _ProdutoProxy()
            produtos_enfileirados = 0

            for usuario in usuarios:
                # Carregar personas ativas do usuário
                res_personas = await sessao.execute(
                    select(Persona).where(
                        Persona.usuario_id == usuario.id,
                        Persona.ativa == True,
                    )
                )
                personas = res_personas.scalars().all()

                # Rastrear personas que foram 100% rejeitadas pelo pré-filtro
                # (candidatas ao fallback semântico)
                personas_pre_rejeitadas: list = []

                # Etapa 1: pré-filtro — separa personas que passam da IA
                # e coleta filtro_resultado para usar no threshold adaptativo
                personas_para_ia: list[tuple] = []  # (persona, resultado_filtro)

                for persona in personas:
                    # Verificar se já foi analisado
                    res_analise_existente = await sessao.execute(
                        select(AnaliseProdutoPersona).where(
                            AnaliseProdutoPersona.produto_id == produto.id,
                            AnaliseProdutoPersona.persona_id == persona.id,
                        )
                    )
                    if res_analise_existente.scalar_one_or_none():
                        continue

                    # Pré-filtro
                    resultado_filtro = pre_filtrar_produto_persona(produto, persona)

                    if not resultado_filtro.enviar_para_ia:
                        # Registrar rejeição no AnaliseProdutoPersona
                        justificativa = f"Pré-filtro: {resultado_filtro.motivo}"
                        if resultado_filtro.detalhes:
                            justificativa += f" ({resultado_filtro.detalhes})"
                        analise = AnaliseProdutoPersona(
                            produto_id=produto.id,
                            persona_id=persona.id,
                            relevante=False,
                            pontuacao_relevancia=0.0,
                            justificativa=justificativa,
                            gerado_em=datetime.now(timezone.utc),
                            origin=OrigemMatch.AUTO,
                        )
                        sessao.add(analise)
                        analises_criadas += 1

                        # Log estruturado de rejeição para auditoria
                        threshold_usado = float(
                            getattr(persona, "pre_filter_threshold", None) or 0.45
                        )
                        pre_log = PreRejectedLog(
                            produto_id=produto.id,
                            produto_nome=produto.nome or "",
                            produto_categoria_ids=[
                                str(c) for c in (produto.categoria_ids or [])
                            ],
                            produto_tags=list(produto.tags or []),
                            persona_id=persona.id,
                            score_calculado=resultado_filtro.score,
                            threshold_usado=threshold_usado,
                            keyword_match_ratio=resultado_filtro.keyword_match_ratio,
                            motivo_rejeicao=resultado_filtro.motivo,
                            detalhes=resultado_filtro.detalhes,
                            auditado=False,
                            amostra_auditoria=random.random() < 0.15,
                        )
                        sessao.add(pre_log)
                        personas_pre_rejeitadas.append(persona)
                        continue

                    personas_para_ia.append((persona, resultado_filtro))

                # Etapa 2: agrupar personas similares → 1 chamada Gemini por grupo
                grupos = agrupar_personas_por_similaridade(
                    [p for p, _ in personas_para_ia]
                )
                # Mapear persona.id → resultado_filtro para consulta rápida
                filtro_por_persona = {id(p): rf for p, rf in personas_para_ia}

                for grupo in grupos:
                    representante = grupo[0]
                    resultado_filtro = filtro_por_persona[id(representante)]

                    # Classificar com Gemini UMA VEZ para o representante do grupo
                    try:
                        resultado_ia = await classificador.classificar(
                            proxy,
                            representante,
                        )

                        if resultado_ia is None:
                            logger.warning(
                                f"Gemini retornou None para produto {produto.id} "
                                f"persona {representante.id}, pulando grupo"
                            )
                            continue

                        grad = classificar_resultado(
                            float(resultado_ia.get("pontuacao") or 0.0)
                        )
                        prio = _PRIORIDADE_ENVIO.get(grad, 5)

                        # Replicar resultado para TODAS as personas do grupo
                        for persona in grupo:
                            eh_representante = (persona is representante)
                            justificativa = resultado_ia.get("motivo", "")
                            if not eh_representante:
                                justificativa = (
                                    f"[dedup replica de persona {representante.id}] "
                                    + justificativa
                                )

                            analise = AnaliseProdutoPersona(
                                produto_id=produto.id,
                                persona_id=persona.id,
                                relevante=resultado_ia["aprovado"],
                                pontuacao_relevancia=resultado_ia.get("pontuacao", 0.0),
                                justificativa=justificativa,
                                texto_gerado=(
                                    resultado_ia.get("offer_text")
                                    or resultado_ia.get("destaque_principal")
                                ),
                                gerado_em=datetime.now(timezone.utc),
                                origin=OrigemMatch.AUTO,
                                resultado_graduado=grad,
                            )
                            sessao.add(analise)
                            analises_criadas += 1

                            # Ajustar threshold adaptativo
                            rf_persona = filtro_por_persona.get(id(persona), resultado_filtro)
                            ajustar_threshold_persona(
                                persona,
                                pre_score=rf_persona.score,
                                ia_aprovou=resultado_ia["aprovado"],
                            )

                            # Se aprovado, enfileirar para envio
                            if resultado_ia["aprovado"]:
                                res_campanhas = await sessao.execute(
                                    select(GrupoCampanha).where(
                                        GrupoCampanha.persona_id == persona.id,
                                        GrupoCampanha.usuario_id == usuario.id,
                                        GrupoCampanha.ativo == True,
                                    )
                                )
                                for campanha in res_campanhas.scalars().all():
                                    res_duplicata = await sessao.execute(
                                        select(SendQueue).where(
                                            SendQueue.campaign_id == campanha.id,
                                            SendQueue.product_id == produto.id,
                                            SendQueue.status.in_([
                                                StatusFilaEnvio.PENDING,
                                                StatusFilaEnvio.GENERATING,
                                                StatusFilaEnvio.READY,
                                                StatusFilaEnvio.SENDING,
                                            ])
                                        )
                                    )
                                    if res_duplicata.scalar_one_or_none():
                                        continue
                                    sessao.add(SendQueue(
                                        campaign_id=campanha.id,
                                        user_id=usuario.id,
                                        product_id=produto.id,
                                        persona_id=persona.id,
                                        origin=OrigemMatch.AUTO,
                                        status=StatusFilaEnvio.PENDING,
                                        scheduled_after=datetime.now(timezone.utc),
                                        prioridade_envio=prio,
                                    ))
                                    produtos_enfileirados += 1

                        await sessao.flush()

                    except Exception as exc_ia:
                        logger.error(
                            f"Erro ao classificar produto {produto.id} com persona (grupo rep={representante.id}): {exc_ia}",
                            exc_info=True,
                        )

                # ── Fallback semântico ─────────────────────────────────
                # Roda apenas quando nenhuma persona passou no pré-filtro
                # (personas_pre_rejeitadas conteria TODAS as personas do usuário)
                if personas_pre_rejeitadas and len(personas_pre_rejeitadas) == len(personas):
                    candidatas = fallback_semantico(produto, personas_pre_rejeitadas)
                    for persona_fb, score_fb in candidatas:
                        # Verificar se já existe análise (pode ter sido criada acima)
                        res_existente = await sessao.execute(
                            select(AnaliseProdutoPersona).where(
                                AnaliseProdutoPersona.produto_id == produto.id,
                                AnaliseProdutoPersona.persona_id == persona_fb.id,
                            )
                        )
                        if res_existente.scalar_one_or_none():
                            continue

                        try:
                            resultado_ia = await classificador.classificar(proxy, persona_fb)
                            if resultado_ia is None:
                                continue

                            analise = AnaliseProdutoPersona(
                                produto_id=produto.id,
                                persona_id=persona_fb.id,
                                relevante=resultado_ia["aprovado"],
                                pontuacao_relevancia=resultado_ia.get("pontuacao", 0.0),
                                justificativa=(
                                    f"[semantic_fallback score={score_fb:.3f}] "
                                    + (resultado_ia.get("motivo") or "")
                                ),
                                texto_gerado=(
                                    resultado_ia.get("offer_text")
                                    or resultado_ia.get("destaque_principal")
                                ),
                                gerado_em=datetime.now(timezone.utc),
                                origin=OrigemMatch.AUTO,
                            )
                            sessao.add(analise)
                            await sessao.flush()
                            analises_criadas += 1

                            if resultado_ia["aprovado"]:
                                res_campanhas = await sessao.execute(
                                    select(GrupoCampanha).where(
                                        GrupoCampanha.persona_id == persona_fb.id,
                                        GrupoCampanha.usuario_id == usuario.id,
                                        GrupoCampanha.ativo == True,
                                    )
                                )
                                for campanha in res_campanhas.scalars().all():
                                    res_dup = await sessao.execute(
                                        select(SendQueue).where(
                                            SendQueue.campaign_id == campanha.id,
                                            SendQueue.product_id == produto.id,
                                            SendQueue.status.in_([
                                                StatusFilaEnvio.PENDING,
                                                StatusFilaEnvio.GENERATING,
                                                StatusFilaEnvio.READY,
                                                StatusFilaEnvio.SENDING,
                                            ])
                                        )
                                    )
                                    if res_dup.scalar_one_or_none():
                                        continue
                                    sessao.add(SendQueue(
                                        campaign_id=campanha.id,
                                        user_id=usuario.id,
                                        product_id=produto.id,
                                        persona_id=persona_fb.id,
                                        origin=OrigemMatch.AUTO,
                                        status=StatusFilaEnvio.PENDING,
                                        scheduled_after=datetime.now(timezone.utc),
                                    ))
                                    produtos_enfileirados += 1

                        except Exception as exc_fb:
                            logger.error(
                                f"Erro no fallback semântico produto {produto.id} "
                                f"persona {persona_fb.id}: {exc_fb}",
                                exc_info=True,
                            )

            # Atualizar status do produto baseado nas análises
            if analises_criadas > 0:
                # Buscar se alguma análise foi aprovada (relevante=True)
                res_aprovada = await sessao.execute(
                    select(AnaliseProdutoPersona).where(
                        AnaliseProdutoPersona.produto_id == produto.id,
                        AnaliseProdutoPersona.relevante == True,  # noqa: E712
                    ).limit(1)
                )
                analise_aprovada = res_aprovada.scalar_one_or_none()
                
                if analise_aprovada:
                    # Pelo menos uma persona aprovou
                    produto.status = StatusProduto.APROVADO
                    logger.info(f"Produto {produto_id} marcado como APROVADO (tem análises relevantes)")
                else:
                    # Todas as personas rejeitaram
                    produto.status = StatusProduto.REJEITADO
                    logger.info(f"Produto {produto_id} marcado como REJEITADO (sem análises relevantes)")
                
                await sessao.flush()

            await sessao.commit()

            logger.info(
                f"Análise concluída: produto {produto_id}, "
                f"{analises_criadas} análises, {produtos_enfileirados} enfileirados"
            )

            return {
                "status": "ok",
                "produto_id": produto_id,
                "analises": analises_criadas,
                "enfileirados": produtos_enfileirados,
            }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro em tarefa_analisar_produto_shopee: {exc}", exc_info=True)
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.workers.ai.tasks.tarefa_analise_compatibilidade",
    max_retries=2,
    default_retry_delay=120,
)
def tarefa_analise_compatibilidade(self) -> dict:
    """
    Análise proativa de compatibilidade produto × persona.
    Busca produtos PENDENTES e executa análise automática.
    
    Queue: queue_ai
    Execução: A cada 5 minutos (via APScheduler)
    """
    logger.info("Análise proativa de compatibilidade iniciada")
    
    async def _run() -> dict:
        from sqlalchemy import select
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import ProdutoShopee, StatusProduto
        
        async with FabricaSessaoAsync() as sessao:
            # Buscar produtos pendentes (limite para evitar sobrecarga)
            res = await sessao.execute(
                select(ProdutoShopee)
                .where(ProdutoShopee.status == StatusProduto.PENDENTE)
                .limit(50)
            )
            produtos = res.scalars().all()
            
            enfileirados = 0
            for produto in produtos:
                tarefa_analisar_produto_shopee.delay(str(produto.id))
                enfileirados += 1
            
            logger.info(f"Análise proativa: {enfileirados} produtos enfileirados")
            return {"status": "ok", "enfileirados": enfileirados}
    
    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro em tarefa_analise_compatibilidade: {exc}")
        raise self.retry(exc=exc)
