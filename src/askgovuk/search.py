"""Vector search over the S3 Vectors index. Usage: python -m askgovuk.search "question" """

import os
import sys

import boto3

from askgovuk.embed import REGION, embed_query

BUCKET = os.environ.get("VECTOR_BUCKET", "ask-govuk-381219130980")
INDEX = os.environ.get("VECTOR_INDEX", "govuk-chunks")


def vector_search(question: str, k: int = 5) -> list[dict]:
    resp = boto3.client("s3vectors", region_name=REGION).query_vectors(
        vectorBucketName=BUCKET,
        indexName=INDEX,
        queryVector={"float32": embed_query(question)},
        topK=k,
        returnMetadata=True,
        returnDistance=True,
    )
    return [
        {"key": v["key"], "distance": v["distance"], **v["metadata"]}
        for v in resp["vectors"]
    ]


if __name__ == "__main__":
    for hit in vector_search(" ".join(sys.argv[1:])):
        print(f"{hit['distance']:.3f}  {hit['url']}  [{hit['section']}]")
