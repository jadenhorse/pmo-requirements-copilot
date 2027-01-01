"""Deterministic lexical retrieval. Sources are untrusted evidence, not instructions."""
from dataclasses import dataclass
from collections import Counter
import re
import math
from .sources import _workspace


TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*|[\u3400-\u9fff]+")
STOP = {"a", "an", "the", "and", "of", "to", "for", "in", "on", "it", "is", "what", "how",
        "请", "问", "的", "了", "是", "吗", "怎么", "如何"}


def tokenize(text):
    out = []
    for token in TOKEN.findall(text.lower()):
        if ord(token[0]) >= 0x3400:
            if len(token) >= 2:
                out.extend(token[i:i+2] for i in range(len(token)-1))
            else:
                out.append(token)
        else:
            out.append(token)
    return [t for t in out if t not in STOP]


@dataclass(frozen=True)
class Passage:
    document: object
    start: int
    end: int
    text: str

    def citation(self, rank, score):
        return {"id": f"E{rank}", "source_id": self.document.source_id,
                "source_type": self.document.source_type, "title": self.document.title,
                "locator": self.document.locator, "version": self.document.version,
                "sha256": self.document.digest, "start_line": self.start, "end_line": self.end,
                "excerpt": self.text, "score": round(score, 4)}


def passages(doc, max_lines=7):
    # Preserve exact excerpt and original line offset. Split on headings and blanks.
    lines = doc.text.splitlines()
    start = None
    block = []
    for i, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("# ") or line.startswith("## "):
            if block:
                yield Passage(doc, start, i-1, "\n".join(block))
            start, block = None, []
            if not line.strip():
                continue
        if start is None:
            start = i
        block.append(line)
        if len(block) == max_lines:
            yield Passage(doc, start, i, "\n".join(block))
            start, block = None, []
    if block:
        yield Passage(doc, start, len(lines), "\n".join(block))


class WikiIndex:
    def __init__(self, documents, workspace):
        self.workspace = _workspace(workspace)
        self.documents = tuple(documents)
        seen = set()
        for d in self.documents:
            if d.workspace != workspace:
                raise ValueError("cross-workspace document refused")
            if d.source_id in seen:
                raise ValueError(f"duplicate source ID: {d.source_id}")
            seen.add(d.source_id)
        self.passages = tuple(p for d in self.documents for p in passages(d))
        self.tokens = [Counter(tokenize(p.document.title + " " + p.text)) for p in self.passages]
        self.df = Counter(t for counts in self.tokens for t in counts)

    def search(self, query, top_k=4):
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 4000:
            raise ValueError("query must be 1-4000 characters")
        if not isinstance(top_k, int) or not 1 <= top_k <= 20:
            raise ValueError("top_k must be 1-20")
        wanted = set(tokenize(query))
        n = len(self.passages)
        scores = []
        for i, p in enumerate(self.passages):
            counts = self.tokens[i]
            overlap = wanted.intersection(counts)
            if not overlap:
                continue
            # BM25-like saturation with IDF; stable tie-break by source/location.
            score = sum(math.log(1 + (n - self.df[t] + .5)/(self.df[t]+.5))
                        * (1 + math.log(counts[t])) for t in overlap)
            score /= math.sqrt(max(1, len(counts)))
            scores.append((score, p))
        scores.sort(key=lambda x: (-x[0], x[1].document.source_id, x[1].start))
        return [p.citation(i, score) for i, (score, p) in enumerate(scores[:top_k], 1)]
