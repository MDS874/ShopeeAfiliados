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


def _normalizar_tag(v: str) -> str:
    """Lowercase, remove pontuação de borda e normaliza espaços internos."""
    v = _RE_BORDA_PUNCT.sub("", v.strip().lower())
    return " ".join(v.split())


def _para_set_lower(valores: Iterable[str] | None) -> set[str]:
    if not valores:
        return set()
    return {_normalizar_tag(v) for v in valores if isinstance(v, str) and v.strip()}


def _tags_intersectam(tags_a: set[str], tags_b: set[str]) -> bool:
    """True se qualquer tag de 'a' for substring de qualquer tag de 'b' (ou vice-versa).

    Isso garante que tags compostas (ex: 'gadgets e tecnologia fitness') casem
    com tags simples do produto (ex: 'fitness'), e vice-versa.
    """
    for a in tags_a:
        for b in tags_b:
            if a in b or b in a:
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
    if not keywords:
        return True
    nome = (nome_produto or "").lower()
    palavras = [k.strip().lower() for k in keywords if isinstance(k, str) and k.strip()]
    if not palavras:
        return True
    # Keywords obrigatórias: todas devem aparecer
    return all(p in nome for p in palavras)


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
    produto_ids = _extrair_categoria_ids_produto(produto)
    match_external = bool(categoria_ids_profile and (categoria_ids_profile & produto_ids))

    tags_persona = _para_set_lower(getattr(persona, "categorias_interesse", []) or [])
    tags_produto = _para_set_lower(getattr(produto, "tags", []) or [])
    # Substring match: 'fitness' casa com 'gadgets e tecnologia fitness', etc.
    match_internal = bool(tags_persona and tags_produto and _tags_intersectam(tags_persona, tags_produto))
    # Fallback: alguma tag da persona (≥4 chars) aparece no nome do produto
    # Ex.: persona tem 'academia' e o produto chama 'Roupa de Academia Treinos'
    if not match_internal and tags_persona:
        nome_lower = (getattr(produto, "nome", "") or "").lower()
        match_internal = any(t in nome_lower for t in tags_persona if len(t) >= 4)

    keywords = profile.get("keywords") or []
    keyword_match = _keywords_no_nome(getattr(produto, "nome", ""), keywords)
    if not keyword_match:
        return ResultadoPreFiltro(
            False,
            "pre_rejected_keywords",
            min_efetiva,
            comissao_produto,
            match_external,
            match_internal,
            False,
            0.0,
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
                True,
                0.0,
            )

        return ResultadoPreFiltro(
            True,
            "pre_approved_for_ia",
            min_efetiva,
            comissao_produto,
            match_external,
            match_internal,
            True,
            1.0,
        )

    score = 0.0
    if match_external:
        score += 0.55
    if match_internal:
        score += 0.35
    if keyword_match:
        score += 0.10

    # Threshold: 0.45 permite match_internal+keyword_match (tag/nome) sem category_ids,
    # mas bloqueia keyword_match isolado (0.10) para evitar falsos positivos.
    # Usa round() na comparação para evitar erros de ponto flutuante (0.35+0.10 = 0.4499...)
    if round(score, 2) < 0.45:
        return ResultadoPreFiltro(
            False,
            "pre_rejected_category",
            min_efetiva,
            comissao_produto,
            match_external,
            match_internal,
            True,
            round(score, 2),
        )

    return ResultadoPreFiltro(
        True,
        "pre_approved_for_ia",
        min_efetiva,
        comissao_produto,
        match_external,
        match_internal,
        True,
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
