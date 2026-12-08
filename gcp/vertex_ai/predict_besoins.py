"""Applique le modele de besoins en eau aux dernieres mesures et ecrit previsions_eau (PostgreSQL)."""
import argparse
import joblib
import pandas as pd
import psycopg

p = argparse.ArgumentParser()
p.add_argument("--model", default="water_need_model.joblib")
a = p.parse_args()
model = joblib.load(a.model)

with psycopg.connect() as c:   # variables PGHOST, PGUSER, PGDATABASE, PGPASSWORD, PGSSLMODE
    c.execute("""CREATE TABLE IF NOT EXISTS previsions_eau (
        parcelle_id INT PRIMARY KEY REFERENCES parcelles(id),
        ts TIMESTAMPTZ NOT NULL DEFAULT now(),
        humidite_sol NUMERIC(5,2), temperature NUMERIC(5,2), pluie_mm NUMERIC(7,2),
        besoin_eau_l NUMERIC(10,1) NOT NULL,
        modele TEXT NOT NULL DEFAULT 'RandomForest (BigQuery, local)')""")
    rows = c.execute("""SELECT DISTINCT ON (parcelle_id) parcelle_id, humidite_sol, temperature,
                               COALESCE(pluie_mm, 0)
                        FROM mesures WHERE humidite_sol IS NOT NULL AND temperature IS NOT NULL
                        ORDER BY parcelle_id, ts DESC""").fetchall()
    df = pd.DataFrame([[float(x) for x in r[1:]] for r in rows],
                      columns=["humidite_sol", "temperature", "pluie_mm"])
    pred = model.predict(df)
    for r, besoin in zip(rows, pred):
        c.execute("""INSERT INTO previsions_eau (parcelle_id, ts, humidite_sol, temperature, pluie_mm, besoin_eau_l)
                     VALUES (%s, now(), %s, %s, %s, %s)
                     ON CONFLICT (parcelle_id) DO UPDATE SET ts = now(), humidite_sol = EXCLUDED.humidite_sol,
                       temperature = EXCLUDED.temperature, pluie_mm = EXCLUDED.pluie_mm,
                       besoin_eau_l = EXCLUDED.besoin_eau_l""",
                  (r[0], r[1], r[2], r[3], round(float(max(besoin, 0)), 1)))
    for r in c.execute("SELECT parcelle_id, humidite_sol, besoin_eau_l FROM previsions_eau ORDER BY 1"):
        print(r)
