import psycopg

with psycopg.connect() as c:
    c.execute(open("azure/db/schema.sql", encoding="utf-8-sig").read())
    tables = [r[0] for r in c.execute(
        "select tablename from pg_tables where schemaname = 'public' order by 1"
    )]
print(tables)
