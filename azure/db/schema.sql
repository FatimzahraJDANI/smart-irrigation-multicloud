CREATE TABLE IF NOT EXISTS adherents (
  id SERIAL PRIMARY KEY,
  nom TEXT NOT NULL,
  email TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS parcelles (
  id SERIAL PRIMARY KEY,
  adherent_id INT REFERENCES adherents(id),
  nom TEXT NOT NULL,
  surface_ha NUMERIC(8,2),
  culture TEXT,
  device_id TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS mesures (
  id BIGSERIAL PRIMARY KEY,
  parcelle_id INT REFERENCES parcelles(id),
  ts TIMESTAMPTZ NOT NULL DEFAULT now(),
  humidite_sol NUMERIC(5,2),
  debit_l_min NUMERIC(8,2),
  volume_l NUMERIC(10,2),
  temperature NUMERIC(5,2)
);
CREATE INDEX IF NOT EXISTS idx_mesures_parcelle_ts ON mesures(parcelle_id, ts DESC);

CREATE TABLE IF NOT EXISTS alertes (
  id BIGSERIAL PRIMARY KEY,
  parcelle_id INT REFERENCES parcelles(id),
  ts TIMESTAMPTZ NOT NULL DEFAULT now(),
  type TEXT NOT NULL,
  detail TEXT
);

CREATE TABLE IF NOT EXISTS tours_eau (
  id SERIAL PRIMARY KEY,
  parcelle_id INT REFERENCES parcelles(id),
  debut TIMESTAMPTZ NOT NULL,
  fin TIMESTAMPTZ NOT NULL,
  volume_alloue_l NUMERIC(10,2)
);

CREATE TABLE IF NOT EXISTS factures (
  id SERIAL PRIMARY KEY,
  adherent_id INT REFERENCES adherents(id),
  periode DATE NOT NULL,
  volume_l NUMERIC(12,2),
  montant NUMERIC(10,2),
  statut TEXT DEFAULT 'emise'
);

ALTER TABLE mesures ADD COLUMN IF NOT EXISTS debit_m3h NUMERIC(8,2);

-- Facturation et suivi des volumes : colonnes compatibles avec les anciennes installations
ALTER TABLE mesures ADD COLUMN IF NOT EXISTS debit_m3h NUMERIC(8,2);
ALTER TABLE mesures ADD COLUMN IF NOT EXISTS volume_l NUMERIC(12,3) NOT NULL DEFAULT 0;
ALTER TABLE factures ADD COLUMN IF NOT EXISTS periode_fin DATE;
ALTER TABLE factures ADD COLUMN IF NOT EXISTS prix_m3 NUMERIC(10,4) NOT NULL DEFAULT 0;
ALTER TABLE factures ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE INDEX IF NOT EXISTS idx_tours_eau_parcelle_dates ON tours_eau(parcelle_id, debut, fin);
CREATE INDEX IF NOT EXISTS idx_factures_adherent_periode ON factures(adherent_id, periode DESC);

ALTER TABLE mesures ALTER COLUMN volume_l SET DEFAULT 0;
UPDATE mesures SET volume_l = 0 WHERE volume_l IS NULL;
ALTER TABLE mesures ALTER COLUMN volume_l SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_factures_adherent_periode
  ON factures(adherent_id, periode, periode_fin) WHERE periode_fin IS NOT NULL;

-- Previsions de besoins en eau (alimentees par le modele Google Cloud / BigQuery)
CREATE TABLE IF NOT EXISTS previsions_eau (
  parcelle_id INT PRIMARY KEY REFERENCES parcelles(id),
  ts TIMESTAMPTZ NOT NULL DEFAULT now(),
  humidite_sol NUMERIC(5,2), temperature NUMERIC(5,2), pluie_mm NUMERIC(7,2),
  besoin_eau_l NUMERIC(10,1) NOT NULL,
  modele TEXT NOT NULL DEFAULT 'RandomForest (BigQuery, local)'
);
