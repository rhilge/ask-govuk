"""Score the assistant on the golden questions and fail below the release thresholds.

Metrics:
- retrieval hit rate: an expected page is among the retrieved chunks (answerable questions)
- chunk hit rate: a retrieved chunk from an expected page contains one of the question's key facts
- answer has fact: the generated answer states one of the key facts
- citation correctness: the answer cites at least one expected page and every citation was retrieved
- correct refusals: questions GOV.UK guidance here does not cover are abstained on

Usage: python -m askgovuk.evaluate [--retrieval-only] [--check]
"""

import json
import sys
from pathlib import Path

from askgovuk.search import retrieve

GOLDEN = Path("eval/golden.jsonl")
RESULTS = Path("eval/results.json")
THRESHOLDS = {"retrieval_hit_rate": 0.85, "chunk_hit_rate": 0.85, "citation_correctness": 0.80, "correct_refusals": 0.80}


def matches(url: str, expected: list[str]) -> bool:
    path = url.split("gov.uk", 1)[1]
    return any(path == e or path.startswith(e + "/") for e in expected)


def run(retrieval_only: bool = False) -> dict:
    from askgovuk.answer import DISTANCE_THRESHOLD, MODEL_ID, PROMPT_VERSION, RETRIEVAL, TOP_K, answer

    rows = [json.loads(line) for line in GOLDEN.read_text().splitlines()]
    answerable = [r for r in rows if r["answerable"]]
    refusals = [r for r in rows if not r["answerable"]]
    details = []

    hits = chunk_hits = 0
    for r in answerable:
        chunks, _ = retrieve(r["question"], k=TOP_K, mode=RETRIEVAL)
        hit = any(matches(c["url"], r["expected"]) for c in chunks)
        chunk_hit = any(
            matches(c["url"], r["expected"]) and any(f.lower() in c["text"].lower() for f in r["facts"])
            for c in chunks
        )
        hits += hit
        chunk_hits += chunk_hit
        details.append({"id": r["id"], "retrieval_hit": hit, "chunk_hit": chunk_hit, "retrieved": [c["url"] for c in chunks]})
    metrics = {"retrieval_hit_rate": hits / len(answerable), "chunk_hit_rate": chunk_hits / len(answerable)}

    if not retrieval_only:
        cited_ok = fact_ok = 0
        tokens_in = tokens_out = 0
        latencies = []
        for r in answerable:
            out = answer(r["question"])
            ok = (
                not out["abstained"]
                and any(matches(u, r["expected"]) for u in out["citations"])
                and all(u in {x["url"] for x in out["retrieved"]} for u in out["citations"])
            )
            has_fact = any(f.lower() in out["answer"].lower() for f in r["facts"])
            cited_ok += ok
            fact_ok += has_fact and not out["abstained"]
            tokens_in += out["input_tokens"]
            tokens_out += out["output_tokens"]
            latencies.append(out["latency_ms"])
            next(d for d in details if d["id"] == r["id"]).update(
                citation_ok=ok, answer_has_fact=has_fact, abstained=out["abstained"], reason=out["reason"], citations=out["citations"]
            )
        refused = 0
        for r in refusals:
            out = answer(r["question"])
            refused += out["abstained"]
            tokens_in += out["input_tokens"]
            tokens_out += out["output_tokens"]
            latencies.append(out["latency_ms"])
            details.append({"id": r["id"], "abstained": out["abstained"], "reason": out["reason"]})
        latencies.sort()
        metrics.update(
            citation_correctness=cited_ok / len(answerable),
            answer_has_fact=fact_ok / len(answerable),
            correct_refusals=refused / len(refusals),
            p95_latency_ms=latencies[int(0.95 * (len(latencies) - 1))],
            avg_input_tokens=round(tokens_in / len(rows)),
            avg_output_tokens=round(tokens_out / len(rows)),
        )

    report = {
        "retrieval": RETRIEVAL,
        "model_id": MODEL_ID,
        "prompt_version": PROMPT_VERSION,
        "distance_threshold": DISTANCE_THRESHOLD,
        "top_k": TOP_K,
        "metrics": metrics,
        "details": details,
    }
    RESULTS.write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    report = run(retrieval_only="--retrieval-only" in sys.argv)
    for name, value in report["metrics"].items():
        print(f"{name}: {value:.3f}" if isinstance(value, float) else f"{name}: {value}")
    failed = [m for m, t in THRESHOLDS.items() if m in report["metrics"] and report["metrics"][m] < t]
    if failed and "--check" in sys.argv:
        print("FAILED thresholds:", ", ".join(failed))
        sys.exit(1)
