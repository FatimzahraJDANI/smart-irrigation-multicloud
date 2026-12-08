-- Table d'entrainement du modele de besoins en eau.
-- ATTENTION : besoin_eau_l est calcule par une regle agronomique simplifiee (etiquette synthetique),
-- pas mesure sur le terrain. Le modele apprend donc cette regle : a dire dans le rapport.
SELECT
  humidite_sol, temperature, pluie_mm,
  ROUND(GREATEST(0,
        (45 - humidite_sol) * 8
        * (1 + 0.03 * (temperature - 20))
        * IF(pluie_mm > 2, 0.5, 1)
        + (RAND() - 0.5) * 10), 1) AS besoin_eau_l
FROM irrigation.mesures_normalisees
WHERE humidite_sol IS NOT NULL AND temperature IS NOT NULL AND pluie_mm IS NOT NULL
