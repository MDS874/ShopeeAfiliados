import asyncio, sys
sys.path.insert(0, '/app')

async def check():
    from app.nucleo.banco import FabricaSessaoAsync
    from app.modelos.produto_shopee import (
        HistoricoEnvio, GrupoCampanha, GrupoWhatsAppCampanha, StatusGrupo
    )
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
    from sqlalchemy import select, func, text
    from datetime import datetime, timezone

    async with FabricaSessaoAsync() as s:
        agora = datetime.now(timezone.utc)
        inicio_dia = agora.replace(hour=0, minute=0, second=0, microsecond=0)

        # Envios hoje por grupo
        r = await s.execute(
            select(HistoricoEnvio.grupo_id, func.count())
            .where(HistoricoEnvio.enviado_em >= inicio_dia)
            .group_by(HistoricoEnvio.grupo_id)
        )
        print('=== ENVIOS HOJE POR GRUPO ===')
        for row in r.all():
            print(f'  grupo_id={row[0]} enviados_hoje={row[1]}')

        # Total envios por grupo (all time)
        r2 = await s.execute(
            select(HistoricoEnvio.grupo_id, func.count())
            .group_by(HistoricoEnvio.grupo_id)
        )
        print('\n=== ENVIOS TOTAIS POR GRUPO ===')
        for row in r2.all():
            print(f'  grupo_id={row[0]} total={row[1]}')

        # Grupos ABERTO com campanha e limit
        r3 = await s.execute(
            select(GrupoWhatsAppCampanha, GrupoCampanha)
            .join(GrupoCampanha, GrupoWhatsAppCampanha.campanha_id == GrupoCampanha.id)
            .where(GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO)
        )
        print('\n=== GRUPOS ABERTOS + CAMPANHAS ===')
        for grupo, campanha in r3.all():
            print(f'  grupo_id={grupo.id}')
            print(f'    jid={grupo.id_grupo_whatsapp}')
            print(f'    campanha={campanha.nome} max_por_dia={campanha.max_envios_por_dia}')
            print(f'    horario={campanha.horario_inicio_envio} - {campanha.horario_fim_envio}')

        # All ABERTO groups (to see their JID)
        r4 = await s.execute(
            select(GrupoWhatsAppCampanha)
            .where(GrupoWhatsAppCampanha.status == StatusGrupo.ABERTO)
        )
        grupos = r4.scalars().all()
        print(f'\n=== ALL ABERTO GROUPS ({len(grupos)}) ===')
        for g in grupos:
            print(f'  id={g.id} jid={g.id_grupo_whatsapp} campanha_id={g.campanha_id}')

        # Instancias WhatsApp
        r5 = await s.execute(select(InstanciaWhatsapp))
        instances = r5.scalars().all()
        print(f'\n=== INSTANCIAS WHATSAPP ({len(instances)}) ===')
        for inst in instances:
            print(f'  id={inst.id} usuario_id={inst.usuario_id} status={inst.status}')
            print(f'    porta_host={inst.porta_host}')

        # Check daily limit for each ABERTO group
        print('\n=== LIMITE DIARIO POR GRUPO ABERTO ===')
        for g in grupos:
            # Get campaign
            r_camp = await s.execute(
                select(GrupoCampanha).where(GrupoCampanha.id == g.campanha_id)
            )
            camp = r_camp.scalar_one_or_none()
            if camp:
                r_count = await s.execute(
                    select(func.count(HistoricoEnvio.id)).where(
                        HistoricoEnvio.grupo_id == g.id,
                        HistoricoEnvio.enviado_em >= inicio_dia,
                    )
                )
                hoje = r_count.scalar_one()
                limite = camp.max_envios_por_dia
                print(f'  grupo={g.id} hoje={hoje} limite={limite} BLOQUEADO={hoje >= limite}')

asyncio.run(check())
