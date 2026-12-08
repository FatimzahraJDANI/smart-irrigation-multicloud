-- Humidité moyenne et débit moyen par parcelle et par jour
SELECT parcelle, DATE(ts) AS jour,
       ROUND(AVG(humidite_sol), 1) AS humidite_moyenne,
       ROUND(AVG(debit_m3h), 2) AS debit_moyen_m3h,
       COUNT(*) AS nombre_mesures
FROM `PROJECT_ID.irrigation.mesures`
GROUP BY parcelle, jour ORDER BY jour DESC, parcelle;

-- Détection analytique des parcelles à risque
SELECT parcelle, COUNTIF(humidite_sol < 25) AS mesures_sol_sec,
       COUNTIF(debit_m3h > 15 AND humidite_sol < 25) AS signaux_fuite
FROM `PROJECT_ID.irrigation.mesures`
WHERE ts >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
GROUP BY parcelle ORDER BY signaux_fuite DESC;
