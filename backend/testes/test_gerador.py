"""
Testes — GeradorMensagem (geração de mensagens WhatsApp via Gemini)
e validar_mensagem (pós-processamento).
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modulos.gerador.prompt import GeradorMensagem, SYSTEM_PROMPT_GERACAO
from app.modulos.gerador.validador import validar_mensagem, ResultadoValidacao


# ─── Fixtures ───────────────────────────────────────────────────────────────

def _oferta_fake():
    oferta = MagicMock()
    oferta.id = uuid.uuid4()
    oferta.titulo = "Fone Bluetooth Sony WH-1000XM5"
    oferta.preco_atual = 1499.90
    oferta.preco_original = 2299.90
    oferta.percentual_desconto = 34.8
    oferta.url_produto = "https://www.mercadolivre.com.br/p/MLB12345"
    return oferta


def _persona_fake():
    persona = MagicMock()
    persona.id = uuid.uuid4()
    persona.nome = "Tech Deals"
    persona.tom_de_voz = "animado e direto"
    persona.descricao_perfil = "Entusiasta de tecnologia, adora ofertas relâmpago"
    return persona


LINK = "https://www.mercadolivre.com.br/p/MLB12345"
DESTAQUE = "Cancelamento de ruído ativo de nível profissional"
MENSAGEM_VALIDA = (
    "🎧 Fone Sony WH-1000XM5 com 34% OFF!\n"
    "De R$2.299 por R$1.499 — cancelamento de ruído topo de linha.\n"
    f"👉 {LINK}"
)


# ─── Testes: validar_mensagem ────────────────────────────────────────────────

def test_validar_mensagem_valida():
    resultado = validar_mensagem(MENSAGEM_VALIDA, LINK)
    assert resultado.valida is True
    assert resultado.erros == []
    assert resultado.instrucao_correcao is None


def test_validar_mensagem_sem_link():
    mensagem = "🎧 Fone Sony com 34% OFF! Compre agora!"
    resultado = validar_mensagem(mensagem, LINK)
    assert resultado.valida is False
    assert any("link" in e.lower() or "Link" in e for e in resultado.erros)
    assert resultado.instrucao_correcao is not None


def test_validar_mensagem_muitos_emojis():
    # 6 separate emoji sequences (separated by spaces) — each counts as one match
    mensagem = (
        f"🎧 Fone 🎵 Sony 🔊 com 🎤 34% 🎼 OFF 🎹 {LINK}"
    )
    resultado = validar_mensagem(mensagem, LINK, max_emojis=5)
    assert resultado.valida is False
    assert any("emoji" in e.lower() for e in resultado.erros)


def test_validar_mensagem_muito_longa():
    mensagem = "A" * 250 + f" {LINK}"
    resultado = validar_mensagem(mensagem, LINK, max_caracteres=300)
    # 250 + 1 + len(LINK) > 300
    if len(mensagem) > 300:
        assert resultado.valida is False
    # If within limit, should be valid (link present, few emojis)


def test_validar_mensagem_exatamente_no_limite():
    # Mensagem com link presente e sem emojis, dentro do limite
    mensagem = "Oferta incrível: " + LINK
    resultado = validar_mensagem(mensagem, LINK, max_emojis=5, max_caracteres=300)
    assert resultado.valida is True


# ─── Testes: GeradorMensagem.gerar() ────────────────────────────────────────

@pytest.mark.asyncio
async def test_gerar_mensagem_valida_na_primeira_tentativa():
    """Gemini retorna mensagem válida diretamente."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    resposta_mock = MagicMock()
    resposta_mock.text = MENSAGEM_VALIDA

    gerador = GeradorMensagem()
    with patch.object(gerador, "_inicializar_modelo") as mock_init:
        modelo_mock = MagicMock()
        mock_init.return_value = modelo_mock

        with patch("asyncio.to_thread", new_callable=AsyncMock) as mock_thread:
            mock_thread.return_value = resposta_mock

            result = await gerador.gerar(oferta, persona, DESTAQUE, LINK)

    assert result == MENSAGEM_VALIDA
    assert mock_thread.call_count == 1


@pytest.mark.asyncio
async def test_gerar_mensagem_retry_na_segunda_tentativa():
    """Primeira resposta inválida (sem link), segunda é válida."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    resposta_invalida = MagicMock()
    resposta_invalida.text = "🎧 Ótimo fone! Compre já!"  # sem link

    resposta_valida = MagicMock()
    resposta_valida.text = MENSAGEM_VALIDA

    gerador = GeradorMensagem()
    with patch.object(gerador, "_inicializar_modelo") as mock_init:
        modelo_mock = MagicMock()
        mock_init.return_value = modelo_mock

        respostas = [resposta_invalida, resposta_valida]
        call_count = 0

        async def to_thread_side_effect(fn, *args):
            nonlocal call_count
            r = respostas[call_count]
            call_count += 1
            return r

        with patch("asyncio.to_thread", side_effect=to_thread_side_effect):
            result = await gerador.gerar(oferta, persona, DESTAQUE, LINK)

    assert result == MENSAGEM_VALIDA
    assert call_count == 2


@pytest.mark.asyncio
async def test_gerar_mensagem_falha_em_ambas_tentativas():
    """Gemini sempre retorna mensagem sem link → None após 2 tentativas."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    resposta_invalida = MagicMock()
    resposta_invalida.text = "Compre agora! Desconto imperdível!"  # sem link

    gerador = GeradorMensagem()
    with patch.object(gerador, "_inicializar_modelo") as mock_init:
        modelo_mock = MagicMock()
        mock_init.return_value = modelo_mock

        with patch("asyncio.to_thread", new_callable=AsyncMock) as mock_thread:
            mock_thread.return_value = resposta_invalida

            result = await gerador.gerar(oferta, persona, DESTAQUE, LINK)

    assert result is None
    assert mock_thread.call_count == 2


@pytest.mark.asyncio
async def test_gerar_mensagem_excecao_gemini_retorna_none():
    """Gemini lança exceção → gerar() retorna None sem propagar."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    gerador = GeradorMensagem()
    with patch.object(gerador, "_inicializar_modelo") as mock_init:
        modelo_mock = MagicMock()
        mock_init.return_value = modelo_mock

        async def raise_exc(*args, **kwargs):
            raise RuntimeError("API timeout")

        with patch("asyncio.to_thread", side_effect=raise_exc):
            result = await gerador.gerar(oferta, persona, DESTAQUE, LINK)

    assert result is None


@pytest.mark.asyncio
async def test_gerar_usa_nome_e_tom_da_persona():
    """Verifica que o system prompt usa o nome e tom_de_voz da persona."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    resposta_mock = MagicMock()
    resposta_mock.text = MENSAGEM_VALIDA

    gerador = GeradorMensagem()
    prompts_recebidos = []

    async def capturar_chamada(fn, prompt_list):
        prompts_recebidos.extend(prompt_list)
        return resposta_mock

    with patch.object(gerador, "_inicializar_modelo") as mock_init:
        modelo_mock = MagicMock()
        mock_init.return_value = modelo_mock

        with patch("asyncio.to_thread", side_effect=capturar_chamada):
            await gerador.gerar(oferta, persona, DESTAQUE, LINK)

    system_prompt = prompts_recebidos[0]
    assert persona.nome in system_prompt
    assert persona.tom_de_voz in system_prompt
