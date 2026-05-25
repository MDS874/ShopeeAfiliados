"""
API: Monitoramento de grupos WhatsApp externos.

Lê diretamente do banco evolution_api para listar todos os grupos
que a instância do usuário faz parte, e as mensagens recentes com produtos.
Usa psycopg síncrono envolvido em asyncio.to_thread para nao bloquear o loop.
"""
import asyncio
import re
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import List, Optional
from sqlalchemy import select, delete

from app.nucleo.config import obter_configuracoes
from app.nucleo.dependencias import obter_usuario_atual, obter_sessao
from app.esquemas.comum import RespostaBase
from app.modelos.usuario import Usuario

roteador = APIRouter(prefix="/monitoramento", tags=["Monitoramento"])

_cfg = obter_configuracoes()
_URL_RE = re.compile(r"https?://\S+")


# ── Helpers ──────────────────────────────────────────────────────────────

def _evolution_db_url() -> str:
    """Constrói URL do banco evolution_api usando o host interno Docker.

    Usa o mesmo host/porta do DATABASE_URL_SYNC mas troca o banco de
    'afiliadoia' para 'evolution_api'.  Dentro do Docker o host é 'banco'.
    """
    raw = _cfg.database_url_sync  # postgresql+psycopg://user:pass@banco:5432/afiliadoia
    parsed = urlparse(raw)
    user = parsed.username or "afiliadoia"
    pwd = parsed.password or ""
    host = parsed.hostname or "banco"
    port = parsed.port or 5432
    return f"postgresql://{user}:{pwd}@{host}:{port}/evolution_api"


def _nome_instancia(usuario_id) -> str:
    return f"evolution_{usuario_id}"


def _extrair_conteudo(msg_type: str, message: dict) -> tuple[str, str | None]:
    """Extrai (texto_caption, thumbnail_base64) do JSONB de uma mensagem."""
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


def _buscar_grupos_sync(instancia_nome: str) -> list[dict]:
    """Consulta todos os grupos @g.us da instância no Evolution DB."""
    import psycopg

    grupos: list[dict] = []
    with psycopg.connect(_evolution_db_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c."remoteJid", c."name", c."unreadMessages", c."updatedAt"
                FROM "Chat" c
                JOIN "Instance" i ON c."instanceId" = i.id
                WHERE i."name" = %s
                  AND c."remoteJid" LIKE '%%@g.us'
                ORDER BY c."updatedAt" DESC NULLS LAST
                """,
                (instancia_nome,),
            )
            for row in cur.fetchall():
                remote_jid, nome, unread, updated_at = row
                grupos.append(
                    {
                        "id": remote_jid,
                        "nome": nome or "Sem nome",
                        "mensagens_nao_lidas": unread or 0,
                        "ultima_atividade": (
                            updated_at.isoformat() if updated_at else None
                        ),
                    }
                )
    return grupos


def _buscar_mensagens_sync(
    instancia_nome: str, group_jid: str, limite: int
) -> list[dict]:
    """Busca mensagens recentes com links de produto de um grupo."""
    import psycopg

    mensagens: list[dict] = []
    # Busca mais do banco para compensar filtragem por link
    buscar = min(limite * 4, 400)

    with psycopg.connect(_evolution_db_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    m."id",
                    m."key"->>'fromMe'   AS from_me,
                    m."pushName",
                    m."participant",
                    m."messageType",
                    m."message",
                    m."messageTimestamp"
                FROM "Message" m
                JOIN "Instance" i ON m."instanceId" = i.id
                WHERE i."name" = %s
                  AND m."key"->>'remoteJid' = %s
                  AND m."messageType" IN (
                      'imageMessage', 'ephemeralMessage',
                      'extendedTextMessage', 'conversation'
                  )
                ORDER BY m."messageTimestamp" DESC
                LIMIT %s
                """,
                (instancia_nome, group_jid, buscar),
            )
            for row in cur.fetchall():
                (
                    msg_id,
                    from_me,
                    push_name,
                    participant,
                    msg_type,
                    message,
                    timestamp,
                ) = row

                texto, thumb = _extrair_conteudo(msg_type, message)
                urls = _URL_RE.findall(texto)
                if not urls:
                    continue  # ignora mensagens sem link de produto

                remetente = (
                    push_name
                    or (participant or "").split("@")[0]
                    or "Desconhecido"
                )
                mensagens.append(
                    {
                        "id": msg_id,
                        "tipo": msg_type,
                        "remetente": remetente,
                        "de_mim": from_me == "true",
                        "texto": texto,
                        "thumbnail": thumb,   # jpeg base64 ou None
                        "link": urls[0],
                        "timestamp": timestamp,
                    }
                )
                if len(mensagens) >= limite:
                    break

    return mensagens


# ── Endpoints ─────────────────────────────────────────────────────────────

@roteador.get("/grupos", response_model=RespostaBase[list[dict]])
async def listar_grupos_monitoramento(
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """
    Lista todos os grupos WhatsApp que a instância do usuário participa.
    Lê diretamente do banco evolution_api (rápido, sem chamar API externa).
    """
    instancia_nome = _nome_instancia(usuario.id)
    try:
        grupos = await asyncio.to_thread(_buscar_grupos_sync, instancia_nome)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Erro ao consultar Evolution DB: {exc}",
        ) from exc
    return RespostaBase(dados=grupos, mensagem=f"{len(grupos)} grupos encontrados")


@roteador.get("/mensagens", response_model=RespostaBase[list[dict]])
async def listar_mensagens_monitoramento(
    group_jid: str = Query(..., description="JID do grupo (ex: 120363...@g.us)"),
    limite: int = Query(30, ge=1, le=100, description="Máximo de mensagens retornadas"),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """
    Lista mensagens recentes com links de produto de um grupo monitorado.
    Filtra apenas mensagens que contêm URLs (links de oferta/produto).
    """
    if not group_jid.endswith("@g.us"):
        raise HTTPException(
            status_code=400, detail="group_jid deve terminar em @g.us"
        )
    instancia_nome = _nome_instancia(usuario.id)
    try:
        mensagens = await asyncio.to_thread(
            _buscar_mensagens_sync, instancia_nome, group_jid, limite
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Erro ao consultar Evolution DB: {exc}",
        ) from exc
    return RespostaBase(
        dados=mensagens, mensagem=f"{len(mensagens)} mensagens com produto"
    )


def _buscar_mensagens_multi_sync(
    instancia_nome: str, group_jids: list[str], limite_por_grupo: int
) -> list[dict]:
    """Busca mensagens com produto de múltiplos grupos em uma só conexão DB.

    Retorna lista mesclada ordenada por timestamp DESC, com 'group_jid' e
    'group_nome' em cada entrada.
    """
    import psycopg

    if not group_jids:
        return []

    # Busca o nome de cada grupo para incluir no resultado
    nomes: dict[str, str] = {}
    mensagens: list[dict] = []

    buscar = min(limite_por_grupo * 4, 400)
    placeholders = ",".join(["%s"] * len(group_jids))

    with psycopg.connect(_evolution_db_url()) as conn:
        # Nomes dos grupos selecionados
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT c."remoteJid", c."name"
                FROM "Chat" c
                JOIN "Instance" i ON c."instanceId" = i.id
                WHERE i."name" = %s
                  AND c."remoteJid" IN ({placeholders})
                """,
                [instancia_nome, *group_jids],
            )
            for jid, nome in cur.fetchall():
                nomes[jid] = nome or "Sem nome"

        # Mensagens de todos os grupos de uma vez
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    m."id",
                    m."key"->>'remoteJid'  AS remote_jid,
                    m."key"->>'fromMe'     AS from_me,
                    m."pushName",
                    m."participant",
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
                ORDER BY m."messageTimestamp" DESC
                LIMIT %s
                """,
                [instancia_nome, *group_jids, buscar * len(group_jids)],
            )
            # Contadores por grupo para respeitar limite_por_grupo
            contadores: dict[str, int] = {}
            for row in cur.fetchall():
                (
                    msg_id,
                    remote_jid,
                    from_me,
                    push_name,
                    participant,
                    msg_type,
                    message,
                    timestamp,
                ) = row

                if remote_jid not in group_jids:
                    continue
                if contadores.get(remote_jid, 0) >= limite_por_grupo:
                    continue

                texto, thumb = _extrair_conteudo(msg_type, message)
                urls = _URL_RE.findall(texto)
                if not urls:
                    continue

                remetente = (
                    push_name
                    or (participant or "").split("@")[0]
                    or "Desconhecido"
                )
                mensagens.append(
                    {
                        "id": msg_id,
                        "group_jid": remote_jid,
                        "group_nome": nomes.get(remote_jid, remote_jid),
                        "tipo": msg_type,
                        "remetente": remetente,
                        "de_mim": from_me == "true",
                        "texto": texto,
                        "thumbnail": thumb,
                        "link": urls[0],
                        "timestamp": timestamp,
                    }
                )
                contadores[remote_jid] = contadores.get(remote_jid, 0) + 1

    # Re-ordena por timestamp desc (já vem ordenado mas misturado por grupo)
    mensagens.sort(key=lambda m: m["timestamp"] or 0, reverse=True)
    return mensagens


@roteador.get("/mensagens-selecionados", response_model=RespostaBase[list[dict]])
async def listar_mensagens_grupos_selecionados(
    group_jids: List[str] = Query(..., description="JIDs dos grupos selecionados"),
    limite_por_grupo: int = Query(20, ge=1, le=100, description="Máximo de mensagens por grupo"),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """
    Lista mensagens com links de produto de múltiplos grupos de uma vez.
    Retorna feed mesclado ordenado por timestamp.
    """
    invalidos = [j for j in group_jids if not j.endswith("@g.us")]
    if invalidos:
        raise HTTPException(
            status_code=400,
            detail=f"JIDs inválidos (devem terminar em @g.us): {invalidos}",
        )
    instancia_nome = _nome_instancia(usuario.id)
    try:
        mensagens = await asyncio.to_thread(
            _buscar_mensagens_multi_sync, instancia_nome, group_jids, limite_por_grupo
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Erro ao consultar Evolution DB: {exc}",
        ) from exc
    return RespostaBase(
        dados=mensagens,
        mensagem=f"{len(mensagens)} mensagens com produto de {len(group_jids)} grupo(s)",
    )


# ── Endpoints: Monitoramento automático ──────────────────────────────────────

# ── Helpers de visibilidade ───────────────────────────────────────────────────

def _nivel_monitoramento(usuario: Usuario) -> int:
    """Retorna o nível de monitoramento efetivo do usuário.
    Admin sempre tem nível 3 (acesso total).
    """
    if usuario.perfil_admin:
        return 3
    plano = getattr(usuario, "plano", None)
    return getattr(plano, "nivel_monitoramento", 1) if plano else 0


def _visibilidade_usuario(usuario: Usuario) -> str:
    """Retorna a visibilidade padrão dos grupos que o usuário cria.
    Admin → global | nivel 2 → ruby | nivel 3 → diamante
    """
    if usuario.perfil_admin:
        return "global"
    nivel = _nivel_monitoramento(usuario)
    if nivel >= 3:
        return "diamante"
    if nivel >= 2:
        return "ruby"
    return "ruby"  # fallback (bloqueado antes de chegar aqui)


@roteador.post("/grupos-monitorados", response_model=RespostaBase[list[dict]])
async def salvar_grupos_monitorados(
    grupos: list[dict],
    sessao=Depends(obter_sessao),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """
    Salva/atualiza a lista de grupos a serem monitorados automaticamente.

    Body: lista de objetos { "jid": "...", "nome": "..." }

    Grupos que já existem são reativados (ativo=True) e mantêm o checkpoint.
    Grupos que foram removidos da lista são desativados (ativo=False).
    """
    from app.nucleo.flags import feature_liberada
    from app.modelos.grupo_monitorado import GrupoMonitoradoAuto as GrupoMonitorado, VisibilidadeMonitoramento

    liberada, motivo = feature_liberada("clonagem_grupos", usuario.plano)
    if not liberada:
        if motivo == "feature_em_manutencao":
            raise HTTPException(
                status_code=503,
                detail="Monitoramento de grupos temporariamente indisponível para manutenção.",
            )
        raise HTTPException(
            status_code=403,
            detail="Seu plano não inclui monitoramento automático de grupos. Faça upgrade para continuar.",
        )

    # Verificar nível de monitoramento do usuário
    nivel = _nivel_monitoramento(usuario)
    if nivel < 2 and not usuario.perfil_admin:
        raise HTTPException(
            status_code=403,
            detail="Seu plano (Ouro) só permite visualizar monitoramentos globais. Faça upgrade para adicionar seus próprios grupos.",
        )

    from app.modelos.grupo_monitorado import GrupoMonitoradoAuto as GrupoMonitorado

    if not grupos:
        raise HTTPException(status_code=400, detail="Envie ao menos um grupo")

    for g in grupos:
        if not g.get("jid", "").endswith("@g.us"):
            raise HTTPException(
                status_code=400,
                detail=f"JID inválido: {g.get('jid')} (deve terminar em @g.us)",
            )

    jids_novos = {g["jid"] for g in grupos}
    vis_str = _visibilidade_usuario(usuario)
    visibilidade = VisibilidadeMonitoramento(vis_str)

    # Desativar grupos que não estão mais na seleção
    res_existentes = await sessao.execute(
        select(GrupoMonitorado).where(
            GrupoMonitorado.usuario_id == usuario.id,
            GrupoMonitorado.ativo == True,  # noqa: E712
        )
    )
    for gm in res_existentes.scalars().all():
        if gm.grupo_jid not in jids_novos:
            gm.ativo = False

    # Inserir ou reativar os grupos selecionados
    salvos: list[dict] = []
    for g in grupos:
        res = await sessao.execute(
            select(GrupoMonitorado).where(
                GrupoMonitorado.usuario_id == usuario.id,
                GrupoMonitorado.grupo_jid == g["jid"],
            )
        )
        gm = res.scalar_one_or_none()
        if gm:
            gm.ativo = True
            gm.grupo_nome = g.get("nome", gm.grupo_nome)
            gm.visibilidade = visibilidade
        else:
            gm = GrupoMonitorado(
                usuario_id=usuario.id,
                grupo_jid=g["jid"],
                grupo_nome=g.get("nome", "Sem nome"),
                ativo=True,
                visibilidade=visibilidade,
            )
            sessao.add(gm)

        await sessao.flush()
        salvos.append({
            "jid": gm.grupo_jid,
            "nome": gm.grupo_nome,
            "ativo": gm.ativo,
            "visibilidade": gm.visibilidade.value,
        })

    await sessao.commit()
    return RespostaBase(
        dados=salvos,
        mensagem=f"{len(salvos)} grupo(s) com monitoramento ativo",
    )


@roteador.get("/grupos-monitorados", response_model=RespostaBase[list[dict]])
async def listar_grupos_monitorados(
    sessao=Depends(obter_sessao),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """Lista todos os grupos com monitoramento ativo do usuário."""
    from app.modelos.grupo_monitorado import GrupoMonitoradoAuto as GrupoMonitorado

    res = await sessao.execute(
        select(GrupoMonitorado).where(
            GrupoMonitorado.usuario_id == usuario.id,
            GrupoMonitorado.ativo == True,  # noqa: E712
        )
    )
    grupos = [
        {
            "jid": gm.grupo_jid,
            "nome": gm.grupo_nome,
            "ultimo_checkpoint": gm.ultimo_msg_timestamp,
        }
        for gm in res.scalars().all()
    ]
    return RespostaBase(dados=grupos, mensagem=f"{len(grupos)} grupos monitorados")


@roteador.get("/grupos-monitorados/stats", response_model=RespostaBase[list[dict]])
async def stats_grupos_monitorados(
    sessao=Depends(obter_sessao),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """
    Retorna estatísticas por grupo monitorado:
    - capturas: total de mensagens capturadas do grupo
    - processados: capturas que geraram um produto_clonado
    - enviados: produtos originados deste grupo que foram enviados via send_queue
    """
    from sqlalchemy import text

    sql = text("""
        SELECT
            gm.grupo_jid,
            gm.grupo_nome,
            gm.ativo,
            gm.ultimo_msg_timestamp,
            COALESCE(st.capturas, 0)    AS capturas,
            COALESCE(st.processados, 0) AS processados,
            COALESCE(st.enviados, 0)    AS enviados
        FROM grupos_monitorados_auto gm
        LEFT JOIN (
            SELECT
                mc.grupo_jid,
                COUNT(DISTINCT mc.id)                                         AS capturas,
                COUNT(DISTINCT pc.id)                                         AS processados,
                COUNT(DISTINCT CASE WHEN sq.status = 'sent' THEN sq.id END)  AS enviados
            FROM mensagens_capturadas mc
            LEFT JOIN produtos_clonados pc
                   ON pc.url_original = mc.link
                  AND pc.usuario_id   = mc.usuario_id
            LEFT JOIN produtos_shopee ps ON ps.id = pc.produto_shopee_id
            LEFT JOIN send_queue sq
                   ON sq.product_id = ps.id
                  AND sq.status = 'sent'
            WHERE mc.usuario_id = :uid
            GROUP BY mc.grupo_jid
        ) st ON st.grupo_jid = gm.grupo_jid
        WHERE gm.usuario_id = :uid
          AND gm.ativo = TRUE
        ORDER BY COALESCE(st.capturas, 0) DESC
    """)

    res = await sessao.execute(sql, {"uid": str(usuario.id)})
    rows = res.fetchall()
    dados = [
        {
            "jid": row.grupo_jid,
            "nome": row.grupo_nome,
            "ativo": row.ativo,
            "ultimo_checkpoint": row.ultimo_msg_timestamp,
            "capturas": row.capturas,
            "processados": row.processados,
            "enviados": row.enviados,
        }
        for row in rows
    ]
    return RespostaBase(dados=dados, mensagem=f"{len(dados)} grupos monitorados")


@roteador.delete("/grupos-monitorados", response_model=RespostaBase[dict])
async def desativar_monitoramento(
    jids: Optional[List[str]] = Query(None, description="JIDs específicos; omitir para desativar todos"),
    sessao=Depends(obter_sessao),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """Desativa o monitoramento de grupos específicos (ou todos, se nenhum JID informado)."""
    from app.modelos.grupo_monitorado import GrupoMonitoradoAuto as GrupoMonitorado

    filtro = [
        GrupoMonitorado.usuario_id == usuario.id,
        GrupoMonitorado.ativo == True,  # noqa: E712
    ]
    if jids:
        filtro.append(GrupoMonitorado.grupo_jid.in_(jids))

    res = await sessao.execute(select(GrupoMonitorado).where(*filtro))
    desativados = 0
    for gm in res.scalars().all():
        gm.ativo = False
        desativados += 1

    await sessao.commit()
    return RespostaBase(dados={"desativados": desativados}, mensagem=f"{desativados} grupo(s) desativados")


@roteador.get("/capturas", response_model=RespostaBase[list[dict]])
async def listar_capturas(
    marketplace: Optional[str] = Query(None, description="Filtrar por marketplace: shopee | ml | amazon | outro"),
    grupo_jid: Optional[str] = Query(None, description="Filtrar por grupo específico"),
    limite: int = Query(50, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    sessao=Depends(obter_sessao),
    usuario: Usuario = Depends(obter_usuario_atual),
):
    """
    Lista mensagens capturadas pelo monitoramento automático.
    Ordenadas por timestamp_msg DESC (mais recentes primeiro).

    Regras de visibilidade:
    - global: visível para todos (nível >= 1)
    - ruby: visível para todos com acesso (nível >= 1)
    - diamante: visível somente para o próprio dono
    - Admin: vê tudo
    """
    from app.modelos.mensagem_capturada import MensagemCapturada, MarketplaceCaptura, VisibilidadeCaptura
    from sqlalchemy import or_

    nivel = _nivel_monitoramento(usuario)
    if nivel == 0 and not usuario.perfil_admin:
        return RespostaBase(dados=[], mensagem="Plano sem acesso ao monitoramento")

    # Filtro de visibilidade baseado no plano do usuário
    if usuario.perfil_admin:
        # Admin vê tudo
        filtro_vis = None
    else:
        # Todos com nivel >= 1 veem global + ruby
        # Diamond vê também seus próprios capturas diamante
        filtro_vis = or_(
            MensagemCapturada.visibilidade == VisibilidadeCaptura.GLOBAL,
            MensagemCapturada.visibilidade == VisibilidadeCaptura.RUBY,
            (MensagemCapturada.visibilidade == VisibilidadeCaptura.DIAMANTE) &
            (MensagemCapturada.usuario_id == usuario.id),
        )

    filtros = []
    if filtro_vis is not None:
        filtros.append(filtro_vis)

    if marketplace:
        try:
            mp = MarketplaceCaptura(marketplace)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"marketplace inválido: {marketplace}. Use: shopee | ml | amazon | outro",
            )
        filtros.append(MensagemCapturada.marketplace == mp)

    if grupo_jid:
        filtros.append(MensagemCapturada.grupo_jid == grupo_jid)

    offset = (pagina - 1) * limite
    query = select(MensagemCapturada).order_by(MensagemCapturada.timestamp_msg.desc()).offset(offset).limit(limite)
    if filtros:
        query = query.where(*filtros)
    res = await sessao.execute(query)
    capturas = [
        {
            "id": str(mc.id),
            "grupo_jid": mc.grupo_jid,
            "grupo_nome": mc.grupo_nome,
            "marketplace": mc.marketplace.value,
            "produto_id": mc.produto_id,
            "link": mc.link,
            "texto": mc.texto,
            "thumbnail": mc.thumbnail,
            "timestamp_msg": mc.timestamp_msg,
            "capturado_em": mc.criado_em.isoformat() if mc.criado_em else None,
            "visibilidade": mc.visibilidade.value if mc.visibilidade else "ruby",
        }
        for mc in res.scalars().all()
    ]
    return RespostaBase(
        dados=capturas,
        mensagem=f"{len(capturas)} capturas",
    )


