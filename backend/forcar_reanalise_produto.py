"""
Script para forcar reanálise de um produto específico para uma persona.
Remove análise anterior e dispara nova task.
"""
import asyncio
import sys
sys.path.insert(0, '/app')

NOME_PRODUTO = "Creme Clareador para Virilha Linha Deborah Secco Intt 50g"

async def main():
    from sqlalchemy import select, delete
    from app.nucleo.banco import FabricaSessaoAsync
    from app.modelos.produto_shopee import ProdutoShopee, AnaliseProdutoPersona
    from app.modelos.persona import Persona

    async with FabricaSessaoAsync() as sessao:
        # Buscar produto pelo nome
        r = await sessao.execute(
            select(ProdutoShopee).where(
                ProdutoShopee.nome.ilike(f"%Creme Clareador%Virilha%Deborah Secco%")
            )
        )
        produtos = r.scalars().all()

        if not produtos:
            print("Produto nao encontrado. Tentando busca mais ampla...")
            r2 = await sessao.execute(
                select(ProdutoShopee).where(ProdutoShopee.nome.ilike("%Creme Clareador%Virilha%"))
            )
            produtos = r2.scalars().all()

        if not produtos:
            print("ERRO: Produto não encontrado no banco de dados.")
            return

        for produto in produtos:
            print(f"Produto encontrado: {produto.nome}")
            print(f"  ID: {produto.id}")
            print(f"  Status: {produto.status}")

            # Mostrar análises existentes
            r_analises = await sessao.execute(
                select(AnaliseProdutoPersona, Persona.nome)
                .join(Persona, Persona.id == AnaliseProdutoPersona.persona_id)
                .where(AnaliseProdutoPersona.produto_id == produto.id)
            )
            rows = r_analises.all()
            print(f"\n  Análises existentes ({len(rows)}):")
            for analise, persona_nome in rows:
                print(f"    Persona: {persona_nome} | relevante={analise.relevante} | criado={analise.criado_em}")

            # Buscar personas do usuário (mesma query que o sistema usa)
            r_personas = await sessao.execute(
                select(Persona).where(Persona.usuario_id == produto.usuario_id)
            )
            personas = r_personas.scalars().all()
            print(f"\n  Personas do usuário ({len(personas)}):")
            for p in personas:
                print(f"    {p.nome} (id={p.id})")

            # Deletar análises existentes para forçar reanálise
            if rows:
                await sessao.execute(
                    delete(AnaliseProdutoPersona).where(
                        AnaliseProdutoPersona.produto_id == produto.id
                    )
                )
                await sessao.commit()
                print(f"\n  Análises anteriores deletadas ({len(rows)} entradas)")

        print("\nDispararando reanálise via Celery...")
        from app.worker import tarefa_analisar_produto_shopee
        for produto in produtos:
            tarefa_analisar_produto_shopee.delay(str(produto.id))
            print(f"  Task disparada para produto {produto.id}")

        print("\nAguardando 30s para resultado...")

async def verificar():
    import time
    time.sleep(30)

    from sqlalchemy import select
    from app.nucleo.banco import FabricaSessaoAsync
    from app.modelos.produto_shopee import ProdutoShopee, AnaliseProdutoPersona
    from app.modelos.persona import Persona

    async with FabricaSessaoAsync() as sessao:
        r = await sessao.execute(
            select(ProdutoShopee).where(
                ProdutoShopee.nome.ilike("%Creme Clareador%Virilha%")
            )
        )
        produtos = r.scalars().all()
        for produto in produtos:
            r_analises = await sessao.execute(
                select(AnaliseProdutoPersona, Persona.nome)
                .join(Persona, Persona.id == AnaliseProdutoPersona.persona_id)
                .where(AnaliseProdutoPersona.produto_id == produto.id)
            )
            rows = r_analises.all()
            print(f"\n=== RESULTADO DA REANÁLISE ===")
            print(f"Produto: {produto.nome}")
            for analise, persona_nome in rows:
                print(f"  Persona: {persona_nome}")
                print(f"    relevante={analise.relevante} score={analise.pontuacao}")
                print(f"    razao={analise.razao_relevancia}")
                print(f"    aprovado_em={analise.criado_em}")

if __name__ == "__main__":
    asyncio.run(main())
    asyncio.run(verificar())
