"""Vector search over the S3 Vectors index. Usage: python -m askgovuk.search "question" """

import os
import sys

import boto3

from askgovuk.bm25 import get_index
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


RRF_K = 60  # standard reciprocal rank fusion constant
CANDIDATES = 20


def hybrid_search(question: str, k: int = 6) -> tuple[list[dict], float]:
    """Fuse vector and BM25 rankings with reciprocal rank fusion.

    Returns the top k chunks and the best vector distance, which callers use for the
    abstain decision (BM25 scores are not comparable across questions).
    """
    vec = vector_search(question, k=CANDIDATES)
    bm = get_index().search(question, k=CANDIDATES)
    fused: dict[str, dict] = {}
    for ranking in (vec, bm):
        for rank, hit in enumerate(ranking, 1):
            entry = fused.setdefault(hit["key"], {**hit, "distance": None, "rrf": 0.0})
            entry["rrf"] += 1.0 / (RRF_K + rank)
            if "distance" in hit and hit["distance"] is not None:
                entry["distance"] = hit["distance"]
    ranked = sorted(fused.values(), key=lambda h: h["rrf"], reverse=True)[:k]
    return ranked, min(h["distance"] for h in vec)


def retrieve(question: str, k: int = 6, mode: str | None = None) -> tuple[list[dict], float]:
    """Return (chunks, best vector distance) using RETRIEVAL=vector|hybrid (default hybrid)."""
    mode = mode or os.environ.get("RETRIEVAL", "hybrid")
    if mode == "hybrid":
        return hybrid_search(question, k)
    hits = vector_search(question, k=k)
    return hits, min(h["distance"] for h in hits)


if __name__ == "__main__":
    hits, best = retrieve(" ".join(sys.argv[1:]))
    print(f"best vector distance {best:.3f}")
    for hit in hits:
        d = f"{hit['distance']:.3f}" if hit.get("distance") is not None else " n/a "
        print(f"{d}  {hit['url']}  [{hit['section']}]")
