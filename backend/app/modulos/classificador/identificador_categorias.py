"""
Módulo: modulos/classificador/identificador_categorias.py
Responsabilidade: Identificação automática de categorias Shopee para personas via IA.

Fluxo de 3 etapas:
  1. Envia todas as categorias Nível 1 → Gemini retorna as relevantes para a persona
  2. Busca subcategorias (L2) das L1 selecionadas → Gemini filtra as relevantes
  3. Busca níveis 3 (L3) das L2 selecionadas → Gemini filtra os relevantes
  4. Monta lista de IDs finais no formato usado por fetch_category_ids
"""
import asyncio
import json
import logging

logger = logging.getLogger("afiliadoia.classificador.identificador_categorias")

_MODELOS_CANDIDATOS = ["gemini-2.5-flash", "gemini-2.0-flash"]

# Máximo de tentativas por modelo (para lidar com JSON truncado intermitente)
_MAX_TENTATIVAS_POR_MODELO = 2


# ─────────────────────────── Gemini helper ───────────────────────────

async def _chamar_gemini(prompt: str) -> dict:
    """Envia prompt ao Gemini e retorna o JSON parseado."""
    import google.generativeai as genai
    from app.nucleo.config import obter_configuracoes

    cfg = obter_configuracoes()
    genai.configure(api_key=cfg.gemini_api_key)

    ultimo_erro: Exception | None = None
    for model_name in _MODELOS_CANDIDATOS:
        for tentativa in range(1, _MAX_TENTATIVAS_POR_MODELO + 1):
            try:
                modelo = genai.GenerativeModel(
                    model_name=model_name,
                    generation_config={
                        "temperature": 0.1,
                        "max_output_tokens": 8192,
                        "response_mime_type": "application/json",
                    },
                )
                resposta = await asyncio.to_thread(modelo.generate_content, prompt)
                texto = (getattr(resposta, "text", "") or "").strip()
                if not texto:
                    raise ValueError("Gemini retornou resposta vazia")
                return json.loads(texto)
            except json.JSONDecodeError as exc:
                ultimo_erro = exc
                logger.warning(
                    "JSON inválido do Gemini modelo=%s tentativa=%d/%d: %s",
                    model_name, tentativa, _MAX_TENTATIVAS_POR_MODELO, exc,
                )
                # Tenta novamente com o mesmo modelo antes de avançar
            except Exception as exc:
                ultimo_erro = exc
                logger.warning("Falha Gemini modelo=%s: %s", model_name, exc)
                break  # Erro não-JSON: vai para o próximo modelo

    raise RuntimeError(f"Todos os modelos Gemini falharam. Último erro: {ultimo_erro}")


def _normalizar(nome: str) -> str:
    """Normaliza nome para comparação case-insensitive sem espaços extras."""
    return nome.strip().lower()


def _filtrar_validos(selecionados: list[str], disponiveis: list[str]) -> list[str]:
    """Retorna apenas os nomes da lista selecionados que existem em disponiveis (case-insensitive)."""
    mapa = {_normalizar(d): d for d in disponiveis}
    resultado = []
    vistos = set()
    for s in selecionados:
        chave = _normalizar(s)
        if chave in mapa and chave not in vistos:
            resultado.append(mapa[chave])
            vistos.add(chave)
    return resultado


# ─────────────────────────── Prompts ────────────────────────────────

def _prompt_nivel1(persona: dict, categorias: list[str]) -> str:
    lista = "\n".join(f"- {c}" for c in categorias)
    cats_interesse = ", ".join(persona.get("categorias_interesse") or []) or "Não informado"
    return f"""Você é especialista em categorização de produtos e-commerce brasileiro.
Analise o perfil de uma persona de marketing de afiliados e identifique quais categorias de produtos fazem sentido para ela.

## Perfil da Persona
Nome: {persona['nome']}
Descrição: {persona['descricao_perfil']}
Categorias de interesse declaradas: {cats_interesse}
Tom de voz: {persona.get('tom_de_voz') or 'Informal'}

## Categorias disponíveis (Nível 1 — categorias principais)
{lista}

## Tarefa
Selecione as categorias de Nível 1 que são relevantes para esta persona.
Critério: inclua se a persona compraria, se interessaria ou se relacionaria com produtos desta categoria — mesmo que indiretamente (ex: persona fitness inclui Roupas e Calçados, Esportes e Lazer, Saúde e Beleza).
Prefira inclusão: quando houver dúvida, inclua. Exclua apenas categorias que claramente não se aplicam (ex: perfil de beleza não inclui Ferramentas e Construção ou Automóveis).

Retorne APENAS este JSON (sem texto adicional):
{{"categorias": ["nome exato da categoria 1", "nome exato da categoria 2"]}}"""


def _prompt_nivel2(persona: dict, subs_por_categoria: dict[str, list[str]]) -> str:
    linhas = []
    for cat, subs in subs_por_categoria.items():
        linhas.append(f"\n**{cat}**:")
        for s in subs:
            linhas.append(f"  - {s}")
    lista = "\n".join(linhas)
    cats_interesse = ", ".join(persona.get("categorias_interesse") or []) or "Não informado"
    return f"""Você é especialista em categorização de produtos e-commerce brasileiro.
Refine a seleção de categorias para uma persona de marketing de afiliados.

## Perfil da Persona
Nome: {persona['nome']}
Descrição: {persona['descricao_perfil']}
Categorias de interesse: {cats_interesse}

## Subcategorias disponíveis (Nível 2, agrupadas por categoria principal)
{lista}

## Tarefa
Selecione as subcategorias (Nível 2) que são relevantes para esta persona.
Inclua todas as subcategorias onde a persona claramente compraria produtos.
Use o nome EXATO conforme listado acima.

Retorne APENAS este JSON (sem texto adicional):
{{"subcategorias": ["nome exato da subcategoria 1", "nome exato da subcategoria 2"]}}"""


def _prompt_nivel3(persona: dict, n3_por_subcategoria: dict[str, list[str]]) -> str:
    linhas = []
    for sub, ns in n3_por_subcategoria.items():
        linhas.append(f"\n**{sub}**:")
        for n in ns:
            linhas.append(f"  - {n}")
    lista = "\n".join(linhas)
    cats_interesse = ", ".join(persona.get("categorias_interesse") or []) or "Não informado"
    return f"""Você é especialista em categorização de produtos e-commerce brasileiro.
Faça a seleção final de categorias de nível 3 para uma persona de marketing de afiliados.

## Perfil da Persona
Nome: {persona['nome']}
Descrição: {persona['descricao_perfil']}
Categorias de interesse: {cats_interesse}

## Categorias Nível 3 disponíveis (agrupadas por subcategoria)
{lista}

## Tarefa
Selecione os níveis 3 relevantes para esta persona.
Se quase todos os itens de uma subcategoria são relevantes, selecione todos.
Se apenas alguns são relevantes, selecione apenas esses.
Se nenhum item de uma subcategoria é relevante, não selecione nenhum dela.
Use o nome EXATO conforme listado acima.

Retorne APENAS este JSON (sem texto adicional):
{{"niveis3": ["nome exato do nível 3 A", "nome exato do nível 3 B"]}}"""


# ─────────────────────────── Função principal ────────────────────────

async def identificar_categorias_ia(persona: dict, sessao) -> dict:
    """
    Executa o fluxo de 3 etapas para identificar categorias Shopee relevantes via Gemini.

    Args:
        persona: dicionário com keys: nome, descricao_perfil, categorias_interesse, tom_de_voz
        sessao: AsyncSession do SQLAlchemy

    Returns:
        {
          "category_ids": list[int],   # IDs no formato fetch_category_ids
          "total": int,
          "categorias_l1": list[str],
          "subcategorias_l2": list[str],
          "niveis3_l3": list[str],
        }
    """
    from sqlalchemy import select
    from app.modelos.categoria_shopee import (
        CategoriaShopee,
        SubCategoriaShopee,
        Nivel3CategoriaShopee,
    )

    # ─── ETAPA 1: Nível 1 ──────────────────────────────────────────────────
    res_l1 = await sessao.execute(
        select(CategoriaShopee).order_by(CategoriaShopee.categoria)
    )
    todas_l1 = res_l1.scalars().all()
    nomes_l1 = [c.categoria for c in todas_l1]

    logger.info("Etapa 1: enviando %d categorias L1 ao Gemini", len(nomes_l1))
    resp1 = await _chamar_gemini(_prompt_nivel1(persona, nomes_l1))
    selecionadas_l1 = _filtrar_validos(resp1.get("categorias") or [], nomes_l1)
    logger.info("Etapa 1 concluída: %d L1 selecionadas: %s", len(selecionadas_l1), selecionadas_l1)

    if not selecionadas_l1:
        return {
            "category_ids": [],
            "total": 0,
            "categorias_l1": [],
            "subcategorias_l2": [],
            "niveis3_l3": [],
        }

    # ─── ETAPA 2: Nível 2 ──────────────────────────────────────────────────
    ids_l1_selecionadas = [c.id for c in todas_l1 if c.categoria in selecionadas_l1]

    res_l2 = await sessao.execute(
        select(SubCategoriaShopee)
        .where(SubCategoriaShopee.idcategoria.in_(ids_l1_selecionadas))
        .order_by(SubCategoriaShopee.subcategoria)
    )
    todas_l2 = res_l2.scalars().all()
    nomes_l2 = [s.subcategoria for s in todas_l2]

    if not todas_l2:
        # Categorias L1 sem subcategorias → retorna IDs das L1
        ids_finais = ids_l1_selecionadas
        return {
            "category_ids": ids_finais,
            "total": len(ids_finais),
            "categorias_l1": selecionadas_l1,
            "subcategorias_l2": [],
            "niveis3_l3": [],
        }

    # Agrupar por categoria para o prompt
    l1_por_id = {c.id: c.categoria for c in todas_l1}
    subs_por_categoria: dict[str, list[str]] = {}
    for sub in todas_l2:
        cat_nome = l1_por_id.get(sub.idcategoria, "?")
        subs_por_categoria.setdefault(cat_nome, []).append(sub.subcategoria)

    logger.info("Etapa 2: enviando %d subcategorias L2 ao Gemini", len(todas_l2))
    resp2 = await _chamar_gemini(_prompt_nivel2(persona, subs_por_categoria))
    selecionadas_l2 = _filtrar_validos(resp2.get("subcategorias") or [], nomes_l2)
    logger.info("Etapa 2 concluída: %d L2 selecionadas", len(selecionadas_l2))

    if not selecionadas_l2:
        # Fallback: sem subcategorias → usar IDs das L1
        return {
            "category_ids": ids_l1_selecionadas,
            "total": len(ids_l1_selecionadas),
            "categorias_l1": selecionadas_l1,
            "subcategorias_l2": [],
            "niveis3_l3": [],
        }

    # ─── ETAPA 3: Nível 3 ──────────────────────────────────────────────────
    ids_l2_selecionadas = [s.id for s in todas_l2 if s.subcategoria in selecionadas_l2]

    res_l3 = await sessao.execute(
        select(Nivel3CategoriaShopee)
        .where(Nivel3CategoriaShopee.idsubcategoria.in_(ids_l2_selecionadas))
        .order_by(Nivel3CategoriaShopee.nivel3)
    )
    todos_l3 = res_l3.scalars().all()
    nomes_l3 = [n.nivel3 for n in todos_l3]

    # IDs de L2 que não têm filhos L3
    ids_l2_com_l3 = {n.idsubcategoria for n in todos_l3}
    ids_l2_sem_l3 = [sid for sid in ids_l2_selecionadas if sid not in ids_l2_com_l3]

    if not todos_l3:
        # Sem L3 → retornar IDs das L2 selecionadas
        return {
            "category_ids": ids_l2_selecionadas,
            "total": len(ids_l2_selecionadas),
            "categorias_l1": selecionadas_l1,
            "subcategorias_l2": selecionadas_l2,
            "niveis3_l3": [],
        }

    # Agrupar L3 por subcategoria para o prompt
    l2_por_id = {s.id: s.subcategoria for s in todas_l2}
    n3_por_subcategoria: dict[str, list[str]] = {}
    for n3 in todos_l3:
        sub_nome = l2_por_id.get(n3.idsubcategoria, "?")
        n3_por_subcategoria.setdefault(sub_nome, []).append(n3.nivel3)

    logger.info("Etapa 3: enviando %d níveis 3 ao Gemini", len(todos_l3))
    resp3 = await _chamar_gemini(_prompt_nivel3(persona, n3_por_subcategoria))
    selecionadas_l3 = _filtrar_validos(resp3.get("niveis3") or [], nomes_l3)
    logger.info("Etapa 3 concluída: %d L3 selecionados", len(selecionadas_l3))

    # ─── Montagem dos IDs finais ────────────────────────────────────────────
    # IDs L3 selecionados pela IA
    set_selecionadas_l3 = set(selecionadas_l3)
    ids_l3_finais = [n.id for n in todos_l3 if n.nivel3 in set_selecionadas_l3]

    # L2 com filhos L3 onde a IA não selecionou NENHUM L3 específico →
    # fallback: incluir TODOS os L3 desta L2 (evita usar IDs de L2 que colidem
    # numericamente com IDs de L1 no mapa plano do frontend)
    ids_l3_fallback: list[int] = []
    for sid in ids_l2_selecionadas:
        if sid in ids_l2_com_l3:
            tem_l3_selecionado = any(
                n.idsubcategoria == sid and n.nivel3 in set_selecionadas_l3
                for n in todos_l3
            )
            if not tem_l3_selecionado:
                ids_l3_fallback.extend(n.id for n in todos_l3 if n.idsubcategoria == sid)

    ids_finais = list(set(ids_l3_finais + ids_l2_sem_l3 + ids_l3_fallback))

    return {
        "category_ids": ids_finais,
        "total": len(ids_finais),
        "categorias_l1": selecionadas_l1,
        "subcategorias_l2": selecionadas_l2,
        "niveis3_l3": selecionadas_l3,
    }
