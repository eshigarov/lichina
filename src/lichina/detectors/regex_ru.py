"""Rule-based detectors for Russian PII.

Precision-first: identifiers that collide with arbitrary numbers (INN, OGRN, KPP,
account, BIK, ZIP) require a nearby label or a valid checksum.
"""

from __future__ import annotations

import re

from .base import Finding
from .checksums import inn10, inn12, luhn, ogrn, snils

_LABEL = r"(?:ИНН|инн|ИНН\s*[:№]?\s*)"
# Cards are either grouped in fours or a bare 16-digit number. This keeps
# 13/15-digit OGRN from being mistaken for a card.
_CARD_SEP = re.compile(r"(?<!\d)\d{4}([ \-])\d{4}\1\d{4}\1\d{1,7}(?!\d)")
_CARD_PLAIN = re.compile(r"(?<!\d)\d{16}(?!\d)")
_PHONE = re.compile(r"(?<![\d+])(?:\+7|8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
# Passport forms: "45 10 123456", "45 10 № 123456", "4510 № 123456".
# Groups must be separated, otherwise any 10-digit number would match.
_PASSPORT = re.compile(r"(?<![\d])(?:\d{2}\s\d{2}\s?№?\s?\d{6}|\d{4}\s*№\s*\d{6})(?![\d])")
_INN = re.compile(r"(?<!\d)\d{10}(?:\d{2})?(?!\d)")
_OGRN = re.compile(r"(?<!\d)\d{13}(?:\d{2})?(?!\d)")
_KPP = re.compile(r"(?<!\d)\d{4}[0-9A-ZА-Я]{2}\d{3}(?!\d)", re.IGNORECASE)
_BIK = re.compile(r"(?<!\d)\d{9}(?!\d)")
_ACC = re.compile(r"(?<!\d)\d{20}(?!\d)")
_ZIP = re.compile(r"(?<!\d)\d{6}(?!\d)")
_ADDRESS = re.compile(
    r"(?:^|(?<=[\s,;.(]))(?:г|гор|город)\.?\s*[А-ЯЁ][а-яё\-]+"
    r"(?:[,\s]+(?:ул|улица|пер|пр-т|проспект|ш|шоссе|наб|набережная|пл|площадь|б-р|бульвар)\.?\s*"
    r"[А-ЯЁа-яё0-9\- ]{1,39}"
    r"(?:[,\s]+(?:д|дом|стр|корп|кв)\.?\s*\d+[А-Яа-я]?)*)",
    re.UNICODE,
)

_LABELS = {
    "INN": re.compile(r"(?:ИНН|инн)\s*[:№]?\s*$", re.IGNORECASE),
    "OGRN": re.compile(r"(?:ОГРН|огрн|ОГРНИП)\s*[:№]?\s*$", re.IGNORECASE),
    "KPP": re.compile(r"(?:КПП|кпп)\s*[:№]?\s*$", re.IGNORECASE),
    "BIK": re.compile(r"(?:БИК|бик)\s*[:№]?\s*$", re.IGNORECASE),
    "ACC": re.compile(r"(?:р/с|расч[её]т\w*\s*сч[её]т|сч[её]т)\s*[:№]?\s*$", re.IGNORECASE),
    "ZIP": re.compile(r"(?:индекс|инд\.)\s*[:№]?\s*$", re.IGNORECASE),
}


def _labelled(text: str, start: int, kind: str, window: int = 28) -> bool:
    head = text[max(0, start - window) : start]
    return bool(_LABELS[kind].search(head))


def _emit(text: str, m: re.Match[str], kind: str, priority: int) -> Finding:
    return Finding(m.start(), m.end(), kind, m.group(0), priority)


class RegexDetector:
    name = "regex-ru"

    def detect(self, text: str) -> list[Finding]:
        out: list[Finding] = []

        for m in _EMAIL.finditer(text):
            out.append(_emit(text, m, "EML", 100))

        for m in _CARD_SEP.finditer(text):
            if luhn(m.group(0)) and not ogrn(m.group(0)):
                out.append(_emit(text, m, "CRD", 95))
        for m in _CARD_PLAIN.finditer(text):
            if luhn(m.group(0)):
                out.append(_emit(text, m, "CRD", 95))

        for m in _PASSPORT.finditer(text):
            out.append(_emit(text, m, "PSP", 90))

        for m in _PHONE.finditer(text):
            out.append(_emit(text, m, "TEL", 80))

        for m in _INN.finditer(text):
            raw = m.group(0)
            ok = inn12(raw) if len(raw) == 12 else inn10(raw)
            if ok or _labelled(text, m.start(), "INN"):
                out.append(_emit(text, m, "INN", 88))

        for m in _OGRN.finditer(text):
            if ogrn(m.group(0)) or _labelled(text, m.start(), "OGRN"):
                out.append(_emit(text, m, "OGR", 86))

        for m in re.finditer(r"(?<!\d)\d{3}-\d{3}-\d{3}[\s-]?\d{2}(?!\d)", text):
            if snils(m.group(0)):
                out.append(_emit(text, m, "SNL", 90))

        for m in _KPP.finditer(text):
            if _labelled(text, m.start(), "KPP"):
                out.append(_emit(text, m, "KPP", 70))

        for m in _BIK.finditer(text):
            if _labelled(text, m.start(), "BIK"):
                out.append(_emit(text, m, "BIK", 70))

        for m in _ACC.finditer(text):
            if _labelled(text, m.start(), "ACC"):
                out.append(_emit(text, m, "ACC", 72))

        for m in _ZIP.finditer(text):
            if _labelled(text, m.start(), "ZIP"):
                out.append(_emit(text, m, "ZIP", 45))

        for m in _ADDRESS.finditer(text):
            out.append(_emit(text, m, "ADR", 60))

        return out
