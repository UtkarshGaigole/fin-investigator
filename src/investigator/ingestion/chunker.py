"""Split a Document into overlapping word windows.

Why fixed word windows (for now)?
- Simple, deterministic and easy to vary in the chunk-size experiment (req. G).
- Overlap reduces the chance that a fact is cut in half at a chunk boundary.
Known limitation: windows can split a sentence or a table row; we measure the effect
of chunk size rather than assume a "best" value.

Each chunk stores char_start/char_end into the document text, plus the section heading
and PDF page it falls in, so citations point to a precise location.
"""
from __future__ import annotations

import bisect
import re

from .models import Chunk, Document

_WORD = re.compile(r"\S+")


def _lookup(entries: list[tuple], pos: int, key_i: int, val_i: int):
    """Entries are sorted by a char offset stored at position key_i.
    Return the value (position val_i) of the last entry whose offset <= pos."""
    if not entries:
        return None
    keys = [e[key_i] for e in entries]
    i = bisect.bisect_right(keys, pos) - 1
    return entries[i][val_i] if i >= 0 else None


def chunk_document(doc: Document, doc_id: int, chunk_words: int = 250, overlap_words: int = 50) -> list[Chunk]:
    if overlap_words >= chunk_words:
        raise ValueError("overlap_words must be smaller than chunk_words")
    spans = [(m.start(), m.end()) for m in _WORD.finditer(doc.text)]
    if not spans:
        return []
    stride = chunk_words - overlap_words
    chunks: list[Chunk] = []
    for idx, start in enumerate(range(0, len(spans), stride)):
        window = spans[start:start + chunk_words]
        c_start, c_end = window[0][0], window[-1][1]
        chunks.append(Chunk(
            doc_id=doc_id, chunk_index=idx, text=doc.text[c_start:c_end],
            char_start=c_start, char_end=c_end,
            section=_lookup(doc.section_offsets, c_start, key_i=0, val_i=1),  # (offset, heading)
            page=_lookup(doc.page_offsets, c_start, key_i=1, val_i=0),        # (page_no, offset)
        ))
        if start + chunk_words >= len(spans):
            break
    return chunks
