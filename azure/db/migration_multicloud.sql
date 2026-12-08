-- Migration additive pour les échanges multi-cloud (exécuter après schema.sql)
ALTER TABLE mesures ADD COLUMN IF NOT EXISTS pluie_mm NUMERIC(7,2);
ALTER TABLE mesures ADD COLUMN IF NOT EXISTS source TEXT DEFAULT 'azure-iot';
CREATE TABLE IF NOT EXISTS meteo_externe (
  id BIGSERIAL PRIMARY KEY,
  ts TIMESTAMPTZ NOT NULL,
  latitude NUMERIC(9,6), longitude NUMERIC(9,6),
  temperature NUMERIC(5,2), humidite_relative NUMERIC(5,2),
  precipitation_mm NUMERIC(7,2), probabilite_pluie NUMERIC(5,2),
  source TEXT NOT NULL DEFAULT 'open-meteo',
  payload JSONB
);
CREATE INDEX IF NOT EXISTS idx_meteo_ts ON meteo_externe(ts DESC);

-- Gestion opérationnelle des tours d'eau et facturation au volume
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
