"""
Script temporário para forçar análise de todos os produtos pendentes.
Executa: docker compose exec api python forcar_analise.py
"""
import asyncio
from sqlalchemy import select
from app.nucleo.banco import FabricaSessaoAsync
from app.modelos.produto_shopee import ProdutoShopee, StatusProduto
from app.worker import tarefa_analisar_produto_shopee


async def main():
    print("🔍 Buscando produtos pendentes...")
    
    async with FabricaSessaoAsync() as sessao:
        resultado = await sessao.execute(
            select(ProdutoShopee).where(ProdutoShopee.status == StatusProduto.PENDENTE)
        )
        produtos = resultado.scalars().all()
        
        total = len(produtos)
        print(f"📦 Encontrados {total} produtos pendentes")
        
        if total == 0:
            print("✅ Nenhum produto pendente para analisar!")
            return
        
        print(f"🚀 Enfileirando {total} análises...")
        
        enfileirados = 0
        for produto in produtos:
            try:
                tarefa_analisar_produto_shopee.delay(str(produto.id))
                enfileirados += 1
                if enfileirados % 10 == 0:
                    print(f"   ⏳ {enfileirados}/{total} enfileirados...")
            except Exception as e:
                print(f"   ❌ Erro ao enfileirar {produto.id}: {e}")
        
        print(f"\n✅ Total enfileirado: {enfileirados}/{total}")
        print(f"⏰ As análises serão processadas pelo worker automaticamente")
        print(f"📊 Acompanhe os logs: docker compose logs -f worker")


if __name__ == "__main__":
    asyncio.run(main())
