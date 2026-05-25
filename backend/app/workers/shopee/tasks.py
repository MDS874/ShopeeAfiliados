"""
Tasks do Worker Shopee
Responsável por scraping e integração com Shopee API.
"""
import asyncio
import uuid as uuid_mod
from celery.utils.log import get_task_logger

from app.workers.celery_config import celery_app

logger = get_task_logger("afiliadoia.workers.shopee")


async def _resolver_categoria_canonica(cat_ids: list, sessao) -> int | None:
    """Retorna o primeiro canonical leaf ID mapeado a partir dos IDs Shopee do produto."""
    if not cat_ids:
        return None
    try:
        from sqlalchemy import select as _select
        from app.modelos.categoria import CategoriaLoja, Categoria
        res = await sessao.execute(
            _select(CategoriaLoja.categoria_id)
            .join(Categoria, Categoria.id == CategoriaLoja.categoria_id)
            .where(
                CategoriaLoja.loja == "shopee",
                CategoriaLoja.id_externo.in_([str(c) for c in cat_ids]),
                Categoria.parent_id.isnot(None),
            )
            .limit(1)
        )
        row = res.scalar_one_or_none()
        return row
    except Exception as exc:
        logger.warning("Falha ao resolver categoria canônica: %s", exc)
        return None


@celery_app.task(
    bind=True,
    name="app.workers.shopee.tasks.tarefa_buscar_ofertas_shopee",
    max_retries=1,
    default_retry_delay=600,
    soft_time_limit=3600,
    time_limit=4500,
)
def tarefa_buscar_ofertas_shopee(self) -> dict:
    """
    Busca ofertas no programa de afiliados da Shopee via GraphQL.
    
    Fluxo:
    1. Chama buscar_todas_ofertas() e normaliza cada node
    2. Faz upsert em produtos_shopee (chave: shopee_product_id)
    3. Enfileira tarefa_analisar_produto_shopee para novos produtos
    
    Queue: queue_shopee
    Retry: 2x com backoff exponencial
    """
    # Kill switch global — sem verificação de plano pois é tarefa global
    from app.nucleo.flags import get_flag
    if not get_flag("scraping_shopee_auto"):
        logger.info("tarefa_buscar_ofertas_shopee: flag 'scraping_shopee_auto' desativada — abortando")
        return {"status": "ignorado", "motivo": "flag_desativada"}

    async def _run() -> dict:
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import ProdutoShopee
        from app.modulos.scraper.shopee import (
            buscar_ofertas_por_categorias, normalizar_produto,
            resolver_cat_nomes_para_ids, _CATS_L1_BR,
        )
        from app.modulos.classificador.shopee_tags import classificar_produto_db
        from app.nucleo.config import obter_configuracoes
        from sqlalchemy import select, text as sql_text

        # Import dinamico para evitar circular
        from app.workers.ai.tasks import tarefa_analisar_produto_shopee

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

        # Calcula limite por categoria a partir do total configurado
        n_cats = len(cat_ids_api) if cat_ids_api else len(_CATS_L1_BR)
        max_por_cat = max(100, cfg.shopee_max_produtos_por_busca // max(1, n_cats))

        novos = 0
        atualizados = 0

        # Processa uma categoria por vez: fetch → save → commit → próxima
        async for cat_nome, produtos_cat in buscar_ofertas_por_categorias(
            max_por_categoria=max_por_cat,
            min_comissao=5.0,
            cat_ids_api=cat_ids_api,
        ):
            if not produtos_cat:
                continue

            async with FabricaSessaoAsync() as sessao:
                for node in produtos_cat:
                    try:
                        dados = normalizar_produto(node)
                        cat_ids = node.get("productCatIds") or []
                        dados["tags"] = await classificar_produto_db(cat_ids, sessao)
                        dados["categoria_canonica_id"] = await _resolver_categoria_canonica(cat_ids, sessao)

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
                            e_novo = False
                        else:
                            produto = ProdutoShopee(**dados)
                            sessao.add(produto)
                            await sessao.flush()
                            novos += 1
                            e_novo = True

                        produto_id = str(produto.id)
                        await sessao.flush()

                        # Enfileira análise de IA para produtos novos
                        if e_novo:
                            tarefa_analisar_produto_shopee.delay(produto_id)

                    except Exception as exc_p:
                        logger.warning(
                            f"Falha ao persistir produto Shopee {node.get('itemId')}: {exc_p}",
                            exc_info=True,
                        )

                await sessao.commit()
                logger.info(
                    "Categoria '%s' salva: acumulado %d novos, %d atualizados",
                    cat_nome, novos, atualizados,
                )

        logger.info(f"Scraping Shopee concluído: {novos} novos, {atualizados} atualizados")
        return {"status": "ok", "novos": novos, "atualizados": atualizados}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        from billiard.exceptions import SoftTimeLimitExceeded
        logger.error(f"Erro em tarefa_buscar_ofertas_shopee: {exc}", exc_info=True)
        if isinstance(exc, SoftTimeLimitExceeded):
            # Não retentar em timeout — aguardar próxima execução agendada
            return {"status": "timeout", "novos": 0, "atualizados": 0}
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="app.workers.shopee.tasks.tarefa_scraping_marketplace",
    max_retries=2,
    default_retry_delay=300,
)
def tarefa_scraping_marketplace(self, marketplace: str) -> dict:
    """
    Scraping genérico de marketplaces (Mercado Livre, Amazon, etc).
    
    Args:
        marketplace: 'ml', 'amazon', 'shopee'
    
    Queue: queue_shopee (pode ser movido para queue_marketplace dedicada)
    """
    logger.info(f"Scraping marketplace: {marketplace}")
    
    # Implementação futura para outros marketplaces
    if marketplace == "shopee":
        return tarefa_buscar_ofertas_shopee.apply()
    
    logger.warning(f"Marketplace {marketplace} não implementado")
    return {"status": "not_implemented", "marketplace": marketplace}


# ── Processamento de capturas Shopee dos grupos monitorados ──────────────────

@celery_app.task(
    bind=True,
    name="app.workers.shopee.tasks.tarefa_processar_capturas_shopee",
    max_retries=0,
    queue="queue_shopee",
)
def tarefa_processar_capturas_shopee(self) -> dict:
    """
    Processa mensagens_capturadas com marketplace='shopee':
    1. Resolve a URL encurtada → extrai item_id + shop_id
    2. Busca produto na API Shopee por item_id
    3. Salva como ProdutoShopee (upsert) e dispara análise de IA
    4. Registra ProdutoClonado como rastreio da origem

    Executa a cada 5 min via APScheduler.
    Queue: queue_shopee
    """
    # Kill switch global — coleta por IDs/clonagem de grupos
    from app.nucleo.flags import get_flag
    if not get_flag("coleta_shopee_por_ids"):
        logger.info("tarefa_processar_capturas_shopee: flag 'coleta_shopee_por_ids' desativada — abortando")
        return {"status": "ignorado", "motivo": "flag_desativada"}

    async def _run() -> dict:
        from sqlalchemy import select
        from sqlalchemy.exc import IntegrityError
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker
        from datetime import datetime, timezone
        import re

        from app.nucleo.config import obter_configuracoes
        from app.modelos.mensagem_capturada import MensagemCapturada, MarketplaceCaptura
        from app.modelos.produto_shopee import (
            ProdutoShopee,
            ProdutoClonado,
            StatusProduto,
            StatusConversao,
            OrigemProduto,
            GrupoCampanha,
            GrupoWhatsAppCampanha,
            StatusGrupo,
        )
        from app.modulos.scraper.shopee import (
            resolver_url_shopee,
            buscar_produto_por_item_id,
        )
        from app.modulos.classificador.shopee_tags import classificar_produto_db
        from app.workers.ai.tasks import tarefa_analisar_produto_shopee

        cfg = obter_configuracoes()
        engine = create_async_engine(cfg.database_url, pool_pre_ping=True)
        AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        # ── Regex de detecção de cupom ────────────────────────────────────────
        # Padrão de URL com item/produto Shopee identificável sem seguir redirect
        _SHOPEE_PRODUTO_URL_RE = re.compile(
            r"shopee\.\w+/(?:"
            r"product/\d+/\d+"          # /product/shopId/itemId
            r"|[^/]+-i\.\d+\.\d+"       # nome-produto-i.shopId.itemId
            r"|[^/\d][^/]*/\d{5,}/\d{5,}"  # /usuario/shopId/itemId
            r")",
            re.IGNORECASE,
        )

        # Padrões FORTES de cupom: exigem código real ou locução específica
        # Evita falso positivo em produtos que apenas mencionam cupom na descrição
        _CUPOM_CODE_RE = re.compile(
            r'(?:'
            r'(?:CUPOM|COUPON|VOUCHER|C[ÓO]DIGO|CODE)\s*[:\-=\s]+[A-Z0-9]{3,}'
            r'|USE\s+(?:O\s+)?(?:CUPOM|C[ÓO]DIGO|VOUCHER)'
            r'|RESGATE\s+(?:O\s+)?(?:CUPOM|C[ÓO]DIGO)'
            r'|VALE\s*DESCONTO\s*[:\-=]'
            r'|R\$\s*\d+[\s]*OFF\s+(?:em|no|na|para)\s+(?:toda|compras|pedidos)'
            r')',
            re.IGNORECASE,
        )

        # Preço de produto: qualquer valor com R$ (ex: R$ 289, R$ 28,49, R$ 1.234,56)
        # Inclui preços inteiros (R$ 289) para não confundir com cupons de valor
        _PRECO_PRODUTO_RE = re.compile(
            r'R\$\s*\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?',
            re.IGNORECASE,
        )

        # Frase indicando cupom disponível NO anúncio do produto — não é broadcast de cupom
        # Ex.: "Resgate o cupom no anúncio", "cupom de 5% OFF no anúncio"
        _CUPOM_NO_ANUNCIO_RE = re.compile(
            r'\bcupom\b[^.!?\n]{0,60}no\s+an[uú]ncio',
            re.IGNORECASE,
        )

        def _e_mensagem_cupom(texto: str, link: str) -> bool:
            """
            Retorna True APENAS se a mensagem for de cupom puro para broadcast, não de produto.
            - Se a URL já contém padrão de produto Shopee → é produto, retorna False
            - Se o texto tem qualquer preço com R$ → é produto (com ou sem cupom), retorna False
            - Se o texto menciona "cupom no anúncio" → é produto com cupom disponível, retorna False
            - Caso contrário exige padrão forte de código de cupom no texto
            """
            # URL diretamente resolvível como produto → não é cupom
            if _SHOPEE_PRODUTO_URL_RE.search(link or ""):
                return False
            # Tem preço com R$ (inteiro ou decimal) → é mensagem de produto, não cupom puro
            if _PRECO_PRODUTO_RE.search(texto or ""):
                return False
            # "Resgate o cupom no anúncio" / "cupom de X% no anúncio" → produto com desconto in-app
            if _CUPOM_NO_ANUNCIO_RE.search(texto or ""):
                return False
            # URL encurtada ou genérica → exige sinal forte de código de cupom
            return bool(_CUPOM_CODE_RE.search(texto or ""))

        # ── Personalização de cupom via Gemini ────────────────────────────────
        _CUPOM_SYSTEM_PROMPT = """\
Você é um copywriter especialista em grupos de ofertas no WhatsApp.
Sua tarefa é REESCREVER uma mensagem de cupom/desconto Shopee para nosso estilo próprio.

REGRAS OBRIGATÓRIAS:
1. Remova qualquer referência a grupos de WhatsApp, nomes de grupos, tags (@), convites ou links de grupos
2. Remova assinaturas, créditos, nomes de canais ou lojas terceiros
3. Mantenha o código do cupom, o valor/percentual do desconto e a validade (se houver)
4. Mantenha o link de afiliado exatamente como fornecido (não altere)
5. Reescreva com emojis, urgência e entusiasmo no estilo de grupo de ofertas brasileiro
6. Máximo 400 caracteres (sem o link)
7. Responda APENAS com a mensagem final, sem explicações"""

        async def _personalizar_cupom_gemini(texto_original: str, link_afiliado: str) -> str:
            """
            Chama o Gemini para personalizar a mensagem de cupom.
            Retorna o texto personalizado. Em caso de falha, retorna versão simplificada.
            """
            import google.generativeai as genai
            try:
                genai.configure(api_key=cfg.gemini_api_key)
                modelo = genai.GenerativeModel(
                    model_name="gemini-pro",
                    generation_config={"temperature": 0.7, "max_output_tokens": 512},
                )
                user_prompt = (
                    f"Reescreva esta mensagem de cupom Shopee para nosso estilo:\n\n"
                    f"{texto_original.strip()}\n\n"
                    f"Link de afiliado (use EXATAMENTE este link no final): {link_afiliado}"
                )
                resposta = await asyncio.to_thread(
                    modelo.generate_content,
                    [_CUPOM_SYSTEM_PROMPT, user_prompt],
                )
                msg = resposta.text.strip()
                # Garantir que o link afiliado está presente
                if link_afiliado not in msg:
                    msg = msg.rstrip() + f"\n\n🔗 {link_afiliado}"
                return msg
            except Exception as exc:
                logger.warning("Gemini falhou ao personalizar cupom: %s", exc)
                # Fallback: versão simplificada removendo menções a grupos
                import re as _re
                texto_limpo = _re.sub(
                    r'(?:entre|acesse|link|grupo|canal|comunidade)[^\n]*\n?',
                    '', texto_original, flags=_re.IGNORECASE
                )
                texto_limpo = _re.sub(r'@\w+', '', texto_limpo).strip()
                # Substituir o link original pelo afiliado
                texto_limpo = _re.sub(r'https?://\S+', link_afiliado, texto_limpo)
                if link_afiliado not in texto_limpo:
                    texto_limpo = texto_limpo.rstrip() + f"\n\n🔗 {link_afiliado}"
                return texto_limpo

        processadas = 0
        erros = 0
        cupons_encaminhados = 0

        # ── 1. Carregar capturas e URLs já processadas (sessão curta) ─────────
        async with AsyncSessionLocal() as sessao:
            res = await sessao.execute(
                select(MensagemCapturada).where(
                    MensagemCapturada.marketplace == MarketplaceCaptura.SHOPEE,
                )
            )
            capturas = list(res.scalars().all())
            # Carregar captura fields antes de fechar a sessão
            capturas_dados = [
                (captura.link, captura.usuario_id, captura.texto)
                for captura in capturas
            ]

            urls_existentes_res = await sessao.execute(
                select(ProdutoClonado.url_original, ProdutoClonado.usuario_id)
            )
            urls_existentes = {(row[0], row[1]) for row in urls_existentes_res.all()}

        # ── 2. Processar cada captura com sessão isolada ──────────────────────
        for link, usuario_id, texto in capturas_dados:
            chave = (link, usuario_id)
            if chave in urls_existentes:
                continue  # já processada

            urls_existentes.add(chave)  # dedup em memória para esta execução

            # ── Detectar e encaminhar cupons ──────────────────────────────────
            if _e_mensagem_cupom(texto or "", link):
                async with AsyncSessionLocal() as sessao:
                    # Registro de rastreio para dedup futuro
                    clonado_cupom = ProdutoClonado(
                        usuario_id=usuario_id,
                        url_original=link,
                        status_conversao=StatusConversao.SUCESSO,
                        nome_produto="CUPOM",
                        mensagem_original=(texto or "")[:2000],
                        criado_em=datetime.now(timezone.utc),
                    )
                    sessao.add(clonado_cupom)
                    try:
                        await sessao.flush()
                    except IntegrityError:
                        await sessao.rollback()
                        continue

                    try:
                        # 1. Gerar link afiliado curto para o cupom
                        from app.modulos.afiliados.shopee import gerar_short_link_cupom

                        link_afiliado = await gerar_short_link_cupom(
                            origin_url=link,
                            usuario_id=usuario_id,
                            sessao=sessao,
                        )
                        # Se não conseguiu gerar link, usa o original
                        link_final = link_afiliado or link
                        clonado_cupom.url_afiliado = link_final

                        # 2. Personalizar mensagem com Gemini (estilo próprio)
                        texto_encaminhado = await _personalizar_cupom_gemini(
                            texto_original=(texto or ""),
                            link_afiliado=link_final,
                        )
                        clonado_cupom.mensagem_gerada = texto_encaminhado[:4000]

                        # 3. Encaminhar para os grupos de campanha do usuário
                        from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
                        from app.modulos.publicador.evolution import ClienteEvolutionAPI

                        res_inst = await sessao.execute(
                            select(InstanciaWhatsapp).where(
                                InstanciaWhatsapp.usuario_id == usuario_id,
                            )
                        )
                        instancia = res_inst.scalar_one_or_none()

                        if instancia and instancia.status == StatusInstancia.CONECTADO:
                            base_url = (
                                f"http://host.docker.internal:{instancia.porta_host}"
                                if instancia.porta_host
                                else cfg.evolution_api_base_url
                            )
                            cliente = ClienteEvolutionAPI(
                                base_url=base_url,
                                token=instancia.token_api,
                                instancia=f"evolution_{usuario_id}",
                            )

                            res_campanhas = await sessao.execute(
                                select(GrupoCampanha).where(
                                    GrupoCampanha.usuario_id == usuario_id,
                                    GrupoCampanha.ativo == True,  # noqa: E712
                                )
                            )
                            campanhas = res_campanhas.scalars().all()

                            for campanha in campanhas:
                                res_grupos = await sessao.execute(
                                    select(GrupoWhatsAppCampanha).where(
                                        GrupoWhatsAppCampanha.campanha_id == campanha.id,
                                        GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO,
                                        GrupoWhatsAppCampanha.id_grupo_whatsapp.isnot(None),
                                    )
                                )
                                for grupo in res_grupos.scalars().all():
                                    try:
                                        await cliente.enviar_mensagem(
                                            grupo.id_grupo_whatsapp,
                                            texto_encaminhado,
                                        )
                                        logger.info(
                                            "Cupom encaminhado para grupo",
                                            extra={
                                                "grupo": grupo.id_grupo_whatsapp,
                                                "usuario_id": str(usuario_id),
                                            },
                                        )
                                    except Exception as exc_send:
                                        logger.warning(
                                            "Falha ao encaminhar cupom para grupo %s: %s",
                                            grupo.id_grupo_whatsapp,
                                            exc_send,
                                        )
                            cupons_encaminhados += 1
                        else:
                            logger.debug(
                                "Cupom detectado mas instância WhatsApp indisponível",
                                extra={"usuario_id": str(usuario_id)},
                            )

                        await sessao.commit()

                    except Exception as exc:
                        logger.error(
                            "Erro ao encaminhar cupom Shopee",
                            extra={"link": link, "erro": str(exc)},
                            exc_info=True,
                        )
                        try:
                            clonado_cupom.status_conversao = StatusConversao.ERRO
                            clonado_cupom.erro_conversao = str(exc)[:500]
                            await sessao.commit()
                        except Exception:
                            await sessao.rollback()
                        erros += 1

                continue  # Não processar como produto

            async with AsyncSessionLocal() as sessao:
                # Cria registro de rastreio
                clonado = ProdutoClonado(
                    usuario_id=usuario_id,
                    url_original=link,
                    status_conversao=StatusConversao.PENDENTE,
                    criado_em=datetime.now(timezone.utc),
                )
                sessao.add(clonado)
                try:
                    await sessao.flush()
                except IntegrityError:
                    await sessao.rollback()
                    continue  # corrida de condição — já existe, pular

                try:
                    # 1. Resolver URL encurtada
                    item_id, shop_id = await resolver_url_shopee(link)
                    if not item_id:
                        clonado.status_conversao = StatusConversao.ERRO
                        clonado.erro_conversao = "Não foi possível extrair item_id da URL"
                        await sessao.commit()
                        erros += 1
                        continue

                    clonado.item_id = int(item_id)

                    # 2. Buscar produto na API Shopee
                    dados_produto = None
                    if shop_id:
                        dados_produto = await buscar_produto_por_item_id(item_id, shop_id)

                    if not dados_produto:
                        # Fallback: cria produto mínimo com o que temos
                        dados_produto = {
                            "shopee_product_id": item_id,
                            "nome": texto[:500] if texto else f"Produto Shopee {item_id}",
                            "url_imagem": None,
                            "preco_original": None,
                            "preco_com_desconto": 0.0,
                            "percentual_desconto": 0.0,
                            "percentual_comissao": 0.0,
                            "valor_comissao": None,
                            "link_afiliado": link,
                            "categoria": None,
                            "categoria_ids": [],
                            "avaliacao": None,
                            "quantidade_vendida": None,
                            "expira_em": None,
                            "buscado_em": datetime.now(timezone.utc),
                            "tags": [],
                        }

                    # 3. Classificar tags e upsert em produtos_shopee
                    cat_ids = dados_produto.get("categoria_ids") or []
                    dados_produto["tags"] = await classificar_produto_db(cat_ids, sessao)
                    dados_produto["categoria_canonica_id"] = await _resolver_categoria_canonica(cat_ids, sessao)
                    dados_produto["origem"] = OrigemProduto.MONITORAMENTO
                    # Feature 1: armazena texto original para uso no prompt Gemini
                    if texto:
                        dados_produto["mensagem_original"] = texto[:2000]

                    res_p = await sessao.execute(
                        select(ProdutoShopee).where(
                            ProdutoShopee.shopee_product_id == dados_produto["shopee_product_id"]
                        )
                    )
                    produto = res_p.scalar_one_or_none()
                    e_novo = produto is None

                    if produto:
                        for campo, valor in dados_produto.items():
                            setattr(produto, campo, valor)
                    else:
                        produto = ProdutoShopee(**dados_produto)
                        sessao.add(produto)
                        await sessao.flush()

                    # 4. Atualizar registro de rastreio
                    produto_id = str(produto.id)
                    clonado.produto_shopee_id = produto.id
                    clonado.nome_produto = produto.nome
                    clonado.url_afiliado = produto.link_afiliado
                    clonado.status_conversao = StatusConversao.SUCESSO

                    await sessao.commit()

                    # 5. Disparar análise de IA apenas para produtos novos
                    if e_novo:
                        tarefa_analisar_produto_shopee.delay(produto_id)

                    processadas += 1
                    logger.info("Captura Shopee processada", extra={"item_id": item_id})

                except Exception as exc:
                    logger.error(
                        "Erro ao processar captura Shopee",
                        extra={"link": link, "erro": str(exc)},
                        exc_info=True,
                    )
                    try:
                        clonado.status_conversao = StatusConversao.ERRO
                        clonado.erro_conversao = str(exc)[:500]
                        await sessao.commit()
                    except Exception:
                        await sessao.rollback()
                    erros += 1

        await engine.dispose()
        logger.info(
            "tarefa_processar_capturas_shopee concluída",
            extra={"processadas": processadas, "erros": erros, "cupons_encaminhados": cupons_encaminhados},
        )
        return {"status": "ok", "processadas": processadas, "erros": erros, "cupons_encaminhados": cupons_encaminhados}

    return asyncio.run(_run())


# ── Importação manual por lista de IDs ────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.workers.shopee.tasks.tarefa_importar_ids_shopee",
    max_retries=0,
    queue="queue_shopee",
    soft_time_limit=3600,
    time_limit=4500,
)
def tarefa_importar_ids_shopee(self, item_ids: list[str]) -> dict:
    """
    Busca individualmente cada item_id na API de afiliados Shopee,
    salva como ProdutoShopee e enfileira análise de IA.

    Args:
        item_ids: lista de shopee item IDs (strings)

    Queue: queue_shopee
    """
    async def _run() -> dict:
        from datetime import datetime, timezone
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker

        from app.nucleo.config import obter_configuracoes
        from app.modelos.produto_shopee import ProdutoShopee, OrigemProduto
        from app.modulos.scraper.shopee import buscar_produto_por_item_id
        from app.modulos.classificador.shopee_tags import classificar_produto_db
        from app.workers.ai.tasks import tarefa_analisar_produto_shopee

        cfg = obter_configuracoes()
        engine = create_async_engine(cfg.database_url, pool_pre_ping=True)
        AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        novos = 0
        atualizados = 0
        erros = 0

        for item_id in item_ids:
            item_id = str(item_id).strip()
            if not item_id:
                continue
            try:
                dados_produto = await buscar_produto_por_item_id(item_id, "")
                if not dados_produto:
                    logger.warning("tarefa_importar_ids_shopee: produto %s não encontrado na API", item_id)
                    erros += 1
                    continue

                async with AsyncSessionLocal() as sessao:
                    cat_ids = dados_produto.get("categoria_ids") or []
                    dados_produto["tags"] = await classificar_produto_db(cat_ids, sessao)
                    dados_produto["categoria_canonica_id"] = await _resolver_categoria_canonica(cat_ids, sessao)

                    dados_produto["origem"] = OrigemProduto.MANUAL

                    res_p = await sessao.execute(
                        select(ProdutoShopee).where(
                            ProdutoShopee.shopee_product_id == dados_produto["shopee_product_id"]
                        )
                    )
                    produto = res_p.scalar_one_or_none()
                    e_novo = produto is None

                    if produto:
                        for campo, valor in dados_produto.items():
                            setattr(produto, campo, valor)
                        atualizados += 1
                    else:
                        produto = ProdutoShopee(**dados_produto)
                        sessao.add(produto)
                        await sessao.flush()
                        novos += 1

                    produto_id = str(produto.id)
                    await sessao.commit()

                if e_novo:
                    tarefa_analisar_produto_shopee.delay(produto_id)

                logger.info("tarefa_importar_ids_shopee: item %s importado (novo=%s)", item_id, e_novo)

            except Exception as exc:
                logger.error(
                    "tarefa_importar_ids_shopee: erro ao importar %s: %s",
                    item_id, exc, exc_info=True,
                )
                erros += 1

        await engine.dispose()
        logger.info(
            "Importação por IDs concluída: %d novos, %d atualizados, %d erros",
            novos, atualizados, erros,
        )
        return {"status": "ok", "novos": novos, "atualizados": atualizados, "erros": erros}

    return asyncio.run(_run())


@celery_app.task(
    bind=True,
    name="app.workers.shopee.tasks.tarefa_expirar_ofertas",
    max_retries=1,
    default_retry_delay=120,
    soft_time_limit=120,
    time_limit=180,
    queue="queue_shopee",
)
def tarefa_expirar_ofertas(self) -> dict:
    """
    Marca como EXPIRADO qualquer produto com buscado_em > 48h
    cujo status ainda seja PENDENTE ou APROVADO.

    Também cancela (FAILED) os itens da fila de envio associados.

    Queue: queue_shopee  |  Frequência: a cada 30 min
    """
    async def _run() -> dict:
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import select, update as sql_update
        from app.nucleo.banco import FabricaSessaoAsync
        from app.modelos.produto_shopee import ProdutoShopee, StatusProduto, SendQueue, StatusFilaEnvio

        limite = datetime.now(timezone.utc) - timedelta(hours=48)

        async with FabricaSessaoAsync() as sessao:
            # 1. Buscar IDs dos produtos que devem expirar
            res = await sessao.execute(
                select(ProdutoShopee.id).where(
                    ProdutoShopee.buscado_em < limite,
                    ProdutoShopee.status.in_([StatusProduto.PENDENTE, StatusProduto.APROVADO]),
                )
            )
            ids_expirar = [row[0] for row in res.all()]

            if not ids_expirar:
                return {"status": "ok", "expirados": 0, "fila_cancelados": 0}

            # 2. Marcar produtos como EXPIRADO
            await sessao.execute(
                sql_update(ProdutoShopee)
                .where(ProdutoShopee.id.in_(ids_expirar))
                .values(status=StatusProduto.EXPIRADO)
            )

            # 3. Cancelar itens PENDING/GENERATING/READY na fila de envio
            res_fila = await sessao.execute(
                sql_update(SendQueue)
                .where(
                    SendQueue.product_id.in_(ids_expirar),
                    SendQueue.status.in_([
                        StatusFilaEnvio.PENDING,
                        StatusFilaEnvio.GENERATING,
                        StatusFilaEnvio.READY,
                    ]),
                )
                .values(
                    status=StatusFilaEnvio.FAILED,
                    error_message="Oferta expirada (coleta > 48h)",
                )
            )
            fila_cancelados = res_fila.rowcount

            await sessao.commit()

        logger.info(
            "tarefa_expirar_ofertas: %d produto(s) expirado(s), %d item(s) de fila cancelados",
            len(ids_expirar), fila_cancelados,
        )
        return {"status": "ok", "expirados": len(ids_expirar), "fila_cancelados": fila_cancelados}

    return asyncio.run(_run())

