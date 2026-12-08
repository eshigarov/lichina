"""Optional NER adapter (Natasha). Disabled unless installed and enabled in config."""

from __future__ import annotations

from .base import Finding

_MAP = {"PER": "PER", "ORG": "ORG", "LOC": "ADR"}


class NerDetector:
    name = "ner"

    def __init__(self) -> None:
        from natasha import (  # noqa: PLC0415  (optional dependency)
            Doc,
            MorphVocab,
            NewsEmbedding,
            NewsMorphTagger,
            NewsNerTagger,
            NewsSyntaxParser,
            Segmenter,
        )

        self._Doc = Doc
        self._segmenter = Segmenter()
        self._morph_vocab = MorphVocab()
        self._emb = NewsEmbedding()
        self._morph_tagger = NewsMorphTagger(self._emb)
        self._syntax_parser = NewsSyntaxParser(self._emb)
        self._ner_tagger = NewsNerTagger(self._emb)

    def detect(self, text: str) -> list[Finding]:
        doc = self._Doc(text)
        doc.segment(self._segmenter)
        doc.tag_morph(self._morph_tagger)
        doc.parse_syntax(self._syntax_parser)
        doc.tag_ner(self._ner_tagger)
        out: list[Finding] = []
        for span in doc.spans:
            kind = _MAP.get(span.type)
            if kind:
                out.append(Finding(span.start, span.stop, kind, span.text, priority=82))
        return out
