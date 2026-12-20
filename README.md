# Ask GOV.UK

A cited question-answering assistant over HMRC guidance on GOV.UK. Every answer links to the exact pages it came from, or says it can't find one.

> Not official HMRC advice. Built as a portfolio project using public, Open Government Licence content.

Status: work in progress. Demo and write-up will live at [elcid.me](https://elcid.me).

## What exists so far

- `askgovuk.fetch` downloads HMRC `guide` and `answer` documents from the public GOV.UK APIs.
- `askgovuk.chunk` splits them by heading structure, keeping tables whole and merging short sections (3,636 chunks across 1,393 pages).
- `askgovuk.embed` embeds chunks with Titan Text Embeddings v2 and loads them into Amazon S3 Vectors.
- `askgovuk.search` runs a vector search over that index.
- `infra/` holds the Terraform: `bootstrap` (budget alarm, GitHub OIDC deploy role) and `stack` (vector bucket and index).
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
