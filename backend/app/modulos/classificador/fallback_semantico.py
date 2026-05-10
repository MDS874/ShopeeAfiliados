"""
Módulo: modulos/classificador/fallback_semantico.py
Responsabilidade: Fallback semântico para produtos que não passaram no pré-filtro
de nenhuma persona.

Usa TF-IDF + similaridade de cosseno (scikit-learn) como motor semântico leve,
sem dependência de GPU ou modelo de embedding externo.

Fluxo de uso (chamado em worker_ai/tasks.py após o loop de personas):
    candidatas = fallback_semantico(produto, personas_sem_match)
    for persona, score in candidatas:
        enviar_para_ia(produto, persona, flags={"match_type": "semantic_fallback",
                                                "semantic_score": score})
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from app.nucleo.registrador import obter_logger

if TYPE_CHECKING:
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.classificador.fallback_semantico")

_THRESHOLD_SEMANTICO = 0.55
_MAX_CANDIDATAS = 3


def _texto_produto(produto) -> str:
    """Texto representativo do produto para vetorização."""
    nome = (getattr(produto, "nome", "") or "").strip()
    tags = " ".join(getattr(produto, "tags", []) or [])
    return f"{nome} {tags}".strip()


def _texto_persona(persona: "Persona") -> str:
    """Texto representativo da persona para vetorização."""
    cats = " ".join(getattr(persona, "categorias_interesse", []) or [])
    profile = getattr(persona, "fetch_profile", None) or {}
    keywords = " ".join(profile.get("keywords") or [])
    return f"{cats} {keywords}".strip()


def calcular_similaridade_semantica(texto_a: str, texto_b: str) -> float:
    """
    Retorna similaridade de cosseno TF-IDF entre dois textos (0.0–1.0).
    Retorna 0.0 se qualquer texto estiver vazio ou scikit-learn não estiver disponível.
    """
    if not texto_a or not texto_b:
        return 0.0
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
    except ImportError:
        logger.warning(
            "scikit-learn não instalado — fallback semântico desativado. "
            "Adicione 'scikit-learn' ao requirements.txt para ativá-lo."
        )
        return 0.0

    try:
        vec = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1)
        matriz = vec.fit_transform([texto_a, texto_b])
        score = float(cosine_similarity(matriz[0:1], matriz[1:2])[0][0])
        return round(score, 4)
    except Exception as exc:
        logger.debug(f"Erro ao calcular similaridade semântica: {exc}")
        return 0.0


def fallback_semantico(
    produto,
    personas: list["Persona"],
    threshold: float = _THRESHOLD_SEMANTICO,
    max_candidatas: int = _MAX_CANDIDATAS,
) -> list[tuple["Persona", float]]:
    """
    Retorna até `max_candidatas` personas ordenadas por score semântico decrescente,
    filtrando por `threshold`.

    Chamado SOMENTE quando nenhuma persona passou no pré-filtro normal para
    o produto — evita sobrepor análises já agendadas.

    Args:
        produto: Objeto ProdutoShopee (ou duck-type com .nome e .tags).
        personas: Lista de personas candidatas (já sem match no pré-filtro).
        threshold: Score mínimo para considerar como candidata (default 0.55).
        max_candidatas: Limite de personas retornadas (default 3).

    Returns:
        Lista de tuplas (persona, score_semantico) ordenada por score desc.
    """
    texto_prod = _texto_produto(produto)
    if not texto_prod:
        return []

    candidatas: list[tuple["Persona", float]] = []
    for persona in personas:
        texto_per = _texto_persona(persona)
        if not texto_per:
            continue
        score = calcular_similaridade_semantica(texto_prod, texto_per)
        if score >= threshold:
            candidatas.append((persona, score))
            logger.debug(
                "Fallback semântico: candidata encontrada",
                extra={
                    "persona_id": str(getattr(persona, "id", "?")),
                    "score_semantico": score,
                    "produto_nome": getattr(produto, "nome", "?"),
                },
            )

    candidatas.sort(key=lambda x: -x[1])
    return candidatas[:max_candidatas]
