import asyncio
import sys
sys.path.insert(0, '/app')

from app.nucleo.banco import FabricaSessaoAsync
from app.modelos.produto_shopee import ProdutoShopee
from app.modelos.persona import Persona
from app.modulos.classificador.gemini import ClassificadorGemini
from sqlalchemy import select

async def main():
    async with FabricaSessaoAsync() as sessao:
        produto = (await sessao.execute(
            select(ProdutoShopee).where(ProdutoShopee.shopee_product_id == '22993672474')
        )).scalar_one()
        
        persona = (await sessao.execute(
            select(Persona).where(Persona.id == '812168f0-f63d-499c-859b-1d76c81c425e')
        )).scalar_one()
        
        print("nome:", produto.nome[:50])
        print("percentual_comissao:", produto.percentual_comissao)
        print("tipo comissao:", type(produto.percentual_comissao))
        
        # Replicar o _ProdutoProxy do worker
        class _ProdutoProxy:
            id = produto.id
            titulo = produto.nome
            preco_original = float(produto.preco_original) if produto.preco_original else None
            percentual_desconto = float(produto.percentual_desconto or 0)
            nota_media = float(produto.avaliacao) if produto.avaliacao else None
            quantidade_vendas = int(produto.quantidade_vendida or 0)
            descricao = (
                f"Desconto: {float(produto.percentual_desconto or 0):.0f}%"
                f" | Comissão: {float(produto.percentual_comissao):.1f}%"
            )
            preco_atual = float(produto.preco_com_desconto or 0)
            categorias = produto.tags or []
            marketplace = "shopee"

        print("preco_original:", _ProdutoProxy.preco_original)
        print("pontuacao_minima persona:", persona.pontuacao_minima)
        
        classificador = ClassificadorGemini()
        try:
            resultado = await classificador.classificar(_ProdutoProxy(), persona)
            print("\n=== RESULTADO CLASSIFICAR() ===")
            print(resultado)
        except Exception as e:
            print("\n=== ERRO em classificar() ===")
            print(type(e).__name__, str(e))
            import traceback
            traceback.print_exc()

asyncio.run(main())
