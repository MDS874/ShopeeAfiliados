"""
MÃ³dulo: modulos/classificador/identificador_categorias.py
Responsabilidade: IdentificaÃ§Ã£o automÃ¡tica de categorias canÃ´nicas para personas via IA.

Fluxo em 2 etapas (store-agnostic, usa taxonomia canÃ´nica prÃ³pria):
  1. Envia as 16 macrocategorias â†’ Gemini seleciona as relevantes
  2. Envia as folhas das macros selecionadas â†’ Gemini filtra as mais especÃ­ficas
  3. Retorna IDs canÃ´nicos das folhas selecionadas
"""
import asyncio
import json
import logging

logger = logging.getLogger("afiliadoia.classificador.identificador_categorias")

_MODELOS_CANDIDATOS = ["gemini-2.5-flash", "gemini-2.0-flash"]

# MÃ¡ximo de tentativas por modelo (para lidar com JSON truncado intermitente)
_MAX_TENTATIVAS_POR_MODELO = 2


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ Gemini helper â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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
                    "JSON invÃ¡lido do Gemini modelo=%s tentativa=%d/%d: %s",
                    model_name, tentativa, _MAX_TENTATIVAS_POR_MODELO, exc,
                )
                # Tenta novamente com o mesmo modelo antes de avanÃ§ar
            except Exception as exc:
                ultimo_erro = exc
                logger.warning("Falha Gemini modelo=%s: %s", model_name, exc)
                break  # Erro nÃ£o-JSON: vai para o prÃ³ximo modelo

    raise RuntimeError(f"Todos os modelos Gemini falharam. Ãšltimo erro: {ultimo_erro}")


def _normalizar(nome: str) -> str:
    """Normaliza nome para comparaÃ§Ã£o case-insensitive sem espaÃ§os extras."""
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


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ Prompts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _prompt_macros(persona: dict, macros: list[str]) -> str:
    lista = "\n".join(f"- {m}" for m in macros)
    cats = ", ".join(persona.get("categorias_interesse") or []) or "NÃ£o informado"
    return f"""VocÃª Ã© especialista em e-commerce brasileiro e marketing de afiliados.
Analise o perfil de uma persona e identifique quais macrocategorias de produtos sÃ£o relevantes.

## Perfil da Persona
Nome: {persona['nome']}
DescriÃ§Ã£o: {persona['descricao_perfil']}
Categorias de interesse declaradas: {cats}

## Macrocategorias disponÃ­veis
{lista}

## Tarefa
Selecione as macrocategorias relevantes para esta persona.
Inclua quando hÃ¡ relaÃ§Ã£o direta OU indireta (ex: persona fitness inclui Moda Esportiva, SaÃºde e Bem-estar, Tecnologia).
Exclua apenas categorias que claramente nÃ£o se aplicam.
Use o nome EXATO conforme listado.

Retorne APENAS este JSON:
{{"macros": ["nome exato 1", "nome exato 2"]}}"""


def _prompt_folhas(persona: dict, folhas_por_macro: dict[str, list[str]]) -> str:
    linhas = []
    for macro, folhas in folhas_por_macro.items():
        linhas.append(f"\n**{macro}**:")
        for f in folhas:
            linhas.append(f"  - {f}")
    lista = "\n".join(linhas)
    cats = ", ".join(persona.get("categorias_interesse") or []) or "NÃ£o informado"
    return f"""VocÃª Ã© especialista em e-commerce brasileiro e marketing de afiliados.
Refine a seleÃ§Ã£o de categorias para uma persona de marketing de afiliados.

## Perfil da Persona
Nome: {persona['nome']}
DescriÃ§Ã£o: {persona['descricao_perfil']}
Categorias de interesse: {cats}

## Categorias disponÃ­veis (agrupadas por macrocategoria)
{lista}

## Tarefa
Selecione as categorias especÃ­ficas que esta persona realmente compraria ou se interessaria.
Se quase todas as categorias de uma macro sÃ£o relevantes, inclua todas.
Use o nome EXATO conforme listado.

Retorne APENAS este JSON:
{{"categorias": ["nome exato 1", "nome exato 2"]}}"""


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ FunÃ§Ã£o principal â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def identificar_categorias_ia(persona: dict, sessao) -> dict:
    """
    Executa o fluxo em 2 etapas para identificar categorias canÃ´nicas via Gemini.

    Args:
        persona: dicionÃ¡rio com keys: nome, descricao_perfil, categorias_interesse
        sessao: AsyncSession do SQLAlchemy

    Returns:
        {
          "category_ids": list[int],   # IDs canÃ´nicos das folhas selecionadas
          "total": int,
          "macros": list[str],
          "categorias": list[str],
        }
    """
    from sqlalchemy import select
    from app.modelos.categoria import Categoria

    # â”€â”€â”€ ETAPA 1: Macros â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    res_macros = await sessao.execute(
        select(Categoria)
        .where(Categoria.parent_id.is_(None))
        .order_by(Categoria.ordem, Categoria.nome)
    )
    todas_macros = res_macros.scalars().all()
    nomes_macros = [m.nome for m in todas_macros]

    logger.info("Etapa 1: enviando %d macros ao Gemini", len(nomes_macros))
    resp1 = await _chamar_gemini(_prompt_macros(persona, nomes_macros))
    selecionadas_macros = _filtrar_validos(resp1.get("macros") or [], nomes_macros)
    logger.info("Etapa 1 concluÃ­da: %d macros: %s", len(selecionadas_macros), selecionadas_macros)

    if not selecionadas_macros:
        return {"category_ids": [], "total": 0, "macros": [], "categorias": []}

    # â”€â”€â”€ ETAPA 2: Folhas â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    ids_macros = [m.id for m in todas_macros if m.nome in selecionadas_macros]

    res_folhas = await sessao.execute(
        select(Categoria)
        .where(Categoria.parent_id.in_(ids_macros))
        .order_by(Categoria.parent_id, Categoria.ordem, Categoria.nome)
    )
    todas_folhas = res_folhas.scalars().all()
    nomes_folhas = [f.nome for f in todas_folhas]

    if not todas_folhas:
        return {
            "category_ids": ids_macros,
            "total": len(ids_macros),
            "macros": selecionadas_macros,
            "categorias": [],
        }

    macro_por_id = {m.id: m.nome for m in todas_macros}
    folhas_por_macro: dict[str, list[str]] = {}
    for folha in todas_folhas:
        macro_nome = macro_por_id.get(folha.parent_id, "?")
        folhas_por_macro.setdefault(macro_nome, []).append(folha.nome)

    logger.info("Etapa 2: enviando %d folhas ao Gemini", len(todas_folhas))
    resp2 = await _chamar_gemini(_prompt_folhas(persona, folhas_por_macro))
    selecionadas_folhas = _filtrar_validos(resp2.get("categorias") or [], nomes_folhas)
    logger.info("Etapa 2 concluÃ­da: %d folhas selecionadas", len(selecionadas_folhas))

    ids_finais = [f.id for f in todas_folhas if f.nome in selecionadas_folhas]
    return {
        "category_ids": ids_finais,
        "total": len(ids_finais),
        "macros": selecionadas_macros,
        "categorias": selecionadas_folhas,
    }

