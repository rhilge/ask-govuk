# Ask GOV.UK

A cited question-answering assistant over HMRC guidance on GOV.UK. Every answer links to the exact pages it came from, or says it can't find one.

> Not official HMRC advice. Built as a portfolio project using public, Open Government Licence content.

Status: work in progress. Demo and write-up will live at [elcid.me](https://elcid.me).

## What exists so far

- `askgovuk.fetch` downloads HMRC `guide` and `answer` documents from the public GOV.UK APIs.
- `askgovuk.chunk` splits them by heading structure, keeping tables whole and merging short sections (3,636 chunks across 1,393 pages).
- `askgovuk.embed` embeds chunks with Titan Text Embeddings v2 and loads them into Amazon S3 Vectors.
- `askgovuk.search` runs a vector search over that index.
- `askgovuk.answer` retrieves (hybrid by default), abstains below the score threshold, asks Claude to answer only from the numbered sources, and checks every citation.
- `askgovuk.handler` is the Lambda behind API Gateway (`POST /ask`).
- `askgovuk.evaluate` scores the golden questions; CI fails the build below the thresholds.
- `infra/` holds the Terraform: `bootstrap` (budget alarm, GitHub OIDC deploy role) and `stack` (vector bucket and index, Lambda, throttled API with a daily quota).
- [Decisions log](docs/decisions.md) records what was chosen and what was rejected.

## Run it

```bash
uv sync
uv run pytest
uv run python -m askgovuk.fetch 20   # omit the number to fetch everything
uv run python -m askgovuk.chunk      # writes data/chunks.jsonl
```

## Planned

Embeddings with Bedrock, pgvector hybrid search, a Lambda query path with a score threshold and citation check, an evaluation suite run as a CI gate, and Terraform with GitHub Actions OIDC.

## Results

Claude Haiku 4.5 on Bedrock, Titan Text Embeddings v2, S3 Vectors, top 6 chunks, distance threshold 0.70, 40 golden questions (35 answerable, 5 to refuse). Raw output is in `eval/results-vector.json` and `eval/results-hybrid.json`.

| Metric | Vector only | Hybrid (vector + BM25, RRF) |
|---|---|---|
| Page hit rate (expected page retrieved) | 100% | 100% |
| Chunk hit rate (retrieved chunk contains the key fact) | 88.6% (31/35) | **97.1% (34/35)** |
| Answer states the key fact | 74.3% | **88.6%** |
| Citation correctness | 94.3% | **97.1%** |
| Correct refusals | 100% | 100% |
| p95 latency | 2.7 s | 2.8 s |
| Average tokens per question | 1,241 in, 192 out | 1,195 in, 191 out |

The page-level hit rate was 100% for both, which hid the problem: vector search found the right page but often not the chunk with the figure, so the model correctly said it could not find the answer. Adding keyword search fixed that for the Rent a Room, Income Tax rates and Capital Gains Tax reporting questions.

Limits: the golden set is small and written by the author, and "answer states the key fact" is a substring check, so it under-counts correct answers that are phrased differently.

## Delivery

GitHub Actions runs on every push to `main`: tests, then the evaluation as a release gate, then a Lambda code update. AWS access is through OIDC with no stored keys; the role trusts only this repository's `main` branch (by immutable owner and repository ID) and can only call the two Bedrock models, query the one vector index and update the one function.

The public API is capped at 1 request per second (burst 3) and 150 requests per day, with at most 3 concurrent Lambda executions, and a monthly budget alarm of about 10 GBP. Infrastructure changes are applied from a laptop; CI deploys code only.
