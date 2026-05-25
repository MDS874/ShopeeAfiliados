"""Pré-filtro de associação Produto × Persona antes da IA.

Regras centrais:
- effective_min_commission = max(persona.min_comissao, fetch_profile.min_commission)
- Matching por categoria externa (IDs) e tags internas
- Gate opcional por keywords no nome
- Estratégia de decisão: estrita (AND) ou flexível (OR ponderado)
"""
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable

from app.nucleo.registrador import obter_logger

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.classificador.pre_filtro")

# Remove pontuação de borda (ex.: "Academia." → "academia", "fitness!" → "fitness")
_RE_BORDA_PUNCT = re.compile(r"^[^\w]+|[^\w]+$")


@dataclass
class ResultadoPreFiltro:
    enviar_para_ia: bool
    motivo: str
    min_comissao_efetiva: float
    comissao_produto: float
    match_external_ids: bool
    match_internal_tags: bool
    keyword_match: bool
    score: float
    keyword_match_ratio: float = 0.0
    detalhes: str | None = None


def _normalizar_tag(v: str) -> str:
    """Lowercase, remove pontuação de borda e normaliza espaços internos."""
    v = _RE_BORDA_PUNCT.sub("", v.strip().lower())
    return " ".join(v.split())


def _para_set_lower(valores: Iterable[str] | None) -> set[str]:
    if not valores:
        return set()
    return {_normalizar_tag(v) for v in valores if isinstance(v, str) and v.strip()}


def _tags_intersectam(tags_a: set[str], tags_b: set[str]) -> bool:
    """True se qualquer tag de 'a' ocorrer como palavra inteira em qualquer tag de 'b'
    (ou vice-versa), usando word-boundary (\\b).

    Evita falsos positivos como 'casa' batendo em 'casaco'.
    Tags compostas continuam funcionando: 'fitness' casa com 'gadgets e tecnologia fitness'.
    """
    for a in tags_a:
        a_pattern = re.compile(r"\b" + re.escape(a) + r"\b")
        for b in tags_b:
            if a_pattern.search(b) or re.search(r"\b" + re.escape(b) + r"\b", a):
                return True
    return False


def _normalizar_fetch_profile(persona: "Persona") -> dict:
    if isinstance(persona.fetch_profile, dict):
        return persona.fetch_profile
    return {}


def _extrair_categoria_ids_produto(produto) -> set[int]:
    """Extrai todos os IDs de categoria do produto (campo categoria_ids ou fallback para categoria)."""
    ids: set[int] = set()
    # Preferir campo com todos os IDs retornados pela Shopee
    categoria_ids = getattr(produto, "categoria_ids", None)
    if categoria_ids:
        for c in categoria_ids:
            try:
                ids.add(int(c))
            except (TypeError, ValueError):
                pass
    # Fallback para campo legado (apenas primeiro ID)
    if not ids:
        categoria = getattr(produto, "categoria", None)
        if categoria is not None:
            try:
                ids.add(int(categoria))
            except (TypeError, ValueError):
                pass
    return ids


def _keywords_no_nome(nome_produto: str, keywords: list[str]) -> bool:
    """Mantido por compatibilidade. Use _keyword_ratio para lógica de ratio."""
    return _keyword_ratio(nome_produto, keywords) >= 1.0


def _keyword_ratio(nome_produto: str, keywords: list[str]) -> float:
    """Retorna a proporção de keywords encontradas no nome do produto (0.0 – 1.0)."""
    if not keywords:
        return 1.0
    nome = (nome_produto or "").lower()
    palavras = [k.strip().lower() for k in keywords if isinstance(k, str) and k.strip()]
    if not palavras:
        return 1.0
    matches = sum(1 for p in palavras if p in nome)
    return matches / len(palavras)


def _min_comissao_efetiva(persona: "Persona") -> float:
    base = float(getattr(persona, "min_comissao", 0.0) or 0.0)
    profile = _normalizar_fetch_profile(persona)
    override = profile.get("min_commission")
    if override is None:
        return base
    try:
        return max(base, float(override))
    except (TypeError, ValueError):
        return base


def pre_filtrar_produto_persona(
    produto,
    persona: "Persona",
    estrategia: str = "flexivel",
) -> ResultadoPreFiltro:
    """
    Decide se o par Produto×Persona deve seguir para IA.

    estratégia:
      - "estrita": exige ambos os matches quando ambos filtros existem
      - "flexivel": OR ponderado com score
    """
    if not persona.ativa:
        return ResultadoPreFiltro(False, "persona_inativa", 0.0, 0.0, False, False, False, 0.0)

    min_efetiva = _min_comissao_efetiva(persona)
    comissao_produto = float(getattr(produto, "percentual_comissao", 0.0) or 0.0)
    if comissao_produto < min_efetiva:
        return ResultadoPreFiltro(
            False,
            "pre_rejected_commission",
            min_efetiva,
            comissao_produto,
            False,
            False,
            False,
            0.0,
        )

    profile = _normalizar_fetch_profile(persona)
    categoria_ids_profile = {
        int(cid) for cid in (profile.get("category_ids") or []) if str(cid).strip()
    }

    # ── Match externo: canônico (preferido) ou Shopee IDs (fallback) ──────────
    produto_canonical_id = getattr(produto, "categoria_canonica_id", None)
    if produto_canonical_id is not None:
        # Sistema canônico: IDs < 10000 (1–9999)
        match_external = bool(categoria_ids_profile and int(produto_canonical_id) in categoria_ids_profile)
    else:
        # Fallback legado: interseção direta de IDs Shopee
        produto_ids = _extrair_categoria_ids_produto(produto)
        match_external = bool(categoria_ids_profile and (categoria_ids_profile & produto_ids))

    tags_persona = _para_set_lower(getattr(persona, "categorias_interesse", []) or [])
    tags_produto = _para_set_lower(getattr(produto, "tags", []) or [])
    # Substring match: 'fitness' casa com 'gadgets e tecnologia fitness', etc.
    match_internal = bool(tags_persona and tags_produto and _tags_intersectam(tags_persona, tags_produto))
    # Fallback: alguma tag da persona (≥4 chars) aparece como palavra inteira no nome do produto
    # Ex.: persona tem 'academia' e o produto chama 'Roupa de Academia Treinos'
    # Word-boundary evita 'casa' bater em 'casaco'
    if not match_internal and tags_persona:
        nome_lower = (getattr(produto, "nome", "") or "").lower()
        match_internal = any(
            re.search(r"\b" + re.escape(t) + r"\b", nome_lower)
            for t in tags_persona if len(t) >= 4
        )

    if estrategia == "estrita":
        if categoria_ids_profile:
            categoria_ok = match_external and match_internal
        else:
            categoria_ok = match_internal

        if not categoria_ok:
            return ResultadoPreFiltro(
                False,
                "pre_rejected_category",
                min_efetiva,
                comissao_produto,
                match_external,
                match_internal,
                False,
                0.0,
            )

        return ResultadoPreFiltro(
            True,
            "pre_approved_for_ia",
            min_efetiva,
            comissao_produto,
            match_external,
            match_internal,
            False,
            1.0,
        )

    score = 0.0
    if match_external:
        score += 0.55
    if match_internal:
        score += 0.35

    # Threshold adaptativo por persona (default 0.45).
    threshold = float(getattr(persona, "pre_filter_threshold", None) or 0.45)
    if round(score, 2) < threshold:
        return ResultadoPreFiltro(
            False,
            "pre_rejected_category",
            min_efetiva,
            comissao_produto,
            match_external,
            match_internal,
            False,
            round(score, 2),
            detalhes=f"score={round(score, 2)} < threshold={threshold}",
        )

    return ResultadoPreFiltro(
        True,
        "pre_approved_for_ia",
        min_efetiva,
        comissao_produto,
        match_external,
        match_internal,
        False,
        round(score, 2),
    )


def filtrar_personas_relevantes(
    oferta: "Oferta",
    personas: list["Persona"],
) -> list["Persona"]:
    """
    Filtra personas que têm ao menos uma categoria em comum com a oferta.
    Esta função é usada ANTES de chamar o Gemini para reduzir custos de API.

    Args:
        oferta: Oferta capturada pelo scraper
        personas: Lista de personas ativas do usuário

    Returns:
        Subset de personas com ao menos uma categoria relevante para a oferta.
        Personas com zero categorias em comum são descartadas silenciosamente.

    Implementação: Fase 4
    """
    personas_relevantes = []
    categorias_oferta = {c.lower() for c in oferta.categorias}

    for persona in personas:
        if not persona.ativa:
            continue

        categorias_persona = {c.lower() for c in persona.categorias_interesse}
        intersecao = categorias_oferta & categorias_persona

        if intersecao:
            logger.debug(
                "Persona relevante encontrada",
                extra={
                    "persona_id": str(persona.id),
                    "oferta_id": str(oferta.id),
                    "intersecao": list(intersecao),
                },
            )
            personas_relevantes.append(persona)
        else:
            logger.debug(
                "Persona descartada pelo pré-filtro",
                extra={
                    "persona_id": str(persona.id),
                    "oferta_id": str(oferta.id),
                },
            )

    return personas_relevantes


# ── Threshold adaptativo ──────────────────────────────────────────────────────

_THRESHOLD_MIN = 0.25
_THRESHOLD_MAX = 0.65
_STEP_RELAXAR  = 0.03  # pré-filtro teria bloqueado o que a IA aprovou → relaxar
_STEP_APERTAR  = 0.02  # pré-filtro deixou passar o que a IA rejeitou → apertar


def ajustar_threshold_persona(persona, pre_score: float, ia_aprovou: bool) -> bool:
    """Ajusta ``persona.pre_filter_threshold`` com base no resultado da IA.

    Chamada pelo worker_ai após cada análise de IA.
    Modifica o atributo em memória; o chamador é responsável por persistir
    (o SQLAlchemy rastreia a mudança automaticamente dentro da sessão).

    Returns:
        True se o threshold foi alterado, False se não houve ajuste necessário.
    """
    threshold_atual = float(getattr(persona, "pre_filter_threshold", None) or 0.45)

    if ia_aprovou and pre_score < threshold_atual:
        # Pré-filtro teria bloqueado algo que a IA aprovou → relaxar
        novo = max(_THRESHOLD_MIN, threshold_atual - _STEP_RELAXAR)
    elif not ia_aprovou and pre_score >= threshold_atual:
        # Pré-filtro deixou passar algo que a IA rejeitou → apertar
        novo = min(_THRESHOLD_MAX, threshold_atual + _STEP_APERTAR)
    else:
        return False

    novo = round(novo, 4)
    persona.pre_filter_threshold = novo
    logger.info(
        "Threshold adaptativo ajustado",
        extra={
            "persona_id": str(getattr(persona, "id", "?")),
            "threshold_anterior": threshold_atual,
            "threshold_novo": novo,
            "pre_score": pre_score,
            "ia_aprovou": ia_aprovou,
        },
    )
    return True


# ── Graduação do resultado ────────────────────────────────────────────────────

def classificar_resultado(pontuacao_ia: float) -> str:
    """Converte pontuação numérica da IA em status graduado de 4 níveis.

    Returns:
        ``"aprovado_alto"``   — pontuacao >= 7.5 → envia imediatamente
        ``"aprovado_medio"``  — pontuacao >= 5.0 → envia no próximo ciclo
        ``"aprovado_baixo"``  — pontuacao >= 3.5 → acumula batch semanal
        ``"rejeitado_ia"``    — pontuacao < 3.5
    """
    if pontuacao_ia >= 7.5:
        return "aprovado_alto"
    elif pontuacao_ia >= 5.0:
        return "aprovado_medio"
    elif pontuacao_ia >= 3.5:
        return "aprovado_baixo"
    return "rejeitado_ia"


_PRIORIDADE_ENVIO: dict[str, int] = {
    "aprovado_alto":  10,
    "aprovado_medio":  5,
    "aprovado_baixo":  1,
    "rejeitado_ia":    0,
}


# ── Deduplicação de análises entre personas similares ────────────────────────

_JACCARD_THRESHOLD_DEFAULT = 0.80


def personas_similares(
    persona_a: "Persona",
    persona_b: "Persona",
    threshold: float = _JACCARD_THRESHOLD_DEFAULT,
) -> bool:
    """Retorna True se o Jaccard de category_ids for >= threshold.

    Personas sem category_ids configurados nunca são consideradas similares
    (não há base de comparação suficiente).
    """
    profile_a = persona_a.fetch_profile or {} if isinstance(persona_a.fetch_profile, dict) else {}
    profile_b = persona_b.fetch_profile or {} if isinstance(persona_b.fetch_profile, dict) else {}

    ids_a: set[int] = set()
    ids_b: set[int] = set()
    for cid in (profile_a.get("category_ids") or []):
        try:
            ids_a.add(int(cid))
        except (TypeError, ValueError):
            pass
    for cid in (profile_b.get("category_ids") or []):
        try:
            ids_b.add(int(cid))
        except (TypeError, ValueError):
            pass

    if not ids_a or not ids_b:
        return False

    jaccard = len(ids_a & ids_b) / len(ids_a | ids_b)
    return jaccard >= threshold


def agrupar_personas_por_similaridade(
    personas: list["Persona"],
    threshold: float = _JACCARD_THRESHOLD_DEFAULT,
) -> list[list["Persona"]]:
    """Agrupa personas por similaridade de category_ids (Jaccard >= threshold).

    Retorna lista de grupos, onde o primeiro elemento de cada grupo é a
    persona "representante" (a que será enviada ao Gemini).

    Complexidade: O(n²) — aceitável para o número típico de personas por usuário (≤20).

    Example:
        grupos = agrupar_personas_por_similaridade(personas)
        for grupo in grupos:
            representante = grupo[0]
            resultado_ia = classificar(produto, representante)
            for persona in grupo:
                salvar_analise(produto, persona, resultado_ia, representante.id)
    """
    if not personas:
        return []

    visitados: set = set()
    grupos: list[list["Persona"]] = []

    for i, p in enumerate(personas):
        if id(p) in visitados:
            continue
        grupo = [p]
        visitados.add(id(p))

        for q in personas[i + 1:]:
            if id(q) not in visitados and personas_similares(p, q, threshold):
                grupo.append(q)
                visitados.add(id(q))

        grupos.append(grupo)

    return grupos
