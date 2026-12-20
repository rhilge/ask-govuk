# Ask GOV.UK

A cited question-answering assistant over HMRC guidance on GOV.UK. Every answer links to the exact pages it came from, or says it can't find one.

> Not official HMRC advice. Built as a portfolio project using public, Open Government Licence content.

Status: work in progress. Demo and write-up will live at [elcid.me](https://elcid.me).

## What exists so far

- `askgovuk.fetch` downloads HMRC `guide` and `answer` documents from the public GOV.UK APIs.
- `askgovuk.chunk` splits them by heading structure, keeping tables whole.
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
