"""Embed chunks with Amazon Titan Text Embeddings v2 and load them into S3 Vectors."""

import json
import os
import sys
from pathlib import Path

import boto3

REGION = os.environ.get("AWS_REGION", "eu-west-2")
MODEL_ID = "amazon.titan-embed-text-v2:0"
DIMENSION = 1024
BATCH = 100  # put_vectors accepts up to 500 per call


def embed_text(bedrock, text: str) -> list[float]:
    resp = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps({"inputText": text, "dimensions": DIMENSION, "normalize": True}),
    )
    return json.loads(resp["body"].read())["embedding"]


def embed_query(text: str) -> list[float]:
    return embed_text(boto3.client("bedrock-runtime", region_name=REGION), text)


def load_chunks(path: Path = Path("data/chunks.jsonl")) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def to_vector(chunk: dict, embedding: list[float]) -> dict:
    return {
        "key": chunk["id"],
        "data": {"float32": embedding},
        "metadata": {k: chunk[k] for k in ("url", "title", "section", "text", "updated")},
    }


def index_all(bucket: str, index: str) -> int:
    bedrock = boto3.client("bedrock-runtime", region_name=REGION)
    vectors = boto3.client("s3vectors", region_name=REGION)
    chunks = load_chunks()
    batch: list[dict] = []
    done = 0
    for chunk in chunks:
        # The title and section go into the embedded text so a chunk matches on what it is about.
        text = f"{chunk['title']} - {chunk['section']}\n{chunk['text']}"
        batch.append(to_vector(chunk, embed_text(bedrock, text)))
        if len(batch) == BATCH:
            vectors.put_vectors(vectorBucketName=bucket, indexName=index, vectors=batch)
            done += len(batch)
            batch = []
            print(f"{done}/{len(chunks)}", flush=True)
    if batch:
        vectors.put_vectors(vectorBucketName=bucket, indexName=index, vectors=batch)
        done += len(batch)
    return done


if __name__ == "__main__":
    n = index_all(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "govuk-chunks")
    print(f"indexed {n} chunks")
