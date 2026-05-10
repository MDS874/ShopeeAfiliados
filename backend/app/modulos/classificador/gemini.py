"""
Módulo: modulos/classificador/gemini.py
Responsabilidade: Classificação de ofertas por persona usando Google Gemini.
Temperatura: 0.2 (determinístico — saída JSON estruturada)
Modelo: gemini-pro
Implementação completa: Fase 4

Prompt de classificação (seção 8.1 do documento técnico):
  SYSTEM: Você é um especialista em marketing de afiliados. Avalie se a oferta é
  adequada para a persona. Retorne APENAS um JSON válido, sem texto adicional.
  USER: { "oferta": {...}, "persona": {...} }
  OUTPUT: { "pontuacao": 8.5, "aprovado": true, "motivo": "...", "destaque_principal": "..." }
"""
import asyncio
import json
import logging
import re
from typing import TYPE_CHECKING, Optional

from app.nucleo.registrador import obter_logger
from app.nucleo.config import obter_configuracoes

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.classificador.gemini")

# Template do prompt de classificação (seção 8.1 do documento técnico)
SYSTEM_PROMPT_CLASSIFICACAO = (
    "Você é um especialista em marketing de afiliados brasileiro. "
    "Analise produtos e determine sua relevância para públicos-alvo específicos. "
    "Responda SEMPRE em JSON válido, sem markdown, sem texto extra."
)

SCHEMA_SAIDA_CLASSIFICACAO = {
    "pontuacao": "float (0.0 a 10.0)",
    "aprovado": "boolean",
    "motivo": "string",
    "destaque_principal": "string",
}


class ClassificadorGemini:
    """
    Classifica a relevância de uma oferta para uma persona específica.
    Usa temperature=0.2 para resultado mais determinístico e estruturado.
    """

    def __init__(self) -> None:
        self._modelo = None  # Inicializado em _inicializar_modelo()
        cfg = obter_configuracoes()
        candidatos = [
            cfg.gemini_model,
            "gemini-2.5-flash",
        ]
        # Remove vazios/duplicados preservando ordem.
        self._modelos_candidatos = list(dict.fromkeys([m for m in candidatos if m]))

    def _inicializar_modelo(self):
        """Inicializa o cliente Gemini. Lazy loading para evitar import na startup."""
        import google.generativeai as genai
        from app.nucleo.config import obter_configuracoes
        cfg = obter_configuracoes()
        genai.configure(api_key=cfg.gemini_api_key)
        return genai.GenerativeModel(
            model_name=self._modelos_candidatos[0],
            generation_config={
                "temperature": 0.2,
                "max_output_tokens": 4000,
                "response_mime_type": "application/json",
            },
        )

    @staticmethod
    def _extrair_texto_resposta(resposta) -> str:
        texto = (getattr(resposta, "text", "") or "").strip()
        if texto:
            return texto

        try:
            dados = resposta.to_dict()
            candidatos = dados.get("candidates") or []
            if not candidatos:
                return ""
            partes = (((candidatos[0] or {}).get("content") or {}).get("parts") or [])
            for parte in partes:
                t = (parte or {}).get("text")
                if t and str(t).strip():
                    return str(t).strip()
        except Exception:
            return ""

        return ""

    def _salvar_resposta_debug(self, texto: str, prompt: str) -> None:
        """Salva a última resposta bruta do Gemini em /tmp/gemini_debug.json para análise."""
        import os, json as _json, datetime as _dt
        try:
            dados_parsed = _json.loads(texto)
        except Exception:
            dados_parsed = None

        payload = {
            "timestamp": _dt.datetime.now().isoformat(),
            "prompt_length": len(prompt),
            "prompt_preview": prompt[:300] + ("..." if len(prompt) > 300 else ""),
            "raw_response": texto,
            "parsed_ok": dados_parsed is not None,
            "parsed": dados_parsed,
        }
        caminho = "/tmp/gemini_debug.json"
        try:
            with open(caminho, "w", encoding="utf-8") as f:
                _json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            logger.warning("Não foi possível salvar debug do Gemini: %s", exc)

    def _construir_prompt(
        self,
        oferta: "Oferta",
        persona: "Persona",
    ) -> str:
        """
        Constrói o prompt de classificação com dados reais.
        Conforme template da seção 8.1 do documento técnico.
        """
        def _p(obj, key, default=None):
            if isinstance(obj, dict):
                return obj.get(key, default)
            return getattr(obj, key, default)

        def _estilo_para_texto(persona) -> str:
            """Converte estilo_linguagem (dict ou obj) em frase descritiva para o prompt."""
            el = _p(persona, "estilo_linguagem", None)
            if not el:
                # fallback para campo legado (migração gradual)
                return _p(persona, "tom_de_voz", "informal")
            if isinstance(el, dict):
                tom      = el.get("tom", 5)
                linguagem = el.get("linguagem", 5)
                abordagem = el.get("abordagem", 5)
                energia  = el.get("energia", 5)
                emoji    = el.get("emoji", 5)
            else:
                tom      = getattr(el, "tom", 5)
                linguagem = getattr(el, "linguagem", 5)
                abordagem = getattr(el, "abordagem", 5)
                energia  = getattr(el, "energia", 5)
                emoji    = getattr(el, "emoji", 5)
            partes = []
            partes.append("casual" if tom < 4 else ("formal" if tom > 6 else "moderado"))
            partes.append("linguagem simples" if linguagem < 4 else ("linguagem técnica" if linguagem > 6 else "linguagem acessível"))
            partes.append("abordagem informativa" if abordagem < 4 else ("abordagem persuasiva" if abordagem > 6 else "abordagem equilibrada"))
            partes.append("energia tranquila" if energia < 4 else ("energia empolgante" if energia > 6 else "energia moderada"))
            partes.append("sem emojis" if emoji < 3 else ("uso intenso de emojis" if emoji > 7 else "emojis moderados"))
            return ", ".join(partes)
        descricao = str(_p(oferta, "description", _p(oferta, "descricao", "")) or "")[:500]

        preco_desconto = float(_p(oferta, "discounted_price", _p(oferta, "preco_atual", _p(oferta, "preco_com_desconto", 0))) or 0)
        preco_maximo = _p(oferta, "price_max", _p(oferta, "preco_original", None))
        try:
            preco_maximo = float(preco_maximo) if preco_maximo is not None else None
        except (TypeError, ValueError):
            preco_maximo = None

        tem_faixa = bool(preco_maximo and preco_maximo > preco_desconto)
        if tem_faixa:
            price_label = f"a partir de R$ {preco_desconto:.2f} (até R$ {preco_maximo:.2f})"
        else:
            price_label = f"R$ {preco_desconto:.2f}"

        cats_interesse = _p(persona, "categorias_interesse", None) or []
        if isinstance(cats_interesse, (list, tuple)):
            categorias = ", ".join(str(c) for c in cats_interesse) or "Não informado"
        else:
            categorias = str(cats_interesse) or "Não informado"

        prompt = f'''Você é um especialista em marketing de afiliados brasileiro.
Analise produtos e determine sua relevância para públicos-alvo específicos.
Responda SEMPRE em JSON válido, sem markdown, sem texto extra.

## Persona (público-alvo)
A persona abaixo descreve o PERFIL DO PÚBLICO-ALVO — não é o destinatário da mensagem.
Use-a apenas para ajustar tom e relevância. NUNCA use o nome da persona no texto.
Descrição: {_p(persona, "description", _p(persona, "descricao_perfil", ""))}
Tom de comunicação: {_estilo_para_texto(persona)}
Categorias de interesse: {categorias}

## Produto
Nome: {_p(oferta, "name", _p(oferta, "nome", _p(oferta, "titulo", "Produto")))}
Categoria: {_p(oferta, "category", _p(oferta, "categoria", "N/A"))}
Preço original: R$ {float(_p(oferta, "original_price", _p(oferta, "preco_original", 0)) or 0):.2f}
Preço com desconto: {price_label}
Desconto: {float(_p(oferta, "discount_percent", _p(oferta, "percentual_desconto", 0)) or 0):.1f}%
Comissão: {float(_p(oferta, "commission_percent", _p(oferta, "percentual_comissao", 0)) or 0):.1f}%
Avaliação: {float(_p(oferta, "rating", _p(oferta, "nota_media", _p(oferta, "avaliacao", 0))) or 0)}/5
Descrição: {descricao}

## Tarefa
1. Determine se este produto é relevante para esta persona (true/false)
2. Dê uma nota de relevância de 0 a 10
3. Se relevante (nota >= 6), crie um texto de oferta para disparar em grupo de WhatsApp.

⚠️ REGRAS ABSOLUTAS para o offer_text — violá-las invalida o resultado:

   ESTRUTURA OBRIGATÓRIA (3 a 4 linhas, nada mais):

   Linha 1: TÍTULO EM CAIXA ALTA
            - Frase curta e bem-humorada que fala da SITUAÇÃO do usuário, não do produto
            - Pode ter ironia leve ou provocação amigável
            - Exemplos: "TROCA ESSA CARREGADOR CAPENGA", "PANELAS NOVAS PRA SUA COZINHA"
            - PROIBIDO: adjetivos de marketing ("incrível", "imperdível", "perfeito")
            - PROIBIDO: saudações ("Oi!", "Amigos!", "Pessoal!")

   Linha 2: [emoji] + Nome exato do produto
            - 1 emoji temático do produto ou categoria
            - Nome do produto sem adjetivos extras

   Linha 3: 💵 Preço
            - Com desconto: "De R$ X por R$ Y"
            - Sem desconto: "Por R$ X"

   Linha 4 (opcional): - Cupom: [CODIGO]
            - Inclua SOMENTE se houver cupom disponível
            - Omita a linha inteira se não houver cupom

   PROIBIÇÕES GERAIS:
   - PROIBIDO mais de 1 emoji (somente na linha do produto)
   - PROIBIDO CTA explícito ("Garanta já!", "Compre agora!", "Não perca!")
   - PROIBIDO mencionar nomes próprios de pessoas
   - PROIBIDO textos com mais de 4 linhas
   - NÃO inclua link (será adicionado depois)

Responda APENAS com este JSON (sem justification, sem campos extras):
{{"is_relevant": boolean, "relevance_score": float, "offer_text": "string ou null se não relevante"}}'''

        return prompt

    async def classificar(
        self,
        oferta: "Oferta",
        persona: "Persona",
    ) -> Optional[dict]:
        """
        Classifica a oferta para a persona via Gemini.
        Returns:
            Dict com pontuacao, aprovado, motivo, destaque_principal.
            None se o Gemini retornar resposta inválida (após log).
        """
        if self._modelo is None:
            self._modelo = self._inicializar_modelo()

        prompt_usuario = self._construir_prompt(oferta, persona)

        try:
            ultimo_erro = None
            resultado = None

            for model_name in self._modelos_candidatos:
                try:
                    import google.generativeai as genai
                    modelo = genai.GenerativeModel(
                        model_name=model_name,
                        generation_config={
                            "temperature": 0.2,
                            "max_output_tokens": 4000,
                            "response_mime_type": "application/json",
                        },
                    )
                    resposta = await asyncio.to_thread(
                        modelo.generate_content,
                        prompt_usuario,
                    )
                    texto = self._extrair_texto_resposta(resposta)
                    self._salvar_resposta_debug(texto, prompt_usuario)
                    resultado = self._parsear_resposta(texto)
                    break
                except Exception as exc_model:
                    ultimo_erro = exc_model
                    logger.warning(
                        "Falha ao usar modelo Gemini %s: %s",
                        model_name,
                        str(exc_model),
                        extra={"erro": str(exc_model)},
                    )

            if resultado is None:
                raise RuntimeError(f"Falha em todos os modelos Gemini. Último erro: {ultimo_erro}")

            # Garantir que aprovado reflita pontuação vs limite da persona
            resultado["aprovado"] = float(resultado["pontuacao"]) >= float(persona.pontuacao_minima)

            logger.info(
                "Classificação Gemini concluída",
                extra={
                    "oferta_id": str(oferta.id),
                    "persona_id": str(persona.id),
                    "pontuacao": resultado["pontuacao"],
                    "aprovado": resultado["aprovado"],
                },
            )
            return resultado

        except ValueError as exc:
            # Resposta JSON mal-formada — descartar silenciosamente
            logger.warning(
                "Resposta inválida do Gemini — oferta descartada",
                extra={
                    "oferta_id": str(oferta.id),
                    "persona_id": str(persona.id),
                    "erro": str(exc),
                },
            )
            return None
        except Exception as exc:
            logger.error(
                "Erro inesperado na classificação Gemini",
                extra={
                    "oferta_id": str(oferta.id),
                    "persona_id": str(persona.id),
                    "erro": str(exc),
                },
                exc_info=True,
            )
            return None

    async def gerar_texto_oferta(self, oferta: "Oferta", persona: "Persona") -> Optional[str]:
        """Gera uma legenda curta para WhatsApp sem exigir JSON."""
        def _p(obj, key, default=None):
            if isinstance(obj, dict):
                return obj.get(key, default)
            return getattr(obj, key, default)

        def _estilo_para_texto(persona) -> str:
            el = _p(persona, "estilo_linguagem", None)
            if not el:
                return _p(persona, "tom_de_voz", "informal")
            if isinstance(el, dict):
                tom      = el.get("tom", 5)
                linguagem = el.get("linguagem", 5)
                abordagem = el.get("abordagem", 5)
                energia  = el.get("energia", 5)
                emoji    = el.get("emoji", 5)
            else:
                tom      = getattr(el, "tom", 5)
                linguagem = getattr(el, "linguagem", 5)
                abordagem = getattr(el, "abordagem", 5)
                energia  = getattr(el, "energia", 5)
                emoji    = getattr(el, "emoji", 5)
            partes = []
            partes.append("casual" if tom < 4 else ("formal" if tom > 6 else "moderado"))
            partes.append("linguagem simples" if linguagem < 4 else ("linguagem técnica" if linguagem > 6 else "linguagem acessível"))
            partes.append("abordagem informativa" if abordagem < 4 else ("abordagem persuasiva" if abordagem > 6 else "abordagem equilibrada"))
            partes.append("energia tranquila" if energia < 4 else ("energia empolgante" if energia > 6 else "energia moderada"))
            partes.append("sem emojis" if emoji < 3 else ("uso intenso de emojis" if emoji > 7 else "emojis moderados"))
            return ", ".join(partes)
        preco_original = float(_p(oferta, "preco_original", 0) or 0)
        preco_desconto = float(_p(oferta, "preco_atual", _p(oferta, "preco_com_desconto", 0)) or 0)
        desconto = float(_p(oferta, "percentual_desconto", 0) or 0)
        categoria = _p(oferta, "categoria", "N/A")

        prompt = f"""
Você é um redator de ofertas para grupos de WhatsApp no Brasil.

Crie APENAS o texto final da oferta (sem JSON, sem markdown, sem explicações) para o produto abaixo.

Persona:
- Perfil: {_p(persona, "descricao_perfil", "")}
- Tom: {_estilo_para_texto(persona)}

Produto:
- Nome: {nome}
- Categoria: {categoria}
- Preço original: R$ {preco_original:.2f}
- Preço atual: R$ {preco_desconto:.2f}
- Desconto: {desconto:.1f}%

Regras obrigatórias:
- Não usar saudação pessoal e não citar nome próprio.
- Texto em 3 a 5 linhas, entre 180 e 350 caracteres, com emojis.
- Destacar desconto e preço final.
- Incluir CTA no final.
- Não incluir link.
""".strip()

        ultimo_erro = None
        melhor_texto_curto: Optional[str] = None
        for model_name in self._modelos_candidatos:
            for _tentativa in range(2):
                try:
                    import google.generativeai as genai
                    modelo = genai.GenerativeModel(
                        model_name=model_name,
                        generation_config={"temperature": 0.5, "max_output_tokens": 260},
                    )
                    resposta = await asyncio.to_thread(modelo.generate_content, prompt)
                    texto = self._extrair_texto_resposta(resposta)
                    texto = re.sub(r"^```(?:\w+)?\s*|\s*```$", "", texto, flags=re.IGNORECASE | re.DOTALL).strip()
                    if texto and len(texto) >= 80:
                        return texto
                    if texto and len(texto) >= 20:
                        melhor_texto_curto = texto
                        prompt_expansao = (
                            "Reescreva e expanda o texto abaixo para 3 a 5 linhas, com 180 a 350 caracteres, "
                            "mantendo tom informal, sem nome próprio, com CTA no final e sem link.\n\n"
                            f"Texto base:\n{texto}"
                        )
                        resposta2 = await asyncio.to_thread(modelo.generate_content, prompt_expansao)
                        texto2 = self._extrair_texto_resposta(resposta2)
                        texto2 = re.sub(r"^```(?:\w+)?\s*|\s*```$", "", texto2, flags=re.IGNORECASE | re.DOTALL).strip()
                        if texto2 and len(texto2) >= 80:
                            return texto2
                except Exception as exc_model:
                    ultimo_erro = exc_model
                    logger.warning(
                        "Falha ao gerar texto com Gemini %s: %s",
                        model_name,
                        str(exc_model),
                    )

        if melhor_texto_curto:
            return melhor_texto_curto

        logger.warning("Nao foi possivel gerar texto de oferta via Gemini: %s", str(ultimo_erro) if ultimo_erro else "sem detalhe")
        return None

    def _parsear_resposta(self, resposta_texto: str) -> dict:
        """
        Parseia a resposta JSON do Gemini.
        O modelo é instruído a retornar APENAS JSON — sem markdown, sem texto extra.
        Em caso de falha: descartar e logar conforme regras do documento.
        Raises:
            ValueError: Se a resposta não for JSON válido ou não contiver campos esperados.
        """
        try:
            bruto = (resposta_texto or "").strip()

            # Tentar parsing direto primeiro.
            try:
                dados = json.loads(bruto)
            except json.JSONDecodeError:
                # Remover code fences (```json ... ```), comuns em LLM.
                sem_fence = re.sub(r"^```(?:json)?\s*|\s*```$", "", bruto, flags=re.IGNORECASE | re.DOTALL).strip()
                try:
                    dados = json.loads(sem_fence)
                except json.JSONDecodeError:
                    # Extrair primeiro objeto JSON do texto, se houver conteúdo extra.
                    ini = sem_fence.find("{")
                    fim = sem_fence.rfind("}")
                    if ini == -1 or fim == -1 or fim <= ini:
                        raise
                    dados = json.loads(sem_fence[ini:fim + 1])

            # Formato compacto (sem justification)
            if {"is_relevant", "relevance_score"}.issubset(dados.keys()):
                pontuacao = float(dados.get("relevance_score", 0.0) or 0.0)
                if not 0.0 <= pontuacao <= 10.0:
                    raise ValueError(f"Pontuação fora do range: {pontuacao}")
                return {
                    "pontuacao": pontuacao,
                    "aprovado": bool(dados.get("is_relevant", False)),
                    "motivo": "",
                    "destaque_principal": str(dados.get("offer_text") or ""),
                    "offer_text": dados.get("offer_text"),
                }

            # Compatibilidade com formato legado
            campos_obrigatorios = {"pontuacao", "aprovado", "motivo", "destaque_principal"}
            if not campos_obrigatorios.issubset(dados.keys()):
                raise ValueError(f"Campos faltando: {campos_obrigatorios - dados.keys()}")
            if not 0.0 <= float(dados["pontuacao"]) <= 10.0:
                raise ValueError(f"Pontuação fora do range: {dados['pontuacao']}")
            return dados
        except json.JSONDecodeError as exc:
            logger.error(
                "Gemini retornou resposta não-JSON: %r",
                (resposta_texto or "")[:300],
                extra={"resposta": (resposta_texto or "")[:200]},
            )
            raise ValueError("Resposta inválida do Gemini") from exc
