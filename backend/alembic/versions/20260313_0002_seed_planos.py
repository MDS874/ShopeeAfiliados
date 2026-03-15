"""Seed: planos iniciais (Free, Starter, Pro, Business, Enterprise)

Revision ID: 0002_seed_planos
Revises: 0001_inicial
Create Date: 2026-03-13

Popula a tabela planos com os 5 planos definidos no domínio.
Idempotente: usa WHERE NOT EXISTS para não duplicar.
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers
revision = "0002_seed_planos"
down_revision = "0001_inicial"
branch_labels = None
depends_on = None

# ── Dados dos planos ──────────────────────────────────────────────────
PLANOS = [
    {
        "nome": "Free",
        "preco_mensal": 0.00,
        "max_personas": 1,
        "max_grupos_por_persona": 1,
        "marketplaces_permitidos": ["ml"],
        "max_publicacoes_dia": 10,
        "duracao_trial_dias": 7,
        "stripe_price_id": None,
        "ativo": True,
    },
    {
        "nome": "Starter",
        "preco_mensal": 49.90,
        "max_personas": 3,
        "max_grupos_por_persona": 5,
        "marketplaces_permitidos": ["ml", "amazon"],
        "max_publicacoes_dia": 50,
        "duracao_trial_dias": 7,
        "stripe_price_id": None,
        "ativo": True,
    },
    {
        "nome": "Pro",
        "preco_mensal": 149.90,
        "max_personas": 10,
        "max_grupos_por_persona": 15,
        "marketplaces_permitidos": ["ml", "amazon", "shopee"],
        "max_publicacoes_dia": 200,
        "duracao_trial_dias": 0,
        "stripe_price_id": None,
        "ativo": True,
    },
    {
        "nome": "Business",
        "preco_mensal": 399.90,
        "max_personas": -1,
        "max_grupos_por_persona": -1,
        "marketplaces_permitidos": ["ml", "amazon", "shopee"],
        "max_publicacoes_dia": -1,
        "duracao_trial_dias": 0,
        "stripe_price_id": None,
        "ativo": True,
    },
    {
        "nome": "Enterprise",
        "preco_mensal": 999.90,
        "max_personas": -1,
        "max_grupos_por_persona": -1,
        "marketplaces_permitidos": ["ml", "amazon", "shopee"],
        "max_publicacoes_dia": -1,
        "duracao_trial_dias": 0,
        "stripe_price_id": None,
        "ativo": True,
    },
]


def upgrade() -> None:
    for p in PLANOS:
        marketplaces = "ARRAY[" + ",".join(f"'{m}'" for m in p["marketplaces_permitidos"]) + "]::varchar[]"
        stripe = f"'{p['stripe_price_id']}'" if p["stripe_price_id"] else "NULL"
        op.execute(sa.text(f"""
            INSERT INTO planos (id, nome, preco_mensal, max_personas, max_grupos_por_persona,
                                marketplaces_permitidos, max_publicacoes_dia, duracao_trial_dias,
                                stripe_price_id, ativo)
            SELECT
                gen_random_uuid(), '{p["nome"]}', {p["preco_mensal"]}, {p["max_personas"]},
                {p["max_grupos_por_persona"]}, {marketplaces}, {p["max_publicacoes_dia"]},
                {p["duracao_trial_dias"]}, {stripe}, {str(p["ativo"]).lower()}
            WHERE NOT EXISTS (SELECT 1 FROM planos WHERE nome = '{p["nome"]}')
        """))


def downgrade() -> None:
    nomes = ", ".join(f"'{p['nome']}'" for p in PLANOS)
    op.execute(sa.text(f"DELETE FROM planos WHERE nome IN ({nomes})"))
