"""
0026 taxonomia canônica de categorias

Cria tabelas `categorias` e `categorias_lojas` com a taxonomia canônica
store-agnostic (16 macros, 65 folhas) e o mapeamento completo dos IDs Shopee.
Também adiciona `categoria_canonica_id` em `produtos_shopee` e popula a partir
dos `categoria_ids` já existentes. Migra personas para IDs canônicos.

Revision ID: 0026_taxonomia_canonica
Revises: 0025_estilo_linguagem
Create Date: 2026-05-09
"""
from alembic import op
import sqlalchemy as sa

revision = '0026_taxonomia_canonica'
down_revision = '0025_estilo_linguagem'
branch_labels = None
depends_on = None


# ── Taxonomia: macros (parent_id = NULL) ─────────────────────────────────────
_MACROS = [
    (1,  'casa',               'Casa',                     1),
    (2,  'moda-feminina',      'Moda Feminina',             2),
    (3,  'moda-masculina',     'Moda Masculina',            3),
    (4,  'moda-infantil',      'Moda Infantil e Kids',      4),
    (5,  'moda-esportiva',     'Moda Esportiva',            5),
    (6,  'acessorios-moda',    'Acessórios de Moda',        6),
    (7,  'beleza',             'Beleza e Cuidados Pessoais',7),
    (8,  'saude',              'Saúde e Bem-estar',         8),
    (9,  'tecnologia',         'Tecnologia',                9),
    (10, 'bebe-maternidade',   'Bebê e Maternidade',        10),
    (11, 'brinquedos-hobbies', 'Brinquedos e Hobbies',      11),
    (12, 'pets',               'Pets',                      12),
    (13, 'alimentos-bebidas',  'Alimentos e Bebidas',       13),
    (14, 'automotivo',         'Automotivo',                14),
    (15, 'viagem-bagagem',     'Viagem e Bagagem',          15),
    (16, 'livros-papelaria',   'Livros, Papelaria e Arte',  16),
]

# ── Taxonomia: folhas (id, slug, nome, parent_id, ordem) ─────────────────────
_FOLHAS = [
    # Casa (1)
    (101, 'casa-decoracao',     'Decoração',                          1, 1),
    (102, 'casa-banheiro',      'Banheiro',                           1, 2),
    (103, 'casa-cama-banho',    'Cama e Banho',                       1, 3),
    (104, 'casa-cozinha-mesa',  'Cozinha e Mesa',                     1, 4),
    (105, 'casa-moveis',        'Móveis',                             1, 5),
    (106, 'casa-organizacao',   'Organização para Casa',              1, 6),
    (107, 'casa-ferramentas',   'Ferramentas e Construção',           1, 7),
    (108, 'casa-jardim',        'Jardim e Área Externa',              1, 8),
    (109, 'casa-fragrancias',   'Fragrâncias e Aromaterapia',         1, 9),
    (110, 'casa-festas',        'Artigos de Festa',                   1, 10),
    # Moda Feminina (2)
    (201, 'mf-roupas',          'Roupas Femininas',                   2, 1),
    (202, 'mf-lingerie',        'Lingerie e Pijamas',                 2, 2),
    (203, 'mf-calcados',        'Calçados Femininos',                 2, 3),
    (204, 'mf-bolsas',          'Bolsas Femininas',                   2, 4),
    (205, 'mf-relogios',        'Relógios e Joias Femininos',         2, 5),
    # Moda Masculina (3)
    (301, 'mm-roupas',          'Roupas Masculinas',                  3, 1),
    (302, 'mm-calcados',        'Calçados Masculinos',                3, 2),
    (303, 'mm-bolsas',          'Bolsas e Mochilas Masculinas',       3, 3),
    (304, 'mm-relogios',        'Relógios Masculinos',                3, 4),
    # Moda Infantil (4)
    (401, 'ki-roupas',          'Roupas Infantis',                    4, 1),
    (402, 'ki-calcados',        'Calçados Infantis',                  4, 2),
    (403, 'ki-acessorios',      'Acessórios Infantis',                4, 3),
    # Moda Esportiva (5)
    (501, 'es-roupas',          'Roupas Esportivas',                  5, 1),
    (502, 'es-calcados',        'Calçados Esportivos',                5, 2),
    (503, 'es-equipamentos',    'Acessórios e Equipamentos Esportivos', 5, 3),
    # Acessórios de Moda (6)
    (601, 'ac-joias',           'Joias, Bijuterias e Colares',        6, 1),
    (602, 'ac-oculos-chapeus',  'Óculos, Chapéus e Gorros',           6, 2),
    (603, 'ac-cintos',          'Cintos, Cachecóis e Luvas',          6, 3),
    (604, 'ac-cabelo',          'Acessórios de Cabelo',               6, 4),
    # Beleza (7)
    (701, 'be-maquiagem',       'Maquiagem',                          7, 1),
    (702, 'be-skincare',        'Skincare e Cuidados com o Rosto',    7, 2),
    (703, 'be-cabelo',          'Cuidados com o Cabelo',              7, 3),
    (704, 'be-corpo-banho',     'Corpo e Banho',                      7, 4),
    (705, 'be-perfumes',        'Perfumes e Fragrâncias',             7, 5),
    (706, 'be-utensilios',      'Utensílios de Beleza',               7, 6),
    (707, 'be-cuidados-masc',   'Cuidados Masculinos',                7, 7),
    # Saúde (8)
    (801, 'sa-suplementos',     'Suplementos e Vitaminas',            8, 1),
    (802, 'sa-equipamentos',    'Equipamentos e Suprimentos Médicos', 8, 2),
    (803, 'sa-higiene',         'Higiene e Cuidados Pessoais',        8, 3),
    # Tecnologia (9)
    (901, 'te-celulares',       'Celulares e Smartphones',            9, 1),
    (902, 'te-acess-cel',       'Capas e Acessórios para Celular',    9, 2),
    (903, 'te-tablets',         'Tablets e Wearables',                9, 3),
    (904, 'te-computadores',    'Computadores e Notebooks',           9, 4),
    (905, 'te-acess-pc',        'Acessórios para Computador',         9, 5),
    (906, 'te-tv-monitores',    'TV, Monitores e Projetores',         9, 6),
    (907, 'te-audio',           'Áudio e Som',                        9, 7),
    (908, 'te-cameras',         'Câmeras e Fotografia',               9, 8),
    (909, 'te-games',           'Games e Consoles',                   9, 9),
    (910, 'te-eletro-grandes',  'Eletrodomésticos Grandes',           9, 10),
    (911, 'te-eletro-pequenos', 'Eletrodomésticos Pequenos',          9, 11),
    # Bebê (10)
    (1001, 'bb-cuidados',       'Produtos e Cuidados para Bebê',      10, 1),
    (1002, 'bb-brinquedos',     'Brinquedos para Bebê',               10, 2),
    # Brinquedos (11)
    (1101, 'br-brinquedos',     'Brinquedos Infantis',                11, 1),
    (1102, 'br-hobbies',        'Hobbies e Artesanato',               11, 2),
    # Pets (12)
    (1201, 'pe-cuidados',       'Alimentação e Cuidados com Pets',    12, 1),
    (1202, 'pe-acessorios',     'Acessórios para Pets',               12, 2),
    # Alimentos (13)
    (1301, 'al-alimentos',      'Alimentos e Bebidas',                13, 1),
    # Automotivo (14)
    (1401, 'au-carro',          'Acessórios para Carro',              14, 1),
    (1402, 'au-moto',           'Acessórios para Moto',               14, 2),
    (1403, 'au-ferramentas',    'Ferramentas Veiculares',              14, 3),
    # Viagem (15)
    (1501, 'vi-bagagens',       'Malas e Bagagens',                   15, 1),
    (1502, 'vi-acessorios',     'Acessórios de Viagem',               15, 2),
    # Livros (16)
    (1601, 'li-livros',         'Livros e Revistas',                  16, 1),
    (1602, 'li-papelaria',      'Papelaria e Material Escolar',       16, 2),
    (1603, 'li-arte',           'Arte e Artesanato',                  16, 3),
]

# ── Mapeamento Shopee → ID canônico ──────────────────────────────────────────
# Chave: shopee_id  Valor: canonical leaf id
_SHOPEE_MAP: dict[int, int] = {
    # ── CASA ──────────────────────────────────────────────────────────────
    # L1 genérico → Decoração (default mais comum)
    100636: 101,
    # Decoração (101)
    100711: 101, 101156: 101,
    # Banheiro (102)
    100709: 102, 101132: 102, 101136: 102, 101160: 102,
    # Cama e Banho (103)
    100710: 103, 101146: 103,
    # Cozinha e Mesa (104)
    100717: 104, 100718: 104, 101220: 104, 101241: 104,
    # Móveis (105)
    100713: 105, 101174: 105,
    # Organização (106)
    100721: 106, 101207: 106, 101214: 106, 101253: 106,
    # Ferramentas e Construção (107)
    100715: 107, 100720: 107, 101191: 107, 101251: 107,
    # Jardim (108)
    100714: 108, 101181: 108,
    # Fragrâncias (109)
    100708: 109, 101128: 109,
    # Artigos de Festa (110)
    100722: 110, 101267: 110,
    # ── MODA FEMININA ─────────────────────────────────────────────────────
    # Roupas Femininas (201) — L1 + todas L2 exceto lingerie/pijamas
    100017: 201,
    100099: 201, 100100: 201, 100101: 201, 100102: 201, 100103: 201,
    100104: 201, 100105: 201, 100106: 201, 100108: 201, 100109: 201,
    100110: 201, 100115: 201, 100116: 201, 100118: 201,
    # Lingerie e Pijamas (202)
    100111: 202, 100112: 202,
    # Calçados Femininos (203)
    100532: 203, 100557: 203, 100559: 203, 100560: 203, 100561: 203, 100563: 203,
    # Bolsas Femininas (204)
    100016: 204, 100089: 204, 100091: 204, 100092: 204, 100093: 204,
    100094: 204, 100095: 204, 100096: 204, 100098: 204,
    # Relógios e Joias Femininos (205)
    100573: 205, 100575: 205,
    # ── MODA MASCULINA ────────────────────────────────────────────────────
    100011: 301,
    100047: 301, 100048: 301, 100049: 301, 100050: 301, 100052: 301,
    100053: 301, 100054: 301, 100055: 301, 100056: 301, 100057: 301,
    100059: 301, 100060: 301, 100061: 301, 100062: 301,
    # Calçados (302)
    100012: 302, 100064: 302, 100065: 302, 100066: 302, 100067: 302,
    100068: 302, 100069: 302, 100070: 302,
    # Bolsas/Mochilas (303)
    100533: 303, 100564: 303, 100565: 303, 100566: 303, 100567: 303,
    100568: 303, 100569: 303, 100570: 303, 100572: 303,
    # Relógios (304)
    100574: 304, 100577: 304,
    # ── MODA INFANTIL ─────────────────────────────────────────────────────
    100633: 401,
    100687: 401, 100691: 401,
    100692: 402, 100693: 402, 100688: 402,
    100689: 403, 100694: 403,
    # ── MODA ESPORTIVA ────────────────────────────────────────────────────
    100637: 501,
    100727: 501,
    100726: 502,
    100725: 503, 100728: 503,
    # ── ACESSÓRIOS DE MODA ────────────────────────────────────────────────
    100009: 601,
    100021: 601, 100022: 601, 100026: 601, 100027: 601, 100029: 601,
    100035: 601, 100036: 601,
    100028: 602, 100030: 602,
    100023: 603, 100024: 603, 100032: 603, 100033: 603,
    100025: 604,
    # ── BELEZA ────────────────────────────────────────────────────────────
    100630: 701,
    # Maquiagem (701)
    100662: 701,
    100880: 701, 100881: 701, 100883: 701, 100884: 701, 101636: 701,
    100885: 701, 100665: 701, 100666: 701,
    # Skincare (702)
    100664: 702,
    100891: 702, 100892: 702, 100893: 702, 100894: 702, 100895: 702,
    100896: 702, 100897: 702, 100898: 702, 100900: 702, 100901: 702,
    100902: 702, 100903: 702, 100904: 702, 100905: 702, 101669: 702,
    # Cabelo (703)
    100659: 703,
    100869: 703, 100870: 703, 100871: 703, 100872: 703, 100873: 703, 100874: 703,
    # Corpo e Banho (704)
    102002: 704,
    102003: 704, 102004: 704, 102005: 704, 102006: 704, 102007: 704,
    102008: 704, 102009: 704, 102010: 704, 102012: 704, 102013: 704, 102014: 704,
    100658: 704, 100866: 704, 100867: 704,
    # Perfumes (705)
    100661: 705,
    # Utensílios de Beleza (706)
    100663: 706,
    100886: 706, 100887: 706, 100888: 706, 100889: 706, 100890: 706,
    # Cuidados Masculinos (707)
    100660: 707,
    100875: 707, 100877: 707, 100878: 707, 100879: 707, 101616: 707,
    # ── SAÚDE ─────────────────────────────────────────────────────────────
    100001: 801,
    # Suplementos (801)
    100002: 801,
    100003: 801, 100004: 801, 100005: 801, 100006: 801, 100007: 801,
    # Equipamentos Médicos (802)
    100018: 802,
    100121: 802, 100122: 802, 100123: 802, 100125: 802, 100127: 802,
    100128: 802, 100130: 802, 100425: 802, 100430: 802,
    # Higiene (803)
    100019: 803,
    100008: 803, 100131: 803, 100133: 803, 100135: 803, 100136: 803,
    100137: 803, 100139: 803, 100435: 803, 100438: 803,
    # ── TECNOLOGIA ────────────────────────────────────────────────────────
    # Celulares (901)
    100013: 901, 100073: 901, 100076: 901, 100077: 901,
    # Acessórios Celular (902)
    100075: 902,
    # Tablets/Wearables (903)
    100072: 903, 100074: 903,
    # Computadores (904)
    100644: 904, 101934: 904, 101942: 904, 101943: 904,
    # Acessórios PC (905)
    101936: 905, 101940: 905, 101941: 905,
    # TV/Monitores (906)
    100037: 906, 101933: 906,
    # Áudio (907)
    100535: 907,
    100578: 907, 100580: 907, 100581: 907, 100582: 907, 100583: 907, 100584: 907,
    # Câmeras (908)
    100635: 908,
    100700: 908, 100701: 908, 100703: 908, 100705: 908, 100706: 908, 100707: 908,
    # Games (909)
    100634: 909, 100695: 909, 100696: 909, 100698: 909,
    # Eletro Grandes (910)
    100010: 910, 100039: 910, 100042: 910, 100043: 910, 100045: 910, 100046: 910,
    # Eletro Pequenos (911)
    100038: 911, 100041: 911,
    # ── BEBÊ ──────────────────────────────────────────────────────────────
    100632: 1001,
    100674: 1001, 100675: 1001, 100677: 1001, 100678: 1001,
    100679: 1001, 100680: 1001, 100685: 1001, 100686: 1001,
    100684: 1002,
    # ── BRINQUEDOS ────────────────────────────────────────────────────────
    100639: 1101,
    100744: 1102,
    # ── PETS ──────────────────────────────────────────────────────────────
    100631: 1201,
    100670: 1201, 100673: 1201,
    100668: 1202, 100669: 1202, 100671: 1202,
    # ── ALIMENTOS ─────────────────────────────────────────────────────────
    100629: 1301, 100646: 1301, 100648: 1301, 100650: 1301,
    # ── AUTOMOTIVO ────────────────────────────────────────────────────────
    102187: 1401, 102224: 1401, 102249: 1401, 102272: 1401,
    102260: 1402,
    102265: 1403,
    # ── VIAGEM ────────────────────────────────────────────────────────────
    100015: 1501, 100085: 1501, 100086: 1501, 100088: 1501,
    100087: 1502,
    # ── LIVROS / PAPELARIA ────────────────────────────────────────────────
    100643: 1601, 100777: 1601, 100779: 1601,
    100638: 1602, 100731: 1602, 100732: 1602, 100734: 1602, 100736: 1602,
    100733: 1603,
}


def upgrade() -> None:
    # ── 1. Criar tabela `categorias` ─────────────────────────────────────────
    op.create_table(
        'categorias',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
        sa.Column('slug', sa.String(100), unique=True, nullable=False),
        sa.Column('nome', sa.String(200), nullable=False),
        sa.Column('parent_id', sa.Integer(), sa.ForeignKey('categorias.id'), nullable=True),
        sa.Column('ordem', sa.Integer(), nullable=False, server_default='0'),
    )
    op.create_index('ix_categorias_slug', 'categorias', ['slug'])
    op.create_index('ix_categorias_parent_id', 'categorias', ['parent_id'])

    # ── 2. Criar tabela `categorias_lojas` ────────────────────────────────────
    op.create_table(
        'categorias_lojas',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column('categoria_id', sa.Integer(), sa.ForeignKey('categorias.id'), nullable=False),
        sa.Column('loja', sa.String(50), nullable=False),
        sa.Column('id_externo', sa.String(100), nullable=False),
        sa.UniqueConstraint('loja', 'id_externo', name='uq_categorias_lojas_loja_externo'),
    )
    op.create_index('ix_categorias_lojas_categoria_id', 'categorias_lojas', ['categoria_id'])
    op.create_index('ix_categorias_lojas_loja', 'categorias_lojas', ['loja'])

    # ── 3. Seed: macros ───────────────────────────────────────────────────────
    macro_vals = ", ".join(
        f"({cid}, '{slug}', '{nome}', NULL, {ordem})"
        for cid, slug, nome, ordem in _MACROS
    )
    op.execute(f"INSERT INTO categorias (id, slug, nome, parent_id, ordem) VALUES {macro_vals}")

    # ── 4. Seed: folhas ───────────────────────────────────────────────────────
    folha_vals = ", ".join(
        f"({cid}, '{slug}', '{nome}', {parent_id}, {ordem})"
        for cid, slug, nome, parent_id, ordem in _FOLHAS
    )
    op.execute(f"INSERT INTO categorias (id, slug, nome, parent_id, ordem) VALUES {folha_vals}")

    # Ajustar a sequence para não colidir com IDs manuais (max=1603)
    op.execute("SELECT setval(pg_get_serial_sequence('categorias', 'id'), 10000, true)")

    # ── 5. Seed: mapeamentos Shopee ───────────────────────────────────────────
    map_vals = ", ".join(
        f"({cat_id}, 'shopee', '{shopee_id}')"
        for shopee_id, cat_id in _SHOPEE_MAP.items()
    )
    op.execute(
        f"INSERT INTO categorias_lojas (categoria_id, loja, id_externo) VALUES {map_vals} "
        f"ON CONFLICT (loja, id_externo) DO NOTHING"
    )

    # ── 6. Adicionar coluna `categoria_canonica_id` em `produtos_shopee` ──────
    op.add_column(
        'produtos_shopee',
        sa.Column(
            'categoria_canonica_id',
            sa.Integer(),
            sa.ForeignKey('categorias.id'),
            nullable=True,
            comment='ID canônico da categoria (store-agnostic)',
        ),
    )
    op.create_index('ix_produtos_shopee_cat_canonica', 'produtos_shopee', ['categoria_canonica_id'])

    # ── 7. Popular `categoria_canonica_id` para produtos existentes ───────────
    # Prefere o ID Shopee mais alto dentro do array (mais específico: L3 > L2 > L1)
    # depois filtra apenas folhas (parent_id IS NOT NULL)
    op.execute("""
        UPDATE produtos_shopee ps
        SET categoria_canonica_id = (
            SELECT cl.categoria_id
            FROM unnest(ps.categoria_ids) AS sid(shopee_id)
            JOIN categorias_lojas cl
                ON cl.loja = 'shopee' AND cl.id_externo = shopee_id::text
            JOIN categorias c ON c.id = cl.categoria_id AND c.parent_id IS NOT NULL
            ORDER BY shopee_id DESC
            LIMIT 1
        )
        WHERE categoria_canonica_id IS NULL
          AND array_length(categoria_ids, 1) > 0
    """)

    # ── 8. Migrar fetch_profile.category_ids das personas para IDs canônicos ──
    # Para cada persona, substitui o array de IDs Shopee por IDs canônicos
    op.execute("""
        UPDATE personas
        SET fetch_profile = jsonb_set(
            fetch_profile,
            '{category_ids}',
            COALESCE(
                (
                    SELECT jsonb_agg(DISTINCT cl.categoria_id ORDER BY cl.categoria_id)
                    FROM jsonb_array_elements_text(fetch_profile->'category_ids') AS sid
                    JOIN categorias_lojas cl
                        ON cl.loja = 'shopee' AND cl.id_externo = sid
                    JOIN categorias c ON c.id = cl.categoria_id AND c.parent_id IS NOT NULL
                ),
                '[]'::jsonb
            )
        )
        WHERE fetch_profile IS NOT NULL
          AND fetch_profile ? 'category_ids'
          AND jsonb_array_length(fetch_profile->'category_ids') > 0
    """)


def downgrade() -> None:
    # Remover coluna de produtos
    op.drop_index('ix_produtos_shopee_cat_canonica', table_name='produtos_shopee')
    op.drop_column('produtos_shopee', 'categoria_canonica_id')

    # Remover tabelas (cascade implícito pelo drop de lojas antes de categorias)
    op.drop_index('ix_categorias_lojas_loja', table_name='categorias_lojas')
    op.drop_index('ix_categorias_lojas_categoria_id', table_name='categorias_lojas')
    op.drop_table('categorias_lojas')

    op.drop_index('ix_categorias_parent_id', table_name='categorias')
    op.drop_index('ix_categorias_slug', table_name='categorias')
    op.drop_table('categorias')
