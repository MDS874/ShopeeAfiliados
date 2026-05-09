import asyncio
import json
import time

CATS_L1 = {
    100001: "Celulares e Dispositivos",
    100006: "Computadores e Acessórios",
    100013: "Eletrodomésticos",
    100018: "Câmeras e Drones",
    100022: "Áudio",
    100030: "Jogos e Consoles",
    100035: "Beleza",
    100041: "Saúde",
    100046: "Roupas Femininas",
    100054: "Roupas Masculinas",
    100060: "Sapatos",
    100068: "Bolsas e Acessórios",
    100091: "Esportes e Lazer",
    100109: "Brinquedos e Hobbies",
    100154: "Alimentos e Bebidas",
    100195: "Animais Domésticos",
    100535: "Viagens e Bagagens",
    100578: "Casa e Construção",
    100630: "Mãe e Bebê",
    100634: "Livros",
    100636: "Papelaria",
    100638: "Automóveis",
    100640: "Motocicletas",
    100645: "Hobbies e Coleções",
}

MAX_POR_CAT = 1000  # 50 páginas * 20 produtos


async def buscar_categoria(s, cat_id, nome):
    from app.modulos.scraper.shopee import ShopeeService

    produtos = []
    pagina = 0
    while len(produtos) < MAX_POR_CAT:
        pagina += 1
        q = (
            "{"
            "productOfferV2(page:%d,productCatId:%d,sortType:2){"
            "nodes{itemId productName commissionRate sales priceDiscountRate}"
            "pageInfo{hasNextPage}"
            "}}"
        ) % (pagina, cat_id)
        try:
            data = await s._graphql(q)
            nodes = data.get("data", {}).get("productOfferV2", {}).get("nodes", [])
            hn = data.get("data", {}).get("productOfferV2", {}).get("pageInfo", {}).get("hasNextPage")
            produtos.extend(nodes)
            if not hn or not nodes:
                break
            await asyncio.sleep(1.5)  # respeita rate limit
        except Exception as e:
            print("  ERRO pagina %d: %s" % (pagina, e))
            await asyncio.sleep(10)  # backoff em caso de rate limit
            break

    comissao_media = 0.0
    vendas_media = 0
    if produtos:
        comissao_media = round(
            sum(float(p.get("commissionRate", 0)) * 100 for p in produtos) / len(produtos), 1
        )
        vendas_media = int(sum(int(p.get("sales", 0)) for p in produtos) / len(produtos))

    print(
        "cat=%d | %-35s | %4d produtos | %2d pag | comissao_media=%.1f%% | vendas_media=%d"
        % (cat_id, nome, len(produtos), pagina, comissao_media, vendas_media)
    )
    return {
        "cat_id": cat_id,
        "nome": nome,
        "total": len(produtos),
        "paginas": pagina,
        "comissao_media": comissao_media,
        "vendas_media": vendas_media,
    }


async def main():
    from app.modulos.scraper.shopee import ShopeeService

    s = ShopeeService()
    resumo = []
    for cat_id, nome in CATS_L1.items():
        r = await buscar_categoria(s, cat_id, nome)
        resumo.append(r)
        await asyncio.sleep(5)  # pausa entre categorias
    await s.close()

    total_geral = sum(r["total"] for r in resumo)
    print()
    print("=" * 80)
    print("TOTAL GERAL: %d produtos em %d categorias" % (total_geral, len(resumo)))
    print("=" * 80)

    with open("/tmp/shopee_cats_result.json", "w", encoding="utf-8") as f:
        json.dump({"total": total_geral, "categorias": resumo}, f, ensure_ascii=False, indent=2)
    print("Resultado salvo em /tmp/shopee_cats_result.json")


asyncio.run(main())
