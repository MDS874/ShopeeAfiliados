"""
Tasks do Worker WhatsApp
Responsável por envios e gerenciamento de grupos via Evolution API.
"""
import asyncio
import uuid as uuid_mod
from datetime import datetime, timezone
from celery.utils.log import get_task_logger

from app.workers.celery_config import celery_app

logger = get_task_logger("afiliadoia.workers.whatsapp")


@celery_app.task(
    bind=True,
    name="app.workers.whatsapp.tasks.tarefa_processar_fila_envio",
    max_retries=1,  # Evitar flood no WhatsApp
    default_retry_delay=300,
)
def tarefa_processar_fila_envio(self) -> dict:
    """
    Processa fila de envio com cadenciamento anti-spam.
    
    Fluxo:
    1. Busca SendQueue items PENDING/READY
    2. Verifica janelas de horário permitidas
    3. Calcula cadenciamento (mín 15min entre envios)
    4. Gera link afiliado + mensagem
    5. Envia via Evolution API
    6. Atualiza status
    
    Queue: queue_whatsapp
    Priority: 8 (máxima)
    Execução: A cada 60s (via APScheduler)
    """
    async def _run() -> dict:
        from datetime import datetime, timezone
        from sqlalchemy import select, func
        from sqlalchemy.orm import selectinload
        from zoneinfo import ZoneInfo
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import (
            GrupoCampanha,
            GrupoWhatsAppCampanha,
            HistoricoEnvio,
            ProdutoShopee,
            SendQueue,
            StatusFilaEnvio,
            StatusGrupo,
            AnaliseProdutoPersona,
        )
        from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
        from app.modulos.publicador.evolution import ClienteEvolutionAPI
        from app.modulos.afiliados.shopee import gerar_link_afiliado_shopee
        from app.nucleo.config import obter_configuracoes

        cfg = obter_configuracoes()
        agora = datetime.now(timezone.utc)
        # Comparar horários da campanha com hora local (BRT = UTC-3)
        tz_brasil = ZoneInfo("America/Sao_Paulo")
        hora_atual = datetime.now(tz_brasil).time().replace(tzinfo=None)
        
        items_processados = 0
        items_enviados = 0
        items_failed = 0

        async with FabricaSessaoAsync() as sessao:
            # Buscar todas as campanhas ativas
            res_campanhas = await sessao.execute(
                select(GrupoCampanha).where(
                    GrupoCampanha.ativo == True,  # noqa: E712
                )
            )
            campanhas = res_campanhas.scalars().all()

            for campanha in campanhas:
                # Verificar janela de horário
                if campanha.horario_inicio_envio and campanha.horario_fim_envio:
                    inicio = campanha.horario_inicio_envio
                    fim = campanha.horario_fim_envio
                    if inicio <= fim:
                        dentro_janela = inicio <= hora_atual <= fim
                    else:
                        dentro_janela = hora_atual >= inicio or hora_atual <= fim
                    
                    if not dentro_janela:
                        logger.debug(
                            f"Campanha {campanha.id} fora da janela de horário {inicio}-{fim}",
                            extra={"campanha_id": str(campanha.id), "hora_atual": str(hora_atual)}
                        )
                        continue

                # Buscar último envio desta campanha para verificar cadenciamento
                res_ultimo = await sessao.execute(
                    select(SendQueue)
                    .where(
                        SendQueue.campaign_id == campanha.id,
                        SendQueue.status == StatusFilaEnvio.SENT,
                    )
                    .order_by(SendQueue.sent_at.desc())
                    .limit(1)
                )
                ultimo_envio = res_ultimo.scalar_one_or_none()

                # Intervalo mínimo padrão: 15 minutos
                intervalo_minimo_segundos = 15 * 60
                
                if ultimo_envio and ultimo_envio.sent_at:
                    segundos_desde_ultimo = (agora - ultimo_envio.sent_at).total_seconds()
                    if segundos_desde_ultimo < intervalo_minimo_segundos:
                        logger.debug(
                            f"Campanha {campanha.id} em cooldown (aguardar {intervalo_minimo_segundos - segundos_desde_ultimo:.0f}s)",
                            extra={"campanha_id": str(campanha.id), "segundos_restantes": intervalo_minimo_segundos - segundos_desde_ultimo}
                        )
                        continue

                # Buscar próximo item PENDING desta campanha
                # Ordenado por prioridade DESC (ALTO=10 antes de MEDIO=5 e BAIXO=1)
                # e depois por scheduled_after ASC (FIFO dentro da mesma prioridade)
                res_item = await sessao.execute(
                    select(SendQueue)
                    .where(
                        SendQueue.campaign_id == campanha.id,
                        SendQueue.status == StatusFilaEnvio.PENDING,
                        SendQueue.scheduled_after <= agora,
                    )
                    .order_by(SendQueue.prioridade_envio.desc(), SendQueue.scheduled_after.asc())
                    .limit(1)
                )
                item = res_item.scalar_one_or_none()

                if not item:
                    continue

                items_processados += 1
                logger.info(
                    f"Processando item {item.id} da campanha {campanha.id}",
                    extra={"item_id": item.id, "campanha_id": str(campanha.id), "product_id": str(item.product_id)}
                )

                try:
                    # 1. Carregar produto
                    res_produto = await sessao.execute(
                        select(ProdutoShopee).where(ProdutoShopee.id == item.product_id)
                    )
                    produto = res_produto.scalar_one_or_none()
                    if not produto:
                        item.status = StatusFilaEnvio.FAILED
                        item.error_message = "Produto não encontrado no banco"
                        await sessao.commit()
                        items_failed += 1
                        continue

                    # 2. Gerar link de afiliado (com credenciais do CLIENTE)
                    if not item.affiliate_url:
                        item.status = StatusFilaEnvio.GENERATING
                        await sessao.commit()
                        
                        try:
                            link = await gerar_link_afiliado_shopee(
                                produto_id=produto.shopee_product_id,
                                usuario_id=item.user_id,
                                sessao=sessao,
                            )
                            item.affiliate_url = link
                            logger.info(
                                f"Link de afiliado gerado para item {item.id}",
                                extra={"item_id": item.id, "produto_id": produto.shopee_product_id}
                            )
                        except ValueError:
                            # Sem credenciais de afiliado — usar link_afiliado do produto como fallback
                            if produto.link_afiliado:
                                item.affiliate_url = produto.link_afiliado
                                logger.info(
                                    f"Usando link_afiliado do produto como fallback para item {item.id}",
                                    extra={"item_id": item.id, "link": produto.link_afiliado}
                                )
                            else:
                                item.status = StatusFilaEnvio.FAILED
                                item.error_message = "Sem link de afiliado disponível (configure credenciais Shopee)"
                                item.retry_count += 1
                                await sessao.commit()
                                items_failed += 1
                                continue
                        except Exception as exc_link:
                            logger.error(
                                f"Falha ao gerar link de afiliado: {exc_link}",
                                extra={"item_id": item.id, "erro": str(exc_link)}
                            )
                            item.status = StatusFilaEnvio.FAILED
                            item.error_message = f"Erro ao gerar link: {str(exc_link)}"
                            item.retry_count += 1
                            await sessao.commit()
                            items_failed += 1
                            continue

                    # 3. Gerar mensagem Gemini (se ainda não foi gerada)
                    if not item.generated_message:
                        # Buscar análise para pegar texto gerado
                        res_analise = await sessao.execute(
                            select(AnaliseProdutoPersona).where(
                                AnaliseProdutoPersona.produto_id == item.product_id,
                                AnaliseProdutoPersona.persona_id == item.persona_id,
                            )
                        )
                        analise = res_analise.scalar_one_or_none()
                        
                        if analise and analise.texto_gerado:
                            # Adicionar link de afiliado ao texto
                            mensagem = analise.texto_gerado.strip()
                            if item.affiliate_url and item.affiliate_url not in mensagem:
                                mensagem += f"\n\n🛍️ Compre aqui: {item.affiliate_url}"
                            item.generated_message = mensagem
                        else:
                            # Gerar mensagem padrão
                            if produto.preco_original and float(produto.preco_original) > float(produto.preco_com_desconto):
                                mensagem = (
                                    f"🔥 *{produto.nome}*\n"
                                    f"💸 De R$ {float(produto.preco_original):.2f} por apenas "
                                    f"*R$ {float(produto.preco_com_desconto):.2f}*"
                                )
                            else:
                                mensagem = f"🔥 *{produto.nome}*\n💸 *R$ {float(produto.preco_com_desconto):.2f}*"
                            
                            if "OFF" not in mensagem and produto.percentual_desconto and float(produto.percentual_desconto) > 0:
                                mensagem += f" ({float(produto.percentual_desconto):.0f}% OFF)"
                            mensagem += f"\n\n🛍️ Compre aqui: {item.affiliate_url}"
                            item.generated_message = mensagem
                        
                        item.status = StatusFilaEnvio.READY
                        await sessao.commit()

                    # 4. Buscar instância WhatsApp do usuário
                    res_inst = await sessao.execute(
                        select(InstanciaWhatsapp).where(InstanciaWhatsapp.usuario_id == item.user_id)
                    )
                    instancia = res_inst.scalar_one_or_none()
                    if instancia is None or instancia.status != StatusInstancia.CONECTADO:
                        item.status = StatusFilaEnvio.FAILED
                        item.error_message = "Instância WhatsApp não disponível"
                        await sessao.commit()
                        items_failed += 1
                        continue

                    base_url = (
                        f"http://host.docker.internal:{instancia.porta_host}"
                        if instancia.porta_host
                        else cfg.evolution_api_base_url
                    )
                    cliente = ClienteEvolutionAPI(
                        base_url=base_url,
                        token=instancia.token_api,
                        instancia=f"evolution_{item.user_id}",
                    )

                    # 5. Buscar grupos WhatsApp da campanha
                    res_grupos = await sessao.execute(
                        select(GrupoWhatsAppCampanha).where(
                            GrupoWhatsAppCampanha.campanha_id == campanha.id,
                            GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO,
                            GrupoWhatsAppCampanha.id_grupo_whatsapp.isnot(None),
                        )
                    )
                    grupos = res_grupos.scalars().all()

                    if not grupos:
                        item.status = StatusFilaEnvio.FAILED
                        item.error_message = "Nenhum grupo disponível na campanha"
                        await sessao.commit()
                        items_failed += 1
                        continue

                    # 6. Enviar para cada grupo
                    item.status = StatusFilaEnvio.SENDING
                    await sessao.commit()
                    
                    enviou_algum = False
                    for grupo in grupos:
                        # Verificar limite diário do grupo
                        if campanha.max_envios_por_dia:
                            inicio_dia = agora.replace(hour=0, minute=0, second=0, microsecond=0)
                            res_count = await sessao.execute(
                                select(func.count(HistoricoEnvio.id)).where(
                                    HistoricoEnvio.grupo_id == grupo.id,
                                    HistoricoEnvio.enviado_em >= inicio_dia,
                                )
                            )
                            if res_count.scalar_one() >= campanha.max_envios_por_dia:
                                logger.debug(f"Grupo {grupo.id} atingiu limite diário")
                                continue

                        # Verificar duplicata
                        res_dup = await sessao.execute(
                            select(HistoricoEnvio).where(
                                HistoricoEnvio.grupo_id == grupo.id,
                                HistoricoEnvio.produto_id == item.product_id,
                            )
                        )
                        if res_dup.scalar_one_or_none():
                            logger.debug(f"Produto {item.product_id} já enviado para grupo {grupo.id}")
                            continue

                        # Enviar mensagem
                        try:
                            if produto.url_imagem:
                                await cliente.enviar_imagem_com_legenda(
                                    grupo.id_grupo_whatsapp,
                                    produto.url_imagem,
                                    item.generated_message,
                                )
                            else:
                                await cliente.enviar_mensagem(grupo.id_grupo_whatsapp, item.generated_message)
                            
                            # Registrar histórico
                            historico = HistoricoEnvio(
                                produto_id=item.product_id,
                                grupo_id=grupo.id,
                                enviado_em=agora,
                            )
                            sessao.add(historico)
                            enviou_algum = True
                            logger.info(
                                f"✓ Produto {item.product_id} enviado para grupo {grupo.id_grupo_whatsapp}",
                                extra={"item_id": item.id, "grupo_id": str(grupo.id)}
                            )
                        except Exception as exc_send:
                            logger.warning(
                                f"Falha ao enviar para grupo {grupo.id_grupo_whatsapp}: {exc_send}",
                                extra={"item_id": item.id, "erro": str(exc_send)}
                            )

                    # 7. Marcar como enviado ou falho
                    if enviou_algum:
                        item.status = StatusFilaEnvio.SENT
                        item.sent_at = agora
                        items_enviados += 1
                        logger.info(
                            f"Item {item.id} processado e enviado com sucesso",
                            extra={"item_id": item.id}
                        )
                    else:
                        item.status = StatusFilaEnvio.FAILED
                        item.error_message = "Nenhum grupo recebeu a mensagem (duplicatas ou limites)"
                        items_failed += 1

                    await sessao.commit()

                except Exception as exc_item:
                    logger.error(
                        f"Erro ao processar item {item.id}: {exc_item}",
                        extra={"item_id": item.id, "erro": str(exc_item)},
                        exc_info=True,
                    )
                    item.status = StatusFilaEnvio.FAILED
                    item.error_message = str(exc_item)
                    item.retry_count += 1
                    await sessao.commit()
                    items_failed += 1

        logger.info(
            f"Processamento de fila concluído: {items_processados} processados, {items_enviados} enviados, {items_failed} falharam",
            extra={"processados": items_processados, "enviados": items_enviados, "falharam": items_failed}
        )
        return {
            "status": "ok",
            "items_processados": items_processados,
            "items_enviados": items_enviados,
            "items_failed": items_failed,
        }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error("Erro em tarefa_processar_fila_envio", extra={"erro": str(exc)})
        return {"status": "error", "erro": str(exc)}


@celery_app.task(
    bind=True,
    name="app.workers.whatsapp.tasks.tarefa_monitorar_grupos",
    max_retries=2,
    default_retry_delay=180,
)
def tarefa_monitorar_grupos(self) -> dict:
    """
    Monitora número de membros em grupos WhatsApp e auto-cria novos.
    
    Fluxo:
    1. Busca grupos WHERE is_current=true
    2. Consulta Evolution API para contar membros
    3. Salva checkpoint in group_member_checks
    4. Se ≥90% capacidade: marca is_current=false + cria novo grupo
    
    Queue: queue_whatsapp
    Execução: A cada 5 minutos (via APScheduler)
    """
    async def _run() -> dict:
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker
        from app.nucleo.config import obter_configuracoes
        from app.modelos.produto_shopee import (
            GroupSet,
            GrupoCampanha,
            GrupoWhatsAppCampanha,
            GroupMemberCheck,
        )
        from app.modelos.instancia_whatsapp import InstanciaWhatsapp
        from app.modulos.publicador.evolution import ClienteEvolutionAPI
        from app.modulos.grupos.manager import (
            salvar_verificacao_membros,
            verificar_e_criar_novo_grupo,
        )

        logger.info("♻️ Iniciando tarefa de monitoramento de grupos")
        
        cfg = obter_configuracoes()
        engine = create_async_engine(cfg.database_url, pool_pre_ping=True)
        maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        grupos_verificados = 0
        grupos_criados = 0
        erros = 0

        async with maker() as sessao:
            # Buscar todos os grupos marcados como "current"
            stmt = (
                select(GrupoWhatsAppCampanha)
                .where(GrupoWhatsAppCampanha.is_current == True)  # noqa: E712
                .join(GrupoCampanha)
                .where(GrupoCampanha.ativo == True)  # noqa: E712
            )
            resultado = await sessao.execute(stmt)
            grupos = resultado.scalars().all()

            logger.info(f"Encontrados {len(grupos)} grupos para verificar")

            for grupo in grupos:
                try:
                    # Buscar campanha + group_set
                    stmt_campanha = (
                        select(GrupoCampanha)
                        .where(GrupoCampanha.id == grupo.campanha_id)
                    )
                    resultado_campanha = await sessao.execute(stmt_campanha)
                    campanha = resultado_campanha.scalar_one_or_none()

                    if not campanha or not campanha.group_set_id:
                        logger.debug(f"Grupo {grupo.id} sem group_set vinculado, pulando")
                        continue

                    # Buscar GroupSet
                    stmt_set = select(GroupSet).where(GroupSet.id == campanha.group_set_id)
                    resultado_set = await sessao.execute(stmt_set)
                    group_set = resultado_set.scalar_one_or_none()

                    if not group_set:
                        logger.warning(f"GroupSet {campanha.group_set_id} não encontrado")
                        continue

                    # Buscar instância Evolution
                    stmt_inst = (
                        select(InstanciaWhatsapp)
                        .where(InstanciaWhatsapp.usuario_id == campanha.usuario_id)
                        .where(InstanciaWhatsapp.ativa == True)  # noqa: E712
                    )
                    resultado_inst = await sessao.execute(stmt_inst)
                    instancia = resultado_inst.scalar_one_or_none()

                    if not instancia:
                        logger.warning(f"Instância Evolution não encontrada para usuário {campanha.usuario_id}")
                        continue

                    # Cliente Evolution API
                    cliente = ClienteEvolutionAPI(
                        base_url=f"http://{instancia.nome_container}:{instancia.porta}",
                        token=instancia.api_key,
                        instancia=instancia.nome_container,
                    )

                    # Obter info do grupo
                    try:
                        info_grupo = await cliente.obter_info_grupo(grupo.id_grupo_whatsapp)
                        member_count = len(info_grupo.get("participants", []))
                        
                        # Atualizar total_membros no banco
                        grupo.total_membros = member_count
                        grupo.last_checked_at = datetime.now(timezone.utc)
                        
                        # Salvar checkpoint
                        await salvar_verificacao_membros(
                            grupo_id=grupo.id,
                            member_count=member_count,
                            sessao=sessao,
                        )
                        
                        grupos_verificados += 1
                        
                        logger.debug(
                            f"Grupo {grupo.id_grupo_whatsapp}: {member_count}/{group_set.max_members_per_group} membros"
                        )
                        
                        # Verificar se precisa criar novo grupo
                        percentual = (member_count / group_set.max_members_per_group * 100)
                        if percentual >= 90:
                            logger.info(
                                f"Grupo {grupo.id} atingiu {percentual:.1f}% da capacidade - criando novo"
                            )
                            novo_grupo = await verificar_e_criar_novo_grupo(
                                group_set=group_set,
                                grupo_atual=grupo,
                                sessao=sessao,
                            )
                            if novo_grupo:
                                grupos_criados += 1
                        
                        await sessao.commit()
                        
                    except Exception as exc_api:
                        logger.warning(
                            f"Erro ao consultar Evolution API para grupo {grupo.id}: {exc_api}"
                        )
                        erros += 1

                except Exception as exc_grupo:
                    logger.error(
                        f"Erro ao processar grupo {grupo.id}: {exc_grupo}",
                        exc_info=True,
                    )
                    erros += 1

        logger.info(
            f"✓ Monitoramento concluído: {grupos_verificados} verificados, {grupos_criados} criados, {erros} erros"
        )
        return {
            "status": "ok",
            "grupos_verificados": grupos_verificados,
            "grupos_criados": grupos_criados,
            "erros": erros,
        }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error("Erro em tarefa_monitorar_grupos", extra={"erro": str(exc)})
        return {"status": "error", "erro": str(exc)}


# ── Captura automática de mensagens nos grupos monitorados ───────────────────

@celery_app.task(
    bind=True,
    name="app.workers.whatsapp.tasks.tarefa_capturar_mensagens_grupos",
    max_retries=0,
    queue="queue_whatsapp",
)
def tarefa_capturar_mensagens_grupos(self) -> dict:
    """
    Captura mensagens com links de produto dos grupos monitorados pelo usuário.
    Lê do banco evolution_api via psycopg sync (tabelas "Message"/"Instance"),
    classifica por marketplace e salva em mensagens_capturadas.
    Executa a cada 2 min via APScheduler.
    """
    import re
    import asyncio
    from urllib.parse import urlparse

    _URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

    def _evo_db_url() -> str:
        from app.nucleo.config import obter_configuracoes
        cfg = obter_configuracoes()
        raw = cfg.database_url_sync  # postgresql+psycopg://user:pass@banco:5432/afiliadoia
        parsed = urlparse(raw)
        return (
            f"postgresql://{parsed.username}:{parsed.password}"
            f"@{parsed.hostname}:{parsed.port or 5432}/evolution_api"
        )

    def _extrair_texto(msg_type: str, message: dict) -> tuple[str, str | None]:
        """Espelha a lógica de _extrair_conteudo em app.api.monitoramento."""
        texto = ""
        thumb = None
        if msg_type == "imageMessage":
            img = message.get("imageMessage") or {}
            texto = img.get("caption", "")
            thumb = img.get("jpegThumbnail")
        elif msg_type == "ephemeralMessage":
            inner = (message.get("ephemeralMessage") or {}).get("message", {})
            img = inner.get("imageMessage") or {}
            texto = (
                img.get("caption", "")
                or inner.get("conversation", "")
                or (inner.get("extendedTextMessage") or {}).get("text", "")
            )
            thumb = img.get("jpegThumbnail")
        elif msg_type == "extendedTextMessage":
            texto = (message.get("extendedTextMessage") or {}).get("text", "")
        elif msg_type == "conversation":
            texto = message.get("conversation", "")
        return texto, thumb

    def _buscar_mensagens_sync(
        evo_url: str, instancia_nome: str, grupos: list[dict]
    ) -> list[dict]:
        """Lê mensagens novas na evolution_api DB usando psycopg síncrono.

        Usa tabelas PascalCase "Message" e "Instance" conforme schema Evolution API.
        Placeholders %s (psycopg3 style).
        """
        import psycopg

        checkpoints = {g["grupo_jid"]: g["checkpoint"] or 0 for g in grupos}
        jids = list(checkpoints.keys())
        if not jids:
            return []

        # Usa condição de timestamp por grupo diretamente no SQL para evitar que
        # um grupo sem checkpoint (ts=0) cause min_ts=0 e encha o LIMIT com
        # mensagens históricas antigas, descartando as recentes dos outros grupos.
        per_group_conditions = " OR ".join(
            [f"(m.\"key\"->>'remoteJid' = %s AND m.\"messageTimestamp\" > %s)"] * len(jids)
        )
        per_group_params: list = []
        for jid in jids:
            per_group_params.extend([jid, checkpoints[jid]])

        rows: list[dict] = []
        try:
            with psycopg.connect(evo_url, connect_timeout=10) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""
                        SELECT
                            m."key"->>'remoteJid' AS group_jid,
                            m."id"                AS msg_id,
                            m."messageType"       AS msg_type,
                            m."message"           AS message,
                            m."messageTimestamp"  AS ts
                        FROM "Message" m
                        JOIN "Instance" i ON m."instanceId" = i.id
                        WHERE i."name" = %s
                          AND (m."key"->>'fromMe')::boolean = false
                          AND m."messageType" IN (
                              'imageMessage', 'ephemeralMessage',
                              'extendedTextMessage', 'conversation'
                          )
                          AND ({per_group_conditions})
                        ORDER BY m."messageTimestamp" ASC
                        LIMIT 2000
                        """,
                        [instancia_nome, *per_group_params],
                    )
                    for row in cur.fetchall():
                        g_jid = row[0]
                        if not g_jid or g_jid not in checkpoints:
                            continue
                        rows.append({
                            "grupo_jid": g_jid,
                            "msg_id":    row[1],
                            "msg_type":  row[2],
                            "message":   row[3] or {},
                            "ts":        row[4] or 0,
                        })
        except Exception as exc:
            logger.warning(
                "tarefa_capturar_mensagens_grupos: erro Evolution DB",
                extra={"erro": str(exc), "instancia": instancia_nome},
            )
        return rows

    async def _run() -> dict:
        from collections import defaultdict
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker
        from app.nucleo.config import obter_configuracoes
        from app.modelos.grupo_monitorado import GrupoMonitoradoAuto
        from app.modelos.mensagem_capturada import MensagemCapturada, MarketplaceCaptura
        from app.modulos.monitoramento.classificador import classificar_link

        cfg = obter_configuracoes()
        engine = create_async_engine(cfg.database_url, pool_pre_ping=True)
        AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        total_capturadas = 0
        evo_url = _evo_db_url()

        async with AsyncSessionLocal() as sessao:
            res = await sessao.execute(
                select(GrupoMonitoradoAuto).where(GrupoMonitoradoAuto.ativo.is_(True))
            )
            grupos_todos = list(res.scalars().all())

            if not grupos_todos:
                logger.debug("tarefa_capturar_mensagens_grupos: nenhum grupo monitorado ativo")
                await engine.dispose()
                return {"status": "ok", "capturadas": 0}

            por_usuario: dict = defaultdict(list)
            for g in grupos_todos:
                por_usuario[g.usuario_id].append(g)

            for usuario_id, grupos_usuario in por_usuario.items():
                # Nome da instância é sempre evolution_{usuario_id} — sem lookup adicional
                instancia_nome = f"evolution_{usuario_id}"
                grupo_map = {g.grupo_jid: g for g in grupos_usuario}
                grupos_payload = [
                    {"grupo_jid": g.grupo_jid, "checkpoint": g.ultimo_msg_timestamp}
                    for g in grupos_usuario
                ]

                mensagens = await asyncio.to_thread(
                    _buscar_mensagens_sync, evo_url, instancia_nome, grupos_payload
                )

                for msg in mensagens:
                    gm = grupo_map.get(msg["grupo_jid"])
                    if not gm:
                        continue

                    texto, thumb = _extrair_texto(msg["msg_type"], msg["message"])
                    urls = _URL_RE.findall(texto)
                    if not urls:
                        continue

                    primeiro_url = urls[0]
                    marketplace, produto_id = classificar_link(primeiro_url)

                    # Deduplicação por (usuario_id, msg_id)
                    dup = (await sessao.execute(
                        select(MensagemCapturada).where(
                            MensagemCapturada.usuario_id == usuario_id,
                            MensagemCapturada.msg_id == msg["msg_id"],
                        )
                    )).scalar_one_or_none()
                    if dup:
                        continue

                    sessao.add(MensagemCapturada(
                        usuario_id=usuario_id,
                        grupo_jid=msg["grupo_jid"],
                        grupo_nome=gm.grupo_nome,
                        marketplace=MarketplaceCaptura(marketplace),
                        msg_id=msg["msg_id"],
                        produto_id=produto_id,
                        link=primeiro_url,
                        texto=texto,
                        thumbnail=thumb,
                        timestamp_msg=msg["ts"],
                    ))
                    total_capturadas += 1

                    if msg["ts"] > (gm.ultimo_msg_timestamp or 0):
                        gm.ultimo_msg_timestamp = msg["ts"]

            await sessao.commit()

        await engine.dispose()
        logger.info(
            "tarefa_capturar_mensagens_grupos concluída",
            extra={"capturadas": total_capturadas},
        )
        return {"status": "ok", "capturadas": total_capturadas}

    return asyncio.run(_run())


@celery_app.task(
    bind=True,
    name="app.workers.whatsapp.tasks.tarefa_enviar_oferta_shopee_grupos",
    max_retries=3,
    default_retry_delay=120,
)
def tarefa_enviar_oferta_shopee_grupos(
    self,
    analise_id: str,
    usuario_id: str,
) -> dict:
    """
    Envia oferta específica para grupos do WhatsApp.
    
    DEPRECATED: Substituído por fila + tarefa_processar_fila_envio.
    Mantido para compatibilidade com chamadas antigas.
    
    Queue: queue_whatsapp
    """
    logger.warning(
        f"tarefa_enviar_oferta_shopee_grupos DEPRECATED - "
        f"Use SendQueue + tarefa_processar_fila_envio"
    )
    
    # Enfileirar na nova arquitetura
    return {
        "status": "deprecated",
        "message": "Use SendQueue para novos envios",
    }
