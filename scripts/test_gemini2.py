import asyncio
import sys
sys.path.insert(0, '/app')

import google.generativeai as genai
from app.nucleo.config import obter_configuracoes
from app.nucleo.banco import FabricaSessaoAsync
from app.modelos.produto_shopee import ProdutoShopee
from app.modelos.persona import Persona
from app.modulos.classificador.gemini import ClassificadorGemini
from sqlalchemy import select

cfg = obter_configuracoes()
genai.configure(api_key=cfg.gemini_api_key)

async def main():
    async with FabricaSessaoAsync() as sessao:
        produto = (await sessao.execute(
            select(ProdutoShopee).where(ProdutoShopee.shopee_product_id == '22993672474')
        )).scalar_one()
        
        persona = (await sessao.execute(
            select(Persona).where(Persona.id == '812168f0-f63d-499c-859b-1d76c81c425e')
        )).scalar_one()
        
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
        
        classificador = ClassificadorGemini()
        prompt = classificador._construir_prompt(_ProdutoProxy(), persona)
        print("=== PROMPT (primeiros 500 chars) ===")
        print(prompt[:500])
        print("... (total chars:", len(prompt), ")")
        
        # Fazer chamada direta para ver resposta bruta
        modelo = genai.GenerativeModel(
            model_name='gemini-2.5-flash',
            generation_config={
                'temperature': 0.2,
                'max_output_tokens': 1500,
                'response_mime_type': 'application/json',
            },
        )
        
        try:
            resposta = await asyncio.to_thread(modelo.generate_content, prompt)
            try:
                txt = resposta.text or ''
            except Exception as e:
                txt = ''
                print('resposta.text ERRO:', type(e).__name__, str(e))
            print('\n=== RESPOSTA BRUTA ===')
            print(repr(txt[:1000]))
            
            # Tentar via to_dict
            try:
                d = resposta.to_dict()
                cands_d = d.get('candidates', [])
                if cands_d:
                    partes = ((cands_d[0].get('content') or {}).get('parts') or [])
                    for p in partes:
                        print('PARTE:', repr(str(p.get('text', ''))[:200]))
            except Exception as e2:
                print('to_dict ERRO:', e2)
            
            cands = getattr(resposta, 'candidates', []) or []
            if cands:
                c = cands[0]
                print("FINISH_REASON:", getattr(c, 'finish_reason', 'N/A'))
                safety = getattr(c, 'safety_ratings', [])
                if safety:
                    for s in safety:
                        print(f"  safety: {s}")
        except Exception as e:
            print('ERRO:', type(e).__name__, str(e))

asyncio.run(main())
