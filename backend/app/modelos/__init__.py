"""
Módulo: modelos/__init__.py
Exporta todos os models SQLAlchemy para facilitar importação.
A ordem de importação respeita as dependências de FK.
"""
from app.modelos.base import Base, ModeloBase, MixinIsolamentoUsuario
from app.modelos.plano import Plano
from app.modelos.usuario import Usuario, StatusUsuario
from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
from app.modelos.conta_afiliado import ContaAfiliado, MarketplaceEnum, StatusContaAfiliado
from app.modelos.persona import Persona
from app.modelos.grupo_whatsapp import GrupoWhatsapp
from app.modelos.grupo_pendente import GrupoPendente
from app.modelos.oferta import Oferta
from app.modelos.classificacao_ia import ClassificacaoIA
from app.modelos.publicacao import Publicacao, StatusPublicacao
from app.modelos.metrica import Metrica
from app.modelos.categoria_shopee import CategoriaShopee, SubCategoriaShopee, Nivel3CategoriaShopee
from app.modelos.grupo_monitorado import GrupoMonitoradoAuto
from app.modelos.mensagem_capturada import MensagemCapturada, MarketplaceCaptura

__all__ = [
    "Base", "ModeloBase", "MixinIsolamentoUsuario",
    "Plano",
    "Usuario", "StatusUsuario",
    "InstanciaWhatsapp", "StatusInstancia",
    "ContaAfiliado", "MarketplaceEnum", "StatusContaAfiliado",
    "Persona",
    "GrupoWhatsapp",
    "GrupoPendente",
    "Oferta",
    "ClassificacaoIA",
    "Publicacao", "StatusPublicacao",
    "Metrica",
    "CategoriaShopee", "SubCategoriaShopee", "Nivel3CategoriaShopee",
    "GrupoMonitoradoAuto",
    "MensagemCapturada", "MarketplaceCaptura",
]

