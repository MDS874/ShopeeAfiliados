import csv
import psycopg

conn = psycopg.connect("host=banco port=5432 dbname=afiliadoia user=afiliadoia password=afiliadoia_senha")
cur = conn.cursor()

rows = []
with open("/tmp/categorias.csv", encoding="utf-8") as f:
    reader = csv.reader(f)
    next(reader)  # skip header
    for row in reader:
        while len(row) < 4:
            row.append(None)
        cid = int(row[0]) if row[0] else None
        if cid:
            rows.append((cid, row[1] or "", row[2] or "", row[3] or None))

cur.executemany(
    "INSERT INTO categorias_shopee (id, categoria, subcategoria, nivel3) "
    "VALUES (%s, %s, %s, %s) "
    "ON CONFLICT (id) DO UPDATE SET "
    "categoria=EXCLUDED.categoria, subcategoria=EXCLUDED.subcategoria, nivel3=EXCLUDED.nivel3",
    rows
)
conn.commit()
cur.execute("SELECT COUNT(*) FROM categorias_shopee")
print(f"Upserted: {len(rows)}. Total na tabela: {cur.fetchone()[0]}")
cur.close()
conn.close()
