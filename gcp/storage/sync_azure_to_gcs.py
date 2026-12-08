"""Copie les exports JSONL d'Azure Blob vers Google Cloud Storage."""
import os
from azure.storage.blob import BlobServiceClient
from google.cloud import storage

def main():
    src=BlobServiceClient.from_connection_string(os.environ['AZURE_STORAGE_CONNECTION_STRING'])
    container=os.getenv('AZURE_BLOB_CONTAINER','irrigation-exports')
    dst=storage.Client(project=os.environ['GCP_PROJECT_ID']).bucket(os.environ['GCP_BUCKET'])
    prefix=os.getenv('AZURE_BLOB_PREFIX','raw/')
    for blob in src.get_container_client(container).list_blobs(name_starts_with=prefix):
        data=src.get_blob_client(container,blob.name).download_blob().readall()
        target=dst.blob(blob.name)
        target.upload_from_string(data,content_type='application/x-ndjson')
        print(f'{container}/{blob.name} -> gs://{dst.name}/{blob.name}')
if __name__=='__main__': main()
