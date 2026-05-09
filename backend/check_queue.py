import asyncio, sys
sys.path.insert(0, '/app')

async def check():
    from app.nucleo.banco import FabricaSessaoAsync
    from app.modelos.produto_shopee import (
        ProdutoClonado, StatusConversao, SendQueue, StatusFilaEnvio,
        HistoricoEnvio, GrupoCampanha, GrupoWhatsAppCampanha, StatusGrupo
    )
    from sqlalchemy import select, func

    async with FabricaSessaoAsync() as s:
        # Cupons por status
        r = await s.execute(
            select(ProdutoClonado.status_conversao, func.count())
            .where(ProdutoClonado.nome_produto == 'CUPOM')
            .group_by(ProdutoClonado.status_conversao)
        )
        print('=== CUPONS POR STATUS ===')
        for row in r.all():
            print(f'  {row[0]}: {row[1]}')

        # Ultimos 3 cupons SUCESSO
        r3 = await s.execute(
            select(ProdutoClonado)
            .where(ProdutoClonado.nome_produto == 'CUPOM', ProdutoClonado.status_conversao == StatusConversao.SUCESSO)
            .order_by(ProdutoClonado.criado_em.desc())
            .limit(3)
        )
        items3 = r3.scalars().all()
        print(f'\n=== ULTIMOS 3 CUPONS SUCESSO ===')
        for i in items3:
            print(f'  id={i.id} criado={i.criado_em} url_afiliado={str(i.url_afiliado or "")[:60]}')
            print(f'  msg_gerada={str(i.mensagem_gerada or "")[:80]}')

        # Ultimos 3 cupons ERRO
        r4 = await s.execute(
            select(ProdutoClonado)
            .where(ProdutoClonado.nome_produto == 'CUPOM', ProdutoClonado.status_conversao == StatusConversao.ERRO)
            .order_by(ProdutoClonado.criado_em.desc())
            .limit(3)
        )
        items4 = r4.scalars().all()
        print(f'\n=== ULTIMOS 3 CUPONS ERRO ===')
        for i in items4:
            print(f'  id={i.id} criado={i.criado_em} err={i.erro_conversao}')

        # SendQueue por status
        r5 = await s.execute(
            select(SendQueue.status, func.count())
            .group_by(SendQueue.status)
        )
        print('\n=== SEND QUEUE POR STATUS ===')
        for row in r5.all():
            print(f'  {row[0]}: {row[1]}')

        # Ultimos 5 FAILED
        r6 = await s.execute(
            select(SendQueue)
            .where(SendQueue.status == StatusFilaEnvio.FAILED)
            .order_by(SendQueue.criado_em.desc())
            .limit(5)
        )
        items6 = r6.scalars().all()
        print(f'\n=== ULTIMOS 5 FAILED ===')
        for i in items6:
            print(f'  id={i.id} product_id={i.product_id} criado={i.criado_em}')
            print(f'  err={i.error_message}')

        # HistoricoEnvio count por grupo
        r7 = await s.execute(
            select(HistoricoEnvio.grupo_id, func.count())
            .group_by(HistoricoEnvio.grupo_id)
        )
        rows7 = r7.all()
        print(f'\n=== HISTORICO ENVIOS POR GRUPO ({len(rows7)} grupos) ===')
        for row in rows7:
            print(f'  grupo_id={row[0]} enviados={row[1]}')

        # Grupos ABERTO disponíveis
        r8 = await s.execute(
            select(GrupoWhatsAppCampanha)
            .where(GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO)
        )
        grupos = r8.scalars().all()
        print(f'\n=== GRUPOS ABERTOS ({len(grupos)}) ===')
        for g in grupos:
            print(f'  id={g.id} campanha_id={g.campanha_id} jid={g.id_grupo_whatsapp}')
            print(f'    max_msgs_dia={g.max_msgs_dia} msgs_hoje={g.msgs_hoje}')

        # Campanhas ativas
        r9 = await s.execute(
            select(GrupoCampanha).where(GrupoCampanha.ativo == True)
        )
        campanhas = r9.scalars().all()
        print(f'\n=== CAMPANHAS ATIVAS ({len(campanhas)}) ===')
        for c in campanhas:
            print(f'  id={c.id} nome={c.nome} usuario_id={c.usuario_id}')

asyncio.run(check())
