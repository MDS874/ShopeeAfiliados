import asyncio
import sys
sys.path.insert(0, '/app')

import uuid as uuid_mod
from datetime import datetime, timezone
from sqlalchemy import select
from app.nucleo.banco import FabricaSessaoAsync
from app.modelos.produto_shopee import ProdutoShopee, AnaliseProdutoPersona, StatusProduto, GrupoCampanha, SendQueue, StatusFilaEnvio, OrigemMatch
from app.modelos.persona import Persona
from app.modelos.usuario import Usuario, StatusUsuario
from app.modulos.classificador.gemini import ClassificadorGemini
from app.modulos.classificador.pre_filtro import pre_filtrar_produto_persona

produto_id = '3284fa92-7497-4f69-97e4-b05d96491831'
uid_produto = uuid_mod.UUID(produto_id)

async def main():
    async with FabricaSessaoAsync() as sessao:
        produto = (await sessao.execute(select(ProdutoShopee).where(ProdutoShopee.id == uid_produto))).scalar_one_or_none()
        print(f"Produto: {produto.nome[:40] if produto else 'NAO ENCONTRADO'}")
        
        usuarios = (await sessao.execute(select(Usuario).where(Usuario.status == StatusUsuario.ATIVO))).scalars().all()
        print(f"Usuarios ativos: {len(usuarios)}")
        
        classificador = ClassificadorGemini()
        analises_criadas = 0
        agora = datetime.now(timezone.utc)
        
        for usuario in usuarios:
            personas = (await sessao.execute(select(Persona).where(
                Persona.usuario_id == usuario.id,
                Persona.ativa == True,
            ))).scalars().all()
            print(f"  Usuario {usuario.email}: {len(personas)} personas ativas")
            
            for persona in personas:
                print(f"    -> Persona: {persona.nome}")
                
                res_analise = await sessao.execute(select(AnaliseProdutoPersona).where(
                    AnaliseProdutoPersona.produto_id == uid_produto,
                    AnaliseProdutoPersona.persona_id == persona.id,
                ))
                if res_analise.scalar_one_or_none():
                    print("    -> Analise ja existe, pulando")
                    continue
                
                pre = pre_filtrar_produto_persona(produto, persona, estrategia="flexivel")
                print(f"    -> Pre-filtro: {pre.motivo} score={pre.score}")
                if not pre.enviar_para_ia:
                    continue
                
                class _ProdutoProxy:
                    id = produto.id
                    titulo = produto.nome
                    preco_original = float(produto.preco_original) if produto.preco_original else None
                    percentual_desconto = float(produto.percentual_desconto or 0)
                    nota_media = float(produto.avaliacao) if produto.avaliacao else None
                    quantidade_vendas = int(produto.quantidade_vendida or 0)
                    descricao = f"Desconto: {float(produto.percentual_desconto or 0):.0f}% | Comissão: {float(produto.percentual_comissao):.1f}%"
                    preco_atual = float(produto.preco_com_desconto or 0)
                    categorias = produto.tags or []
                    marketplace = "shopee"

                try:
                    resultado_ia = await classificador.classificar(_ProdutoProxy(), persona)
                except Exception as exc_gemini:
                    print(f"    -> Gemini erro (exc): {exc_gemini}")
                    continue
                
                if resultado_ia is None:
                    print("    -> Gemini retornou None")
                    continue
                
                print(f"    -> Gemini: pontuacao={resultado_ia.get('pontuacao')} aprovado={resultado_ia.get('aprovado')}")
                
                is_relevant = bool(resultado_ia.get("aprovado", False))
                relevance_score = float(resultado_ia.get("pontuacao", 0.0))
                aprovado = is_relevant and relevance_score >= 6.0
                
                analise = AnaliseProdutoPersona(
                    produto_id=uid_produto,
                    persona_id=persona.id,
                    pontuacao_relevancia=relevance_score,
                    relevante=aprovado,
                    justificativa=resultado_ia.get("motivo"),
                    texto_gerado=resultado_ia.get("offer_text") or resultado_ia.get("destaque_principal"),
                    gerado_em=agora,
                    origin=OrigemMatch.AUTO,
                )
                sessao.add(analise)
                analises_criadas += 1
                print(f"    -> Analise criada (aprovado={aprovado})")
                
                if aprovado:
                    await sessao.flush()
                    print("    -> Flush OK, verificando campanhas...")
                    
                    campanhas = (await sessao.execute(select(GrupoCampanha).where(
                        GrupoCampanha.usuario_id == usuario.id,
                        GrupoCampanha.persona_id == persona.id,
                        GrupoCampanha.ativo == True,
                    ))).scalars().all()
                    print(f"    -> Campanhas ativas: {len(campanhas)}")
                    
                    for campanha in campanhas:
                        res_fila = await sessao.execute(select(SendQueue).where(
                            SendQueue.campaign_id == campanha.id,
                            SendQueue.product_id == uid_produto,
                            SendQueue.status.in_([StatusFilaEnvio.PENDING, StatusFilaEnvio.GENERATING, StatusFilaEnvio.READY, StatusFilaEnvio.SENDING]),
                        ))
                        if res_fila.scalar_one_or_none() is None:
                            item_fila = SendQueue(
                                campaign_id=campanha.id,
                                user_id=usuario.id,
                                product_id=uid_produto,
                                persona_id=persona.id,
                                origin=OrigemMatch.AUTO,
                                status=StatusFilaEnvio.PENDING,
                                scheduled_after=agora,
                            )
                            sessao.add(item_fila)
                            print(f"    -> Item adicionado à fila para campanha {campanha.id}")
        
        print(f"\n-> Totais: {analises_criadas} analises criadas")
        
        try:
            await sessao.commit()
            print("-> COMMIT OK!")
        except Exception as e:
            print(f"-> COMMIT ERRO: {type(e).__name__}: {e}")
            import traceback; traceback.print_exc()

asyncio.run(main())
