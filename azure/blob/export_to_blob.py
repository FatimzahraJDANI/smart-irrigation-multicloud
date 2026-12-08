"""Export PostgreSQL measurements to Azure Blob Storage as daily JSONL files."""
import json, os
from datetime import datetime, timezone
from decimal import Decimal
import psycopg
from azure.storage.blob import BlobServiceClient


def to_json(o):
    # Decimal -> nombre JSON ; le reste (dates...) -> texte
    return float(o) if isinstance(o, Decimal) else str(o)


def main():
    conn_str = os.environ["AZURE_STORAGE_CONNECTION_STRING"]
    container = os.getenv("AZURE_BLOB_CONTAINER", "irrigation-exports")
    with psycopg.connect() as conn:
        rows = conn.execute("""SELECT p.nom AS parcelle, m.ts, m.humidite_sol,
            m.debit_m3h, m.temperature FROM mesures m JOIN parcelles p
            ON p.id=m.parcelle_id WHERE m.ts >= now() - interval '1 day'
            ORDER BY m.ts""").fetchall()
        columns = [d.name for d in conn.execute("""SELECT p.nom AS parcelle, m.ts,
            m.humidite_sol, m.debit_m3h, m.temperature FROM mesures m JOIN parcelles p
            ON p.id=m.parcelle_id LIMIT 0""").description]
    payload = "\n".join(json.dumps(dict(zip(columns, row)), default=to_json) for row in rows)
    service = BlobServiceClient.from_connection_string(conn_str)
    cc = service.get_container_client(container)
    try: cc.create_container()
    except Exception: pass
    name = datetime.now(timezone.utc).strftime("raw/mesures-%Y-%m-%dT%H%M%SZ.jsonl")
    cc.upload_blob(name, payload.encode(), overwrite=True)
    print(f"{len(rows)} mesures exportées vers {container}/{name}")

if __name__ == "__main__": main()