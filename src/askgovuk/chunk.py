"""Split GOV.UK documents into chunks along their heading structure.

Each chunk is one section under an h2/h3. Tables are never split. Sections longer
than MAX_CHARS are split between blocks, never mid-paragraph, and runs of short sections on
the same page are merged up to MAX_CHARS so a chunk carries enough context to be retrieved.
"""

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from bs4 import BeautifulSoup, Tag

BASE = "https://www.gov.uk"
MAX_CHARS = 2000
MIN_CHARS = 400
HEADINGS = ("h2", "h3")


@dataclass
class Chunk:
    id: str
    url: str
    title: str
    section: str
    text: str
    updated: str


def _block_text(el: Tag) -> str:
    if el.name == "table":
        rows = [" | ".join(c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])) for tr in el.find_all("tr")]
        return "\n".join(rows)
    if el.name in ("ul", "ol"):
        return "\n".join("- " + li.get_text(" ", strip=True) for li in el.find_all("li"))
    return el.get_text(" ", strip=True)


def split_html(html: str, fallback_heading: str, min_chars: int = MIN_CHARS) -> list[tuple[str, str]]:
    """Return (heading, text) sections from an HTML body."""
    soup = BeautifulSoup(html, "html.parser")
    sections: list[tuple[str, list[str]]] = [(fallback_heading, [])]
    for el in soup.find_all(recursive=False):
        if el.name in HEADINGS:
            sections.append((el.get_text(" ", strip=True), []))
        else:
            text = _block_text(el)
            if text:
                sections[-1][1].append(text)

    out: list[tuple[str, str]] = []
    for heading, blocks in sections:
        current: list[str] = []
        size = 0
        for block in blocks:
            if current and size + len(block) > MAX_CHARS:
                out.append((heading, "\n\n".join(current)))
                current, size = [], 0
            current.append(block)
            size += len(block)
        if current:
            out.append((heading, "\n\n".join(current)))

    merged: list[tuple[str, str]] = []
    for heading, text in out:
        if merged and len(merged[-1][1]) < min_chars and len(merged[-1][1]) + len(text) <= MAX_CHARS:
            prev_heading, prev_text = merged[-1]
            merged[-1] = (prev_heading, f"{prev_text}\n\n{heading}\n{text}")
        else:
            merged.append((heading, text))
    return merged


def chunk_document(doc: dict) -> list[Chunk]:
    base_path = doc["base_path"]
    title = doc["title"]
    updated = doc.get("public_updated_at", "")
    details = doc["details"]

    if "parts" in details:
        pages = [
            (f"{BASE}{base_path}/{p['slug']}", p["title"], p["body"])
            for p in details["parts"]
        ]
    elif "body" in details:
        pages = [(f"{BASE}{base_path}", title, details["body"])]
    else:
        return []

    chunks: list[Chunk] = []
    for url, page_title, html in pages:
        for n, (heading, text) in enumerate(split_html(html, page_title)):
            chunks.append(
                Chunk(
                    id=f"{url.removeprefix(BASE)}#{n}",
                    url=url,
                    title=title,
                    section=heading if heading == page_title else f"{page_title} > {heading}",
                    text=text,
                    updated=updated,
                )
            )
    return chunks


def chunk_all(raw_dir: Path = Path("data/raw"), out: Path = Path("data/chunks.jsonl")) -> int:
    n = 0
    with out.open("w") as f:
        for path in sorted(raw_dir.glob("*.json")):
            for c in chunk_document(json.loads(path.read_text())):
                f.write(json.dumps(asdict(c)) + "\n")
                n += 1
    return n


if __name__ == "__main__":
    print(f"wrote {chunk_all()} chunks")
