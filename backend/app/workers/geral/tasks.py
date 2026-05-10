"""
Tasks do Worker Geral
Responsável por tarefas administrativas e genéricas.
"""
import asyncio
from celery.utils.log import get_task_logger

from app.workers.celery_config import celery_app

logger = get_task_logger("afiliadoia.workers.geral")


@celery_app.task(
    bind=True,
    name="app.workers.geral.tasks.tarefa_enviar_email_trial",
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
    
    Args:
        usuario_id: UUID do usuário
        dias_restantes: Dias restantes de trial
    
    Queue: default
    Trigger: Webhook Stripe customer.subscription.trial_will_end
    """
    logger.info(f"Enviando email trial para {usuario_id} ({dias_restantes} dias)")
    
    async def _run() -> bool:
        import aiosmtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from sqlalchemy import select
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.usuario import Usuario
        from app.nucleo.config import obter_configuracoes
        
        cfg = obter_configuracoes()
        
        async with FabricaSessaoAsync() as sessao:
            res = await sessao.execute(
                select(Usuario).where(Usuario.id == usuario_id)
            )
            usuario = res.scalar_one_or_none()
            
            if not usuario:
                logger.error(f"Usuário {usuario_id} não encontrado")
                return False
            
            if dias_restantes == 0:
                assunto = "⏰ Seu trial gratuito expirou - AfiliadoIA"
                corpo_html = f"""
                <h2>Olá {usuario.nome},</h2>
                <p>Seu período de trial gratuito expirou hoje.</p>
                <p>Para continuar usando o AfiliadoIA, escolha um plano:</p>
                <a href="https://app.afiliadoia.com/pricing">Ver Planos</a>
                """
            else:
                assunto = f"⚠️ Seu trial expira em {dias_restantes} dias"
                corpo_html = f"""
                <h2>Olá {usuario.nome},</h2>
                <p>Seu trial gratuito expira em <b>{dias_restantes} dias</b>.</p>
                <p>Não perca acesso aos seus grupos e análises automáticas!</p>
                <a href="https://app.afiliadoia.com/pricing">Assinar Agora</a>
                """
            
            msg = MIMEMultipart("alternative")
            msg["Subject"] = assunto
            msg["From"] = cfg.email_remetente
            msg["To"] = usuario.email
            msg.attach(MIMEText(corpo_html, "html", "utf-8"))
            
            await aiosmtplib.send(
                msg,
                hostname=cfg.smtp_host,
                port=cfg.smtp_port,
                username=cfg.smtp_user or None,
                password=cfg.smtp_password or None,
                start_tls=True,
            )
            
            logger.info(f"Email trial enviado para {usuario.email}")
            return True
    
    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro em tarefa_enviar_email_trial: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.workers.geral.tasks.tarefa_atualizar_metricas",
    max_retries=2,
    default_retry_delay=300,
)
def tarefa_atualizar_metricas(self, usuario_id: str) -> dict:
    """
    Sincroniza métricas de cliques/conversões com API do Mercado Livre.
    
    Fluxo:
    1. Carrega publicações ENVIADAS do usuário
    2. Obtém access_token da ContaAfiliado ML
    3. Consulta ML Affiliation API
    4. Faz upsert na tabela metricas
    
    Queue: default
    Execução: A cada 6 horas (via APScheduler)
    """
    async def _run() -> dict:
        import httpx
        import json
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import select
        from sqlalchemy.orm import joinedload
        import uuid as _uuid

        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum
        from app.modelos.grupo_whatsapp import GrupoWhatsapp
        from app.modelos.metrica import Metrica
        from app.modelos.oferta import Oferta
        from app.modelos.persona import Persona
        from app.modelos.publicacao import Publicacao, StatusPublicacao
        from app.nucleo.seguranca import descriptografar_credenciais

        uid = _uuid.UUID(usuario_id)

        async with FabricaSessaoAsync() as sessao:
            # 1. Buscar credencial ML do usuário
            res_conta = await sessao.execute(
                select(ContaAfiliado).where(
                    ContaAfiliado.usuario_id == uid,
                    ContaAfiliado.marketplace == MarketplaceEnum.MERCADO_LIVRE,
                    ContaAfiliado.ativa == True,  # noqa: E712
                )
            )
            conta = res_conta.scalar_one_or_none()
            if not conta:
                logger.warning("ContaAfiliado ML não encontrada para usuario_id=%s", usuario_id)
                return {"status": "sem_conta", "metricas_atualizadas": 0}

            creds_json = descriptografar_credenciais(str(conta.credenciais))
            creds = json.loads(creds_json)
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
            async with httpx.AsyncClient(timeout=15.0) as http:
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
        logger.error(f"Erro em tarefa_atualizar_metricas: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.workers.geral.tasks.tarefa_verificar_trials",
    max_retries=1,
    default_retry_delay=3600,
)
def tarefa_verificar_trials(self) -> dict:
    """
    Verifica trials expirados e processa conversão/cancelamento.
    
    Queue: default
    Execução: Diariamente às 8h (via APScheduler)
    """
    logger.info("Verificando trials expirados")
    
    async def _run() -> dict:
        from datetime import datetime, timezone
        from sqlalchemy import select
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.usuario import Usuario, StatusUsuario
        
        async with FabricaSessaoAsync() as sessao:
            agora = datetime.now(timezone.utc)
            
            res = await sessao.execute(
                select(Usuario).where(
                    Usuario.status == StatusUsuario.TRIAL,
                    Usuario.trial_expira_em <= agora,
                )
            )
            usuarios_expirados = res.scalars().all()
            
            processados = 0
            for usuario in usuarios_expirados:
                # Verificar se tem assinatura ativa no Stripe
                if usuario.stripe_assinatura_id:
                    logger.info(f"Usuario {usuario.id} converteu para pago")
                else:
                    # Suspender
                    usuario.status = StatusUsuario.SUSPENSO
                    logger.info(f"Usuario {usuario.id} suspenso (trial expirado)")
                
                processados += 1
            
            await sessao.commit()
            
            logger.info(f"Trials verificados: {processados} processados")
            return {"status": "ok", "processados": processados}
    
    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro em tarefa_verificar_trials: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.workers.geral.tasks.tarefa_calcular_persona_health",
    max_retries=2,
    default_retry_delay=120,
)
def tarefa_calcular_persona_health(self) -> dict:
    """
    Calcula e persiste o PersonaHealth para todas as personas ativas.

    Fórmula:
      health_score = (taxa_aprovacao_ia × 60) + ((1 - taxa_pre_rejeicao) × 40)

    Status:
      - saudavel  : score ≥ 60
      - atencao   : 35 ≤ score < 60
      - critico   : score < 35
      - sem_dados : nenhum produto analisado na janela

    Queue: default (WorkerGeral)
    Execução: diária às 03:00 (via APScheduler)
    """
    async def _run() -> dict:
        from datetime import timedelta
        from sqlalchemy import select, func, and_
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.persona import Persona
        from app.modelos.produto_shopee import AnaliseProdutoPersona
        from app.modelos.pre_rejected_log import PreRejectedLog
        from app.modelos.persona_health import PersonaHealth
        from datetime import datetime, timezone

        JANELA_DIAS = 30
        agora = datetime.now(timezone.utc)
        inicio_janela = agora - timedelta(days=JANELA_DIAS)

        calculados = 0
        async with FabricaSessaoAsync() as sessao:
            res = await sessao.execute(
                select(Persona).where(Persona.ativa == True)  # noqa: E712
            )
            personas = res.scalars().all()

            for persona in personas:
                # Contagem de análises que passaram pelo pré-filtro na janela
                res_pre_aprovados = await sessao.execute(
                    select(func.count(AnaliseProdutoPersona.id)).where(
                        AnaliseProdutoPersona.persona_id == persona.id,
                        AnaliseProdutoPersona.gerado_em >= inicio_janela,
                        # registros gerados pela IA começam com justificativa que não tem "Pré-filtro:"
                        ~AnaliseProdutoPersona.justificativa.like("Pré-filtro:%"),
                    )
                )
                total_pre_aprovados = res_pre_aprovados.scalar_one() or 0

                # IA aprovados (relevante=True)
                res_ia_aprovados = await sessao.execute(
                    select(func.count(AnaliseProdutoPersona.id)).where(
                        AnaliseProdutoPersona.persona_id == persona.id,
                        AnaliseProdutoPersona.gerado_em >= inicio_janela,
                        AnaliseProdutoPersona.relevante == True,  # noqa: E712
                    )
                )
                total_ia_aprovados = res_ia_aprovados.scalar_one() or 0

                # Pré-rejeitados na janela (via pre_rejected_log)
                res_pre_rejeitados = await sessao.execute(
                    select(func.count(PreRejectedLog.id)).where(
                        PreRejectedLog.persona_id == persona.id,
                        PreRejectedLog.criado_em >= inicio_janela,
                    )
                )
                total_pre_rejeitados = res_pre_rejeitados.scalar_one() or 0

                total_produtos = total_pre_aprovados + total_pre_rejeitados

                if total_produtos == 0:
                    health_score = 0.0
                    taxa_aprovacao_ia = 0.0
                    taxa_pre_rejeicao = 0.0
                    status = "sem_dados"
                else:
                    taxa_aprovacao_ia = (
                        total_ia_aprovados / total_pre_aprovados
                        if total_pre_aprovados else 0.0
                    )
                    taxa_pre_rejeicao = total_pre_rejeitados / total_produtos
                    health_score = (taxa_aprovacao_ia * 60) + ((1 - taxa_pre_rejeicao) * 40)
                    health_score = round(health_score, 1)

                    if health_score >= 60:
                        status = "saudavel"
                    elif health_score >= 35:
                        status = "atencao"
                    else:
                        status = "critico"

                # Upsert: INSERT … ON CONFLICT UPDATE
                stmt = pg_insert(PersonaHealth).values(
                    id=__import__("uuid").uuid4(),
                    persona_id=persona.id,
                    health_score=health_score,
                    taxa_aprovacao_ia=round(taxa_aprovacao_ia, 4),
                    taxa_pre_rejeicao=round(taxa_pre_rejeicao, 4),
                    total_analisados=total_produtos,
                    status=status,
                    janela_dias=JANELA_DIAS,
                    calculado_em=agora,
                ).on_conflict_do_update(
                    constraint="uq_persona_health_persona",
                    set_={
                        "health_score": health_score,
                        "taxa_aprovacao_ia": round(taxa_aprovacao_ia, 4),
                        "taxa_pre_rejeicao": round(taxa_pre_rejeicao, 4),
                        "total_analisados": total_produtos,
                        "status": status,
                        "janela_dias": JANELA_DIAS,
                        "calculado_em": agora,
                    },
                )
                await sessao.execute(stmt)
                calculados += 1

                if status == "critico":
                    logger.warning(
                        "Persona com status CRÍTICO",
                        extra={
                            "persona_id": str(persona.id),
                            "health_score": health_score,
                            "total_analisados": total_produtos,
                        },
                    )

            await sessao.commit()

        logger.info(f"Persona health calculado para {calculados} personas")
        return {"status": "ok", "calculados": calculados}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.error(f"Erro em tarefa_calcular_persona_health: {exc}", exc_info=True)
        raise self.retry(exc=exc)

