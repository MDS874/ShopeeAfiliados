"""
Módulo: modulos/classificador/feedback_clique.py
Responsabilidade: Feedback loop baseado em cliques e compras nos links afiliados.

Quando um usuário clica (peso=1) ou compra (peso=3) via link enviado, os
category_ids e tags do produto clicado reforçam o perfil da persona.

Os scores são persistidos diretamente no JSONB fetch_profile da persona:
  - fetch_profile["category_id_scores"]: {str(cat_id): float}
  - fetch_profile["categorias_interesse_score"]: {str(tag): float}

O SQLAlchemy detecta mutações em MutableDict automaticamente.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from app.nucleo.registrador import obter_logger

if TYPE_CHECKING:
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.classificador.feedback_clique")

_PESO_CLIQUE  = 1
_PESO_COMPRA  = 3
_STEP_CAT_ID  = 0.10   # incremento por category_id por evento
_STEP_TAG     = 0.05   # incremento por tag por evento
_SCORE_INICIAL_CAT = 1.0  # score base ao ver cat_id pela primeira vez
_SCORE_INICIAL_TAG = 0.0  # tags novas começam em 0 e precisam de reforço


def processar_feedback_clique(
    persona: "Persona",
    produto,
    acao: str,  # "clique" | "compra"
) -> None:
    """Reforça o perfil da persona com base nos atributos do produto clicado.

    Modifica ``persona.fetch_profile`` in-place; o chamador é responsável
    por persistir (sessão SQLAlchemy rastreia a mudança via MutableDict).

    Args:
        persona:  Objeto Persona da sessão ativa.
        produto:  Objeto ProdutoShopee com .categoria_ids e .tags.
        acao:     ``"clique"`` (peso 1) ou ``"compra"`` (peso 3).
    """
    peso = _PESO_COMPRA if acao == "compra" else _PESO_CLIQUE

    # Garantir estrutura básica do fetch_profile
    if not isinstance(persona.fetch_profile, dict):
        persona.fetch_profile = {}

    profile = persona.fetch_profile

    # ── Reforçar category_ids ──────────────────────────────────────────────
    cat_scores: dict[str, float] = profile.get("category_id_scores") or {}
    categoria_ids = getattr(produto, "categoria_ids", None) or []
    for cat_id in categoria_ids:
        key = str(cat_id)
        cat_scores[key] = cat_scores.get(key, _SCORE_INICIAL_CAT) + (_STEP_CAT_ID * peso)
    profile["category_id_scores"] = cat_scores

    # ── Reforçar tags ─────────────────────────────────────────────────────
    tag_scores: dict[str, float] = profile.get("categorias_interesse_score") or {}
    tags_produto = [
        t.strip().lower()
        for t in (getattr(produto, "tags", None) or [])
        if isinstance(t, str) and t.strip()
    ]
    cats_atuais = {c.lower() for c in (getattr(persona, "categorias_interesse", None) or [])}

    for tag in tags_produto:
        if tag not in cats_atuais:
            # Tag nova: só pontua, não é adicionada diretamente às categorias_interesse
            tag_scores[tag] = tag_scores.get(tag, _SCORE_INICIAL_TAG) + (_STEP_TAG * peso)
    profile["categorias_interesse_score"] = tag_scores

    # Marcar como modificado para o SQLAlchemy rastrear (MutableDict)
    # Reatribuir a chave de nível superior força o rastreamento
    persona.fetch_profile = dict(profile)

    logger.info(
        "Feedback de clique processado",
        extra={
            "persona_id": str(getattr(persona, "id", "?")),
            "produto_id": str(getattr(produto, "id", "?")),
            "acao": acao,
            "peso": peso,
            "categoria_ids_reforçados": len(categoria_ids),
            "tags_reforçadas": len(tags_produto),
        },
    )
