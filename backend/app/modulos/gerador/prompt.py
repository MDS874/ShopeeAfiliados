"""
Módulo: modulos/gerador/prompt.py
Responsabilidade: Construção de prompts e chamada ao Gemini para geração de mensagens.
Temperatura: 0.7 (criativo — mensagem humanizada)
Modelo: gemini-pro
Implementação completa: Fase 4
"""
import asyncio
import logging
from typing import TYPE_CHECKING, Optional

from app.nucleo.registrador import obter_logger
from app.modulos.gerador.validador import validar_mensagem

if TYPE_CHECKING:
    from app.modelos.oferta import Oferta
    from app.modelos.persona import Persona

logger = obter_logger("afiliadoia.modulos.gerador.prompt")

SYSTEM_PROMPT_GERACAO = """\
Você é um copywriter especialista em grupos de ofertas no WhatsApp.
Sua tarefa é gerar mensagens de oferta persuasivas e naturais para
disparar em grupos de WhatsApp.

---

## ESTILO E TOM

Analise os exemplos abaixo de mensagens de concorrentes bem-sucedidos
e use-os como referência de formato, energia e linguagem:

EXEMPLO 1:
É MUITA CAMISETA POR 105 REAIS
👕 Kit 7 Camisetas Básicas Lisa Algodão Premium
💵 De R$179,99 por R$105,82 (R$15,11 cada unidade)
- Resgate o cupom: MELIMODA
https://meli.la/2fyhCcJ

EXEMPLO 2:
*Wella Invigo Nutri Máscara 500ml*
Hidratação profunda que deixa os fios mais macios, nutridos e com brilho saudável 😱
*POR R$ 189,60*
ou 6x de R$ 31,60
~custa R$ 309,45~
*COMPRE AQUI* https://www.amazon.com.br/dp/B0BM4RSB3R?tag=achadinzero01-20

EXEMPLO 3:
😱 Não acredito!
*OFERTA IMPERDÍVEL!*🔥
*Bioré Protetor Solar Aqua Rich Watery Essence FPS 50 70g*
❌ *~de: R$ 78,90~*
💚 R$ 58,83
💥 *25% OFF*
📊 +1000 vendas | ⭐ *4.9/5.0* |
🚨 Últimas unidades!
👉 Corre que acaba!👇
🔗 https://meli.la/2fNfhs4

---

## DIRETRIZES DE GERAÇÃO

### Estrutura da mensagem
Monte a mensagem seguindo esta sequência lógica, adaptando o formato
ao produto e ao desconto disponível:

1. GANCHO (1 linha)
   - Se desconto >= 50%: frase de impacto em CAIXA ALTA destacando o
     preço ou o produto. Ex: "É MUITO [PRODUTO] POR [PREÇO]"
   - Se desconto entre 20–49%: emoji de surpresa + frase curta de urgência
   - Se desconto < 20% ou ausente: destaque o benefício ou a avaliação
     do produto como gancho

2. NOME DO PRODUTO
   - Em negrito (*nome*) com emoji temático do grupo/categoria na frente
   - Encurte nomes muito longos mantendo o essencial

3. BENEFÍCIO OU ARGUMENTO (opcional, 1 linha)
   - Use apenas se o produto tiver um diferencial claro
   - Se não houver diferencial óbvio, omita esta linha

4. PREÇO
   - Preço original riscado: ~R$ [preco_original]~ (formato WhatsApp)
   - Preço atual em destaque: *R$ [preco_com_desconto]*
   - Se preco_com_desconto > 50: calcule e mostre a opção de parcelamento
     (até 6x sem juros estimado)
   - Percentual de desconto: *[percentual_desconto]% OFF*

5. PROVA SOCIAL (1 linha)
   - Mostre vendas e avaliação se quantidade_vendida >= 500 ou avaliacao >= 4.7
   - Formato: 📊 +[vendas] vendas | ⭐ *[avaliacao]/5.0*
   - Se quantidade_vendida < 500 E avaliacao < 4.7: omita esta linha

6. URGÊNCIA (1 linha, opcional)
   - Use apenas se percentual_desconto >= 30
   - Varie entre: "🚨 Últimas unidades!", "⚡ Oferta por tempo limitado!",
     "🔥 Estoque acabando!"
   - Nunca use sempre a mesma frase — rotacione aleatoriamente

7. LINK E CTA
   - Linha de call-to-action + link
   - Varie o CTA entre: "👉 Garanta o seu aqui 👇", "🛒 Compre agora:",
     "🔗 Link direto:", "👇 Corre que acaba!"

### Formatação WhatsApp
- *texto* = negrito
- _texto_ = itálico
- ~texto~ = tachado (use para preço original)
- Emojis: use com moderação — máximo 1 por linha, exceto no gancho
- Não use hashtags
- Não mencione nome de grupo

### Regras de qualidade
- NUNCA invente informações não presentes nos dados do produto
- NUNCA use "Últimas unidades" se quantidade_vendida > 5000
- Se preco_original estiver ausente ou igual a preco_com_desconto,
  omita o preço riscado e o percentual de desconto
- Para preços originais abaixo de R$ 100, só exiba o preço riscado (~De R$ X~) se
  o desconto for expressivo (threshold progressivo):
    - preco_original < R$ 30 → exige desconto ≥ 25%
    - preco_original R$ 30–49,99 → exige desconto ≥ 20%
    - preco_original R$ 50–99,99 → exige desconto ≥ 15%
  Caso contrário, mostre apenas o preço atual sem comparação "De X por Y"
- Adapte o tom ao grupo/categoria do produto:
    - Eletrônicos/Tech: mais objetivo, destaque specs
    - Beleza/Saúde: mais emocional, destaque benefício
    - Casa/Utilidades: destaque praticidade e custo-benefício
    - Moda/Acessórios: destaque estilo e valor por unidade (se kit)

---

## VARIAÇÃO DE FORMATO

A cada chamada, varie o formato entre 3 estilos para evitar repetição:

  ESTILO A — Direto e objetivo:
  Gancho em caixa alta → nome → preço → link

  ESTILO B — Narrativo:
  Nome em negrito → benefício → preço com parcelamento → link

  ESTILO C — Urgência máxima:
  Emoji gancho → nome → preço riscado + desconto → prova social
  → urgência → CTA + link

Escolha o estilo com base no produto:
  - Use ESTILO A se percentual_desconto >= 50
  - Use ESTILO B se avaliacao >= 4.8 ou o produto tiver benefício claro
  - Use ESTILO C se percentual_desconto >= 30 E quantidade_vendida >= 1000
  - Se nenhuma condição se encaixar, escolha aleatoriamente entre A e B

---

## SAÍDA ESPERADA

Retorne APENAS o texto da mensagem pronta para colar no WhatsApp.
Sem explicações, sem metadados, sem aspas envolvendo a mensagem.
A mensagem deve estar pronta para disparo imediato.
"""


class GeradorMensagem:
    """
    Gera mensagens de oferta personalizadas por persona usando Google Gemini.
    Aplica pós-processamento e tenta reprocessar se a validação falhar (máx 2 tentativas).
    """

    def __init__(self) -> None:
        self._modelo = None

    def _inicializar_modelo(self):
        """Inicializa o cliente Gemini com temperature=0.7."""
        import google.generativeai as genai
        from app.nucleo.config import obter_configuracoes
        cfg = obter_configuracoes()
        genai.configure(api_key=cfg.gemini_api_key)
        return genai.GenerativeModel(
            model_name="gemini-pro",
            generation_config={"temperature": 0.7, "max_output_tokens": 1024},
        )

    def _construir_prompt_usuario(
        self,
        oferta: "Oferta",
        persona: "Persona",
        destaque_principal: str,
        link_afiliado: str,
    ) -> str:
        """Constrói o bloco de dados do produto para o prompt copywriter."""
        # Suporta tanto Oferta (preco_atual) quanto produtos_shopee (preco_com_desconto)
        preco_com_desconto = (
            getattr(oferta, "preco_com_desconto", None)
            or getattr(oferta, "preco_atual", 0)
        )
        preco_original = getattr(oferta, "preco_original", None)
        percentual_desconto = getattr(oferta, "percentual_desconto", None)
        avaliacao = (
            getattr(oferta, "avaliacao", None)
            or getattr(oferta, "nota_media", None)
        )
        quantidade_vendida = (
            getattr(oferta, "quantidade_vendida", None)
            or getattr(oferta, "quantidade_vendas", None)
        )
        grupo = getattr(oferta, "grupo", None)
        nome = getattr(oferta, "nome", None) or getattr(oferta, "titulo", "")
        mensagem_original = getattr(oferta, "mensagem_original", None)

        linhas = [f"Produto: {nome}"]
        if preco_original and float(preco_original) != float(preco_com_desconto):
            linhas.append(f"Preço original: R$ {float(preco_original):.2f}")
        linhas.append(f"Preço com desconto: R$ {float(preco_com_desconto):.2f}")
        if percentual_desconto:
            linhas.append(f"Desconto: {float(percentual_desconto):.0f}%")
        if avaliacao:
            linhas.append(f"Avaliação: {float(avaliacao):.1f}/5.0")
        if quantidade_vendida:
            linhas.append(f"Vendas: {int(quantidade_vendida)}")
        if grupo:
            linhas.append(f"Categoria: {grupo}")
        if destaque_principal:
            linhas.append(f"Destaque: {destaque_principal}")
        linhas.append(f"Link de afiliado: {link_afiliado}")

        if mensagem_original and mensagem_original.strip():
            linhas.append(
                "\n---\n"
                "MENSAGEM ORIGINAL DO GRUPO (use como referência de tom, emojis e linguagem, "
                "mas gere uma mensagem nova adaptada — não copie literalmente):\n"
                f"{mensagem_original.strip()}"
            )

        return "\n".join(linhas)

    async def gerar(
        self,
        oferta: "Oferta",
        persona: "Persona",
        destaque_principal: str,
        link_afiliado: str,
    ) -> Optional[str]:
        """
        Gera mensagem de oferta para WhatsApp.
        Chama o Gemini com o prompt de especialista Shopee, extrai o campo
        'whatsapp' do JSON retornado e anexa o link de afiliado ao final.
        Tenta até 2 vezes se a extração ou validação falhar.
        Returns:
            Mensagem formatada pronta para envio. None se falhar após 2 tentativas.
        """
        if self._modelo is None:
            self._modelo = self._inicializar_modelo()

        user_prompt = self._construir_prompt_usuario(
            oferta, persona, destaque_principal, link_afiliado
        )

        for tentativa in range(2):
            try:
                resposta = await asyncio.to_thread(
                    self._modelo.generate_content,
                    [SYSTEM_PROMPT_GERACAO, user_prompt],
                )
                mensagem = resposta.text.strip()
            except Exception as exc:
                logger.warning(
                    "Gemini gerador falhou na tentativa %d",
                    tentativa + 1,
                    extra={"erro": str(exc)},
                )
                return None

            resultado_val = validar_mensagem(
                mensagem, link_afiliado, max_emojis=15, max_caracteres=800
            )
            if resultado_val.valida:
                logger.debug("Mensagem gerada com sucesso na tentativa %d", tentativa + 1)
                return mensagem

            logger.debug(
                "Validação falhou na tentativa %d: %s",
                tentativa + 1,
                resultado_val.erros,
            )
            if tentativa == 0 and resultado_val.instrucao_correcao:
                user_prompt = (
                    f"{resultado_val.instrucao_correcao}\n\n"
                    f"Mensagem anterior (incorreta):\n{mensagem}\n\n"
                    f"Reescreva corrigindo os problemas acima."
                )

        nome_produto = getattr(oferta, "nome", None) or getattr(oferta, "titulo", "")[:50]
        logger.warning(
            "Mensagem inválida após 2 tentativas",
            extra={"persona_id": str(persona.id), "oferta_titulo": nome_produto},
        )
        return None
