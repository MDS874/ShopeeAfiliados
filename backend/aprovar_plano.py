#!/usr/bin/env python3
"""
Script manual para aprovar a 'compra' de um plano.

Uso:
  python aprovar_plano.py <email_usuario> [nome_plano]

Exemplo:
  python aprovar_plano.py joao@exemplo.com Pro

Se nome_plano não for informado, lista os planos disponíveis.
"""
import asyncio
import sys
import os

# Adiciona o diretório backend ao path
sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker


async def main():
    from app.nucleo.config import obter_configuracoes
    from app.modelos.usuario import Usuario
    from app.modelos.plano import Plano

    cfg = obter_configuracoes()
    engine = create_async_engine(cfg.database_url, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with AsyncSessionLocal() as sessao:
        # Listar planos disponíveis
        planos_res = await sessao.execute(select(Plano).where(Plano.ativo == True))
        planos = planos_res.scalars().all()

        if len(sys.argv) < 2:
            print("\nUso: python aprovar_plano.py <email_usuario> [nome_plano]\n")
            print("Planos disponíveis:")
            for p in planos:
                print(f"  - {p.nome}  (R$ {p.preco_mensal:.2f}/mês)")
            return

        email = sys.argv[1]
        nome_plano = sys.argv[2] if len(sys.argv) >= 3 else None

        # Buscar usuário
        res = await sessao.execute(select(Usuario).where(Usuario.email == email))
        usuario = res.scalar_one_or_none()
        if not usuario:
            print(f"[ERRO] Usuário não encontrado: {email}")
            return

        if not nome_plano:
            print(f"\nUsuário: {usuario.nome} <{usuario.email}>")
            print(f"Plano atual: {usuario.plano_id}")
            print("\nPlanos disponíveis:")
            for p in planos:
                print(f"  - {p.nome}  (R$ {p.preco_mensal:.2f}/mês)")
            print("\nExecute novamente com o nome do plano para aprovar.")
            return

        plano = next((p for p in planos if p.nome.lower() == nome_plano.lower()), None)
        if not plano:
            print(f"[ERRO] Plano '{nome_plano}' não encontrado.")
            print("Planos disponíveis:", [p.nome for p in planos])
            return

        usuario.plano_id = plano.id
        await sessao.commit()

        print(f"\n✓ Plano '{plano.nome}' aprovado para {usuario.nome} <{email}>")
        print(f"  Plano ID: {plano.id}")


if __name__ == "__main__":
    asyncio.run(main())
