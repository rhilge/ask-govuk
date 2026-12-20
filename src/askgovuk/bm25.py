"""Small in-memory BM25 index over the chunk file, for the keyword half of hybrid search."""

import json
import math
import re
from collections import Counter
from pathlib import Path

K1 = 1.5
B = 0.75
STOPWORDS = frozenset(
    "a an and are as at be but by can do does for from has have how i if in is it its my of on or "
    "so that the their there this to was what when where which who will with you your".split()
)


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9£%.]+", text.lower().replace("’", "'"))
    out = []
    for w in words:
        w = w.strip(".")
        if not w or w in STOPWORDS:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # crude plural stripping so "penalties"/"penalty"-style forms line up
        out.append(w)
    return out


class BM25:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.tf = [Counter(tokenize(f"{c['title']} {c['section']} {c['text']}")) for c in chunks]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = sum(self.len) / len(self.len)
        df: Counter = Counter()
        for t in self.tf:
            df.update(t.keys())
        n = len(chunks)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}

    def search(self, query: str, k: int = 20) -> list[dict]:
        terms = tokenize(query)
        scored = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in terms:
                f = tf.get(w)
                if f:
                    s += self.idf[w] * f * (K1 + 1) / (f + K1 * (1 - B + B * self.len[i] / self.avg))
            if s > 0:
                scored.append((s, i))
        scored.sort(reverse=True)
        return [{"key": self.chunks[i]["id"], "bm25": s, **self.chunks[i]} for s, i in scored[:k]]


_index: BM25 | None = None


def get_index(path: Path = Path("data/chunks.jsonl")) -> BM25:
    global _index
    if _index is None:
        _index = BM25([json.loads(line) for line in path.read_text().splitlines()])
    return _index
