import asyncio, sys
sys.path.insert(0, '/app')

async def check():
    from app.nucleo.banco import FabricaSessaoAsync
    from app.modelos.produto_shopee import (
        SendQueue, StatusFilaEnvio, HistoricoEnvio, GrupoCampanha,
        GrupoWhatsAppCampanha, StatusGrupo, ProdutoClonado
    )
    from sqlalchemy import select, func
    import uuid

    async with FabricaSessaoAsync() as s:
        # Check FAILED items: which campaigns are they in?
        r = await s.execute(
            select(SendQueue)
            .where(SendQueue.status == StatusFilaEnvio.FAILED)
            .order_by(SendQueue.criado_em.desc())
        )
        failed_items = r.scalars().all()
        print(f'=== FAILED ITEMS ({len(failed_items)}) COM DETALHES ===')
        for item in failed_items:
            # Get campaign
            r_camp = await s.execute(
                select(GrupoCampanha).where(GrupoCampanha.id == item.campaign_id)
            )
            camp = r_camp.scalar_one_or_none()
            camp_nome = camp.nome if camp else 'N/A'

            # Get groups in this campaign that are ABERTO
            r_grp = await s.execute(
                select(GrupoWhatsAppCampanha).where(
                    GrupoWhatsAppCampanha.campanha_id == item.campaign_id,
                    GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO,
                )
            )
            grupos = r_grp.scalars().all()

            print(f'\n  send_queue_id={item.id} campaign="{camp_nome}" product={item.product_id}')
            for g in grupos:
                # Check if product already in historico for this group
                r_dup = await s.execute(
                    select(func.count(HistoricoEnvio.id)).where(
                        HistoricoEnvio.grupo_id == g.id,
                        HistoricoEnvio.produto_id == item.product_id,
                    )
                )
                dup_count = r_dup.scalar_one()
                print(f'    grupo={g.id} jid={g.id_grupo_whatsapp} duplicata={dup_count > 0}')

        # Now check cupons: verify if enviar_mensagem was actually called
        # by checking if there's any log / or check the JIDs
        r2 = await s.execute(
            select(ProdutoClonado)
            .where(ProdutoClonado.nome_produto == 'CUPOM')
            .order_by(ProdutoClonado.criado_em.desc())
            .limit(5)
        )
        cupons = r2.scalars().all()
        print(f'\n=== CUPONS RECENTES (top 5) ===')
        for c in cupons:
            print(f'  id={c.id} status={c.status_conversao} usuario={c.usuario_id}')
            print(f'  url_afiliado={c.url_afiliado}')
            print(f'  msg_gerada (60ch)={str(c.mensagem_gerada or "")[:60]}')

        # Check: is there a 3rd group (958e6e51) that has 0 historico?
        # And which campaign's FAILED items belong to campaigns with empty historico?
        grp_id_3 = uuid.UUID('958e6e51-7c4f-4090-8caf-92c333692f31')
        r3 = await s.execute(
            select(GrupoWhatsAppCampanha).where(GrupoWhatsAppCampanha.id == grp_id_3)
        )
        grp3 = r3.scalar_one_or_none()
        if grp3:
            print(f'\n=== GRUPO 3 (sem historico) ===')
            print(f'  campanha_id={grp3.campanha_id}')
            r_camp3 = await s.execute(
                select(GrupoCampanha).where(GrupoCampanha.id == grp3.campanha_id)
            )
            camp3 = r_camp3.scalar_one_or_none()
            if camp3:
                print(f'  campanha nome={camp3.nome} ativo={camp3.ativo}')

asyncio.run(check())
