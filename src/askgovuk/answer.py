"""Answer a question from retrieved GOV.UK chunks only, with checked citations.

Flow: retrieve -> drop chunks above the distance threshold -> abstain if none remain ->
ask Claude to answer from the numbered sources -> verify every citation points at a
retrieved source -> log the request.
"""

import json
import os
import re
import time

import boto3

from askgovuk.embed import REGION
from askgovuk.search import retrieve

MODEL_ID = os.environ.get("ANSWER_MODEL", "eu.anthropic.claude-haiku-4-5-20251001-v1:0")
PROMPT_VERSION = "v1"
RETRIEVAL = os.environ.get("RETRIEVAL", "hybrid")
DISTANCE_THRESHOLD = float(os.environ.get("DISTANCE_THRESHOLD", "0.70"))
TOP_K = int(os.environ.get("TOP_K", "6"))
NOT_FOUND = "I can't find this in GOV.UK guidance."

SYSTEM = f"""You answer questions about UK government guidance using only the numbered sources provided.

Rules:
- Use only facts stated in the sources. Do not use outside knowledge.
- After every sentence that states a fact, add the source number in square brackets, like [1] or [2][3].
- If the sources do not contain the answer, reply with exactly: {NOT_FOUND}
- Be concise and plain. Do not give personal financial advice; describe what the guidance says.
"""

_bedrock = None


def _client():
    global _bedrock
    if _bedrock is None:
        _bedrock = boto3.client("bedrock-runtime", region_name=REGION)
    return _bedrock


def build_prompt(question: str, sources: list[dict]) -> str:
    blocks = [
        f"[{i}] {s['title']} - {s['section']}\nURL: {s['url']}\n{s['text']}"
        for i, s in enumerate(sources, 1)
    ]
    return "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def check_citations(text: str, sources: list[dict]) -> tuple[list[str], bool]:
    """Return the cited URLs and whether every [n] marker refers to a retrieved source."""
    numbers = [int(n) for n in re.findall(r"\[(\d+)\]", text)]
    valid = all(1 <= n <= len(sources) for n in numbers)
    urls = list(dict.fromkeys(sources[n - 1]["url"] for n in numbers if 1 <= n <= len(sources)))
    return urls, valid and bool(numbers)


def answer(question: str) -> dict:
    start = time.time()
    hits, best = retrieve(question, k=TOP_K, mode=RETRIEVAL)
    if RETRIEVAL == "hybrid":
        sources = hits if best <= DISTANCE_THRESHOLD else []
    else:
        sources = [h for h in hits if h["distance"] <= DISTANCE_THRESHOLD]
    result = {
        "question": question,
        "answer": NOT_FOUND,
        "citations": [],
        "abstained": True,
        "reason": "below_threshold",
        "sources": [],
        "retrieval": RETRIEVAL,
        "retrieved": [{"url": h["url"], "distance": None if h.get("distance") is None else round(h["distance"], 3)} for h in hits],
        "model_id": MODEL_ID,
        "prompt_version": PROMPT_VERSION,
        "input_tokens": 0,
        "output_tokens": 0,
    }

    if sources:
        resp = _client().converse(
            modelId=MODEL_ID,
            system=[{"text": SYSTEM}],
            messages=[{"role": "user", "content": [{"text": build_prompt(question, sources)}]}],
            inferenceConfig={"maxTokens": 700, "temperature": 0},
        )
        text = resp["output"]["message"]["content"][0]["text"].strip()
        result["input_tokens"] = resp["usage"]["inputTokens"]
        result["output_tokens"] = resp["usage"]["outputTokens"]
        if text.startswith(NOT_FOUND):
            result["reason"] = "model_abstained"
        else:
            urls, ok = check_citations(text, sources)
            if ok:
                result.update(
                    answer=text,
                    citations=urls,
                    sources=[{"n": i, "url": s["url"], "title": s["title"], "section": s["section"]} for i, s in enumerate(sources, 1)],
                    abstained=False,
                    reason="answered",
                )
            else:
                result["reason"] = "citation_check_failed"

    result["latency_ms"] = round((time.time() - start) * 1000)
    print(json.dumps({k: v for k, v in result.items() if k not in ("answer", "sources")}))
    return result


if __name__ == "__main__":
    import sys

    out = answer(" ".join(sys.argv[1:]))
    print("\n" + out["answer"])
    for u in out["citations"]:
        print(" -", u)
