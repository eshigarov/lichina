"""Address detection as a chain of marker tokens.

A single template ("г. Город, ул. X, д. N") covers only a fraction of real text.
Addresses are parsed as a sequence of marker+value pairs, then merged while the
separator between them is punctuation only. A chain counts as an address only if
it contains a street marker, or a city plus a house number.

Deterministic: no models, no network, fixed vocabulary of markers.
"""

from __future__ import annotations

import re

from .base import Finding

CITY, REGION, STREET, HOUSE, FLAT = "CITY", "REGION", "STREET", "HOUSE", "FLAT"

_ANCHORS: dict[str, str] = {
    "г": CITY,
    "город": CITY,
    "пос": CITY,
    "посёлок": CITY,
    "поселок": CITY,
    "с": CITY,
    "село": CITY,
    "дер": CITY,
    "деревня": CITY,
    "ст": CITY,
    "станица": CITY,
    "хут": CITY,
    "хутор": CITY,
    "аул": CITY,
    "обл": REGION,
    "область": REGION,
    "респ": REGION,
    "республика": REGION,
    "край": REGION,
    "ул": STREET,
    "улица": STREET,
    "пр": STREET,
    "пр-т": STREET,
    "проспект": STREET,
    "пер": STREET,
    "переулок": STREET,
    "бул": STREET,
    "бульвар": STREET,
    "ш": STREET,
    "шоссе": STREET,
    "наб": STREET,
    "набережная": STREET,
    "пл": STREET,
    "площадь": STREET,
    "алл": STREET,
    "аллея": STREET,
    "туп": STREET,
    "тупик": STREET,
    "проезд": STREET,
    "мкр": STREET,
    "микрорайон": STREET,
    "линия": STREET,
    "д": HOUSE,
    "дом": HOUSE,
    "стр": HOUSE,
    "строение": HOUSE,
    "корп": HOUSE,
    "корпус": HOUSE,
    "зд": HOUSE,
    "здание": HOUSE,
    "кв": FLAT,
    "квартира": FLAT,
    "кв-ра": FLAT,
    "офис": FLAT,
    "пом": FLAT,
    "помещение": FLAT,
    "комн": FLAT,
    "комната": FLAT,
    "подъезд": FLAT,
}

# Single letters and short forms collide with prepositions and abbreviations:
# "с ООО", "п 1", "2024 г". They are accepted only with a dot.
_REQUIRE_DOT = {
    "г",
    "с",
    "д",
    "п",
    "ш",
    "ст",
    "пл",
    "зд",
    "пом",
    "комн",
    "хут",
    "аул",
    "туп",
    "мкр",
    "обл",
    "респ",
    "дер",
    "пос",
    "кв",
}

# "пр. 40 лет Октября", "ул. 8 Марта": a street name may start with a number
# followed by lowercase words and a capitalised last word.
_NUM_STREET = re.compile(r"[ \t]+(?:[а-яё]{2,8}[ \t]+){0,2}[А-ЯЁ][\w\-]*")

_LEGAL = {"ооо", "ао", "пао", "зао", "оао", "ип", "гуп", "муп", "нко", "фгуп"}

_ALT = "|".join(sorted((re.escape(a) for a in _ANCHORS), key=len, reverse=True))
_NAME = r"[А-ЯЁA-Z][\w\-]*(?:\s+(?:[А-ЯЁA-Z][\w\-]*|\d{1,3})){0,2}"
_NUM = r"\d{1,5}[а-яА-Яa-zA-Z]?(?:/\d{1,3})?"

# Case-insensitivity applies to the marker only: the value must start with a
# capital letter, otherwise "передать" parses as "пер" + name.
_PATTERN = re.compile(
    rf"(?<![\w-])(?P<anchor>(?i:{_ALT}))(?P<dot>\.?)(?P<sep>[ \t]*)"
    rf"(?:(?P<num>{_NUM})|(?P<name>{_NAME}))?"
)

# "Хабаровский край", "Ростовская область" — the marker follows the name.
_REGION_SUFFIX = re.compile(
    r"[А-ЯЁ][\w\-]+(?:\s+[А-ЯЁ][\w\-]+)?\s+(?:край|область|обл\.|республика|респ\.)"
)

# "Бологое, пер. Городская 149" — city without a marker, separated by a comma.
_CITY_BEFORE = re.compile(r"([А-ЯЁ][а-яё\-]+(?:-[А-ЯЁ][а-яё\-]+)?),\s*$")

# Gap that may still belong to one address: punctuation and an optional short
# parenthetical ("(Бурят.)"). Letters are deliberately not allowed: "и", "это"
# would glue two different addresses together.
_GAP = re.compile(r"^\s*(?:\([^)]{0,20}\)\s*)?[\s,;.\-]{0,4}$")

_STREET_STOP = {
    "в",
    "на",
    "с",
    "по",
    "из",
    "к",
    "о",
    "об",
    "у",
    "за",
    "от",
    "до",
    "для",
    "при",
    "без",
    "под",
    "над",
    "про",
    "через",
    "это",
    "не",
    "и",
    "а",
    "или",
}


class _Seg:
    __slots__ = ("start", "end", "kind")

    def __init__(self, start: int, end: int, kind: str) -> None:
        self.start = start
        self.end = end
        self.kind = kind


def _segments(text: str) -> list[_Seg]:
    out: list[_Seg] = []
    for m in _PATTERN.finditer(text):
        raw = m.group("anchor")
        anchor = raw.lower()
        has_dot = bool(m.group("dot"))
        kind = _ANCHORS.get(anchor)
        if kind is None:
            continue
        if anchor in _REQUIRE_DOT and not has_dot:
            continue

        num, name = m.group("num"), m.group("name")
        if name and name.lower() in _LEGAL:
            continue

        if kind is CITY:
            before = text[: m.start()].rstrip()
            if anchor == "г" and before[-1:].isdigit():
                continue
            if not name:
                continue
        elif kind == REGION:
            if not name:
                continue
        elif kind == STREET:
            if not name and not has_dot:
                continue
        elif kind == HOUSE:
            if not num:
                # "д. Костомукша" is a village, not a house
                if anchor == "д" and name and name[:1].isupper():
                    kind = CITY
                else:
                    continue
        elif kind == FLAT and not num:
            continue

        end = m.end() if (num or name) else m.end("anchor")

        if kind == STREET and num and not name:
            extra = _NUM_STREET.match(text[end:])
            if extra:
                end += extra.end()

        if kind == STREET and not name and has_dot:
            # "наб. абрикосовая 66": lowercase street names appear in real text.
            # Stop before the next marker word so "кв" is not swallowed.
            cursor = m.end("sep")
            head = re.compile(r"[а-яё]{3,}").match(text, cursor)
            if head and head.group(0) not in _STREET_STOP:
                cursor = head.end()
                for _ in range(2):
                    nxt = re.compile(r"[ \t]+([а-яё0-9\-]{2,})").match(text, cursor)
                    if not nxt or nxt.group(1) in _ANCHORS:
                        break
                    cursor = nxt.end()
                end = cursor

        if kind == STREET and (num or name):
            # "пр. 9 Января 10", "ул. 8 Марта 52": the house number has no marker
            extra_num = re.match(r"[ \t]+\d{1,4}[а-яА-Яa-zA-Z]?(?![\w-])", text[end:])
            if extra_num:
                end += extra_num.end()

        out.append(_Seg(m.start(), end, kind))

    for m in _REGION_SUFFIX.finditer(text):
        tail = m.group(0).rsplit(None, 1)[-1].lower().rstrip(".")
        if tail in {"край", "область", "обл", "республика", "респ"}:
            out.append(_Seg(m.start(), m.end(), REGION))

    out.sort(key=lambda s: s.start)
    return out


def _chains(text: str, segs: list[_Seg]) -> list[list[_Seg]]:
    chains: list[list[_Seg]] = []
    for seg in segs:
        if chains:
            prev = chains[-1][-1]
            gap = text[prev.end : seg.start]
            if seg.start >= prev.end and len(gap) <= 24 and _GAP.match(gap):
                chains[-1].append(seg)
                continue
        chains.append([seg])
    return chains


def _is_address(chain: list[_Seg]) -> bool:
    kinds = {s.kind for s in chain}
    if STREET in kinds:
        return True
    return CITY in kinds and HOUSE in kinds


class AddressDetector:
    name = "address-chain"

    def detect(self, text: str) -> list[Finding]:
        out: list[Finding] = []
        for chain in _chains(text, _segments(text)):
            if not _is_address(chain):
                continue
            start, end = chain[0].start, chain[-1].end
            if chain[0].kind == STREET:
                m = _CITY_BEFORE.search(text[:start])
                if m:
                    start = m.start()
            while end > start and text[end - 1].isspace():
                end -= 1
            value = text[start:end]
            if len(value) < 5:
                continue
            # A bare street ("ул. Попова") is a location mention, not an address.
            if not any(ch.isdigit() for ch in value) and HOUSE not in {s.kind for s in chain}:
                continue
            out.append(Finding(start, end, "ADR", value, priority=76))
        return out
