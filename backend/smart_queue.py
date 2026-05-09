"""
smart_queue.py
Fila inteligente de disparo de ofertas Shopee para WhatsApp.

Arquitetura:
  1. classify_and_score_pending() — classifica e pontua novos produtos via Gemini
  2. build_queue()                — monta fila interleaved por score/grupo
  3. enqueue_next_for_campaign()  — insere o melhor produto em send_queue
  4. run_once() / --daemon        — orquestra o ciclo completo

  O worker_whatsapp (Celery) continua sendo a única responsável pelo envio.
  Esta fila atua como pré-processador: alimenta send_queue sem duplicatas.

Variáveis de ambiente (herdadas do projeto):
  DATABASE_URL_SYNC  — postgresql://...  (preferencial, formato psycopg2)
  DATABASE_URL       — postgresql+psycopg://...  (fallback, converte automaticamente)
  GEMINI_API_KEY     — chave da API Google Generative AI
  GEMINI_MODEL       — modelo Gemini (padrão: gemini-2.5-flash)
"""

import argparse
import json
import logging
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Optional

import psycopg
import psycopg.rows
import google.generativeai as genai

# ── Configurações ──────────────────────────────────────────────────────────────

COOLDOWN_SECONDS  = 300   # segundos mínimos entre qualquer envio
MIN_SCORE         = 70    # score mínimo para entrar na fila
GROUP_COOLDOWN_N  = 2     # últimos N envios verificados para cooldown de grupo
LLM_MODEL         = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GROUPS_CACHE_TTL  = 300   # TTL em segundos do cache de grupos ativos
DAEMON_INTERVAL   = 60    # segundos entre ciclos no modo daemon

PRODUTOS_TABLE = "produtos_shopee"   # tabela existente — não alterar nome

# ── Logging ────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("smart_queue")

# ── Cache de grupos em memória ─────────────────────────────────────────────────

_groups_cache: dict = {}   # {"groups": [...], "expires_at": float}

# ── Helpers de conexão DB ──────────────────────────────────────────────────────


def _resolve_db_url() -> str:
    """Retorna uma URL psycopg2-compatível (postgresql://)."""
    url = os.environ.get("DATABASE_URL_SYNC") or os.environ.get("DATABASE_URL", "")
    # Converte URLs async (postgresql+asyncpg://...) para formato síncrono
    url = re.sub(r"^postgresql\+\w+://", "postgresql://", url)
    if not url:
        raise RuntimeError(
            "Defina DATABASE_URL_SYNC ou DATABASE_URL no ambiente."
        )
    return url


def _get_conn():
    conn = psycopg.connect(
        _resolve_db_url(),
        row_factory=psycopg.rows.dict_row,
        autocommit=False,
    )
    return conn


# ── Schema — colunas e tabelas extras ─────────────────────────────────────────


def _setup_schema() -> None:
    """Adiciona colunas e cria tabelas necessárias se ainda não existirem."""
    sql = f"""
        ALTER TABLE {PRODUTOS_TABLE} ADD COLUMN IF NOT EXISTS grupo      TEXT;
        ALTER TABLE {PRODUTOS_TABLE} ADD COLUMN IF NOT EXISTS score      INTEGER;
        ALTER TABLE {PRODUTOS_TABLE} ADD COLUMN IF NOT EXISTS enviado_em TIMESTAMPTZ;

        CREATE TABLE IF NOT EXISTS grupos_categoria (
            id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            nome      TEXT UNIQUE NOT NULL,
            keywords  TEXT[] NOT NULL,
            ativo     BOOLEAN DEFAULT TRUE,
            criado_em TIMESTAMPTZ DEFAULT NOW()
        );
    """
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
        logger.info("Schema verificado/atualizado com sucesso")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Grupos dinâmicos ───────────────────────────────────────────────────────────


def get_active_groups(use_cache: bool = True) -> list[dict]:
    """Retorna grupos ativos do banco. Cache em memória com TTL de 5 min."""
    now = time.monotonic()

    if use_cache and _groups_cache:
        if now < _groups_cache.get("expires_at", 0):
            logger.info("Cache HIT — grupos ativos (%d grupos)", len(_groups_cache["groups"]))
            return _groups_cache["groups"]

    logger.info("Cache MISS — buscando grupos ativos no banco")
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, nome, keywords, ativo, criado_em "
                "FROM grupos_categoria WHERE ativo = TRUE ORDER BY nome"
            )
            rows = [dict(r) for r in cur.fetchall()]
        conn.commit()
    finally:
        conn.close()

    _groups_cache["groups"] = rows
    _groups_cache["expires_at"] = now + GROUPS_CACHE_TTL
    return rows


def _invalidate_groups_cache() -> None:
    _groups_cache.clear()


def add_group(nome: str, keywords: list[str]) -> dict:
    """Insere (ou reactiva) um grupo e invalida o cache."""
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO grupos_categoria (nome, keywords) VALUES (%s, %s) "
                "ON CONFLICT (nome) DO UPDATE "
                "  SET keywords = EXCLUDED.keywords, ativo = TRUE "
                "RETURNING id::text, nome, keywords, ativo, criado_em",
                (nome, keywords),
            )
            row = dict(cur.fetchone())
        conn.commit()
        _invalidate_groups_cache()
        logger.info("Grupo adicionado/atualizado: %s", nome)
        return row
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def remove_group(nome: str) -> None:
    """Desativa um grupo (soft delete) e invalida o cache."""
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE grupos_categoria SET ativo = FALSE WHERE nome = %s",
                (nome,),
            )
        conn.commit()
        _invalidate_groups_cache()
        logger.info("Grupo desativado: %s", nome)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Classificação via Gemini ───────────────────────────────────────────────────


def _build_classification_prompt(nome: str, groups: list[dict]) -> str:
    grupos_str = "\n".join(
        f"- {g['nome']}: keywords: {', '.join(g['keywords'])}"
        for g in groups
    )
    return (
        f"Produto: {nome}\n\n"
        f"Grupos disponíveis:\n{grupos_str}\n\n"
        "Qual grupo melhor descreve este produto?"
    )


def classify_with_llm(produto_id: str, nome: str) -> str:
    """Classifica o produto via Gemini e salva o grupo no banco."""
    groups = get_active_groups()
    if not groups:
        logger.info("Produto %s → 'outros' (nenhum grupo ativo)", produto_id)
        _save_group_to_db(produto_id, "outros")
        return "outros"

    api_key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or ""
    )
    genai.configure(api_key=api_key)

    model = genai.GenerativeModel(
        model_name=LLM_MODEL,
        system_instruction=(
            "Você é um classificador de produtos de e-commerce. "
            "Responda APENAS com o nome exato de um dos grupos listados, "
            "sem explicações, sem pontuação extra. "
            "Se o produto não se encaixar em nenhum grupo, responda: outros"
        ),
    )

    prompt = _build_classification_prompt(nome, groups)
    try:
        response = model.generate_content(
            prompt,
            generation_config={"temperature": 0.0, "max_output_tokens": 50},
        )
        grupo_raw = response.text.strip()
    except Exception as exc:
        logger.warning(
            "Gemini falhou para produto %s: %s — usando 'outros'", produto_id, exc
        )
        grupo_raw = "outros"

    nomes_ativos = {g["nome"] for g in groups}
    grupo = grupo_raw if grupo_raw in nomes_ativos else "outros"

    _save_group_to_db(produto_id, grupo)
    logger.info("Produto %s classificado como '%s'", produto_id, grupo)
    return grupo


def _save_group_to_db(produto_id: str, grupo: str) -> None:
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE {PRODUTOS_TABLE} SET grupo = %s WHERE id = %s::uuid",
                (grupo, produto_id),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Score ──────────────────────────────────────────────────────────────────────


def calc_score(produto: dict) -> int:
    """Calcula score 0–100 com base em vendas, avaliação, desconto e comissão."""
    sales          = float(produto.get("quantidade_vendida") or 0)
    rating         = float(produto.get("avaliacao") or 0)
    discount       = float(produto.get("percentual_desconto") or 0)
    commission     = float(produto.get("percentual_comissao") or 0)
    comissao_valor = float(produto.get("valor_comissao") or 0)

    score = (
        min(sales / 2000, 1.0) * 30
        + (rating / 5.0) * 20
        + min(discount / 70, 1.0) * 25
        + min(commission / 30, 1.0) * 15
    )

    if comissao_valor >= 5:
        score += 5
    if comissao_valor >= 10:
        score += 5

    result = min(round(score), 100)
    logger.info("Score calculado para produto %s: %d", produto.get("id"), result)
    return result


def _save_score_to_db(produto_id: str, score: int) -> None:
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE {PRODUTOS_TABLE} SET score = %s WHERE id = %s::uuid",
                (score, produto_id),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Batch: classificação + score ───────────────────────────────────────────────


def classify_and_score_pending() -> None:
    """Processa em batch todos os produtos aprovados sem grupo ou sem score."""
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT id::text, nome, quantidade_vendida, avaliacao, "
                f"percentual_desconto, percentual_comissao, valor_comissao, "
                f"grupo, score "
                f"FROM {PRODUTOS_TABLE} "
                f"WHERE status = 'aprovado' "
                f"AND (grupo IS NULL OR score IS NULL)"
            )
            pendentes = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    if not pendentes:
        logger.info("Nenhum produto pendente de classificação/score")
        return

    logger.info("%d produto(s) pendente(s) de processamento", len(pendentes))

    sem_grupo = [p for p in pendentes if p["grupo"] is None]
    sem_score = [p for p in pendentes if p["score"] is None]

    # Classificação via LLM — paraleliza se > 5 produtos
    if sem_grupo:
        if len(sem_grupo) > 5:
            with ThreadPoolExecutor(max_workers=5) as ex:
                futures = {
                    ex.submit(classify_with_llm, p["id"], p["nome"]): p
                    for p in sem_grupo
                }
                for future in as_completed(futures):
                    produto = futures[future]
                    try:
                        produto["grupo"] = future.result()
                    except Exception as exc:
                        logger.warning(
                            "Erro ao classificar produto %s: %s", produto["id"], exc
                        )
                        produto["grupo"] = "outros"
                        _save_group_to_db(produto["id"], "outros")
        else:
            for p in sem_grupo:
                try:
                    p["grupo"] = classify_with_llm(p["id"], p["nome"])
                except Exception as exc:
                    logger.warning("Erro ao classificar produto %s: %s", p["id"], exc)
                    p["grupo"] = "outros"
                    _save_group_to_db(p["id"], "outros")

    # Score — cálculo local, sempre síncrono
    for p in sem_score:
        score = calc_score(p)
        _save_score_to_db(p["id"], score)
        p["score"] = score


# ── Histórico de envios ────────────────────────────────────────────────────────


def get_send_history(n: int) -> list[str]:
    """
    Retorna os grupos dos últimos N produtos enviados (mais recente primeiro).
    Lê de historico_envios — fonte canônica de envios realizados.
    """
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT ps.grupo "
                f"FROM historico_envios h "
                f"JOIN {PRODUTOS_TABLE} ps ON ps.id = h.produto_id "
                f"WHERE ps.grupo IS NOT NULL "
                f"ORDER BY h.enviado_em DESC LIMIT %s",
                (n,),
            )
            return [r["grupo"] for r in cur.fetchall()]
    finally:
        conn.close()


def is_group_blocked(grupo: str, history: list[str]) -> bool:
    """True se todos os envios recentes são do mesmo grupo (evita repetição)."""
    if not history:
        return False
    return all(g == grupo for g in history)


# ── Cooldown global ────────────────────────────────────────────────────────────


def seconds_since_last_send() -> float:
    """
    Segundos desde o último envio. Retorna 999999 se nunca houve envio.
    Lê de historico_envios — fonte canônica de envios realizados.
    """
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT MAX(enviado_em) AS last_sent FROM historico_envios")
            row = cur.fetchone()
            last_sent = row["last_sent"] if row else None
    finally:
        conn.close()

    if last_sent is None:
        return 999_999.0

    now = datetime.now(timezone.utc)
    if last_sent.tzinfo is None:
        last_sent = last_sent.replace(tzinfo=timezone.utc)
    return (now - last_sent).total_seconds()


# ── Campanhas ativas ───────────────────────────────────────────────────────────


def get_active_campaigns() -> list[dict]:
    """Retorna todas as campanhas ativas com usuario_id e persona_id."""
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, usuario_id::text, persona_id::text "
                "FROM grupos_campanha WHERE ativo = TRUE"
            )
            return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


# ── Fila interleaved ───────────────────────────────────────────────────────────


def build_queue() -> list[dict]:
    """
    Monta fila interleaved: ordenada por score DESC, alternando grupos.
    Exclui produtos que já estão em send_queue com status ativo
    (pending, generating, ready, sending) para evitar concorrência com
    o worker de envio, e produtos que já constam em historico_envios.
    """
    history = get_send_history(GROUP_COOLDOWN_N)

    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT ps.id::text, ps.nome, ps.preco_original, "
                f"ps.preco_com_desconto, ps.percentual_desconto, "
                f"ps.percentual_comissao, ps.valor_comissao, "
                f"ps.avaliacao, ps.quantidade_vendida, ps.status, "
                f"ps.link_afiliado, ps.url_imagem, ps.criado_em, "
                f"ps.enviado_em, ps.grupo, ps.score "
                f"FROM {PRODUTOS_TABLE} ps "
                f"WHERE ps.status = 'aprovado' "
                f"  AND ps.score >= %s "
                f"  AND ps.grupo IS NOT NULL "
                f"  AND NOT EXISTS ( "
                f"      SELECT 1 FROM send_queue sq "
                f"      WHERE sq.product_id = ps.id "
                f"        AND sq.status NOT IN ('sent', 'failed') "
                f"  ) "
                f"  AND NOT EXISTS ( "
                f"      SELECT 1 FROM historico_envios h "
                f"      WHERE h.produto_id = ps.id "
                f"  ) "
                f"ORDER BY ps.score DESC",
                (MIN_SCORE,),
            )
            candidatos = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    if not candidatos:
        return []

    # Filtra grupos bloqueados pelo histórico de cooldown
    aptos = [p for p in candidatos if not is_group_blocked(p["grupo"], history)]

    # Se todos os grupos estiverem bloqueados, ignora o cooldown de grupo
    if not aptos:
        logger.info(
            "Todos os grupos estão bloqueados pelo cooldown — usando lista completa"
        )
        aptos = candidatos

    # Interleaving: alterna grupos para não enviar o mesmo consecutivamente
    fila: list[dict] = []
    restantes = list(aptos)  # já ordenado por score DESC

    while restantes:
        ultimo_grupo = fila[-1]["grupo"] if fila else None
        candidato = next(
            (p for p in restantes if p["grupo"] != ultimo_grupo),
            restantes[0],
        )
        fila.append(candidato)
        restantes.remove(candidato)

    return fila


# ── Enfileiramento na send_queue ───────────────────────────────────────────────


def enqueue_next_for_campaign(campaign: dict) -> bool:
    """
    Verifica se a campanha já tem itens ativos em send_queue.
    Se não tiver, seleciona o melhor produto disponível e insere em send_queue.

    Usa INSERT condicional (WHERE NOT EXISTS) para garantir atomicidade
    mesmo com múltiplas instâncias rodando simultaneamente — sem race condition.

    Retorna True se enfileirou um produto, False caso contrário.
    """
    campaign_id = campaign["id"]
    user_id     = campaign["usuario_id"]
    persona_id  = campaign["persona_id"]

    if persona_id is None:
        logger.debug("Campanha %s sem persona_id — pulando", campaign_id)
        return False

    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS total FROM send_queue "
                "WHERE campaign_id = %s::uuid "
                "  AND status NOT IN ('sent', 'failed')",
                (campaign_id,),
            )
            total_ativos = cur.fetchone()["total"]

        if total_ativos > 0:
            logger.debug(
                "Campanha %s já tem %d item(ns) ativo(s) na fila — pulando",
                campaign_id, total_ativos,
            )
            conn.close()
            return False
    except Exception:
        conn.close()
        raise

    # Busca o próximo produto da fila interleaved
    fila = build_queue()
    if not fila:
        logger.info("Fila vazia — nenhum produto disponível para campanha %s", campaign_id)
        conn.close()
        return False

    produto    = fila[0]
    produto_id = produto["id"]

    try:
        with conn.cursor() as cur:
            # INSERT atômico: só insere se não houver item ativo para este
            # produto na campanha (evita race condition entre instâncias paralelas)
            cur.execute(
                """
                INSERT INTO send_queue
                    (campaign_id, user_id, product_id, persona_id,
                     origin, status, scheduled_after, retry_count, criado_em)
                SELECT
                    %s::uuid, %s::uuid, %s::uuid, %s::uuid,
                    'auto', 'pending', NOW(), 0, NOW()
                WHERE NOT EXISTS (
                    SELECT 1 FROM send_queue sq
                    WHERE sq.campaign_id = %s::uuid
                      AND sq.product_id  = %s::uuid
                      AND sq.status NOT IN ('sent', 'failed')
                )
                """,
                (campaign_id, user_id, produto_id, persona_id,
                 campaign_id, produto_id),
            )
            inserted = cur.rowcount
        conn.commit()

        if inserted:
            logger.info(
                "Enfileirado produto '%s...' (score=%d, grupo=%s) para campanha %s",
                produto["nome"][:55], produto["score"] or 0, produto["grupo"], campaign_id,
            )
            return True
        else:
            logger.debug(
                "Produto %s já estava na fila da campanha %s (race condition evitada)",
                produto_id, campaign_id,
            )
            return False
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Ciclo principal ────────────────────────────────────────────────────────────


def run_once() -> dict:
    """
    Executa um ciclo completo:
      1. Verifica cooldown global
      2. Classifica e pontua produtos pendentes
      3. Para cada campanha ativa sem fila pendente, enfileia o melhor produto
    Retorna summary dict com contagens.
    """
    # 1. Cooldown global
    elapsed   = seconds_since_last_send()
    remaining = COOLDOWN_SECONDS - elapsed
    if remaining > 0:
        logger.info("Cooldown global ativo — %.0f s restantes", remaining)
        return {"status": "cooldown", "restantes_s": remaining}

    # 2. Classifica e pontua pendentes
    classify_and_score_pending()

    # 3. Enfileira para cada campanha ativa
    campanhas = get_active_campaigns()
    if not campanhas:
        logger.info("Nenhuma campanha ativa encontrada")
        return {"status": "ok", "enfileirados": 0, "campanhas": 0}

    enfileirados = 0
    for campanha in campanhas:
        try:
            if enqueue_next_for_campaign(campanha):
                enfileirados += 1
        except Exception as exc:
            logger.warning("Erro ao enfileirar para campanha %s: %s", campanha["id"], exc)

    logger.info(
        "Ciclo concluído: %d produto(s) enfileirado(s) em %d campanha(s)",
        enfileirados, len(campanhas),
    )
    return {"status": "ok", "enfileirados": enfileirados, "campanhas": len(campanhas)}


# ── Utilitário de inspeção ─────────────────────────────────────────────────────


def get_next_product() -> Optional[dict]:
    """
    Retorna o próximo produto da fila interleaved sem enfileirar.
    Uso: inspeção/debug. Para enfileirar, use run_once() ou enqueue_next_for_campaign().
    """
    classify_and_score_pending()
    fila = build_queue()
    if not fila:
        logger.info("Fila vazia — nenhum produto disponível")
        return None
    produto = fila[0]
    logger.info(
        "Próximo produto (preview): '%s...' | grupo=%s | score=%d",
        produto["nome"][:55], produto["grupo"], produto["score"] or 0,
    )
    return produto


# ── Entrypoint ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Smart Queue — fila inteligente de ofertas Shopee"
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help=f"Executa em loop contínuo (intervalo: {DAEMON_INTERVAL}s)",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Cria schema e grupos de exemplo, depois sai",
    )
    args = parser.parse_args()

    if args.setup:
        _setup_schema()
        conn = _get_conn()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM grupos_categoria")
            total = cur.fetchone()["total"]
        conn.close()

        if total == 0:
            exemplos = [
                ("Smartwatch",      ["smartwatch", "relógio inteligente", "smart watch", "smartband"]),
                ("Película",        ["película", "pelicula", "vidro temperado", "hidrogel", "cerâmica"]),
                ("Power Bank",      ["power bank", "carregador portátil", "bateria externa", "powerbank"]),
                ("Câmera",          ["câmera", "camera", "segurança", "wi-fi ip", "lâmpada wi-fi"]),
                ("Suporte Celular", ["suporte", "tripé", "suporte celular", "fixador", "para-brisa"]),
                ("Cartão Memória",  ["micro sd", "cartão memória", "sandisk", "memory card", "microsd"]),
                ("Acessórios",      ["pulseira", "capa", "capinha", "case", "rastreador", "airtag"]),
            ]
            for nome, kw in exemplos:
                add_group(nome, kw)
            print(f"✓ {len(exemplos)} grupos de exemplo criados")

        sys.exit(0)

    if args.daemon:
        logger.info("Iniciando modo daemon (intervalo: %ds)", DAEMON_INTERVAL)
        while True:
            try:
                result = run_once()
                logger.info("Resultado do ciclo: %s", result)
            except Exception as exc:
                logger.error("Erro no ciclo: %s", exc, exc_info=True)
            time.sleep(DAEMON_INTERVAL)
    else:
        # Execução única
        _setup_schema()
        result = run_once()
        print(json.dumps(
            {k: str(v) if not isinstance(v, (int, float, str, type(None), bool)) else v
             for k, v in result.items()},
            ensure_ascii=False, indent=2,
        ))