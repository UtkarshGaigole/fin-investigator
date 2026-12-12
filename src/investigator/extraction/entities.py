"""Named entities (requirement A4): a pretrained spaCy model (en_core_web_sm), no training.

Kept types: ORG, MONEY, DATE, PERCENT, PRODUCT, GPE. Offsets are characters within the input text.
The tagger and lemmatizer are switched off (NER does not need them); the parser stays because relations.py works
sentence by sentence.
"""
from __future__ import annotations

KEEP = ("ORG", "MONEY", "DATE", "PERCENT", "PRODUCT", "GPE")
MODEL = "en_core_web_sm"


def load_nlp(model: str = MODEL):
    import spacy
    return spacy.load(model, disable=["tagger", "attribute_ruler", "lemmatizer"])


def entities(doc) -> list[tuple[str, str, int, int]]:
    """(text, label, start_char, end_char) of a spaCy Doc's entities of the kept types."""
    return [(e.text, e.label_, e.start_char, e.end_char) for e in doc.ents if e.label_ in KEEP]
