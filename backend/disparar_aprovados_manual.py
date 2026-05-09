"""
Disparo manual de produtos Shopee aprovados.
Cria análise relevante (quando necessário) e enfileira envio para grupos.
"""
import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.modelos.persona import Persona
from app.modelos.produto_shopee import AnaliseProdutoPersona, GrupoCampanha, ProdutoShopee, StatusProduto
from app.nucleo.banco import FabricaSessaoAsync
from app.worker import tarefa_enviar_oferta_shopee_grupos


async def main() -> None:
    print("[1/4] Carregando campanhas ativas com grupos...")
    async with FabricaSessaoAsync() as sessao:
        res_camp = await sessao.execute(
            select(GrupoCampanha)
            .where(GrupoCampanha.ativo == True)  # noqa: E712
        )
        campanhas = res_camp.scalars().all()

        if not campanhas:
            print("Nenhuma campanha ativa encontrada.")
            return

        campanha = campanhas[0]
        usuario_id = campanha.usuario_id
        persona_id = campanha.persona_id
        print(f"Campanha: {campanha.nome} | usuario={usuario_id} | persona={persona_id}")

        res_persona = await sessao.execute(
            select(Persona).where(Persona.id == persona_id, Persona.ativa == True)  # noqa: E712
        )
        persona = res_persona.scalar_one_or_none()
        if persona is None:
            print("Persona da campanha não está ativa.")
            return

        print("[2/4] Buscando produtos aprovados...")
        res_prod = await sessao.execute(
            select(ProdutoShopee).where(ProdutoShopee.status == StatusProduto.APROVADO)
        )
        produtos = res_prod.scalars().all()
        if not produtos:
            print("Nenhum produto aprovado para disparar.")
            return

        print(f"Total aprovados: {len(produtos)}")

        print("[3/4] Garantindo análises relevantes e enfileirando envios...")
        enfileirados = 0
        analises_criadas = 0

        for produto in produtos:
            res_ana = await sessao.execute(
                select(AnaliseProdutoPersona).where(
                    AnaliseProdutoPersona.produto_id == produto.id,
                    AnaliseProdutoPersona.persona_id == persona_id,
                )
            )
            analise = res_ana.scalar_one_or_none()

            if analise is None:
                analise = AnaliseProdutoPersona(
                    produto_id=produto.id,
                    persona_id=persona_id,
                    relevante=True,
                    pontuacao_relevancia=10.0,
                    justificativa="Aprovacao manual para disparo",
                    texto_gerado=None,
                    gerado_em=datetime.now(timezone.utc),
                )
                sessao.add(analise)
                await sessao.flush()
                analises_criadas += 1
            elif not analise.relevante:
                analise.relevante = True
                analise.pontuacao_relevancia = max(float(analise.pontuacao_relevancia or 0), 10.0)
                if not analise.justificativa:
                    analise.justificativa = "Aprovacao manual para disparo"
                await sessao.flush()

            tarefa_enviar_oferta_shopee_grupos.delay(str(analise.id), str(usuario_id))
            enfileirados += 1

        await sessao.commit()

    print("[4/4] Finalizado")
    print(f"Analises criadas: {analises_criadas}")
    print(f"Envios enfileirados: {enfileirados}")


if __name__ == "__main__":
    asyncio.run(main())
