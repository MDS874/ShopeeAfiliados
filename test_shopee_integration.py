"""
Script de teste para validar integração Shopee corrigida.
Testa autenticação SHA256 e busca de ofertas.
"""
import asyncio
import os
import sys
from pathlib import Path

# Adicionar backend ao path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

os.environ.setdefault("AMBIENTE", "desenvolvimento")
os.environ.setdefault("SHOPEE_MOCK", "false")  # Alterar para "true" se não tiver credenciais


async def main():
    from app.modulos.scraper.shopee import buscar_todas_ofertas
    
    print("🔍 Testando busca de ofertas Shopee...")
    print("=" * 60)
    
    try:
        produtos = await buscar_todas_ofertas(
            max_produtos=5,
            min_comissao=5.0
        )
        
        print(f"\n✅ Sucesso! {len(produtos)} produtos encontrados\n")
        
        for i, produto in enumerate(produtos, 1):
            print(f"Produto {i}:")
            print(f"  ID: {produto.get('itemId')}")
            print(f"  Nome: {produto.get('productName')}")
            print(f"  Comissão: {float(produto.get('commissionRate', 0)) * 100:.2f}%")
            print(f"  Preço: R$ {float(produto.get('priceMin', 0)) / 100000:.2f}")
            print(f"  Vendas: {produto.get('sales')}")
            print()
            
    except Exception as e:
        print(f"\n❌ Erro: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
