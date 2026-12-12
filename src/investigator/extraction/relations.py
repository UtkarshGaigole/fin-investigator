"""Relations (requirement A5): sentence-level patterns over spaCy entities, no training. Three types:

  reports        a metric word of the alias table (config retrieval.facts.metrics) followed, within 60 characters
                 and before the next metric word, by a MONEY entity: "revenue of $94.9 billion".
                 object = "<metric>: <money>"
  acquires       acquire / acquires / acquired / acquiring / acquisition of, then an ORG (the object)
  partners_with  partnership / agreement / collaboration with, then an ORG (the object)

Subject: the nearest ORG before the trigger word. A sentence with no ORG there gets the company of the document
(from its metadata) and subject_from_metadata = 1 ("We completed the acquisition of ZT Systems" -> AMD).
Table-row chunks (text with "|") get no relations: their "sentences" are rows of numbers.

Extractor ties both modules to the store: entities and relations of one document's chunks, written to the
entities and relations tables (ingest_file calls it for every new document; scripts/extract_entities.py fills an
existing corpus).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..retrieval.facts_lookup import alias_table
from .entities import entities, load_nlp

ACQUIRE = re.compile(r"\b(?:acquires|acquired|acquire|acquiring|acquisition of)\b", re.I)
PARTNER = re.compile(r"\b(?:partnership|agreement|collaboration)s? with\b", re.I)
METRIC_TO_MONEY = 60  # characters allowed between a metric word and its amount


@dataclass
class Relation:
    subject: str
    relation: str
    object: str
    sentence: str
    subject_from_metadata: int


def metric_mentions(text: str, aliases: list[tuple[str, str]]) -> list[tuple[int, int, str]]:
    """(start, end, metric) of every alias in the text, longest alias first, no overlaps, in text order."""
    lower, found = text.lower(), []
    for alias, metric in aliases:
        for m in re.finditer(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", lower):
            if all(m.end() <= s or m.start() >= e for s, e, _ in found):
                found.append((m.start(), m.end(), metric))
    return sorted(found)


def sentence_relations(sent, aliases: list[tuple[str, str]], company: str) -> list[Relation]:
    """Relations of one spaCy sentence (a Span); offsets below are document offsets."""
    orgs = [e for e in sent.ents if e.label_ == "ORG"]
    money = [e for e in sent.ents if e.label_ == "MONEY"]
    base, text = sent.start_char, sent.text.strip()

    def subject(pos: int) -> tuple[str, int]:
        before = [e for e in orgs if e.end_char <= pos]
        return (before[-1].text, 0) if before else (company, 1)

    out = []
    mentions = metric_mentions(sent.text, aliases)
    for i, (start, end, metric) in enumerate(mentions):
        limit = base + (mentions[i + 1][0] if i + 1 < len(mentions) else len(sent.text))
        amount = next((e for e in money if base + end <= e.start_char <= min(limit, base + end + METRIC_TO_MONEY)), None)
        if amount:
            subj, from_meta = subject(base + start)
            out.append(Relation(subj, "reports", f"{metric}: {amount.text}", text, from_meta))
    for rx, name in ((ACQUIRE, "acquires"), (PARTNER, "partners_with")):
        for m in rx.finditer(sent.text):
            obj = next((e for e in orgs if e.start_char >= base + m.end()), None)
            subj, from_meta = subject(base + m.start())
            if obj and obj.text.lower() != subj.lower():
                out.append(Relation(subj, name, obj.text, text, from_meta))
    return out


def relations(doc, aliases: list[tuple[str, str]], company: str) -> list[Relation]:
    return [r for sent in doc.sents for r in sentence_relations(sent, aliases, company)]


def build_extractor(cfg: dict) -> "Extractor | None":
    """The extractor config.yaml's extraction section asks for, or None if extraction is switched off."""
    ex = cfg.get("extraction", {})
    return Extractor(cfg["retrieval"]["facts"]["metrics"], ex.get("model")) if ex.get("enabled") else None


class Extractor:
    def __init__(self, metrics: dict[str, dict], model: str | None = None, batch_size: int = 32):
        self.nlp = load_nlp(model) if model else load_nlp()
        self.aliases = alias_table(metrics)
        self.batch_size = batch_size

    def run(self, store, chunks: list[tuple[int, int, str]], company: str) -> tuple[int, int]:
        """Extract and store for (chunk_id, doc_id, text) chunks of one company; returns (entities, relations)."""
        n_ent = n_rel = 0
        texts = (text for _, _, text in chunks)
        for (chunk_id, doc_id, text), doc in zip(chunks, self.nlp.pipe(texts, batch_size=self.batch_size)):
            ents = entities(doc)
            store.conn.executemany("INSERT INTO entities (chunk_id, doc_id, text, label, start_char, end_char) "
                                   "VALUES (?, ?, ?, ?, ?, ?)", [(chunk_id, doc_id, *e) for e in ents])
            rels = [] if "|" in text else relations(doc, self.aliases, company)
            store.conn.executemany("INSERT INTO relations (chunk_id, doc_id, subject, relation, object, sentence, "
                                   "subject_from_metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                   [(chunk_id, doc_id, r.subject, r.relation, r.object, r.sentence,
                                     r.subject_from_metadata) for r in rels])
            n_ent, n_rel = n_ent + len(ents), n_rel + len(rels)
        return n_ent, n_rel

    def run_document(self, store, doc_id: int) -> tuple[int, int]:
        """Replace the entities and relations of one stored document."""
        company = store.conn.execute("SELECT COALESCE(company, ticker, '') FROM documents WHERE doc_id = ?",
                                     (doc_id,)).fetchone()[0]
        store.conn.execute("DELETE FROM entities WHERE doc_id = ?", (doc_id,))
        store.conn.execute("DELETE FROM relations WHERE doc_id = ?", (doc_id,))
        chunks = [tuple(r) for r in store.conn.execute(
            "SELECT chunk_id, doc_id, text FROM chunks WHERE doc_id = ? ORDER BY chunk_index", (doc_id,))]
        return self.run(store, chunks, company)
