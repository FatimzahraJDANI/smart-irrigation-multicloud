import json, os, random, sys, time
from datetime import datetime, timezone
from dotenv import load_dotenv
from azure.iot.device import IoTHubDeviceClient, Message

load_dotenv()
client = IoTHubDeviceClient.create_from_connection_string(
    os.environ["IOTHUB_DEVICE_CONNECTION_STRING"]
)

INTERVALLE = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 10
PARCELLES = ["P01", "P02", "P03"]
FUITE_SUR = "P02" if "--fuite" in sys.argv else None
cache_local = []   # simule le cache de la passerelle Raspberry Pi

def mesure(parcelle):
    humidite = round(random.uniform(15, 60), 1)
    debit = round(random.uniform(0, 12), 2)
    if parcelle == FUITE_SUR:      # fuite : gros débit, sol qui ne s'humidifie pas
        debit = round(random.uniform(18, 25), 2)
        humidite = round(random.uniform(15, 22), 1)
    return {
        "parcelle": parcelle,
        "humidite_sol": humidite,
        "debit_eau": debit,
        "temperature": round(random.uniform(18, 40), 1),
        "pluie_mm": round(random.uniform(0, 4), 1),
        "ts": datetime.now(timezone.utc).isoformat(),
    }

print(f"Simulateur lancé (toutes les {INTERVALLE}s). Ctrl+C pour arrêter.")
try:
    while True:
        for p in PARCELLES:
            cache_local.append(mesure(p))
        try:
            while cache_local:
                msg = Message(json.dumps(cache_local[0]))
                msg.content_type = "application/json"
                msg.content_encoding = "utf-8"
                client.send_message(msg)
                print("Envoyé :", cache_local[0])
                cache_local.pop(0)      # supprimé seulement après un envoi réussi
        except Exception as e:
            print(f"Réseau coupé, {len(cache_local)} mesures gardées en cache :", e)
        time.sleep(INTERVALLE)
except KeyboardInterrupt:
    client.shutdown()