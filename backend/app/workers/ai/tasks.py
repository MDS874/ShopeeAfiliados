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


# ── Mensagens amigáveis para o usuário final ──────────────────────────────────

def _justificativa_amigavel(resultado_filtro) -> str:
    """Converte o motivo técnico do pré-filtro em mensagem legível pelo usuário."""
    motivo = resultado_filtro.motivo

    if motivo == "persona_inativa":
        return "Persona inativa — ative a persona para receber análises."

    if motivo == "pre_rejected_commission":
        comissao = resultado_filtro.comissao_produto
        minima = resultado_filtro.min_comissao_efetiva
        return (
            f"Comissão do produto ({comissao:.1f}%) abaixo do mínimo exigido "
            f"pela persona ({minima:.1f}%)."
        )

    if motivo == "pre_rejected_category":
        match_cat = resultado_filtro.match_external_ids
        match_tag = resultado_filtro.match_internal_tags
        if not match_cat and not match_tag:
            return (
                "Produto não corresponde às categorias nem às tags de interesse desta persona."
            )
        if not match_cat:
            return "Categoria do produto não está entre as categorias configuradas para esta persona."
        return "As tags do produto não coincidem com os interesses desta persona."

    # Fallback genérico para motivos desconhecidos
    return f"Produto não enviado para análise de IA: {motivo}."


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

            # Rejeição automática por comissão em R$ insuficiente (< R$ 1,00)
            # Esta verificação ocorre antes de qualquer outra validação
            valor_comissao = float(produto.valor_comissao or 0.0)
            if valor_comissao < 1.0:
                produto.status = StatusProduto.REJEITADO
                await sessao.commit()
                logger.info(
                    f"Produto {produto_id} rejeitado automaticamente: "
                    f"comissão R$ {valor_comissao:.2f} < R$ 1,00"
                )
                return {
                    "status": "rejeitado_comissao_insuficiente",
                    "produto_id": produto_id,
                    "valor_comissao": valor_comissao,
                }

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
                        justificativa = _justificativa_amigavel(resultado_filtro)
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
                        # Garantir que nenhuma persona do grupo fique sem análise
                        for persona in grupo:
                            res_existente = await sessao.execute(
                                select(AnaliseProdutoPersona).where(
                                    AnaliseProdutoPersona.produto_id == produto.id,
                                    AnaliseProdutoPersona.persona_id == persona.id,
                                )
                            )
                            if not res_existente.scalar_one_or_none():
                                analise = AnaliseProdutoPersona(
                                    produto_id=produto.id,
                                    persona_id=persona.id,
                                    relevante=False,
                                    pontuacao_relevancia=0.0,
                                    justificativa="Não foi possível realizar a análise de IA neste momento. Tente reanalisar o produto.",
                                    gerado_em=datetime.now(timezone.utc),
                                    origin=OrigemMatch.AUTO,
                                )
                                sessao.add(analise)
                                analises_criadas += 1
                        await sessao.flush()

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


@celery_app.task(
    bind=True,
    name="app.workers.ai.tasks.tarefa_analisar_produtos_manuais",
    max_retries=2,
    default_retry_delay=300,
)
def tarefa_analisar_produtos_manuais(self) -> dict:
    """
    Análise diária dos produtos enviados manualmente.

    Para cada item em `send_queue` com origin='manual' e status='sent' do dia anterior
    que ainda não tenha um registro processado em `analises_envio_manual`, identifica por
    que o produto não foi enviado automaticamente e gera sugestões de melhoria da persona.

    Regra crítica: Nunca sugerir reduzir comissão mínima da persona abaixo de 3%.

    Queue: queue_ai
    Execução: 1x por dia às 04:00 (via APScheduler)
    """
    logger.info("Análise diária de produtos manuais iniciada")

    async def _run() -> dict:
        from datetime import date, timedelta, timezone
        from sqlalchemy import select, and_
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import (
            SendQueue,
            StatusFilaEnvio,
            OrigemMatch,
            AnaliseProdutoPersona,
            AnaliseEnvioManual,
        )
        from app.modelos.persona import Persona

        async with FabricaSessaoAsync() as sessao:
            hoje = date.today()
            ontem_inicio = datetime(hoje.year, hoje.month, hoje.day, tzinfo=timezone.utc) - timedelta(days=1)
            ontem_fim = datetime(hoje.year, hoje.month, hoje.day, tzinfo=timezone.utc)

            # Buscar itens enviados manualmente ontem
            res_itens = await sessao.execute(
                select(SendQueue).where(
                    and_(
                        SendQueue.origin == OrigemMatch.MANUAL,
                        SendQueue.status == StatusFilaEnvio.SENT,
                        SendQueue.sent_at >= ontem_inicio,
                        SendQueue.sent_at < ontem_fim,
                    )
                )
            )
            itens = res_itens.scalars().all()

            processados = 0
            erros = 0

            for item in itens:
                try:
                    # Verificar se já existe análise para este item
                    res_existente = await sessao.execute(
                        select(AnaliseEnvioManual).where(
                            AnaliseEnvioManual.send_queue_id == item.id
                        )
                    )
                    analise = res_existente.scalar_one_or_none()
                    if analise is None:
                        # Criar registro base se não existir (caso tenha sido enviado
                        # antes da migration existir)
                        analise = AnaliseEnvioManual(
                            send_queue_id=item.id,
                            produto_id=item.product_id,
                            persona_id=item.persona_id,
                            usuario_id=item.user_id,
                            relatorio_gerado=False,
                        )
                        sessao.add(analise)
                        await sessao.flush()

                    if analise.relatorio_gerado:
                        continue

                    # Buscar persona para threshold e comissão mínima
                    res_persona = await sessao.execute(
                        select(Persona).where(Persona.id == item.persona_id)
                    )
                    persona = res_persona.scalar_one_or_none()

                    # Buscar análise IA (se existir) para obter score e justificativa
                    res_analise_ia = await sessao.execute(
                        select(AnaliseProdutoPersona).where(
                            and_(
                                AnaliseProdutoPersona.produto_id == item.product_id,
                                AnaliseProdutoPersona.persona_id == item.persona_id,
                            )
                        )
                    )
                    analise_ia = res_analise_ia.scalar_one_or_none()

                    # Determinar motivo da não-automação
                    motivo = "sem_analise"
                    if analise_ia is not None:
                        if analise_ia.relevante:
                            motivo = "enviado_auto"  # Produto também foi aprovado auto — OK
                        else:
                            motivo = "rejeitado_ia"

                    # Preencher campos da análise
                    analise.motivo_nao_automatico = motivo
                    analise.analisado_em = datetime.now(timezone.utc)

                    if persona:
                        analise.comissao_minima_persona = getattr(persona, "comissao_minima", None)
                        analise.threshold_pre_filtro = getattr(persona, "pre_filter_threshold", None)

                    if analise_ia:
                        analise.score_pre_filtro = float(analise_ia.pontuacao_relevancia) if analise_ia.pontuacao_relevancia else None

                    # Gerar sugestões de melhoria (regra de negócio inline)
                    sugestoes = _gerar_sugestoes(
                        motivo=motivo,
                        analise_ia=analise_ia,
                        persona=persona,
                    )
                    analise.sugestoes = sugestoes
                    analise.relatorio_gerado = True

                    processados += 1

                except Exception as e:
                    logger.error(f"Erro ao processar item {item.id}: {e}")
                    erros += 1

            await sessao.commit()

            logger.info(
                f"Análise diária de produtos manuais: {processados} processados, {erros} erros"
            )
            return {"status": "ok", "processados": processados, "erros": erros}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro em tarefa_analisar_produtos_manuais: {exc}")
        raise self.retry(exc=exc)


def _gerar_sugestoes(
    motivo: str,
    analise_ia,
    persona,
) -> list[dict]:
    """
    Gera lista de sugestões de melhoria para a persona com base no motivo da rejeição.

    REGRA CRÍTICA: Nunca sugerir reduzir comissão mínima abaixo de 3%.
    """
    sugestoes = []

    if motivo == "enviado_auto":
        # Produto já foi aprovado automaticamente — nenhuma sugestão necessária
        return []

    if motivo == "rejeitado_ia" and analise_ia is not None:
        justificativa = analise_ia.justificativa or ""

        sugestoes.append({
            "tipo": "revisar_persona",
            "campo_afetado": "categorias_interesse",
            "descricao": (
                "Produto foi rejeitado pela IA. Considere revisar as categorias de interesse "
                "ou tags da persona para incluir este tipo de produto."
            ),
            "valor_sugerido": None,
            "justificativa_ia": justificativa[:500] if justificativa else None,
        })

        # Sugerir ajuste de threshold apenas se score estava próximo do limite
        if analise_ia.pontuacao_relevancia is not None and persona is not None:
            score = float(analise_ia.pontuacao_relevancia)
            threshold = getattr(persona, "pre_filter_threshold", 0.45) or 0.45
            if score >= threshold * 0.8:  # Estava dentro de 20% do threshold
                novo_threshold = round(max(0.10, threshold - 0.05), 2)
                sugestoes.append({
                    "tipo": "ajustar_threshold",
                    "campo_afetado": "pre_filter_threshold",
                    "descricao": (
                        f"O score do produto ({score:.2f}) foi próximo ao threshold "
                        f"({threshold:.2f}). Reduzir ligeiramente o threshold pode "
                        "incluir produtos similares."
                    ),
                    "valor_sugerido": novo_threshold,
                })

    if motivo == "sem_analise":
        sugestoes.append({
            "tipo": "adicionar_categoria",
            "campo_afetado": "categorias_interesse",
            "descricao": (
                "Produto não passou pelo pré-filtro automático. Considere adicionar "
                "a categoria ou tags deste produto à persona."
            ),
            "valor_sugerido": None,
        })

    # Nunca sugerir reduzir comissão mínima abaixo de 3%
    # (Esta função não toca em comissão mínima — regra garantida por design)

    return sugestoes
