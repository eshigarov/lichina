"""Checksum-valid synthetic identifiers for tests."""

from __future__ import annotations


def inn10(base: str = "770708389") -> str:
    w = (2, 4, 10, 3, 5, 9, 4, 6, 8)
    c = sum(int(d) * x for d, x in zip(base, w, strict=False)) % 11 % 10
    return base + str(c)


def inn12(base: str = "500100732259") -> str:
    b = base[:10]
    w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c1 = sum(int(d) * x for d, x in zip(b, w1, strict=False)) % 11 % 10
    b2 = b + str(c1)
    w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c2 = sum(int(d) * x for d, x in zip(b2, w2, strict=False)) % 11 % 10
    return b2 + str(c2)


def snils(base: str = "112233445") -> str:
    total = sum(int(d) * (9 - i) for i, d in enumerate(base))
    if total > 101:
        total %= 101
    if total in (100, 101):
        total = 0
    return f"{base[:3]}-{base[3:6]}-{base[6:9]} {total:02d}"


def ogrn(base13: str = "1027700132195") -> str:
    return base13


def card(body: str = "427612345678901") -> str:
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return body + str((10 - total % 10) % 10)
