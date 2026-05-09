"""
Módulo de Gerenciamento de Grupos WhatsApp
Funções para criação automática e monitoramento de grupos escaláveis.
"""

from .manager import (
    criar_grupo_whatsapp_automatico,
    verificar_e_criar_novo_grupo,
    calcular_capacidade_grupo,
)

__all__ = [
    "criar_grupo_whatsapp_automatico",
    "verificar_e_criar_novo_grupo",
    "calcular_capacidade_grupo",
]
