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
from datetime import datetime, timezone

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
    """Carrega todos os usuários em status ATIVO ou TRIAL."""
    from sqlalchemy import select
    from app.modelos.usuario import Usuario, StatusUsuario
    stmt = select(Usuario).where(
        Usuario.status.in_([StatusUsuario.ATIVO, StatusUsuario.TRIAL]),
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

    # Usar porta dinâmica da instância quando disponível
    base_url_evolution = (
        f"http://localhost:{instancia.porta_host}"
        if instancia.porta_host
        else _cfg.evolution_api_base_url
    )
    cliente_evolution = ClienteEvolutionAPI(
        base_url=base_url_evolution,
        token=instancia.token_api,
        instancia=f"usuario_{usuario_id}",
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
        logger.error(
            "Erro em tarefa_atualizar_metricas",
            extra={"usuario_id": usuario_id, "erro": str(exc)},
        )
        raise self.retry(exc=exc)
