from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, CollectionStatus
import requests
import yaml
import os

from settings import load_config

# Load configuration
config = load_config()

# Qdrant client
qdrant_client = QdrantClient(
    host=config['qdrant']['host'],
    port=config['qdrant']['port'],
    timeout=10
)

# Ollama client (host в config.yaml указан вместе с портом: host.docker.internal:11434)
OLLAMA_URL = f"http://{config['ollama']['host']}"

# Create collection if not exists
def create_collection(collection_name):
    if qdrant_client.get_collection(collection_name) is None:
        qdrant_client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=768, distance='Cosine'),
        )

# Get embedding from Ollama
def get_embedding(text):
    response = requests.post(
        f"{OLLAMA_URL}/api/embed",
        json={
            "model": config['ollama']['model'],
            "prompt": text
        }
    )
    response.raise_for_status()
    return response.json()['embedding']

# Store vector in Qdrant
def store_vector(collection_name, vector, metadata):
    create_collection(collection_name)
    qdrant_client.upsert(
        collection_name=collection_name,
        points=[
            PointStruct(
                id=metadata['id'],
                vector=vector,
                payload=metadata
            )
        ]
    )

# Retrieve vectors from Qdrant
def retrieve_vectors(collection_name, query_vector, limit=5):
    create_collection(collection_name)
    results = qdrant_client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        limit=limit
    )
    return results
