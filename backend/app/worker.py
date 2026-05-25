"""
Módulo: worker.py
Responsabilidade: Configuração do Celery e definição de tasks assíncronas.
Broker: Redis (redis://cache:6379/1)
Backend: Redis (redis://cache:6379/2)

Tasks implementadas neste arquivo:
  - tarefa_processar_oferta: classificar + (gerar + publicar — Fase 4) uma oferta
  - tarefa_scraping_marketplace: disparar scraping por marketplace
  - tarefa_enviar_email_trial: enviar email de aviso de expiração do trial (Fase 4)
  - tarefa_atualizar_metricas: sincronizar métricas com APIs de afiliado (Fase 4)
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from celery import Celery
from celery.signals import worker_ready, worker_shutdown
from celery.utils.log import get_task_logger

from app.nucleo.config import obter_configuracoes

_cfg = obter_configuracoes()

# ── Instância Celery ──────────────────────────────────────────────────────────
celery_app = Celery(
    "afiliadoia",
    broker=_cfg.celery_broker_url,
    backend=_cfg.celery_result_backend,
    include=["app.worker"],
)

# ── Configurações ─────────────────────────────────────────────────────────────
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="America/Sao_Paulo",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=86400,
    task_default_retry_delay=60,
    task_max_retries=3,
    task_routes={
        "app.worker.tarefa_scraping_marketplace": {"queue": "scraping"},
        "app.worker.tarefa_processar_oferta": {"queue": "processamento"},
        "app.worker.tarefa_enviar_email_trial": {"queue": "email"},
        "app.worker.tarefa_atualizar_metricas": {"queue": "metricas"},
    },
    task_queues_default_exchange="afiliadoia",
)

logger = get_task_logger("afiliadoia.worker")


@worker_ready.connect
def ao_iniciar_worker(**kwargs):
    logger.info("Worker Celery iniciado — aguardando tasks")


@worker_shutdown.connect
def ao_encerrar_worker(**kwargs):
    logger.info("Worker Celery encerrado")


# ── Helpers assíncronos ───────────────────────────────────────────────────────

async def _upsert_oferta(dados: dict, sessao) -> "Oferta":  # noqa: F821
    """Insere ou atualiza uma oferta pelo par (marketplace, id_produto_externo)."""
    from sqlalchemy import select
    from app.modelos.oferta import Oferta

    stmt = select(Oferta).where(
        Oferta.marketplace == dados["marketplace"],
        Oferta.id_produto_externo == dados["id_produto_externo"],
    )
    resultado = await sessao.execute(stmt)
    oferta = resultado.scalar_one_or_none()

    if oferta:
        # Atualizar campos mutáveis
        for campo in ("preco_atual", "preco_original", "percentual_desconto",
                      "nota_media", "quantidade_avaliacoes", "quantidade_vendas",
                      "url_imagem", "capturado_em", "valido_ate"):
            valor = dados.get(campo)
            if valor is not None:
                setattr(oferta, campo, valor)
    else:
        oferta = Oferta(**dados)
        sessao.add(oferta)

    await sessao.flush()
    return oferta


async def _executar_scraping_ml(access_token=None) -> list[dict]:
    """Executa o scraping do Mercado Livre e retorna lista de dicts normalizados."""
    from app.modulos.scraper.mercado_livre import ScraperMercadoLivre
    async with ScraperMercadoLivre(access_token=access_token) as scraper:
        return await scraper.scraper_ofertas()


async def _carregar_usuarios_ativos(sessao) -> list:
    """Carrega todos os usuários em status ATIVO."""
    from sqlalchemy import select
    from app.modelos.usuario import Usuario, StatusUsuario
    stmt = select(Usuario).where(
        Usuario.status == StatusUsuario.ATIVO,
    )
    resultado = await sessao.execute(stmt)
    return list(resultado.scalars().all())


async def _classificar_oferta_para_usuario(
    oferta,
    usuario_id: str,
    sessao,
) -> int:
    """
    Pré-filtra personas do usuário e classifica via Gemini.
    Returns: número de classificações criadas/atualizadas.
    """
    import uuid as uuid_mod
    from sqlalchemy import select
    from app.modelos.persona import Persona
    from app.modelos.classificacao_ia import ClassificacaoIA
    from app.modulos.classificador.pre_filtro import filtrar_personas_relevantes
    from app.modulos.classificador.gemini import ClassificadorGemini

    uid = uuid_mod.UUID(usuario_id) if isinstance(usuario_id, str) else usuario_id

    # Carregar personas ativas do usuário
    stmt_personas = select(Persona).where(
        Persona.usuario_id == uid,
        Persona.ativa == True,  # noqa: E712
    )
    resultado = await sessao.execute(stmt_personas)
    personas = list(resultado.scalars().all())

    if not personas:
        return 0

    # Pré-filtro por categoria
    personas_relevantes = filtrar_personas_relevantes(oferta, personas)
    if not personas_relevantes:
        return 0

    classificador = ClassificadorGemini()
    classificacoes_criadas = 0

    for persona in personas_relevantes:
        resultado_ia = await classificador.classificar(oferta, persona)
        if resultado_ia is None:
            continue

        # Upsert ClassificacaoIA (par oferta+persona é único)
        stmt_cls = select(ClassificacaoIA).where(
            ClassificacaoIA.oferta_id == oferta.id,
            ClassificacaoIA.persona_id == persona.id,
        )
        res_cls = await sessao.execute(stmt_cls)
        classificacao = res_cls.scalar_one_or_none()

        if classificacao:
            classificacao.pontuacao = resultado_ia["pontuacao"]
            classificacao.aprovado = resultado_ia["aprovado"]
            classificacao.motivo = resultado_ia.get("motivo")
            classificacao.destaque_principal = resultado_ia.get("destaque_principal")
            classificacao.classificado_em = datetime.now(timezone.utc)
        else:
            classificacao = ClassificacaoIA(
                oferta_id=oferta.id,
                persona_id=persona.id,
                pontuacao=resultado_ia["pontuacao"],
                aprovado=resultado_ia["aprovado"],
                motivo=resultado_ia.get("motivo"),
                destaque_principal=resultado_ia.get("destaque_principal"),
                classificado_em=datetime.now(timezone.utc),
            )
            sessao.add(classificacao)

        classificacoes_criadas += 1

    await sessao.flush()
    return classificacoes_criadas


async def _publicar_classificacoes_aprovadas(
    oferta,
    usuario_id: str,
    sessao,
) -> int:
    """
    Para cada classificação aprovada do par (oferta, usuario), gera mensagem e publica
    em todos os grupos ativos da persona correspondente.
    Returns: número de Publicacao records criados.
    """
    import uuid as uuid_mod
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.modelos.classificacao_ia import ClassificacaoIA
    from app.modelos.persona import Persona
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.publicacao import Publicacao, StatusPublicacao
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
    from app.modelos.usuario import Usuario
    from app.modulos.gerador.prompt import GeradorMensagem
    from app.modulos.publicador.evolution import ClienteEvolutionAPI
    from app.modulos.publicador.controle_frequencia import (
        verificar_limite_diario,
        verificar_duplicata,
    )

    uid = uuid_mod.UUID(usuario_id) if isinstance(usuario_id, str) else usuario_id

    # Carregar usuário + plano
    stmt_user = (
        select(Usuario)
        .options(selectinload(Usuario.plano))
        .where(Usuario.id == uid)
    )
    res_user = await sessao.execute(stmt_user)
    usuario = res_user.scalar_one_or_none()
    if usuario is None or usuario.plano is None:
        return 0

    # Carregar instância WhatsApp do usuário
    stmt_inst = select(InstanciaWhatsapp).where(InstanciaWhatsapp.usuario_id == uid)
    res_inst = await sessao.execute(stmt_inst)
    instancia = res_inst.scalar_one_or_none()
    if instancia is None or instancia.status != StatusInstancia.CONECTADO:
        logger.info(
            "Instância WhatsApp não disponível para usuário",
            extra={"usuario_id": usuario_id},
        )
        return 0

    # Verificar limite diário global do usuário
    pode_publicar, publicacoes_hoje = await verificar_limite_diario(
        sessao, uid, usuario.plano
    )
    if not pode_publicar:
        logger.info(
            "Limite diário atingido",
            extra={"usuario_id": usuario_id, "publicacoes_hoje": publicacoes_hoje},
        )
        return 0

    # Carregar classificações aprovadas desta oferta para personas do usuário
    stmt_cls = (
        select(ClassificacaoIA)
        .join(Persona, Persona.id == ClassificacaoIA.persona_id)
        .options(selectinload(ClassificacaoIA.persona))
        .where(
            ClassificacaoIA.oferta_id == oferta.id,
            Persona.usuario_id == uid,
            ClassificacaoIA.aprovado == True,  # noqa: E712
        )
    )
    res_cls = await sessao.execute(stmt_cls)
    classificacoes = list(res_cls.scalars().all())

    if not classificacoes:
        return 0

    # Usar container Evolution na rede Docker (nome previsível: evolution_{user_id})
    base_url_evolution = (
        f"http://evolution_{usuario_id}:8080"
        if instancia.porta_host
        else _cfg.evolution_api_base_url
    )
    cliente_evolution = ClienteEvolutionAPI(
        base_url=base_url_evolution,
        token=instancia.token_api,
        instancia=f"evolution_{usuario_id}",
    )
    gerador = GeradorMensagem()
    publicacoes_criadas = 0

    for classificacao in classificacoes:
        persona = classificacao.persona

        # Carregar grupos ativos da persona
        stmt_grupos = select(GrupoWhatsapp).where(
            GrupoWhatsapp.persona_id == persona.id,
            GrupoWhatsapp.ativo == True,  # noqa: E712
        )
        res_grupos = await sessao.execute(stmt_grupos)
        grupos = list(res_grupos.scalars().all())

        destaque = classificacao.destaque_principal or oferta.titulo[:80]
        link_afiliado = oferta.url_produto

        for grupo in grupos:
            # Verificar duplicata
            ja_publicado = await verificar_duplicata(sessao, oferta.id, grupo.id)
            if ja_publicado:
                continue

            # Gerar mensagem
            mensagem = await gerador.gerar(oferta, persona, destaque, link_afiliado)
            if mensagem is None:
                logger.warning(
                    "Geração de mensagem falhou",
                    extra={"oferta_id": str(oferta.id), "persona_id": str(persona.id)},
                )
                continue

            # Enviar via Evolution API
            try:
                await cliente_evolution.enviar_mensagem(grupo.id_grupo_whatsapp, mensagem)
                status_pub = StatusPublicacao.ENVIADO
                enviado_em = datetime.now(timezone.utc)
            except Exception as exc:
                logger.error(
                    "Falha ao enviar mensagem WhatsApp",
                    extra={"grupo_id": str(grupo.id), "erro": str(exc)},
                )
                status_pub = StatusPublicacao.FALHOU
                enviado_em = None

            # Registrar Publicacao
            publicacao = Publicacao(
                grupo_id=grupo.id,
                oferta_id=oferta.id,
                classificacao_id=classificacao.id,
                mensagem_gerada=mensagem,
                link_afiliado=link_afiliado,
                status=status_pub,
                enviado_em=enviado_em,
            )
            sessao.add(publicacao)
            publicacoes_criadas += 1

    await sessao.flush()
    return publicacoes_criadas


# ── Tasks ─────────────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.worker.tarefa_processar_oferta",
    max_retries=3,
    default_retry_delay=120,
)
def tarefa_processar_oferta(
    self,
    oferta_id: str,
    usuario_id: str,
) -> dict:
    """
    Processa uma oferta para um usuário específico:
    1. Carregar oferta e personas ativas do usuário
    2. Executar pré-filtro de categorias
    3. Para cada persona elegível: classificar via Gemini
    4. Persist ClassificacaoIA (aprovado=True → pronto para geração/publicação — Fase 4)
    """
    async def _run():
        import uuid as uuid_mod
        from sqlalchemy import select
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.oferta import Oferta

        async with FabricaSessaoAsync() as sessao:
            # Carregar oferta
            uid_oferta = uuid_mod.UUID(oferta_id)
            resultado = await sessao.execute(select(Oferta).where(Oferta.id == uid_oferta))
            oferta = resultado.scalar_one_or_none()

            if oferta is None:
                logger.warning("Oferta não encontrada", extra={"oferta_id": oferta_id})
                return {"status": "ignorado", "motivo": "oferta_nao_encontrada"}

            total_cls = await _classificar_oferta_para_usuario(oferta, usuario_id, sessao)

            # Fase 4: gerar mensagens e publicar nos grupos dos aprovados
            total_pub = await _publicar_classificacoes_aprovadas(oferta, usuario_id, sessao)

            await sessao.commit()

            return {
                "status": "ok",
                "oferta_id": oferta_id,
                "usuario_id": usuario_id,
                "classificacoes": total_cls,
                "publicacoes": total_pub,
            }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(
            "Erro em tarefa_processar_oferta",
            extra={"oferta_id": oferta_id, "usuario_id": usuario_id, "erro": str(exc)},
        )
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_scraping_marketplace",
    max_retries=2,
    default_retry_delay=300,
)
def tarefa_scraping_marketplace(
    self,
    marketplace: str,
) -> dict:
    """
    Executa ciclo de scraping para um marketplace.
    Salva ofertas na tabela 'ofertas' e enfileira tarefa_processar_oferta
    para cada oferta × cada usuário ativo.
    """
    async def _run():
        from app.nucleo.banco import FabricaSessaoAsync

        # 1. Scraping
        if marketplace == "ml":
            ofertas_raw = await _executar_scraping_ml()
        else:
            logger.warning("Marketplace não suportado nesta fase", extra={"marketplace": marketplace})
            return {"status": "ignorado", "marketplace": marketplace}

        logger.info("Scraping concluído", extra={"marketplace": marketplace, "total": len(ofertas_raw)})

        if not ofertas_raw:
            return {"status": "ok", "ofertas_coletadas": 0, "tarefas_enfileiradas": 0}

        # 2. Upsert de ofertas + coleta dos IDs
        ids_ofertas: list[str] = []
        async with FabricaSessaoAsync() as sessao:
            for dados in ofertas_raw:
                try:
                    oferta = await _upsert_oferta(dados, sessao)
                    ids_ofertas.append(str(oferta.id))
                except Exception as exc:
                    logger.warning(
                        "Falha ao persistir oferta",
                        extra={"id_externo": dados.get("id_produto_externo"), "erro": str(exc)},
                    )
            await sessao.commit()

        # 3. Carregar usuários ativos
        async with FabricaSessaoAsync() as sessao:
            usuarios = await _carregar_usuarios_ativos(sessao)

        usuario_ids = [str(u.id) for u in usuarios]
        logger.info(
            "Usuários ativos para processamento",
            extra={"total_usuarios": len(usuario_ids)},
        )

        # 4. Enfileirar tarefa_processar_oferta para cada (oferta, usuário)
        tarefas = 0
        for oferta_id in ids_ofertas:
            for usuario_id in usuario_ids:
                tarefa_processar_oferta.delay(oferta_id, usuario_id)
                tarefas += 1

        return {
            "status": "ok",
            "marketplace": marketplace,
            "ofertas_coletadas": len(ids_ofertas),
            "usuarios": len(usuario_ids),
            "tarefas_enfileiradas": tarefas,
        }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(
            "Erro em tarefa_scraping_marketplace",
            extra={"marketplace": marketplace, "erro": str(exc)},
        )
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_enviar_email_trial",
    max_retries=3,
    default_retry_delay=60,
)
def tarefa_enviar_email_trial(
    self,
    usuario_id: str,
    dias_restantes: int,
) -> bool:
    """
    Envia email de aviso de expiração do trial (D-3, D-1, D0).
    Disparado pelo webhook customer.subscription.trial_will_end do Stripe.
    """
    import aiosmtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from sqlalchemy import select
    from app.nucleo.banco import FabricaSessaoAsync
    from app.modelos.usuario import Usuario

    async def _run() -> bool:
        async with FabricaSessaoAsync() as sessao:
            import uuid as uuid_mod
            uid = uuid_mod.UUID(usuario_id)
            resultado = await sessao.execute(select(Usuario).where(Usuario.id == uid))
            usuario = resultado.scalar_one_or_none()

        if usuario is None:
            logger.warning("Usuário não encontrado para email trial", extra={"usuario_id": usuario_id})
            return False

        if dias_restantes == 0:
            assunto = "🔔 Seu trial expirou hoje — Achadinho IA"
            corpo_html = f"""
            <h2>Olá, {usuario.nome}!</h2>
            <p>Seu período de trial do <strong>Achadinho IA</strong> terminou hoje.</p>
            <p>Para continuar recebendo ofertas automáticas nos seus grupos,
            <a href="https://app.afiliadoia.com/planos">escolha um plano agora</a>.</p>
            """
        else:
            assunto = f"🔔 Seu trial expira em {dias_restantes} dia(s) — Achadinho IA"
            corpo_html = f"""
            <h2>Olá, {usuario.nome}!</h2>
            <p>Seu trial do <strong>Achadinho IA</strong> expira em
            <strong>{dias_restantes} dia(s)</strong>.</p>
            <p>Não perca sua automação!
            <a href="https://app.afiliadoia.com/planos">Assine agora</a> e continue
            recebendo ofertas nos seus grupos de WhatsApp.</p>
            """

        msg = MIMEMultipart("alternative")
        msg["Subject"] = assunto
        msg["From"] = _cfg.email_remetente
        msg["To"] = usuario.email
        msg.attach(MIMEText(corpo_html, "html", "utf-8"))

        await aiosmtplib.send(
            msg,
            hostname=_cfg.smtp_host,
            port=_cfg.smtp_port,
            username=_cfg.smtp_user or None,
            password=_cfg.smtp_password or None,
            start_tls=True,
        )
        logger.info(
            "Email trial enviado",
            extra={"usuario_id": usuario_id, "dias_restantes": dias_restantes},
        )
        return True

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(
            "Erro em tarefa_enviar_email_trial",
            extra={"usuario_id": usuario_id, "erro": str(exc)},
        )
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_atualizar_metricas",
    max_retries=2,
    default_retry_delay=300,
)
def tarefa_atualizar_metricas(
    self,
    usuario_id: str,
) -> dict:
    """
    Sincroniza métricas de cliques e conversões com a API do Mercado Livre.
    Fluxo:
      1. Carrega publicações ENVIADAS do usuário (join Grupo → Persona).
      2. Obtém access_token da ContaAfiliado ML do usuário.
      3. Para cada publicação, consulta ML Affiliation API.
      4. Faz upsert na tabela 'metricas'.
    """
    import httpx as _httpx

    async def _run() -> dict:
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import select
        from sqlalchemy.orm import joinedload

        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum
        from app.modelos.grupo_whatsapp import GrupoWhatsapp
        from app.modelos.metrica import Metrica
        from app.modelos.oferta import Oferta
        from app.modelos.persona import Persona
        from app.modelos.publicacao import Publicacao, StatusPublicacao
        from app.nucleo.seguranca import descriptografar_credenciais

        import uuid as _uuid
        uid = _uuid.UUID(usuario_id)

        async with FabricaSessaoAsync() as sessao:
            # 1. Buscar credencial ML do usuário
            res_conta = await sessao.execute(
                select(ContaAfiliado).where(
                    ContaAfiliado.usuario_id == uid,
                    ContaAfiliado.marketplace == MarketplaceEnum.MERCADO_LIVRE,
                    ContaAfiliado.ativa == True,
                )
            )
            conta = res_conta.scalar_one_or_none()
            if not conta:
                logger.warning("ContaAfiliado ML não encontrada para usuario_id=%s", usuario_id)
                return {"status": "sem_conta", "metricas_atualizadas": 0}

            creds_json = descriptografar_credenciais(str(conta.credenciais))
            import json as _json
            creds = _json.loads(creds_json)
            access_token = creds.get("access_token", "")

            # 2. Buscar publicações ENVIADAS do usuário (via Grupo → Persona)
            stmt = (
                select(Publicacao)
                .join(GrupoWhatsapp, GrupoWhatsapp.id == Publicacao.grupo_id)
                .join(Persona, Persona.id == GrupoWhatsapp.persona_id)
                .where(
                    Persona.usuario_id == uid,
                    Publicacao.status == StatusPublicacao.ENVIADO,
                )
                .options(joinedload(Publicacao.oferta))
            )
            resultado = await sessao.execute(stmt)
            publicacoes = resultado.scalars().unique().all()

            if not publicacoes:
                return {"status": "ok", "metricas_atualizadas": 0}

            # 3. Para cada publicação, buscar dados de cliques na ML Affiliation API
            hoje = datetime.now(timezone.utc).date()
            data_inicio = (datetime.now(timezone.utc) - timedelta(days=30)).date()

            atualizadas = 0
            async with _httpx.AsyncClient(timeout=15.0) as http:
                for pub in publicacoes:
                    try:
                        url_prod = pub.oferta.url_produto if pub.oferta else ""
                        resp = await http.get(
                            "https://api.mercadolibre.com/affiliation/v1/reports/clicks",
                            params={
                                "from": str(data_inicio),
                                "to": str(hoje),
                                "limit": 1,
                                "link": url_prod,
                            },
                            headers={"Authorization": f"Bearer {access_token}"},
                        )

                        cliques = 0
                        conversoes = 0
                        receita = 0.0

                        if resp.status_code == 200:
                            dados = resp.json()
                            cliques = dados.get("total_clicks", 0)
                            conversoes = dados.get("total_conversions", 0)
                            receita = float(dados.get("total_commission", 0.0))

                        # Upsert Metrica
                        res_m = await sessao.execute(
                            select(Metrica).where(Metrica.publicacao_id == pub.id)
                        )
                        metrica = res_m.scalar_one_or_none()
                        agora = datetime.now(timezone.utc)
                        if metrica:
                            metrica.cliques = cliques
                            metrica.conversoes = conversoes
                            metrica.receita_estimada = receita
                            metrica.ultima_atualizacao = agora
                        else:
                            metrica = Metrica(
                                publicacao_id=pub.id,
                                cliques=cliques,
                                conversoes=conversoes,
                                receita_estimada=receita,
                                ultima_atualizacao=agora,
                            )
                            sessao.add(metrica)

                        atualizadas += 1
                    except Exception as exc_pub:
                        logger.warning(
                            "Falha ao atualizar metrica publicacao_id=%s: %s",
                            pub.id,
                            exc_pub,
                        )

            await sessao.commit()
            logger.info(
                "tarefa_atualizar_metricas: %d métricas atualizadas para usuario_id=%s",
                atualizadas,
                usuario_id,
            )
            return {"status": "ok", "metricas_atualizadas": atualizadas}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        raise self.retry(exc=exc)


# ── Tasks Shopee ──────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.worker.tarefa_buscar_ofertas_shopee",
    max_retries=2,
    default_retry_delay=300,
)
def tarefa_buscar_ofertas_shopee(self) -> dict:
    """
    Busca ofertas no programa de afiliados da Shopee via GraphQL.
    1. Chama buscar_todas_ofertas() e normaliza cada node.
    2. Faz upsert em produtos_shopee (chave: shopee_product_id).
    3. Enfileira tarefa_analisar_produto_shopee para novos produtos.
    """
    async def _run() -> dict:
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import ProdutoShopee
        from app.modulos.scraper.shopee import buscar_todas_ofertas, normalizar_produto, resolver_cat_nomes_para_ids
        from app.modulos.classificador.shopee_tags import classificar_produto_db
        from app.nucleo.config import obter_configuracoes
        from sqlalchemy import select, text as sql_text

        cfg = obter_configuracoes()

        # ── Resolve categorias L1 das personas ativas ────────────────────────
        cat_ids_api: list[int] | None = None
        async with FabricaSessaoAsync() as sessao_cat:
            res_cats = await sessao_cat.execute(sql_text("""
                WITH persona_cat_ids AS (
                    SELECT elem::bigint AS cat_id
                    FROM personas p
                    CROSS JOIN LATERAL jsonb_array_elements_text(p.fetch_profile->'category_ids') AS elem
                    WHERE p.ativa = true
                      AND p.fetch_profile IS NOT NULL
                      AND p.fetch_profile ? 'category_ids'
                )
                SELECT DISTINCT c.categoria
                FROM sub_categorias_shopee s
                JOIN categorias_shopee c ON c.id = s.idcategoria
                WHERE s.id IN (SELECT cat_id FROM persona_cat_ids)
                UNION
                SELECT DISTINCT c.categoria
                FROM nivel3_categorias_shopee n
                JOIN sub_categorias_shopee s ON s.id = n.idsubcategoria
                JOIN categorias_shopee c ON c.id = s.idcategoria
                WHERE n.id IN (SELECT cat_id FROM persona_cat_ids)
            """))
            nomes_cat = [row[0] for row in res_cats.all()]

        if nomes_cat:
            cat_ids_api = resolver_cat_nomes_para_ids(nomes_cat) or None
            logger.info(
                "tarefa_buscar_ofertas_shopee: %d categoria(s) de personas: %s",
                len(nomes_cat), sorted(nomes_cat),
            )
        else:
            logger.info("tarefa_buscar_ofertas_shopee: nenhuma persona com categorias — buscando todas as categorias")

        produtos_raw = await buscar_todas_ofertas(
            max_produtos=cfg.shopee_max_produtos_por_busca,
            min_comissao=5.0,
            cat_ids_api=cat_ids_api,
        )

        if not produtos_raw:
            logger.info("tarefa_buscar_ofertas_shopee: nenhum produto retornado pela API")
            return {"status": "ok", "novos": 0, "atualizados": 0}

        novos = 0
        atualizados = 0

        async with FabricaSessaoAsync() as sessao:
            for node in produtos_raw:
                try:
                    dados = normalizar_produto(node)

                    cat_ids = node.get("productCatIds") or []
                    dados["tags"] = await classificar_produto_db(cat_ids, sessao)

                    # Resolve categoria ID → nome legível
                    if cat_ids:
                        from app.modelos.categoria_shopee import CategoriaShopee
                        _res_cat = await sessao.execute(
                            select(CategoriaShopee.categoria).where(CategoriaShopee.id == int(cat_ids[0]))
                        )
                        _nome_cat = _res_cat.scalar_one_or_none()
                        if _nome_cat:
                            dados["categoria"] = _nome_cat

                    res = await sessao.execute(
                        select(ProdutoShopee).where(
                            ProdutoShopee.shopee_product_id == dados["shopee_product_id"]
                        )
                    )
                    produto = res.scalar_one_or_none()

                    if produto:
                        for campo, valor in dados.items():
                            setattr(produto, campo, valor)
                        atualizados += 1
                        produto_id = str(produto.id)
                        e_novo = False
                    else:
                        produto = ProdutoShopee(**dados)
                        sessao.add(produto)
                        await sessao.flush()
                        novos += 1
                        produto_id = str(produto.id)
                        e_novo = True

                    await sessao.flush()

                    if e_novo:
                        tarefa_analisar_produto_shopee.delay(produto_id)

                except Exception as exc_p:
                    logger.warning(
                        "Falha ao persistir produto Shopee: %s",
                        str(exc_p),
                        extra={"shopee_id": node.get("itemId"), "erro": str(exc_p)},
                        exc_info=True,
                    )

            await sessao.commit()

        logger.info(
            "tarefa_buscar_ofertas_shopee: %d novos, %d atualizados",
            novos,
            atualizados,
        )
        return {"status": "ok", "novos": novos, "atualizados": atualizados}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error("Erro em tarefa_buscar_ofertas_shopee", extra={"erro": str(exc)})
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_analisar_produto_shopee",
    max_retries=3,
    default_retry_delay=60,
)
def tarefa_analisar_produto_shopee(self, produto_id: str) -> dict:
    """
    Analisa um ProdutoShopee com Gemini contra cada persona de cada usuário ativo.
    Cria registros AnaliseProdutoPersona e enfileira envio se aprovado.
    """
    async def _run() -> dict:
        import uuid as uuid_mod
        from datetime import datetime, timezone
        from sqlalchemy import select, func
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import ProdutoShopee, AnaliseProdutoPersona, StatusProduto, GrupoCampanha, SendQueue, StatusFilaEnvio, OrigemMatch
        from app.modelos.persona import Persona
        from app.modelos.usuario import Usuario, StatusUsuario
        from app.modulos.classificador.gemini import ClassificadorGemini
        from app.modulos.classificador.pre_filtro import pre_filtrar_produto_persona

        uid_produto = uuid_mod.UUID(produto_id)

        async with FabricaSessaoAsync() as sessao:
            res = await sessao.execute(
                select(ProdutoShopee).where(ProdutoShopee.id == uid_produto)
            )
            produto = res.scalar_one_or_none()
            if produto is None:
                logger.warning("ProdutoShopee não encontrado: %s", produto_id)
                return {"status": "ignorado", "motivo": "produto_nao_encontrado"}

            res_usuarios = await sessao.execute(
                select(Usuario).where(
                    Usuario.status == StatusUsuario.ATIVO
                )
            )
            usuarios = res_usuarios.scalars().all()

            classificador = ClassificadorGemini()
            analises_criadas = 0
            agora = datetime.now(timezone.utc)

            for usuario in usuarios:
                res_personas = await sessao.execute(
                    select(Persona).where(
                        Persona.usuario_id == usuario.id,
                        Persona.ativa == True,  # noqa: E712
                    )
                )
                personas = res_personas.scalars().all()

                for persona in personas:
                    res_analise = await sessao.execute(
                        select(AnaliseProdutoPersona).where(
                            AnaliseProdutoPersona.produto_id == uid_produto,
                            AnaliseProdutoPersona.persona_id == persona.id,
                        )
                    )
                    if res_analise.scalar_one_or_none():
                        continue

                    # Pré-filtro de regras (sem IA): comissão, categoria e keywords
                    pre = pre_filtrar_produto_persona(produto, persona, estrategia="flexivel")
                    if not pre.enviar_para_ia:
                        sessao.add(
                            AnaliseProdutoPersona(
                                produto_id=uid_produto,
                                persona_id=persona.id,
                                pontuacao_relevancia=0.0,
                                relevante=False,
                                justificativa=(
                                    f"Pré-filtro: {pre.motivo} | "
                                    f"comissão={pre.comissao_produto:.2f}% "
                                    f"(mín. {pre.min_comissao_efetiva:.2f}%)"
                                ),
                                gerado_em=agora,
                            )
                        )
                        analises_criadas += 1
                        continue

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

                    try:
                        resultado_ia = await classificador.classificar(_ProdutoProxy(), persona)
                    except Exception as exc_gemini:
                        logger.warning(
                            "Gemini falhou para produto=%s persona=%s: %s",
                            produto_id,
                            persona.id,
                            exc_gemini,
                        )
                        continue

                    if resultado_ia is None:
                        continue

                    is_relevant = bool(resultado_ia.get("aprovado", False))
                    relevance_score = float(resultado_ia.get("pontuacao", 0.0))
                    aprovado = is_relevant and relevance_score >= 6.0
                    analise = AnaliseProdutoPersona(
                        produto_id=uid_produto,
                        persona_id=persona.id,
                        pontuacao_relevancia=relevance_score,
                        relevante=aprovado,
                        justificativa=resultado_ia.get("motivo"),
                        texto_gerado=resultado_ia.get("offer_text") or resultado_ia.get("destaque_principal"),
                        gerado_em=agora,
                        origin=OrigemMatch.AUTO,
                    )
                    sessao.add(analise)
                    analises_criadas += 1

                    # Se aprovado, enfileirar para envio em vez de disparar imediatamente
                    if aprovado:
                        await sessao.flush()
                        
                        # Buscar campanhas ativas desta persona
                        res_campanhas = await sessao.execute(
                            select(GrupoCampanha).where(
                                GrupoCampanha.usuario_id == usuario.id,
                                GrupoCampanha.persona_id == persona.id,
                                GrupoCampanha.ativo == True,  # noqa: E712
                            )
                        )
                        campanhas = res_campanhas.scalars().all()
                        
                        for campanha in campanhas:
                            # Verificar se já existe item na fila para evitar duplicatas
                            res_fila = await sessao.execute(
                                select(SendQueue).where(
                                    SendQueue.campaign_id == campanha.id,
                                    SendQueue.product_id == uid_produto,
                                    SendQueue.status.in_([
                                        StatusFilaEnvio.PENDING,
                                        StatusFilaEnvio.GENERATING,
                                        StatusFilaEnvio.READY,
                                        StatusFilaEnvio.SENDING,
                                    ]),
                                )
                            )
                            if res_fila.scalar_one_or_none() is None:
                                item_fila = SendQueue(
                                    campaign_id=campanha.id,
                                    user_id=usuario.id,
                                    product_id=uid_produto,
                                    persona_id=persona.id,
                                    origin=OrigemMatch.AUTO,
                                    status=StatusFilaEnvio.PENDING,
                                    scheduled_after=agora,
                                )
                                sessao.add(item_fila)
                                logger.info(
                                    f"Produto {uid_produto} enfileirado para campanha {campanha.id} (persona {persona.nome})"
                                )

            # Atualizar status do produto com base nas análises criadas
            analises_aprovadas = await sessao.execute(
                select(func.count()).where(
                    AnaliseProdutoPersona.produto_id == uid_produto,
                    AnaliseProdutoPersona.relevante == True,  # noqa: E712
                )
            )
            total_aprovadas = analises_aprovadas.scalar() or 0
            if total_aprovadas > 0:
                produto.status = StatusProduto.APROVADO
            else:
                produto.status = StatusProduto.REJEITADO

            await sessao.commit()

        return {"status": "ok", "produto_id": produto_id, "analises": analises_criadas}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(
            "Erro em tarefa_analisar_produto_shopee",
            extra={"produto_id": produto_id, "erro": str(exc)},
        )
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_enviar_oferta_shopee_grupos",
    max_retries=3,
    default_retry_delay=120,
)
def tarefa_enviar_oferta_shopee_grupos(self, analise_id: str, usuario_id: str) -> dict:
    """
    Envia uma oferta Shopee aprovada para os grupos de campanha do usuário.
    Respeita janelas de horário, limites diários e delay entre envios.
    """
    async def _run() -> dict:
        import uuid as uuid_mod
        from datetime import datetime, timezone
        from sqlalchemy import select, func
        from sqlalchemy.orm import selectinload
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import (
            AnaliseProdutoPersona,
            GrupoCampanha,
            GrupoWhatsAppCampanha,
            HistoricoEnvio,
            StatusProduto,
            StatusGrupo,
        )
        from app.modelos.persona import Persona
        from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
        from app.modulos.classificador.gemini import ClassificadorGemini
        from app.modulos.publicador.evolution import ClienteEvolutionAPI
        from app.nucleo.config import obter_configuracoes

        cfg = obter_configuracoes()
        uid_analise = uuid_mod.UUID(analise_id)
        uid_usuario = uuid_mod.UUID(usuario_id)
        agora = datetime.now(timezone.utc)

        async with FabricaSessaoAsync() as sessao:
            res = await sessao.execute(
                select(AnaliseProdutoPersona)
                .options(selectinload(AnaliseProdutoPersona.produto))
                .where(AnaliseProdutoPersona.id == uid_analise)
            )
            analise = res.scalar_one_or_none()
            if analise is None or not analise.relevante:
                return {"status": "ignorado", "motivo": "analise_invalida"}

            produto = analise.produto

            res_inst = await sessao.execute(
                select(InstanciaWhatsapp).where(InstanciaWhatsapp.usuario_id == uid_usuario)
            )
            instancia = res_inst.scalar_one_or_none()
            if instancia is None or instancia.status != StatusInstancia.CONECTADO:
                return {"status": "ignorado", "motivo": "instancia_nao_disponivel"}

            res_campanhas = await sessao.execute(
                select(GrupoCampanha).where(
                    GrupoCampanha.usuario_id == uid_usuario,
                    GrupoCampanha.ativo == True,  # noqa: E712
                )
            )
            campanhas = [
                c for c in res_campanhas.scalars().all() if c.persona_id == analise.persona_id
            ]

            if not campanhas:
                return {"status": "ignorado", "motivo": "sem_campanhas_ativas"}

            base_url = (
                f"http://evolution_{usuario_id}:8080"
                if instancia.porta_host
                else cfg.evolution_api_base_url
            )
            cliente = ClienteEvolutionAPI(
                base_url=base_url,
                token=instancia.token_api,
                instancia=f"evolution_{usuario_id}",
            )

            res_persona = await sessao.execute(
                select(Persona).where(Persona.id == analise.persona_id)
            )
            persona = res_persona.scalar_one_or_none()

            # Se a análise não tiver texto, gera oferta personalizada via Gemini.
            if (not analise.texto_gerado or not analise.texto_gerado.strip()) and persona:
                class _ProdutoProxy:
                    id = produto.id
                    titulo = produto.nome
                    nome = produto.nome
                    categoria = produto.categoria
                    preco_original = float(produto.preco_original) if produto.preco_original else 0.0
                    preco_atual = float(produto.preco_com_desconto or 0)
                    percentual_desconto = float(produto.percentual_desconto or 0)
                    percentual_comissao = float(produto.percentual_comissao or 0)
                    nota_media = float(produto.avaliacao) if produto.avaliacao else 0.0
                    avaliacao = float(produto.avaliacao) if produto.avaliacao else 0.0
                    quantidade_vendas = int(produto.quantidade_vendida or 0)
                    descricao = ""
                    categorias = produto.tags or []
                    marketplace = "shopee"

                try:
                    classificador = ClassificadorGemini()
                    resultado_ia = await classificador.classificar(_ProdutoProxy(), persona)
                    if resultado_ia:
                        texto = (resultado_ia.get("offer_text") or resultado_ia.get("destaque_principal") or "").strip()
                        if texto:
                            analise.texto_gerado = texto
                    if not analise.texto_gerado:
                        texto_simplificado = await classificador.gerar_texto_oferta(_ProdutoProxy(), persona)
                        if texto_simplificado:
                            analise.texto_gerado = texto_simplificado.strip()
                except Exception as exc_gemini:
                    logger.warning(
                        "Falha ao gerar texto Gemini no envio analise_id=%s: %s",
                        analise_id,
                        exc_gemini,
                    )

            hora_atual = agora.time().replace(tzinfo=None)
            enviados = 0

            for campanha in campanhas:
                if campanha.horario_inicio_envio and campanha.horario_fim_envio:
                    inicio = campanha.horario_inicio_envio
                    fim = campanha.horario_fim_envio
                    if inicio <= fim:
                        dentro_janela = inicio <= hora_atual <= fim
                    else:
                        dentro_janela = hora_atual >= inicio or hora_atual <= fim
                    if not dentro_janela:
                        continue

                res_gwa = await sessao.execute(
                    select(GrupoWhatsAppCampanha).where(
                        GrupoWhatsAppCampanha.campanha_id == campanha.id,
                        GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO,
                        GrupoWhatsAppCampanha.id_grupo_whatsapp.isnot(None),
                    )
                )
                grupos_wa = res_gwa.scalars().all()

                # Prioriza texto gerado por IA; fallback para mensagem padrão.
                if analise.texto_gerado and analise.texto_gerado.strip():
                    mensagem = analise.texto_gerado.strip()
                elif produto.preco_original and float(produto.preco_original) > float(produto.preco_com_desconto):
                    mensagem = (
                        f"🔥 *{produto.nome}*\n"
                        f"💸 De R$ {float(produto.preco_original):.2f} por apenas "
                        f"*R$ {float(produto.preco_com_desconto):.2f}*"
                    )
                else:
                    mensagem = f"🔥 *{produto.nome}*\n💸 *R$ {float(produto.preco_com_desconto):.2f}*"

                if "OFF" not in mensagem and produto.percentual_desconto and float(produto.percentual_desconto) > 0:
                    mensagem += f" ({float(produto.percentual_desconto):.0f}% OFF)"
                mensagem += f"\n\n🛍️ Compre aqui: {produto.link_afiliado}"

                inicio_dia = agora.replace(hour=0, minute=0, second=0, microsecond=0)

                for grupo_wa in grupos_wa:
                    # Verificar limite diário deste grupo
                    if campanha.max_envios_por_dia:
                        res_count = await sessao.execute(
                            select(func.count(HistoricoEnvio.id)).where(
                                HistoricoEnvio.grupo_id == grupo_wa.id,
                                HistoricoEnvio.enviado_em >= inicio_dia,
                            )
                        )
                        if res_count.scalar_one() >= campanha.max_envios_por_dia:
                            continue

                    # Verificar se já enviado este produto para este grupo
                    res_dup = await sessao.execute(
                        select(HistoricoEnvio).where(
                            HistoricoEnvio.grupo_id == grupo_wa.id,
                            HistoricoEnvio.produto_id == produto.id,
                        )
                    )
                    historico_existente = res_dup.scalar_one_or_none()
                    if historico_existente:
                        logger.info(
                            f"Produto {produto.id} JÁ ENVIADO para grupo {grupo_wa.id_grupo_whatsapp} "
                            f"em {historico_existente.enviado_em}. Pulando.",
                            extra={
                                "produto_id": str(produto.id),
                                "grupo_id": str(grupo_wa.id),
                                "enviado_em": str(historico_existente.enviado_em)
                            }
                        )
                        continue

                    try:
                        logger.info(
                            f"Tentando enviar produto {produto.id} para grupo {grupo_wa.id_grupo_whatsapp}",
                            extra={"produto_id": str(produto.id), "grupo_whatsapp": grupo_wa.id_grupo_whatsapp}
                        )
                        if produto.url_imagem:
                            await cliente.enviar_imagem_com_legenda(
                                grupo_wa.id_grupo_whatsapp,
                                produto.url_imagem,
                                mensagem,
                            )
                        else:
                            await cliente.enviar_mensagem(grupo_wa.id_grupo_whatsapp, mensagem)
                        
                        historico = HistoricoEnvio(
                            produto_id=produto.id,
                            grupo_id=grupo_wa.id,
                            enviado_em=agora,
                        )
                        sessao.add(historico)
                        enviados += 1
                        logger.info(
                            f"✓ Produto {produto.id} ENVIADO para grupo {grupo_wa.id_grupo_whatsapp} com sucesso!",
                            extra={"produto_id": str(produto.id), "grupo_whatsapp": grupo_wa.id_grupo_whatsapp}
                        )
                    except Exception as exc_send:
                        logger.warning(
                            "Falha ao enviar para grupo=%s: %s",
                            grupo_wa.id_grupo_whatsapp,
                            exc_send,
                        )

            if enviados > 0:
                produto.status = StatusProduto.ENVIADO

            await sessao.commit()

        return {"status": "ok", "analise_id": analise_id, "grupos_enviados": enviados}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(
            "Erro em tarefa_enviar_oferta_shopee_grupos",
            extra={"analise_id": analise_id, "usuario_id": usuario_id, "erro": str(exc)},
        )
        raise self.retry(exc=exc)


# ── Worker de Processamento de Fila de Envio ──────────────────────────────────


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_processar_fila_envio",
    max_retries=0,  # Não retry - job periódico vai processar novamente
)
def tarefa_processar_fila_envio(self) -> dict:
    """
    Processa fila de envio (send_queue) com cadenciamento anti-spam.
    
    Para cada campanha ativa:
    1. Verifica se está dentro da janela de horário
    2. Calcula tempo desde último envio
    3. Se cadenciamento OK, pega próximo item da fila
    4. GeraLink de afiliado (se necessário)
    5. Gera mensagem Gemini (se necessário)
    6. Envia para todos grupos da campanha
    7. Marca como SENT ou FAILED
    
    Executado a cada 60 segundos pelo APScheduler.
    """
    async def _run() -> dict:
        import uuid as uuid_mod
        from datetime import datetime, time, timezone
        from sqlalchemy import select, func, and_
        from sqlalchemy.orm import selectinload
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
        hora_atual = agora.time().replace(tzinfo=None)
        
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
                intervalo_minimo_segundos = 15 * 60  # TODO: pegar de campanha.send_interval_minutes quando campo existir
                
                if ultimo_envio and ultimo_envio.sent_at:
                    segundos_desde_ultimo = (agora - ultimo_envio.sent_at).total_seconds()
                    if segundos_desde_ultimo < intervalo_minimo_segundos:
                        logger.debug(
                            f"Campanha {campanha.id} em cooldown (aguardar {intervalo_minimo_segundos - segundos_desde_ultimo:.0f}s)",
                            extra={"campanha_id": str(campanha.id), "segundos_restantes": intervalo_minimo_segundos - segundos_desde_ultimo}
                        )
                        continue

                # Buscar próximo item PENDING desta campanha
                res_item = await sessao.execute(
                    select(SendQueue)
                    .options(selectinload(SendQueue.campaign_id))
                    .where(
                        SendQueue.campaign_id == campanha.id,
                        SendQueue.status == StatusFilaEnvio.PENDING,
                        SendQueue.scheduled_after <= agora,
                    )
                    .order_by(SendQueue.scheduled_after.asc())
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
                        f"http://evolution_{item.user_id}:8080"
                        if instancia.porta_host
                        else cfg.evolution_api_base_url
                    )
                    cliente = ClienteEvolutionAPI(
                        base_url=base_url,
                        token=instancia.token_api,
                        instancia=f"evolution_{item.user_id}",
                    )

                    # 4b. Verificar status REAL da conexão na Evolution API
                    try:
                        status_evo = await cliente.obter_status_conexao()
                    except Exception as exc_status:
                        logger.warning(
                            f"Não foi possível verificar status Evolution API: {exc_status}",
                            extra={"item_id": item.id}
                        )
                        status_evo = "close"

                    if status_evo != "open":
                        logger.warning(
                            f"Instância Evolution desconectada (status={status_evo}) — "
                            f"atualizando DB e pulando item {item.id}",
                            extra={"item_id": item.id, "usuario_id": str(item.user_id)}
                        )
                        instancia.status = StatusInstancia.DESCONECTADO
                        item.status = StatusFilaEnvio.FAILED
                        item.error_message = f"Instância WhatsApp desconectada (Evolution status={status_evo})"
                        await sessao.commit()
                        items_failed += 1
                        continue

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
                    grupos_pulados_duplicata = 0
                    grupos_pulados_limite_diario = 0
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
                                grupos_pulados_limite_diario += 1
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
                            grupos_pulados_duplicata += 1
                            continue

                        # Enviar mensagem
                        try:
                            if produto.url_imagem:
                                try:
                                    await cliente.enviar_imagem_com_legenda(
                                        grupo.id_grupo_whatsapp,
                                        produto.url_imagem,
                                        item.generated_message,
                                    )
                                except Exception as exc_media:
                                    # Fallback: Evolution API falhou ao enviar mídia (ex: 500)
                                    # Tenta enviar somente o texto
                                    logger.warning(
                                        f"sendMedia falhou para grupo {grupo.id_grupo_whatsapp}, "
                                        f"tentando sendText como fallback: {exc_media}",
                                        extra={"item_id": item.id}
                                    )
                                    await cliente.enviar_mensagem(grupo.id_grupo_whatsapp, item.generated_message)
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

                    # 7. Marcar como enviado ou tratar o motivo da falha
                    total_grupos = len(grupos)
                    if enviou_algum:
                        item.status = StatusFilaEnvio.SENT
                        item.sent_at = agora
                        items_enviados += 1
                        logger.info(
                            f"Item {item.id} processado e enviado com sucesso",
                            extra={"item_id": item.id}
                        )
                    elif grupos_pulados_duplicata == total_grupos:
                        # Produto já foi enviado para todos os grupos → considera entregue
                        item.status = StatusFilaEnvio.SENT
                        item.sent_at = agora
                        item.error_message = "Produto já havia sido enviado a todos os grupos (deduplicado)"
                        items_enviados += 1
                        logger.info(
                            f"Item {item.id} marcado como SENT: produto já entregue a todos os grupos",
                            extra={"item_id": item.id, "grupos": total_grupos}
                        )
                    elif grupos_pulados_limite_diario > 0 and grupos_pulados_duplicata + grupos_pulados_limite_diario == total_grupos:
                        # Todos os grupos bloqueados pelo limite diário → reagendar para amanhã
                        amanha = (agora + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0)
                        item.status = StatusFilaEnvio.PENDING
                        item.scheduled_after = amanha
                        item.error_message = None
                        logger.info(
                            f"Item {item.id} reagendado para amanhã: todos os grupos atingiram limite diário",
                            extra={"item_id": item.id, "agendado_para": str(amanha)}
                        )
                    else:
                        item.status = StatusFilaEnvio.FAILED
                        item.error_message = (
                            f"Nenhum grupo recebeu a mensagem — "
                            f"duplicatas: {grupos_pulados_duplicata}, "
                            f"limite diário: {grupos_pulados_limite_diario}, "
                            f"total grupos: {total_grupos}"
                        )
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
        # Não fazer retry - job periódico processará novamente em 60s
        return {"status": "error", "erro": str(exc)}


# ── Tarefa: Monitorar Grupos WhatsApp ─────────────────────────────────────────


@celery_app.task(bind=True, name="app.worker.tarefa_monitorar_grupos")
def tarefa_monitorar_grupos(self) -> dict:
    """
    Job periódico: verifica número de membros em grupos WhatsApp e cria novos quando necessário.
    
    - Busca todos os grupos WHERE is_current=true
    - Para cada grupo, consulta Evolution API para contar membros
    - Salva checkpoint em group_member_checks
    - Se ≥90% da capacidade, marca is_current=false e cria novo grupo
    
    Execução: A cada 5 minutos (via APScheduler)
    """
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker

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

    async def _run() -> dict:
        # ── Sessão Async ──
        engine = create_async_engine(_cfg.database_url, pool_pre_ping=True)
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


# ── Tarefa: Capturar mensagens dos grupos monitorados ─────────────────────────


@celery_app.task(
    bind=True,
    name="app.worker.tarefa_capturar_mensagens_grupos",
    max_retries=0,  # Job periódico — sem retry
)
def tarefa_capturar_mensagens_grupos(self) -> dict:
    """
    Percorre todos os grupos em grupos_monitorados (ativo=True), busca mensagens
    novas no Evolution DB, classifica o link por marketplace e salva em
    mensagens_capturadas. Atualiza o checkpoint ultimo_msg_timestamp por grupo.

    Execução: a cada 2 minutos (via APScheduler).
    """
    async def _run() -> dict:
        import re as _re
        from collections import defaultdict
        from urllib.parse import urlparse as _urlparse
        from sqlalchemy import select
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.grupo_monitorado import GrupoMonitoradoAuto as GrupoMonitorado
        from app.modelos.mensagem_capturada import MensagemCapturada, MarketplaceCaptura, VisibilidadeCaptura
        from app.modulos.monitoramento.classificador import classificar_link

        _URL_RE = _re.compile(r"https?://\S+")

        def _evo_db_url() -> str:
            raw = _cfg.database_url_sync
            parsed = _urlparse(raw)
            user = parsed.username or "afiliadoia"
            pwd = parsed.password or ""
            host = parsed.hostname or "banco"
            port = parsed.port or 5432
            return f"postgresql://{user}:{pwd}@{host}:{port}/evolution_api"

        def _extrair_conteudo(msg_type: str, message: dict) -> tuple[str, str | None]:
            texto = ""
            thumb = None
            if msg_type == "imageMessage":
                img = message.get("imageMessage", {})
                texto = img.get("caption", "")
                thumb = img.get("jpegThumbnail")
            elif msg_type == "ephemeralMessage":
                inner = message.get("ephemeralMessage", {}).get("message", {})
                img = inner.get("imageMessage", {})
                texto = (
                    img.get("caption", "")
                    or inner.get("conversation", "")
                    or inner.get("extendedTextMessage", {}).get("text", "")
                )
                thumb = img.get("jpegThumbnail")
            elif msg_type == "extendedTextMessage":
                texto = message.get("extendedTextMessage", {}).get("text", "")
            elif msg_type == "conversation":
                texto = message.get("conversation", "")
            return texto, thumb

        def _buscar_novas_sync(
            evo_url: str,
            instancia_nome: str,
            grupos: list,
        ) -> list[dict]:
            """Busca mensagens novas de todos os grupos do usuário em uma conexão."""
            import psycopg

            if not grupos:
                return []

            placeholders = ",".join(["%s"] * len(grupos))
            jids = [g.grupo_jid for g in grupos]
            nomes_map = {g.grupo_jid: g.grupo_nome for g in grupos}
            checkpoints = {g.grupo_jid: (g.ultimo_msg_timestamp or 0) for g in grupos}

            resultados: list[dict] = []
            with psycopg.connect(evo_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""
                        SELECT
                            m."id",
                            m."key"->>'remoteJid'  AS remote_jid,
                            m."messageType",
                            m."message",
                            m."messageTimestamp"
                        FROM "Message" m
                        JOIN "Instance" i ON m."instanceId" = i.id
                        WHERE i."name" = %s
                          AND m."key"->>'remoteJid' IN ({placeholders})
                          AND m."messageType" IN (
                              'imageMessage', 'ephemeralMessage',
                              'extendedTextMessage', 'conversation'
                          )
                        ORDER BY m."messageTimestamp" ASC
                        LIMIT 2000
                        """,
                        [instancia_nome, *jids],
                    )
                    for msg_id, remote_jid, msg_type, message, ts in cur.fetchall():
                        if not remote_jid or remote_jid not in nomes_map:
                            continue
                        cp = checkpoints.get(remote_jid, 0)
                        if ts is None or ts <= cp:
                            continue  # Já processado

                        texto, thumb = _extrair_conteudo(msg_type, message)
                        urls = _URL_RE.findall(texto)
                        if not urls:
                            continue

                        resultados.append({
                            "msg_id": msg_id,
                            "grupo_jid": remote_jid,
                            "grupo_nome": nomes_map[remote_jid],
                            "texto": texto,
                            "thumbnail": thumb,
                            "link": urls[0],
                            "timestamp": ts,
                        })

            return resultados

        # ── Carrega grupos monitorados agrupados por usuário ──────────────
        async with FabricaSessaoAsync() as sessao:
            res = await sessao.execute(
                select(GrupoMonitorado).where(GrupoMonitorado.ativo == True)  # noqa: E712
            )
            todos = list(res.scalars().all())

        if not todos:
            logger.debug("tarefa_capturar_mensagens_grupos: nenhum grupo monitorado ativo")
            return {"status": "ok", "capturadas": 0}

        por_usuario: dict = defaultdict(list)
        for gm in todos:
            por_usuario[gm.usuario_id].append(gm)

        evo_url = _evo_db_url()
        total_capturadas = 0

        for usuario_id, grupos_usuario in por_usuario.items():
            instancia_nome = f"evolution_{usuario_id}"

            # Busca síncrona no Evolution DB
            try:
                novas = await asyncio.to_thread(
                    _buscar_novas_sync, evo_url, instancia_nome, grupos_usuario
                )
            except Exception as exc_evo:
                logger.error(
                    "Erro ao buscar mensagens no Evolution DB",
                    extra={"usuario_id": str(usuario_id), "erro": str(exc_evo)},
                )
                continue

            if not novas:
                continue

            # Mapeia novo checkpoint por grupo (máximo timestamp visto)
            novos_checkpoints: dict = {}
            for m in novas:
                jid = m["grupo_jid"]
                ts = m["timestamp"]
                if ts and ts > novos_checkpoints.get(jid, 0):
                    novos_checkpoints[jid] = ts

            # Classifica e persiste
            async with FabricaSessaoAsync() as sessao:
                for m in novas:
                    marketplace_str, produto_id = classificar_link(m["link"])

                    # Verificar duplicata
                    res_dup = await sessao.execute(
                        select(MensagemCapturada).where(
                            MensagemCapturada.usuario_id == usuario_id,
                            MensagemCapturada.msg_id == m["msg_id"],
                        )
                    )
                    if res_dup.scalar_one_or_none():
                        continue

                    # Visibilidade herdada do grupo de origem
                    vis_gm = None
                    for gm_item in grupos_usuario:
                        if gm_item.grupo_jid == m["grupo_jid"]:
                            vis_gm = getattr(gm_item, "visibilidade", None)
                            break
                    if vis_gm is None:
                        vis_enum = VisibilidadeCaptura.RUBY
                    else:
                        try:
                            vis_enum = VisibilidadeCaptura(vis_gm.value if hasattr(vis_gm, "value") else vis_gm)
                        except ValueError:
                            vis_enum = VisibilidadeCaptura.RUBY

                    mc = MensagemCapturada(
                        usuario_id=usuario_id,
                        grupo_jid=m["grupo_jid"],
                        grupo_nome=m["grupo_nome"],
                        marketplace=MarketplaceCaptura(marketplace_str),
                        msg_id=m["msg_id"],
                        produto_id=produto_id,
                        link=m["link"],
                        texto=m["texto"],
                        thumbnail=m["thumbnail"],
                        timestamp_msg=m["timestamp"] or 0,
                        visibilidade=vis_enum,
                    )
                    sessao.add(mc)
                    total_capturadas += 1

                # Atualiza checkpoints nos GrupoMonitorado
                for gm in grupos_usuario:
                    novo_ts = novos_checkpoints.get(gm.grupo_jid)
                    if novo_ts:
                        gm.ultimo_msg_timestamp = novo_ts
                        sessao.add(gm)

                await sessao.commit()

            logger.info(
                "Capturas salvas para usuario",
                extra={"usuario_id": str(usuario_id), "novas": len(novas)},
            )

        logger.info(
            "tarefa_capturar_mensagens_grupos concluída",
            extra={"total_capturadas": total_capturadas, "usuarios": len(por_usuario)},
        )
        return {"status": "ok", "capturadas": total_capturadas}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error("Erro em tarefa_capturar_mensagens_grupos", extra={"erro": str(exc)})
        return {"status": "error", "erro": str(exc)}

