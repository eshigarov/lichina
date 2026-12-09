"""Optional NER adapter (Natasha). Disabled unless installed and enabled in config.

Natasha gives what regex cannot: entity boundaries for names and organisations
that have no fixed shape. It is heavy (~200 MB of models) and slower, so it stays
opt-in.
"""

from __future__ import annotations

from .base import Finding

_MAP = {"PER": "PER", "ORG": "ORG"}
_LEGAL_FORM = ("ООО", "ОАО", "ЗАО", "ПАО", "АО", "ИП", "ГУП", "МУП", "НКО", "ФГУП")
_ABBREV = __import__("re").compile(r"^[А-ЯЁ]{2,}$")
_SALUTATION = {"уважаемый", "уважаемая", "уважаемые", "дорогой", "дорогая", "господин", "госпожа"}
_ADDRESS_WORDS = {
    "улица",
    "ул",
    "проспект",
    "пр-т",
    "переулок",
    "пер",
    "площадь",
    "пл",
    "набережная",
    "наб",
    "шоссе",
    "ш",
    "бульвар",
    "б-р",
    "дом",
    "д",
    "город",
    "г",
}


class NerDetector:
    name = "ner"

    def __init__(self) -> None:
        from natasha import (  # noqa: PLC0415  (optional dependency)
            Doc,
            NewsEmbedding,
            NewsMorphTagger,
            NewsNERTagger,
            Segmenter,
        )

        self._Doc = Doc
        self._segmenter = Segmenter()
        emb = NewsEmbedding()
        self._morph_tagger = NewsMorphTagger(emb)
        self._ner_tagger = NewsNERTagger(emb)

    def detect(self, text: str) -> list[Finding]:
        doc = self._Doc(text)
        doc.segment(self._segmenter)
        doc.tag_morph(self._morph_tagger)
        # Syntax parsing is not needed for span extraction and costs ~2x.
        doc.tag_ner(self._ner_tagger)
        out: list[Finding] = []
        for span in doc.spans:
            kind = _MAP.get(span.type)
            if not kind:
                # LOC is deliberately ignored: the address regex already covers
                # real addresses, while bare city names are pure noise.
                continue
            if kind == "ORG" and not _looks_like_org(span.text):
                continue
            if kind == "PER" and not _looks_like_person(span.text):
                continue
            # Priority below the regex PER detector: a full "Фамилия Имя Отчество"
            # from rules must win over a shorter NER span.
            text = span.text
            start = span.start
            if kind == "PER":
                head = text.split()[0]
                if head.lower() in _SALUTATION and len(text.split()) > 1:
                    start += len(head) + 1
                    text = text[len(head) + 1 :]
            out.append(Finding(start, span.stop, kind, text, priority=74))
        return _merge_persons(text, out)


def _merge_persons(source: str, findings: list[Finding]) -> list[Finding]:
    """Glue adjacent PER spans: NER often splits "Афанасьева" and "Ольга"."""
    persons = sorted((f for f in findings if f.kind == "PER"), key=lambda f: f.start)
    others = [f for f in findings if f.kind != "PER"]
    merged: list[Finding] = []
    for f in persons:
        prev_end = merged[-1].end if merged else -1
        if (
            merged
            and f.start == prev_end + 1
            and prev_end < len(source)
            and source[prev_end] == " "
        ):
            prev = merged[-1]
            merged[-1] = Finding(
                prev.start, f.end, "PER", source[prev.start : f.end], prev.priority
            )
            continue
        merged.append(f)
    return others + merged


def _looks_like_org(value: str) -> bool:
    """Keep only organisations that carry a legal form or quotes.

    NER happily tags "ОУФМС" or a department name as ORG; without a filter that
    floods the output with false positives. Precision beats recall here.
    """
    words = value.split()
    if words and words[0].lower() in _ADDRESS_WORDS:
        return False
    if any(form in words for form in _LEGAL_FORM):
        return True
    if "«" in value or '"' in value:
        return True
    return not _ABBREV.match(value.strip()) and len(value) >= 4


def _looks_like_person(value: str) -> bool:
    """Reject hyphenated common nouns such as "Иван-чай"."""
    if "-" not in value:
        return True
    parts = value.split("-")
    return all(p[:1].isupper() for p in parts if p)
