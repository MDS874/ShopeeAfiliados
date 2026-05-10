"""Adiciona resultado_graduado em analises_produto_persona e prioridade_envio em send_queue

Revision ID: 0023_resultado_graduado
Revises: 0022_persona_health
Create Date: 2026-05-09

Graduação do resultado da IA:
  - analises_produto_persona.resultado_graduado:
      aprovado_alto (pontuacao >= 7.5) → envia imediatamente
      aprovado_medio (pontuacao >= 5.0) → envia no próximo ciclo
      aprovado_baixo (pontuacao >= 3.5) → acumula batch semanal
      rejeitado_ia (pontuacao < 3.5)

  - send_queue.prioridade_envio (int):
      10 = ALTO, 5 = MEDIO, 1 = BAIXO
      Worker ordena por prioridade DESC ao processar a fila.
"""
from alembic import op
import sqlalchemy as sa

revision = "0023_resultado_graduado"
down_revision = "0022_persona_health"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # analises_produto_persona → resultado_graduado
    op.add_column(
        "analises_produto_persona",
        sa.Column(
            "resultado_graduado",
            sa.String(20),
            nullable=True,
            comment=(
                "Resultado graduado: aprovado_alto | aprovado_medio | "
                "aprovado_baixo | rejeitado_ia"
            ),
        ),
    )
    op.create_index(
        "ix_analises_resultado_graduado",
        "analises_produto_persona",
        ["resultado_graduado"],
        postgresql_where=sa.text("resultado_graduado IS NOT NULL"),
    )

    # send_queue → prioridade_envio
    op.add_column(
        "send_queue",
        sa.Column(
            "prioridade_envio",
            sa.Integer(),
            nullable=False,
            server_default="5",
            comment="10=ALTO | 5=MEDIO | 1=BAIXO — worker ordena DESC",
        ),
    )
    op.create_index(
        "ix_send_queue_prioridade",
        "send_queue",
        ["prioridade_envio"],
    )


def downgrade() -> None:
    op.drop_index("ix_send_queue_prioridade", table_name="send_queue")
    op.drop_column("send_queue", "prioridade_envio")

    op.drop_index("ix_analises_resultado_graduado", table_name="analises_produto_persona")
    op.drop_column("analises_produto_persona", "resultado_graduado")
