"""
Migração: 20260509_0025_estilo_linguagem
Substitui o campo de texto tom_de_voz por estilo_linguagem (JSONB)
e remove keywords do fetch_profile (schema-only, JSONB sem coluna dedicada).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0025_estilo_linguagem"
down_revision = "0024_click_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Adicionar coluna estilo_linguagem com default
    op.add_column(
        "personas",
        sa.Column(
            "estilo_linguagem",
            JSONB,
            nullable=True,
            comment="Seletores de estilo de comunicação (0-10): tom, linguagem, abordagem, energia, emoji",
        ),
    )

    # 2. Preencher registros existentes com valores default
    # Usa jsonb_build_object para evitar que o SQLAlchemy interprete :5 como bind param
    op.execute(
        "UPDATE personas SET estilo_linguagem = "
        "jsonb_build_object('tom',5,'linguagem',5,'abordagem',5,'energia',5,'emoji',5) "
        "WHERE estilo_linguagem IS NULL"
    )

    # 3. Remover coluna legada tom_de_voz
    op.drop_column("personas", "tom_de_voz")

    # Nota: keywords dentro do JSONB fetch_profile não exige alteração de coluna.
    # O campo simplesmente deixa de ser enviado/lido pela aplicação.


def downgrade() -> None:
    # Restaurar tom_de_voz com valor genérico
    op.add_column(
        "personas",
        sa.Column(
            "tom_de_voz",
            sa.Text,
            nullable=False,
            server_default="informal",
        ),
    )
    op.drop_column("personas", "estilo_linguagem")
