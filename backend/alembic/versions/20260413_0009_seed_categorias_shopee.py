"""
0009 seed categorias shopee

Revision ID: 0009_seed_categorias_shopee
Revises: 0008_categorias_shopee
Create Date: 2026-04-13

"""
from alembic import op
import sqlalchemy as sa
from pathlib import Path
import csv


# revision identifiers, used by Alembic.
revision = '0009_seed_categorias_shopee'
down_revision = '0008_categorias_shopee'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Popula tabela categorias_shopee com dados do CSV.
    """
    # Obter caminho do CSV (na raiz do projeto backend, que é /app no container)
    csv_path = Path(__file__).parent.parent.parent / 'categorias_shopee.csv'
    
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV não encontrado em: {csv_path}")
    
    # Ler CSV e preparar dados
    categorias = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter=';')
        for row in reader:
            categorias.append({
                'id': int(row['ID']),
                'categoria': row['Categoria'],
                'subcategoria': row['Subcategoria'],
                'nivel3': row['Nivel3'] if row['Nivel3'] != '-' else None,
            })
    
    # Inserir em batch
    if categorias:
        op.bulk_insert(
            sa.table('categorias_shopee',
                sa.column('id', sa.Integer),
                sa.column('categoria', sa.String),
                sa.column('subcategoria', sa.String),
                sa.column('nivel3', sa.String),
            ),
            categorias
        )


def downgrade() -> None:
    """
    Remove todos os registros de categorias_shopee.
    """
    op.execute("DELETE FROM categorias_shopee")
