"""Data lake : envoie les zones raw et curated vers Cloud Storage.
Par defaut, cible l'emulateur local. Pour le vrai Cloud Storage (compte avec facturation) :
supprimer la variable STORAGE_EMULATOR_HOST et s'authentifier avec gcloud."""
import os
from pathlib import Path
from google.cloud import storage
from google.auth.credentials import AnonymousCredentials

os.environ.setdefault("STORAGE_EMULATOR_HOST", "http://localhost:4443")
PROJET = "smart-irrigation-517101"
BUCKET = f"{PROJET}-lake"

if os.environ["STORAGE_EMULATOR_HOST"]:
    client = storage.Client(project=PROJET, credentials=AnonymousCredentials())
else:
    client = storage.Client(project=PROJET)
bucket = client.bucket(BUCKET)
if not bucket.exists():
    client.create_bucket(BUCKET, location="europe-west1")
    print("bucket cree :", BUCKET)
for zone in ("raw", "curated"):
    for f in sorted(Path("data-lake", zone).glob("*.jsonl")):
        bucket.blob(f"{zone}/{f.name}").upload_from_filename(str(f), content_type="application/x-ndjson")
        print(f"envoye : gs://{BUCKET}/{zone}/{f.name}")
print("contenu du bucket :")
for b in client.list_blobs(BUCKET):
    print(" ", b.name, b.size, "octets")
