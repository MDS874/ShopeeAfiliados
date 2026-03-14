"""
Testes — ClassificadorGemini e filtrar_personas_relevantes (pré-filtro).
"""
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modulos.classificador.gemini import ClassificadorGemini, SYSTEM_PROMPT_CLASSIFICACAO
from app.modulos.classificador.pre_filtro import filtrar_personas_relevantes


# ─── Fixtures ───────────────────────────────────────────────────────────────

def _oferta_fake(categorias=None):
    oferta = MagicMock()
    oferta.id = uuid.uuid4()
    oferta.titulo = "Smartphone Samsung 128GB"
    oferta.categorias = categorias or ["eletronicos", "MLB1051", "samsung"]
    oferta.preco_atual = 1299.90
    oferta.preco_original = 1799.90
    oferta.percentual_desconto = 27.78
    oferta.nota_media = 4.7
    oferta.quantidade_vendas = 1500
    return oferta


def _persona_fake(categorias=None, pontuacao_minima=7.0):
    persona = MagicMock()
    persona.id = uuid.uuid4()
    persona.nome = "Tech Lover"
    persona.descricao_perfil = "Entusiasta de tecnologia que busca bons descontos"
    persona.categorias_interesse = categorias or ["eletronicos", "smarthome", "computadores"]
    persona.pontuacao_minima = pontuacao_minima
    persona.ativa = True
    return persona


# ─── Testes: filtrar_personas_relevantes ────────────────────────────────────

def test_filtro_persona_relevante():
    """Persona com categoria em comum deve ser mantida."""
    oferta = _oferta_fake(categorias=["eletronicos", "MLB1051"])
    persona = _persona_fake(categorias=["eletronicos", "fitness"])

    resultado = filtrar_personas_relevantes(oferta, [persona])
    assert len(resultado) == 1
    assert resultado[0] == persona


def test_filtro_persona_irrelevante():
    """Persona sem categoria em comum deve ser descartada."""
    oferta = _oferta_fake(categorias=["eletronicos"])
    persona = _persona_fake(categorias=["moda", "beleza", "roupas"])

    resultado = filtrar_personas_relevantes(oferta, [persona])
    assert len(resultado) == 0


def test_filtro_persona_inativa():
    """Persona inativa não deve ser retornada même com categorias em comum."""
    oferta = _oferta_fake(categorias=["eletronicos"])
    persona = _persona_fake(categorias=["eletronicos"])
    persona.ativa = False

    resultado = filtrar_personas_relevantes(oferta, [persona])
    assert len(resultado) == 0


def test_filtro_case_insensitive():
    """Comparação de categorias deve ser case-insensitive."""
    oferta = _oferta_fake(categorias=["ELETRONICOS", "Samsung"])
    persona = _persona_fake(categorias=["eletronicos"])

    resultado = filtrar_personas_relevantes(oferta, [persona])
    assert len(resultado) == 1


def test_filtro_lista_mista():
    """Deve retornar apenas as personas relevantes de uma lista mista."""
    oferta = _oferta_fake(categorias=["eletronicos"])
    p1 = _persona_fake(categorias=["eletronicos"])  # relevante
    p2 = _persona_fake(categorias=["moda"])         # irrelevante
    p3 = _persona_fake(categorias=["eletronicos", "games"])  # relevante
    p4 = _persona_fake(categorias=["fitness"])      # irrelevante

    resultado = filtrar_personas_relevantes(oferta, [p1, p2, p3, p4])
    assert len(resultado) == 2
    assert p1 in resultado
    assert p3 in resultado


# ─── Testes: ClassificadorGemini ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_classificar_aprovado():
    """Gemini retorna pontuação acima do limiar → aprovado=True."""
    oferta = _oferta_fake()
    persona = _persona_fake(pontuacao_minima=7.0)

    resposta_gemini = json.dumps({
        "pontuacao": 8.5,
        "aprovado": True,
        "motivo": "Produto de eletrônicos com excelente desconto para o perfil tecnológico.",
        "destaque_principal": "27% de desconto em smartphone Samsung de última geração",
    })

    mock_modelo = MagicMock()
    mock_resposta = MagicMock()
    mock_resposta.text = resposta_gemini
    mock_modelo.generate_content.return_value = mock_resposta

    classificador = ClassificadorGemini()
    classificador._modelo = mock_modelo

    resultado = await classificador.classificar(oferta, persona)

    assert resultado is not None
    assert resultado["pontuacao"] == 8.5
    assert resultado["aprovado"] is True
    assert "desconto" in resultado["destaque_principal"].lower()


@pytest.mark.asyncio
async def test_classificar_reprovado_por_limiar():
    """Gemini retorna pontuação abaixo do limiar da persona → aprovado=False."""
    oferta = _oferta_fake()
    persona = _persona_fake(pontuacao_minima=9.0)  # limiar alto

    resposta_gemini = json.dumps({
        "pontuacao": 6.0,
        "aprovado": True,  # Gemini diz true mas pontuação < limiar
        "motivo": "Produto relevante mas desconto moderado.",
        "destaque_principal": "Eletrônico com desconto",
    })

    mock_modelo = MagicMock()
    mock_resposta = MagicMock()
    mock_resposta.text = resposta_gemini
    mock_modelo.generate_content.return_value = mock_resposta

    classificador = ClassificadorGemini()
    classificador._modelo = mock_modelo

    resultado = await classificador.classificar(oferta, persona)

    assert resultado is not None
    assert resultado["pontuacao"] == 6.0
    # Nossa lógica garante que aprovado reflete o limiar da persona (6.0 < 9.0)
    assert resultado["aprovado"] is False


@pytest.mark.asyncio
async def test_classificar_resposta_json_invalida():
    """Gemini retorna texto não-JSON → deve retornar None (descartar silenciosamente)."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    mock_modelo = MagicMock()
    mock_resposta = MagicMock()
    mock_resposta.text = "Desculpe, não posso avaliar este produto agora."
    mock_modelo.generate_content.return_value = mock_resposta

    classificador = ClassificadorGemini()
    classificador._modelo = mock_modelo

    resultado = await classificador.classificar(oferta, persona)
    assert resultado is None


@pytest.mark.asyncio
async def test_classificar_json_incompleto():
    """Gemini retorna JSON sem campos obrigatórios → deve retornar None."""
    oferta = _oferta_fake()
    persona = _persona_fake()

    resposta_parcial = json.dumps({"pontuacao": 7.5})  # faltam campos

    mock_modelo = MagicMock()
    mock_resposta = MagicMock()
    mock_resposta.text = resposta_parcial
    mock_modelo.generate_content.return_value = mock_resposta

    classificador = ClassificadorGemini()
    classificador._modelo = mock_modelo

    resultado = await classificador.classificar(oferta, persona)
    assert resultado is None


def test_parsear_resposta_valida():
    """_parsear_resposta deve extrair corretamente campos obrigatórios."""
    classificador = ClassificadorGemini()
    payload = {
        "pontuacao": 7.5,
        "aprovado": True,
        "motivo": "Bom produto para o perfil.",
        "destaque_principal": "Grande desconto",
    }
    resultado = classificador._parsear_resposta(json.dumps(payload))
    assert resultado["pontuacao"] == 7.5
    assert resultado["aprovado"] is True


def test_parsear_resposta_pontuacao_fora_do_range():
    """Pontuação > 10 deve lançar ValueError."""
    classificador = ClassificadorGemini()
    payload = {
        "pontuacao": 15.0,
        "aprovado": True,
        "motivo": "...",
        "destaque_principal": "...",
    }
    with pytest.raises(ValueError, match="range"):
        classificador._parsear_resposta(json.dumps(payload))
